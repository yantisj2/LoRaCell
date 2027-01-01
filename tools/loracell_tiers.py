#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived simulation data CC BY 4.0.
"""Two-tier LoRaCell 2G. Four elevated MR sites, local SR cells, no WAN."""
import argparse
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache
import json
from pathlib import Path
import random
from types import SimpleNamespace
from unittest.mock import patch

import loracell_neighbor as nr
from loracell_neighbor import b, fb, lc, pr, sp, tr, S, START, END

B,H=fb.B,fb.HOUR
CUT=START+H//2
RESTORE=CUT+H//4
# Disjoint links in each round share time. All backbone radios are half duplex.
PAIRS=(((0,1),(2,3)),((0,3),(1,2)),((0,2),(1,3)))
ROUNDS={'star':(((0,1),),((0,2),),((0,3),)),
        'line':(PAIRS[0],((1,2),)), 'ring':PAIRS[:2],'mesh':PAIRS}
# Number of feeder lanes at each high site, then extension indices with an
# additional long-range feeder. Radio 0 handles access and the first lane.
PLANS={'lean':(1,()),'split':(2,()),'reserved':(2,()),'wide':(3,()),'town':(2,(1,)),
       'fringe':(2,(5,)),'mixed':(2,(1,5)),'dual':(2,(1,2,3,4,5)),
       'focus':(2,()),'one':(2,(1,))}
# Planned private turns per hour per high site, town and quiet extension.
LOADS={'field':(120,24,3),'busy':(144,240,12),'event':(144,1200,12),
       'sensors':(120,24,3),'coastal':(120,24,3),'solo':(120,24,3)}
HUBS=tuple(range(4))
PARENT={i:i%4 for i in range(24)}
ORDER=tuple(range(4,24))
BANDS=('high','town','quiet')


def band(i):
    return BANDS[min(i//len(HUBS),2)]


@dataclass(frozen=True)
class Case:
    graph:str='ring'
    plan:str='split'
    load:str='field'
    cut:bool=False
    rf:str='poor'

    def __post_init__(self):
        if self.graph not in ROUNDS or self.plan not in PLANS or self.load not in LOADS:
            raise ValueError('unknown topology, radio mix or workload')
        if self.rf not in ('poor','equal','clear','access'):
            raise ValueError('unknown placement')

    @property
    def lanes(self):
        return PLANS[self.plan][0]

    @property
    def dual(self):
        return PLANS[self.plan][1]

    @property
    def upgraded(self):
        return (4,) if self.plan=='one' else tuple(i for i in ORDER if i//4 in self.dual)

    @property
    def boards(self):
        return 20+4*(self.lanes+1)+len(self.upgraded)

    def radios_at(self,i):
        return self.lanes+1 if i in HUBS else 1+int(i in self.upgraded)

    def feeders(self,tick,pair):
        # Stable lanes can reflect a known busy venue. No queue knowledge.
        for h in HUBS:
            for lane in range(self.lanes):
                row=((tick*2+pair)*self.lanes+lane)%5
                if self.plan=='reserved' or (self.plan=='focus' and h==0):
                    row=0 if lane==0 else 1+(tick*2+pair)%4
                yield 4*row+h,lane

    def dedicated(self,tick,pair):
        row=self.dual[(tick*2+pair)%len(self.dual)]
        return [4*(row-1)+h for h in HUBS if 4*row+h in self.upgraded]

    def demand(self,i):
        k=min(i//4,2)
        return (1200,.80) if self.load=='solo' and i==4 else (LOADS[self.load][k],(.35,.65,.25)[k])

    def clients_at(self,i):
        return (48,24,24 if self.load=='sensors' else 8)[min(i//len(HUBS),2)]

    def publication_clock(self,rng,seed):
        return rng

    @property
    def target(self):
        if self.load=='coastal':
            return 27
        h,t,q=LOADS[self.load]
        return 4*h+4*t+16*q+(1200-t if self.load=='solo' else 0)


def population(a):
    # Keep the full seat geometry even where only a few users register.
    cells=[b.profiles.cell_shape('MR' if i in HUBS else 'SR',0) for i in PARENT]
    home,seats=[],[]
    for i,c in enumerate(cells):
        seats.append(range(len(home),len(home)+c['seats']))
        home.extend([i]*c['seats'])
    net=SimpleNamespace(home=home,seats=seats,cells=cells,members={},events=[],
                        tracker=SimpleNamespace(venue=len(HUBS),edge=()))
    return net,SimpleNamespace(paths=(),hubs=set(PARENT),parent={}),defaultdict(list)


def flows(a):
    # Shuffled pairs avoid self-routes while preserving every site's
    # symmetric remote demand. One six-turn dialogue uses two remote ends.
    def generate(sim,rates,local,rng):
        if a.load=='coastal':
            # Keep the four-hour run an integral number of six-turn chats.
            weights=[LOADS[a.load][min(i//4,2)] for i in PARENT]
            for _ in range(18):
                i=rng.choices(range(24),weights)[0]
                j=i
                if rng.random()>(.35,.65,.25)[min(i//4,2)]:
                    while j==i:
                        j=rng.choices(range(24),weights)[0]
                yield i,j
            return
        ends=[]
        for i in PARENT:
            rate,share=a.demand(i)
            count=rate*4//6
            near=round(count*share)
            yield from [(i,i)]*near
            ends.extend([i]*(2*(count-near)))
        rng.shuffle(ends)
        for j in range(0,len(ends),2):
            if ends[j]==ends[j+1]:
                options=[k for k in range(j+2,len(ends)) if ends[k]!=ends[j]]
                if not options:
                    options=[k for k in range(j) if ends[k]!=ends[j] and ends[k^1]!=ends[j]]
                x=rng.choice(options)
                ends[x],ends[j+1]=ends[j+1],ends[x]
        for i,j in zip(ends[::2],ends[1::2]):
            assert i!=j
            yield i,j
    return generate


@lru_cache(None)
def links(a):
    return tuple((i,PARENT[i]) for i in ORDER)+sum(ROUNDS[a.graph],())


def layout(a):
    return HUBS,PARENT,links(a),a.boards


@lru_cache(None)
def next_hop(a,broken):
    adj=defaultdict(list)
    for x,y in links(a):
        if broken and (x,y)==(0,1):
            continue
        adj[x].append(y)
        adj[y].append(x)
    routes={}
    for src in PARENT:
        todo=deque([src])
        seen={src}
        while todo:
            u=todo.popleft()
            for v in sorted(adj[u]):
                if v in seen:
                    continue
                seen.add(v)
                routes[src,v]=v if u==src else routes[src,u]
                todo.append(v)
    return routes


def schedule(a,shapes,tick):
    # Keep every client position from the expanded frame.
    events=shapes[tick%18][0]
    out=[e for e in events if e[0]!='R']+lc.return_slots(events,True)
    at=next(t for k,r,t,_,_ in events if k=='F' and r=='LR')
    out.append(('D','SR',at,2,tr.rf(8,108)+30000))
    def turn(t,sf,entries):
        out.append(('R',(sf,tuple(entries)),t,1,tr.rf(sf,216)+30000))
    turns=[(t,r.endswith('>')) for k,r,t,n,w in events if k=='R' and 'SR' in r]
    assert len(turns)==4
    for j,(t,up) in enumerate(turns):
        turn(t,7,[(e,up,0,l,3*(j//2)+l) for e,l in a.feeders(tick,j//2)])
    if a.dual:
        for j,t in enumerate((650000,8200000)):
            for up,dt in ((True,0),(False,420000)):
                turn(t+dt,9,[(e,up,1,1,6+j) for e in a.dedicated(tick,j)])
    rounds=ROUNDS[a.graph]
    for j in range(6):
        pairs=rounds[j%len(rounds)]
        for up,dt in ((True,0),(False,420000)):
            turn(520000+j*1500000+dt,9,
                 [(links(a).index(e),up,a.radios_at(e[0])-1,a.radios_at(e[1])-1,8+j)
                  for e in pairs])
    return sorted(out,key=lambda e:e[2])


def check(a,events):
    occupied=Counter()
    for k,r,t,n,w in events:
        assert t+n*w<=B
        if k=='R' and isinstance(r[0],str):
            k,r='A',r[1]
        if k!='R':
            users=[(i,0) for i in PARENT if ('MR' if i in HUBS else 'SR')==r]
        else:
            sf,entries=r
            users=[]
            assert w==tr.rf(sf,216)+30000 and w-30000<=400000
            for e,up,l,h,pos in entries:
                x,y=links(a)[e]
                users.extend(((x,l),(y,h)))
        for site,board in users:
            assert 0<=board<a.radios_at(site)
            assert occupied[site,board]<=t,(site,board,k,r,t,occupied[site,board])
            occupied[site,board]=t+n*w
    return True


def placement(a,i):
    return 0 if i<2*len(HUBS) or a.rf=='clear' else (2,3,4,5)[i//len(HUBS)-2]


def erasure(a,x,y,sf,tick):
    if x in HUBS:
        if a.cut and (x,y)==(0,1) and CUT<=tick*B<RESTORE:
            return 100
        return 3
    if a.rf in ('clear','access'):
        return 5
    row=x//len(HUBS)
    if row>=4 and (tick+17*x)%180<6:
        return 100
    if sf==9 and a.rf!='equal':
        return (5,6,7,8,10)[row-1]
    return (10,15,20,25,35)[row-1]


class Router(nr.Router):
    def __init__(self,m):
        super().__init__(m)
        self.draws={(e,d):random.Random(72400000*m.a.seed+10000*x+100*y+int(d))
                    for e,(x,y) in enumerate(self.edges) for d in (True,False)}
        self.config={k:replace(self.a,loss=k) for k in range(101)}
        self.incidence=Counter()
        self.busy=Counter()
        self.ready={}

    def forward(self,site,t,kind,expiry,targets,body):
        if t>=min(expiry,self.end):
            self.c[tr.NAMES[kind]+'_expired']+=1
            return
        a=self.m.test
        broken=a.cut and CUT+3*B<=t<RESTORE+3*B
        routes=next_hop(a,broken)
        batches=defaultdict(list)
        for dst in targets:
            if dst==site:
                if kind==tr.GROUP:
                    assert (body,site) not in self.ready
                    self.ready[body,site]=t
                super().forward(site,t,kind,expiry,(site,),body)
                continue
            # Leave isolated traffic on its usual bounded custody queue.
            hop=routes[site,dst] if (site,dst) in routes else next_hop(a,False)[site,dst]
            batches[hop].append(dst)
        for hop,targets in batches.items():
            self.routes[site,hop].put((t,kind,expiry,tuple(targets),body),self.c)

    def turn(self,role,t,width):
        sf,entries=role
        for entry in entries:
            e,up,lo,hi,_=entry
            x,y=self.edges[e]
            self.a=self.config[erasure(self.m.test,x,y,sf,t//B)]
            self.noise=self.draws[e,up]
            before=self.c['rf_tx']
            super().turn((sf,(entry,)),t,width)
            if self.c['rf_tx']>before:
                self.busy['core' if x in HUBS else 'extra' if lo else 'shared']+=self.c['rf_tx']-before

    def deliver(self,item,up,i,t):
        if START<=t<END:
            x,y=self.edges[i]
            self.incidence[x]+=1
            self.incidence[y]+=1
        super().deliver(item,up,i,t)


class Towers(nr.Diversity):
    def admit(self,level,case,burst):
        self.start(lc.sb.SELECTED_TIMER,burst,'mask')
        with patch.object(lc.load,'flows',flows(self.test)):
            lc.load.demand(self,{},'mixed',self.talkers)
        self.done={}
        self.census=[Counter() for _ in self.cells]
        self.forwarded=[set() for _ in self.cells]
        self.clients.intersection_update(self.enrolled)
        for group in list(self.by_role.values())+self.poll+list(self.buckets.values()):
            group.intersection_update(self.enrolled)
        assert self.clients|self.live==self.enrolled
        self.filled=Counter()

    def subscribers(self):
        rng=random.Random(self.a.seed+53311)
        self.talkers=[]
        for i,seats in enumerate(self.users):
            count=self.test.clients_at(i)
            self.talkers.append(rng.sample(seats,count))
        self.enrolled=set().union(*self.talkers)
        self.reserve.intersection_update(self.enrolled)
        def group(sites):
            return {i:tuple(rng.sample(self.talkers[i],len(self.talkers[i])//4)) for i in sites}
        for topic in ('regional','weather'):
            self.net.members[topic]=group(PARENT)
        self.net.events=[group(i for i in PARENT if PARENT[i]==h) for h in HUBS]
        regional,event=(90,0) if self.test.load=='coastal' else (30,12)
        clock=self.test.publication_clock(rng,self.a.seed)
        for topic,g,rate in [('weather',self.net.members['weather'],4),
                             ('regional',self.net.members['regional'],regional),
                             *(('event',g,event) for g in self.net.events)]:
            for j in range(4*rate):
                born=17*H+(j*H//rate if topic=='weather' else clock.randrange(4*H))
                u=-1 if topic=='weather' else rng.choice(g[rng.choice(list(g))])
                p=b.Post(born,u,topic,dict(g),0,born+(900*S if u<0 else H))
                self.traffic[born//B].append(p)

    def region(self,a):
        self.test=a
        rx=nr.Case('stagger')
        run=rx.run()
        self.case=replace(run.event().case(),cells=len(PARENT))
        self.originals,self.receipts,self.landed,self.ups={},{},{},{}
        self.issued=set()
        self.returns=defaultdict(dict)
        self.unconfirmed=[]
        self.calendar={}
        peers,power=nr.paired_links(self)
        for u,i in enumerate(self.home):
            loss=placement(a,i)
            self.radio.power[u]-=loss
            self.radio.estimate[u]-=loss
            power[u]-=placement(a,peers[i])
            if loss and self.radio.estimate[u]<6:
                self.radio.tier[u]='weak'
        self.subscribers()
        self.setup_case('resident',lc.RETURN['expanded'],120,6)
        self.weak=[u for u in self.weak if u in self.enrolled]
        self.group_offer=[p for ps in self.traffic.values() for p in ps if p.topic in b.TOPICS]
        self.setup_spare(run.event()).events_setup('full',0 if a.load=='coastal' else 8).configure_rescue(run)
        with patch.object(nr,'paired_links',return_value=(peers,power)):
            self.setup_diversity(rx)
        self.router=Router(self)
        return self


@contextmanager
def model(a):
    with nr.packet_types(),patch.object(b,'fixture',population), \
         patch.object(lc,'layout',lambda case:layout(a)), \
         patch.object(lc,'timetable',lambda case,shapes,tick:schedule(a,shapes,tick)), \
         patch.object(lc,'check',lambda case,events:check(a,events)), \
         patch.object(lc.frame.packed,'grant_size',pr.priority_grant):
        yield


def build(a,seed):
    return lc.conv.scenario('dense','double',seed,simulation=Towers).region(a)


def score(m):
    c=nr.score(m)
    r=m.router
    for group in m.groups:
        first=group[0]
        if not START<=first.born<END:
            continue
        close=first.born+H
        x,y=m.home[first.sender],next(iter(first.targets))
        if CUT<=first.born<RESTORE and PARENT[x]!=PARENT[y]:
            c['cut_requests']+=1
            c['cut60']+=m.done.get(first.serial,close)-first.born<=60*S
            c['cut180']+=m.done.get(first.serial,close)-first.born<=180*S
            c['cut_done']+=m.done.get(first.serial,close)<close
        for p in group:
            i=m.home[p.sender]
            end=m.done.get(p.serial,close) if p in m.generated else close
            proof=m.receipts.get(p)
            k=band(i)
            c[k+'_n']+=1
            c[k+'_ok']+=end<close
            c[k+'_ack']+=proof is not None and m.done.get(proof.serial,close)<close
            c[k+'_fast']+=end<close and end-p.born<=60*S
    for u,t in m.issued:
        if START<=t<END:
            i=m.home[u]
            for k in (band(i),'row'+str(i//len(HUBS))):
                c[k+'_sample']+=1
                c[k+'_fresh']+=m.landed.get((u,t),t+H)-t<180*S
                c[k+'_landed']+=(u,t) in m.landed
    for p in m.group_offer:
        if START<=p.born<END:
            for i in p.targets:
                elapsed=r.ready.get((p,i),p.born+H)-p.born
                c['branch60']+=elapsed<=60*S
                if p.topic=='regional' and CUT<=p.born<RESTORE and PARENT[m.home[p.sender]]!=PARENT[i]:
                    c['cut_groups']+=1
                    c['cut_groups60']+=elapsed<=60*S
    for p in m.alarms:
        if START<=p.born<END:
            k=band(m.home[p.sender])
            c[k+'_critical']+=1
            c[k+'_received']+=p in m.alarm_done
    for i in PARENT:
        k=band(i)
        c[k+'_links']+=r.incidence[i]
        c[k+'_air']+=m.census[i]['air_us']
    c['link_ends']=sum(r.incidence.values())
    c['peak_link_ends']=max(r.incidence.values(),default=0)
    c.update(r.busy)
    c['erased']=r.c['erased']
    assert c['shared']+c['extra']+c['core']==c['rf_tx']
    assert sum(c[k+'_n'] for k in BANDS)==c['all_planned']
    assert sum(c[k+'_ack'] for k in BANDS)==c['all_verified']
    assert c['branch60']<=c['reached']<=c['branches']
    assert c['boards']==m.test.boards
    return c


def simulate(a,seed):
    with model(a):
        m=build(a,seed)
        assert m.period==6 and m.radio.margin==m.radio.rx==0
        assert len(m.groups)*6==4*a.target
        m.run().summary()
    lc.audit(m)
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    assert len(m.landed)==m.stats['sensor_core']
    return score(m)


def job(args):
    a,seed,cache=args
    if cache:
        path=Path(cache)/('-'.join(map(str,(*vars(a).values(),seed)))+'.json')
        if path.exists():
            result=json.loads(path.read_text())
            assert result['case']==vars(a) and result['seed']==seed
            return result
    result=dict(case=vars(a),seed=seed,c=simulate(a,seed))
    if cache:
        with path.open('x') as f:
            json.dump(result,f)
    return result


def study():
    # Eight seeds for the main siting and resilience comparisons.
    for work in ('field','busy','event','sensors'):
        for p in ('lean','split','reserved','wide','town','fringe','mixed','dual'):
            yield Case('ring',p,work),8 if work in ('field','event') else 4
    for work in ('field','event'):
        for g in ROUNDS:
            for cut in (False,True):
                if cut or g!='ring':
                    yield Case(g,'split',work,cut),8
        for p,rf in (('split','clear'),('split','access'),('town','equal'),('fringe','equal')):
            yield Case('ring',p,work,False,rf),4
    for p in ('lean','split','reserved','town','dual'):
        yield Case('ring',p,'coastal'),4
    for p in ('split','focus','one','town'):
        yield Case('ring',p,'solo'),8
    for g in ROUNDS:
        for cut in (False,True):
            if cut or g!='ring':
                yield Case(g,'town','event',cut),8


def aggregate(a,rows):
    assert rows and len({r['seed'] for r in rows})==len(rows)
    c=Counter()
    for r in rows:
        assert r['case']==vars(a)
        c.update(r['c'])
    h=2*len(rows)
    assert c['alarm_n']==(0 if a.load=='coastal' else 192*h)
    assert c['clients']==(672 if a.load=='sensors' else 416)*len(rows)
    assert c['samples']==40*c['clients']
    assert c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
    out=dict(**vars(a),seeds=' '.join(str(r['seed']) for r in rows),hours=h,
             full_hours=2*h,radios=a.boards,dual_sr=len(a.upgraded),core_radios=a.lanes+1,
             clients=c['clients']//len(rows),target_h=a.target)
    for k in ('all_planned','submitted','all_delivered','all_verified','all_ten','all_minute',
              'remote_planned','across_planned','across_verified','dialogs','return6',
              'blocked','failed_from_SR','at_origin','at_trunk','at_receiver',
              'samples','fresh','landed','publications','branches','reached','branch60',
              'group_wanted','group_heard','urgent_n','urgent_verified','alarm_n','alarm_done',
              'via_only','silent','cut_requests','cut60','cut180','cut_done','cut_groups','cut_groups60'):
        out[k]=c[k]
    for k in ('all_planned','all_delivered','all_verified'):
        out[k+'_h']=round(c[k]/h,2)
    out['verified_per_radio_h']=round(c['all_verified']/(a.boards*h),2)
    for key,cols in (('all_planned',('all_delivered','all_verified','all_ten','all_minute')),
                     ('dialogs',('return6',)),('across_planned',('across_verified',)),
                     ('samples',('fresh','landed')),('branches',('branch60','reached')),
                     ('group_wanted',('group_heard',)),('alarm_n',('alarm_done',)),
                     ('urgent_n',('urgent_verified',)),('cut_requests',('cut60','cut180','cut_done')),
                     ('cut_groups',('cut_groups60',))):
        for col in cols:
            out[col+'_pct']=b.pct(c[col],c[key])
    out['link_ends']=c['link_ends']
    out['busiest_share_pct']=b.pct(c['peak_link_ends'],c['link_ends'])
    for k in BANDS:
        out[k+'_links_pct']=b.pct(c[k+'_links'],c['link_ends'])
        out[k+'_tx_s_site_h']=round(c[k+'_air']/(h*S*(16 if k=='quiet' else 4)),3)
        for d,keys in (('n',('ack','fast')),('sample',('fresh','landed')),('critical',('received',))):
            out[k+'_'+d]=c[k+'_'+d]
            for key in keys:
                out[k+'_'+key+'_pct']=b.pct(c[k+'_'+key],c[k+'_'+d])
    for j in range(1,6):
        k='row'+str(j)
        out[k+'_fresh_pct']=b.pct(c[k+'_fresh'],c[k+'_sample'])
        out[k+'_landed_pct']=b.pct(c[k+'_landed'],c[k+'_sample'])
    for k in ('rf_tx','erased','retry','wifi_fail','post_drops','receipt_drops',
              'sample_drops','group_drops','shared','extra','core','overflow','backlog'):
        out[k]=c[k]
    for k in ('client','down','ctrl','feeder','triangle'):
        out[('backbone' if k=='triangle' else k)+'_tx_s_h']=round(c[k+'_us']/(2*h*S),3)
    out['peak_site_tx_s']=round(max(r['c']['peak'] for r in rows)/S,3)
    out['peak_queue']=max(r['c']['queue_peak'] for r in rows)
    pct=[b.pct(r['c']['all_verified'],r['c']['all_planned']) for r in rows if r['c']['all_planned']]
    out['min_verified_pct']=min(pct,default=None)
    out['max_verified_pct']=max(pct,default=None)
    out['license']='CC BY 4.0, Jonathan Yantis'
    return out


def main():
    from multiprocessing import Pool
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--graph',choices=ROUNDS,default='ring')
    p.add_argument('--plan',choices=PLANS,default='split')
    p.add_argument('--load',choices=LOADS,default='field')
    p.add_argument('--cut',action='store_true',help='interrupt link 0 to 1 for 15 minutes')
    p.add_argument('--rf',choices=('poor','clear','access','equal'),default='poor')
    p.add_argument('--seeds',type=int,nargs='+')
    p.add_argument('--cache',type=Path,help='fresh directory or matching version of this study')
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',action='store_true')
    args=p.parse_args()
    if args.workers<1 or args.seeds and len(set(args.seeds))!=len(args.seeds):
        p.error('choose positive worker count and distinct seeds')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    one=Case(args.graph,args.plan,args.load,args.cut,args.rf)
    cases=list(study()) if args.study else [(one,8)]
    trials={a:args.seeds or lc.SEEDS[:n] for a,n in cases}
    jobs=[(a,s,args.cache) for a,seeds in trials.items() for s in seeds]
    if args.workers==1:
        rows=map(job,jobs)
    else:
        with Pool(args.workers,maxtasksperchild=6) as pool:
            rows=iter(pool.map(job,jobs,chunksize=1))
    results=[]
    for a,seeds in trials.items():
        group=[next(rows) for _ in seeds]
        if args.per_seed:
            results.extend(aggregate(a,[r]) for r in group)
        else:
            results.append(aggregate(a,group))
    sp.sb.idle.write(results)


if __name__=='__main__':
    main()
