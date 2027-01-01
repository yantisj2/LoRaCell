#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""LoRaCell 2G regional baseline. Offline QK-TDMA end-to-end regional simulation."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import partial
import json
from pathlib import Path
import random
from types import SimpleNamespace
from unittest.mock import patch

import qk_cell_load as load
import qk_reply as frame
import qk_star as trunk
from qk_reply import b, conv, sb, START, END, HOUR
from qk_access_review import audit

S, B = b.SECOND, b.BEAT
SEEDS = tuple(trunk.SEEDS)
# lanes for local feeder service, isolated regional interface, dual-radio spokes
PLANS = {'shared1':(1,False,False), 'shared2':(2,False,False),
         'shared3':(3,False,False), 'shared4':(4,False,False),
         'hybrid2':(2,True,False), 'hybrid3':(3,True,False),
         'hybrid4':(4,True,False), 'dual':(2,True,True),
         'single-star':(4,False,False), 'weighted':(4,True,False),
         'weighted-shared':(4,False,False)}
RATES = {'light':(576,48,18), 'resident':(1152,96,36),
         'sr1350':(1350,108,42), 'sr1500':(1500,120,45), 'sr1650':(1650,132,51),
         'busy':(1800,144,54), 'regional':(1152,96,36),
         'sensor':(115,58,29)}
RETURN = {'returns':'short', 'rapid':'protect', 'paced':'metered',
          'lean':'protect','economy':'short','expanded':'protect'}
RETURN_SF = {'SR':8,'MR':9,'LR':10}


def grant_with_returns(role,history,winners,packed_ids,extended=False):
    # Signed custody bitmap for the previous beat's receipt-only positions.
    base,cap=(107+int(extended),152) if role=='SR' else (100,111)
    for depth in range(4,0,-1):
        size=base+frame.qk_policy.selector_bytes(role,winners+sum(list(history)[-depth:]),packed_ids)
        if size<=cap:
            return size,depth
    raise ValueError('receipt grant overflow')


def return_slots(events,extended=False):
    # Independent access channels are required. Reuse time only when a
    # different cell class is active. All existing sensor positions survive.
    out=[]
    for role in b.ROLES:
        needed=(16 if extended else 12) if role=='SR' else 3
        w=trunk.rf(RETURN_SF[role],48)+30000
        index=0
        for kind,owner,t,n,width in events:
            if kind=='R' or owner==role:
                continue
            # Leave the second SR wave for LR, and the first for MR.
            if role!='SR' and (kind!='W' or (role=='LR')!=(t>3000000)):
                continue
            for offset in range(min(needed-index,n*width//w)):
                out.append(('R',('return',role,index),t+offset*w,1,w))
                index+=1
        assert index==needed
    return out


@dataclass(frozen=True)
class Case:
    cells:int=24
    plan:str='hybrid3'
    work:str='resident'
    loss:int=5
    access:str='short'
    sink:str='district'
    awake:bool=False


def layout(case):
    # The first MR of each district also hosts its router and clients.
    assert case.cells in (8,12,16,20,24)
    flat = case.plan=='single-star'
    groups = [list(range(d,case.cells,1 if flat else 3)) for d in range(1 if flat else 3)]
    hubs = [next(i for i in g if i%4 in (0,1)) for g in groups]
    parent = {i:h for g,h in zip(groups,hubs) for i in g}
    edges = [(i,parent[i]) for i in range(case.cells) if i!=parent[i]]
    backbone = [(hubs[i],hubs[j]) for i,j in trunk.complete_graph(0,len(hubs))]
    lanes,isolated,dual = PLANS[case.plan]
    cost = len(hubs)*(lanes+int(isolated))+len(edges)*(1+int(dual))
    return hubs,parent,edges+backbone,cost


def fixed(case,leaf):
    # Public role-based schedule. No current queue or link knowledge.
    return case.plan.startswith('weighted') and leaf%4==3


def timetable(case,shapes,beat):
    """Merge the actual access frame and backhaul turns. Both ends are explicit."""
    hubs,parent,edges,_ = layout(case)
    lanes,isolated,dual = PLANS[case.plan]
    flat = len(hubs)==1
    events = shapes[beat%18][0]
    relays = [(t,r,w) for k,r,t,_,w in events if k=='R']
    result = [e for e in events if e[0]!='R']
    feed = defaultdict(list)
    for i,(x,y) in enumerate(edges):
        if x not in hubs:
            feed[y].append(i)
    def slot(t,sf,entries):
        width=trunk.rf(sf,216)+30000
        result.append(('R',(sf,entries),t,1,width))
    def spokes(t,sf,idx,up):
        entries=[]
        for h in hubs:
            fixed_edges=[e for e in feed[h] if fixed(case,edges[e][0])]
            avail=[e for e in feed[h] if e not in fixed_edges]
            k=min(len(avail),lanes-len(fixed_edges))
            active=fixed_edges+[avail[(idx*k+j)%len(avail)] for j in range(k)]
            for lane,e in enumerate(active):
                # channel index 4..7 for short feeders, 0..3 for backbone
                pos=(4 if sf==7 else 0)+lane+(2*(idx%2) if dual else 0)
                if flat:
                    pos=4*(idx%2)+lane
                entries.append((e,up,int(dual),lane+int(dual),pos))
        slot(t,sf,entries)
    def backbone(t,idx,up):
        edge=len(edges)-3+idx%3
        radio=lanes if isolated else 0
        src=edges[edge][int(not up)]
        pos=uses[src]
        uses[src]+=1
        slot(t,9,[(edge,up,radio,radio,pos)])
    uses=Counter()
    if dual:
        # All transit radios isolated from the cell. Six complete serial cycles.
        for j in range(6):
            anchor=550000+1500000*j
            for up,dt in ((True,0),(False,225000)):
                spokes(anchor+dt,7,beat*6+j,up)
            for up,dt in ((True,490000),(False,980000)):
                backbone(anchor+dt,j,up)
    else:
        for j,(t,r,width) in enumerate(relays):
            up=r.endswith('>')
            sf=7 if 'SR' in r else 9
            assert width>=trunk.rf(sf,216)+30000
            pair=2*beat+j//4
            if flat:
                # Favor the single star. All links qualify for SF7 in both pairs.
                spokes(t,7,2*pair+int(sf==9),up)
            elif sf==7:
                spokes(t,sf,pair,up)
            elif not isolated:
                backbone(t,pair,up)
        if isolated:
            # Reuse the two LR pairs, plus four more on the separate interface.
            lr=[t for t,r,_ in relays if 'LR' in r]
            pairs=[(520000,930000),(1510000,1930000),tuple(lr[:2]),
                   tuple(lr[2:]),(7860000,8270000),(8750000,9190000)]
            for j,(t,z) in enumerate(pairs):
                backbone(t,j,True)
                backbone(z,j,False)
    if case.access in RETURN:
        expanded=case.access=='expanded'
        result.extend(return_slots(events,expanded))
        if expanded:
            # The first long fallback window can run on another cell's
            # frequency in parallel with two additional SR downlinks.
            at,room=next((at,n*w) for k,r,at,n,w in events if k=='F' and r=='LR')
            width=trunk.rf(8,108)+30000
            assert 2*width<=room
            result.append(('D','SR',at,2,width))
    return sorted(result,key=lambda e:e[2])


def check(case,events):
    hubs,parent,edges,cost=layout(case)
    lanes,iso,dual=PLANS[case.plan]
    counts={i:lanes+int(iso) if i in hubs else 1+int(dual) for i in parent}
    assert sum(counts.values())==cost
    occupied=Counter()
    dwell=Counter()
    for k,role,at,n,w in events:
        assert at+n*w<=B
        if k=='R' and role[0]=='return':
            k,role='A',role[1]
        if k!='R':
            for i in parent:
                if ('MR','MR','LR','SR')[i%4]==role:
                    assert occupied[i,0]<=at
                    occupied[i,0]=at+n*w
            continue
        sf,entries=role
        for e,up,lo,hi,pos in entries:
            x,y=edges[e]
            for i,r in ((x,lo),(y,hi)):
                assert 0<=r<counts[i] and occupied[i,r]<=at
                occupied[i,r]=at+w
            src=x if up else y
            assert 0<=pos<8
            dwell[src,pos]+=trunk.rf(sf,216)
            assert dwell[src,pos]<=400000
    return True


class Router(trunk.Star):
    """Route actual access objects through scheduled, bounded custody queues."""
    def __init__(self,m):
        case=m.case
        self.m=m
        self.hubs,self.parent,self.edges,self.cost=layout(case)
        super().__init__(trunk.Config(case.cells,1,rate=0,loss=case.loss),m.a.seed)
        self.end=m.stop*B
        self.routes={}
        self.up=[trunk.Pipe() for _ in self.edges]
        self.down=[trunk.Pipe() for _ in self.edges]
        for e,(x,y) in enumerate(self.edges):
            self.routes[x,y]=self.up[e]
            self.routes[y,x]=self.down[e]
        self.stage=Counter()

    def forward(self,site,t,kind,expiry,targets,body):
        if t>=min(expiry,self.end):
            self.c['expired']+=1
            return
        branches=defaultdict(list)
        for dest in targets:
            if dest==site:
                if kind==trunk.SENSOR:
                    u,born=body
                    self.m.landed[u,born]=t
                    b.Simulation.collected(self.m,body,site,t)
                else:
                    assert site not in body.arrived
                    body.arrived.add(site)
                    body.at_cell=t
                    self.m.enqueue_dl(b.Delivery(body,site),t,0)
                continue
            if site!=self.parent[site]:
                hop=self.parent[site]
            elif self.parent[dest]!=site:
                hop=self.parent[dest]
            else:
                hop=dest
            branches[hop].append(dest)
        for hop,members in branches.items():
            self.routes[site,hop].put((t,kind,expiry,tuple(members),body),self.c)

    def deliver(self,item,up,i,t):
        _,kind,expiry,targets,body=item
        self.forward(self.edges[i][int(up)],t,kind,expiry,targets,body)

    def turn(self,role,t,width):
        sf,entries=role
        for e,up,lo,hi,pos in entries:
            x,y=self.edges[e]
            ends=((x,lo),(y,hi))
            key='up_us' if up else 'hub_us'
            before=self.c[key]
            self.send(e,None,up,t,width,sf,ends if up else ends[::-1])
            elapsed=self.c[key]-before
            if elapsed:
                src=x if up else y
                self.m.tx(src,elapsed,'relay')
                self.stage['triangle' if x in self.hubs else 'feeder']+=elapsed


class Region(frame.Reply):
    def scenario(self,case):
        self.case=case
        self.originals={}
        self.receipts={}
        self.landed={}
        self.issued=set()
        self.ups={}
        self.returns=defaultdict(dict)
        self.unconfirmed=[]
        self.sites={k:[i for i in ids if i<case.cells] for k,ids in self.sites.items()}
        # Keep the existing group publisher clocks. Restrict membership to
        # the active region before the admission sampler selects eligible users.
        for g in list(self.net.members.values())+list(self.net.events):
            # Admission may already have moved a listener across the old
            # coverage boundary. Filter the current home, not the old label.
            for i,users in list(g.items()):
                g[i]=[u for u in users if self.home[u]<case.cells]
        rng=random.Random(self.a.seed+44317)
        for tick,posts in self.traffic.items():
            batch=[]
            for p in posts:
                if p.topic not in b.TOPICS:
                    continue
                p.targets={i:us for i,us in p.targets.items() if i<case.cells}
                if not p.targets:
                    continue
                if p.sender>=0 and self.home[p.sender]>=case.cells:
                    if p.topic=='event':
                        continue
                    p.sender=rng.choice([u for us in p.targets.values() for u in us])
                batch.append(p)
            self.traffic[tick]=batch
        self.setup_case('resident',RETURN.get(case.access,case.access),RATES[case.work][0],6)
        self.weak=[u for u in self.weak if u in self.enrolled]
        if case.awake:
            self.timer=-1
            self.always=self.enrolled.copy()
        self.bridge.hubs=set(range(case.cells))
        self.bridge.parent.clear()
        self.router=Router(self)
        self.calendar={}
        self.group_offer=[p for ps in self.traffic.values() for p in ps if p.topic in b.TOPICS]
        assert all(u in self.live for p in self.group_offer for us in p.targets.values() for u in us)
        assert all(self.home[u]<case.cells for u in self.enrolled)
        assert len(self.enrolled)==case.cells*54
        return self

    def load(self,rates,pattern,burst,participants=None):
        n=self.case.cells
        self.enrolled.intersection_update(u for seats in participants[:n] for u in seats)
        self.reserve.intersection_update(self.enrolled)
        self.start(sb.SELECTED_TIMER,burst,'mask')
        fixture=SimpleNamespace(cells=self.cells[:n],a=self.a,traffic=self.traffic,home=self.home)
        rates=dict(zip(b.ROLES,RATES[self.case.work]))
        local=dict(SR=.5,MR=.3,LR=.1) if self.case.work=='regional' else load.LOCAL
        with patch.object(load,'LOCAL',local):
            load.demand(fixture,rates,pattern,participants)
        self.done={}
        self.census=[Counter() for _ in self.cells]
        self.forwarded=[set() for _ in self.cells]
        return self

    def prepare(self,beat):
        for p in self.unconfirmed:
            self.retry_receipt(p)
        self.unconfirmed=[]
        super().prepare(beat)
        self.turns_now=self.returns
        self.returns=defaultdict(dict)
        for batch in self.turns_now.values():
            self.check.update(p.sender for p in batch.values())
        self.dl_pos={}
        indexes=Counter()
        fallback=Counter()
        for kind,role,at,n,w in self.events:
            if kind=='F':
                fallback[role]+=n
            if kind=='D' or (kind=='F' and fallback[role]==2):
                for j in (range(n) if kind=='D' else [n-1]):
                    self.dl_pos[role,at+j*w]=indexes[role]
                    indexes[role]+=1
        # A rotating spoke assignment can have a longer cycle than the grant.
        key=(beat,tuple(self.tick%max(1,sum(h==p and i!=h and not fixed(self.case,i)
                                            for i,p in self.router.parent.items()))
                        for h in self.router.hubs))
        if key not in self.calendar:
            events=timetable(self.case,self.shapes,self.tick)
            check(self.case,events)
            self.calendar[key]=events
        self.events=self.calendar[key]
        if self.case.access=='expanded':
            start=next(t for k,r,t,_,_ in self.events if k=='F' and r=='LR')
            for j in range(2):
                self.dl_pos['SR',start+j*(trunk.rf(8,108)+30000)]=6+j
            for i in self.sites['SR']:
                self.site_q[i]+=2
        if beat in b.ROWS:
            for i in range(self.case.cells):
                for u in [self.zero[i],*self.primaries[i]]:
                    if u in self.enrolled:
                        self.issued.add((u,self.tick*B))

    def trunk(self,role,start,width):
        if role[0]=='return':
            _,r,j=role
            for site,p in self.turns_now.pop((r,j),{}).items():
                u=p.sender
                if not self.hears(u):
                    self.unconfirmed.append(p)
                    continue
                self.audit(u)
                sf=RETURN_SF[r]
                before=self.stats['client_us']
                self.stats['client_us']+=trunk.rf(sf,48)
                self.sent.add(u)
                if self.ul_ok(u,sf):
                    self.accept_posts(u,[p],False,start,width)
                else:
                    self.stats['uplink_loss']+=1
                    self.unconfirmed.append(p)
                self.record(u,'scheduled',before,False)
            return
        self.router.turn(role,start,width)

    def center(self,i,index):
        if index==7 and self.case.access=='expanded':
            return b.profiles.fixture_schedule(i).slots(self.tick)[8]
        return super().center(i,index)

    def retry_receipt(self,p):
        fifo=self.source[p.sender]
        if len(fifo)>=16:
            self.stats['source_overflow']+=1
            return
        fifo.appendleft(p)
        self.pending[self.home[p.sender]].add(p.sender)

    def send_down(self,site,now,*args,**opts):
        if self.case.access in RETURN:
            role=self.cells[site]['role']
            self.position=self.dl_pos[role,now%B]*(2 if role=='SR' else 1)
        super().send_down(site,now,*args,**opts)

    def extra_copy(self,d):
        if (self.case.access in ('lean','economy','expanded') and d.post.topic in sb.PRIVATE
                and self.cells[d.site]['role']=='SR' and not d.cold
                and self.radio.estimate[sb.target(d)]>=6):
            # Keep ordinary gap repair. Suppress unrequested duplicates
            # for awake receivers with usable estimated margin.
            return False
        return super().extra_copy(d)

    def collected(self,reading,site,now):
        u,born=reading
        sink={'district':self.router.parent[site],'tower':site,'central':0}[self.case.sink]
        self.router.forward(site,now,trunk.SENSOR,now+180*S,(sink,),reading)

    def route(self,p,site,targets,now):
        self.ups[p]=now
        kind=trunk.GROUP if p.topic in b.TOPICS else (trunk.RECEIPT if p in self.originals else trunk.DATA)
        self.router.forward(site,now,kind,p.expires,targets,p)

    def receive_down(self,d,pri,t,*args):
        p=d.post
        if self.case.access in RETURN:
            pos=self.position
            self.position+=1
        before=bool(p.heard)
        super().receive_down(d,pri,t,*args)
        if before or not p.heard or p.topic in b.TOPICS or p in self.originals:
            return
        sender=next(iter(p.heard))
        # The endpoint emits one bound receipt after first decode. Charge a
        # full sealed private object on both air interfaces and every hop.
        ack=b.Post(t+30000,sender,p.topic,{self.home[p.sender]:(p.sender,)},0,p.expires)
        self.originals[ack]=p
        self.receipts[p]=ack
        self.arrive(ack)
        fifo=self.source[sender]
        if self.case.access in RETURN and ack in fifo:
            # Position is derived from the physical downlink and object
            # index. Only the first successful decode earns a return.
            fifo.remove(ack)
            r=self.cells[d.site]['role']
            assert pos<self.return_limit(r) and d.site not in self.returns[r,pos]
            self.returns[r,pos][d.site]=ack
            return
        if len(fifo)>1 and fifo[-1] is ack and fifo[-2].born>ack.born:
            fifo.pop()
            fifo.insert(next(j for j,x in enumerate(fifo) if x.born>ack.born),ack)

    def return_limit(self,role):
        if role=='SR':
            return 16 if self.case.access=='expanded' else 12
        return 3

    def tx(self,site,us,key):
        if site<self.case.cells:
            super().tx(site,us,key)
        elif key=='grant':
            self.depth[site]=4

def run(case,seed):
    m=conv.scenario('dense','double',seed,simulation=Region).scenario(case)
    grant=grant_with_returns if case.access in RETURN else frame.grant
    if case.access=='expanded':
        grant=partial(grant_with_returns,extended=True)
    with patch.object(frame.packed,'grant_size',grant):
        m.run().summary()
    audit(m)
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    assert len(m.landed)==m.stats['sensor_core']
    assert all(p in m.receipts for p in m.posts if p.topic in sb.PRIVATE and p.heard and p not in m.originals)
    return m


def counters(m):
    c=Counter()
    for group in m.groups:
        opener=group[0]
        if not START<=opener.born<END:
            continue
        stop=opener.born+HOUR
        src=m.home[opener.sender]
        dst=next(iter(opener.targets))
        scope=('local' if src==dst else 'remote')
        same=m.router.parent[src]==m.router.parent[dst]
        path=('local' if src==dst else 'within' if same else 'across')
        count=acked=timely=0
        for j,p in enumerate(group):
            recipient=next(iter(p.targets.values()))[0]
            tier=m.radio.tier[recipient]
            keys={'all',scope,path,'reply' if j else 'first',tier,m.cells[m.home[p.sender]]['role']}
            if j:
                keys.add(scope+'_reply')
            submitted=p in m.generated and p.born<stop
            up=m.ups.get(p,stop)
            at=getattr(p,'at_cell',stop)
            arrived=m.done.get(p.serial,stop) if submitted else stop
            ack=m.receipts.get(p)
            verified=m.done.get(ack.serial,stop) if ack else stop
            ok=arrived<stop
            if ok:
                assert submitted and p.born<up<=at<arrived and ack and p.heard=={recipient}
            if verified<stop:
                assert ok and arrived<verified and ack.heard=={p.sender}
            count+=ok
            acked+=verified<stop
            timely+=ok and arrived-p.born<=B
            for k in keys:
                c[k+'_planned']+=1
                c[k+'_delivered']+=ok
                c[k+'_ten']+=ok and arrived-p.born<=B
                c[k+'_minute']+=ok and arrived-p.born<=6*B
                c[k+'_verified']+=verified<stop
                c[k+'_verify60']+=verified<stop and verified-p.born<=6*B
            c['submitted']+=submitted
            c['uploaded']+=up<stop
            c['tower']+=at<stop
            c['verify10']+=verified<stop and verified-p.born<=B
            if ok:
                c['access_us']+=up-p.born
                c['backhaul_us']+=at-up
                c['last_us']+=arrived-at
                c['seconds_'+str(min((arrived-p.born+S-1)//S,3600))]+=1
                if scope=='remote':
                    c['hop_us']+=at-up
                    c['remote_in10']+=at-up<=B
        c['dialogs']+=1
        c['all6']+=count==6
        c['return6']+=acked==6
        c['fast6']+=timely==6
    for key in m.issued:
        u,t=key
        if START<=t<END:
            c['samples']+=1
            if key in m.landed:
                c['landed']+=1
                c['fresh']+=m.landed[key]-t<180*S
    for p in m.group_offer:
        if START<=p.born<END:
            c['publications']+=1
            c['branches']+=len(p.targets)
            c['reached']+=len(p.arrived)
            assert set(p.arrived)<=p.targets.keys()
            for site,users in p.targets.items():
                n=len(users)-int(p.sender in users)
                got=len(p.heard.intersection(users))
                for k in ('group',p.topic):
                    c[k+'_wanted']+=n
                    c[k+'_heard']+=got
    assert c['all_planned']==c['dialogs']*6
    assert c['all_verified']<=c['all_delivered']<=c['tower']<=c['uploaded']<=c['submitted']
    assert c['fresh']<=c['landed']<=c['samples']==getattr(m,'scored_samples',40*len(m.enrolled))
    c['boards']=m.router.cost
    c['clients']=len(m.enrolled)
    c['peak']=m.peak
    c['queue_peak']=max(p.peak for p in m.router.up+m.router.down)
    c['backlog']=sum(p.n for p in m.router.up+m.router.down)
    c['client_us']=m.stats['client_us']
    c['down_us']=m.stats['down_us']
    c['ctrl_us']=sum(m.stats[k+'_us'] for k in ('mgmt','grant','page'))
    c['collisions']=m.stats['collision_attempts']
    c['overflow']=m.stats['source_overflow']
    c['post_drops']=m.router.c['post_drop']
    c['receipt_drops']=m.router.c['receipt_drop']
    c['sample_drops']=m.router.c['sample_drop']+m.router.c['sample_expired']
    c['group_drops']=m.router.c['group_drop']
    c['wifi_fail']=m.router.c['bus_missed']
    c['retry']=m.router.c['retry']
    c['rf_tx']=m.router.c['rf_tx']
    c['feeder_us']=m.router.stage['feeder']
    c['triangle_us']=m.router.stage['triangle']
    assert c['feeder_us']+c['triangle_us']==m.stats['relay_us']
    return c


def job(args):
    case,seed,path=args
    if path:
        path=Path(path)/('-'.join(map(str,(*vars(case).values(),seed)))+'.json')
        if path.exists():
            row=json.loads(path.read_text())
            if row['case']!=vars(case) or row['seed']!=seed:
                raise ValueError(path)
            return row
    row=dict(case=vars(case),seed=seed,c=counters(run(case,seed)))
    if path:
        with path.open('x') as f:
            json.dump(row,f)
    return row


def primary():
    for n in (24,12,8,16,20):
        for plan in ('shared1','shared2','shared4','hybrid3','hybrid4','dual','single-star'):
            yield Case(n,plan)


def stress():
    for plan in ('shared3','hybrid2'):
        yield Case(plan=plan)
    for plan in ('hybrid4','shared4','dual','shared2'):
        for work in ('light','busy','regional','sensor'):
            yield Case(plan=plan,work=work)
        yield Case(plan=plan,loss=15)
        for sink in ('central','tower'):
            yield Case(plan=plan,sink=sink)


def access_panel():
    for work in ('resident','busy','regional'):
        for access in ('short','metered','protect','prompt'):
            for awake in (False,True):
                if access!='short' or awake:
                    yield Case(plan='hybrid4',work=work,access=access,awake=awake)


def experiments():
    for work in ('resident','busy','regional'):
        for name in ('returns','paced','rapid'):
            yield Case(plan='hybrid4',work=work,access=name)
        for name in ('lean','economy','returns','short'):
            yield Case(plan='weighted',work=work,access=name)
        yield Case(plan='weighted',work=work,access='lean',awake=True)


def finalists():
    for plan in ('shared1','shared2','shared4','hybrid4','dual','weighted-shared'):
        yield Case(plan=plan,access='lean')
    for cells in (8,12,16,20):
        yield Case(cells,'weighted',access='lean')
    for work in ('light','sensor'):
        yield Case(plan='weighted',work=work,access='lean')
    for plan in ('weighted','weighted-shared','dual'):
        yield Case(plan=plan,loss=15,access='lean')
    for plan in ('dual','weighted-shared'):
        yield Case(plan=plan,work='regional',access='lean')
    yield Case(plan='weighted',access='lean',sink='central')


def expanded():
    for work in ('resident','busy','regional','light','sensor'):
        yield Case(plan='weighted',work=work,access='expanded')
    for plan in ('dual','weighted-shared','hybrid4'):
        for work in ('resident','busy','regional'):
            yield Case(plan=plan,work=work,access='expanded')
    for n in (8,12,16,20):
        yield Case(n,'weighted',access='expanded')
    yield Case(plan='weighted',loss=15,access='expanded')
    yield Case(plan='weighted',access='expanded',awake=True)


def sizing():
    for plan in ('single-star','shared1','shared2','shared3','shared4','hybrid3'):
        yield Case(plan=plan,access='expanded')
    for work in ('sr1350','sr1500','sr1650'):
        yield Case(plan='weighted',access='expanded',work=work)


def study():
    return [a for panel in (primary,stress,access_panel,experiments,finalists,expanded,sizing)
            for a in panel()]


def aggregate(case,rows):
    assert all(r['case']==vars(case) for r in rows)
    assert len(set(r['seed'] for r in rows))==len(rows)
    c=Counter()
    for r in rows:
        c.update(r['c'])
    hours=2*len(rows)
    out=dict(standard='QK-TDMA',study='LoRaCell 2G regional baseline',**vars(case),
             radios=layout(case)[3],clients=54*case.cells,
             seeds=' '.join(str(r['seed']) for r in rows),scored_hours=hours)
    out['target_h']=case.cells//4*sum(v*w for v,w in zip(RATES[case.work],(1,2,1)))
    for k in ('dialogs','all6','fast6','return6','submitted','uploaded','tower','verify10',
              'samples','landed','fresh','publications','branches','reached','remote_in10'):
        out[k]=c[k]
    for k in ('all','first','reply','local','local_reply','remote','remote_reply',
              'within','across','weak','middle','strong','SR','MR','LR'):
        out[k+'_planned']=n=c[k+'_planned']
        for metric in ('ten','minute','delivered','verified','verify60'):
            label=k+'_'+metric
            out[label]=c[label]
            out[label+'_pct']=b.pct(c[label],n)
    for k,den in [('all6','dialogs'),('fast6','dialogs'),('return6','dialogs'),
                  ('verify10','all_planned'),('landed','samples'),('fresh','samples'),
                  ('reached','branches'),('remote_in10','remote_delivered')]:
        out[k+'_pct']=b.pct(c[k],c[den])
    for k in ('group',*b.TOPICS):
        out[k+'_wanted']=c[k+'_wanted']
        out[k+'_heard']=c[k+'_heard']
        out[k+'_pct']=b.pct(c[k+'_heard'],c[k+'_wanted'])
    for k in ('all_planned','all_delivered','all_verified','all_ten','remote_delivered','landed','publications'):
        out[k+'_h']=round(c[k]/hours,2)
    for k in ('access','backhaul','last','hop'):
        n=c['remote_delivered' if k=='hop' else 'all_delivered']
        out[k+'_mean_s']=round(c[k+'_us']/S/n,3) if n else None
    # Quantiles include missing turns. They are undefined if too few arrive.
    for q in (50,90,95,99):
        total=0
        out['p%d_s'%q]=None
        for second in range(1,3601):
            total+=c['seconds_'+str(second)]
            if c['all_planned'] and total*100>=q*c['all_planned']:
                out['p%d_s'%q]=second
                break
    for k in ('all_ten','all_verified','remote_ten','all_minute'):
        den='remote_planned' if k.startswith('remote_') else 'all_planned'
        values=[b.pct(r['c'][k],r['c'][den]) for r in rows if r['c'][den]]
        out[k+'_min_pct']=min(values,default=None)
        out[k+'_max_pct']=max(values,default=None)
    for k in ('client','down','ctrl','feeder','triangle'):
        out[k+'_tx_s_h']=round(c[k+'_us']/S/(2*hours),3)
    for k in ('retry','rf_tx','wifi_fail','overflow','collisions','post_drops',
              'receipt_drops','group_drops','sample_drops','backlog'):
        out[k]=c[k]
    out['peak_tx_s']=round(max(r['c']['peak'] for r in rows)/S,4)
    out['queue_peak']=max(r['c']['queue_peak'] for r in rows)
    return dict(out,license=sb.idle.LICENSE)


def main():
    from multiprocessing import Pool
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--cells',type=int,choices=(8,12,16,20,24),default=24)
    p.add_argument('--plan',choices=PLANS,default='weighted')
    p.add_argument('--work',choices=RATES,default='resident')
    p.add_argument('--access',choices=('short','metered','protect','prompt',*RETURN),default='expanded')
    p.add_argument('--loss',type=int,default=5)
    p.add_argument('--sink',choices=('tower','district','central'),default='district')
    p.add_argument('--awake',action='store_true')
    p.add_argument('--cache',type=Path,help='new or matching trial directory, never mix model versions')
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',nargs='+',type=int,default=SEEDS[:3])
    args=p.parse_args()
    if args.workers<1 or not 0<=args.loss<=100 or len(set(args.seeds))!=len(args.seeds):
        p.error('choose positive workers, loss in 0..100 and distinct seeds')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    cases=study() if args.study else [Case(args.cells,args.plan,args.work,args.loss,args.access,
                                          args.sink,args.awake)]
    assert len(cases)==len(set(cases))
    jobs=[(case,s,args.cache) for case in cases for s in args.seeds]
    if args.workers==1:
        results=map(job,jobs)
    else:
        with Pool(args.workers,maxtasksperchild=5) as pool:
            results=iter(pool.map(job,jobs,chunksize=1))
    sb.idle.write([aggregate(case,[next(results) for _ in args.seeds]) for case in cases])


if __name__=='__main__':
    main()
