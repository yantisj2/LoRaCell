#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived simulation data CC BY 4.0.
"""LoraCell 1G. Coordinate access, feeder, backbone and downlink in ten seconds."""
import argparse
from bisect import insort
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
from unittest.mock import patch

import loracell_tiers as t
import loracell_mesh as mesh
from loracell_tiers import b, fb, lc, nr, tr, B, S, H, START, END


@dataclass(frozen=True)
class Run:
    mode:str='base'
    load:str='event'
    plan:str='town'
    graph:str='ring'

    def case(self):
        return t.Case(self.graph,self.plan,self.load)


SCOPES=('local','remote','within','across','both_sr','core_only','local_sr','local_mr',
        'all','first','reply','local_reply','remote_reply')
MODES=('base','phase','access','chain','third','open','pace','relay','pulse','sync')
WIDTH=tr.rf(8,72)+30000
LAST_MR=9280000
CORE_STARTS=(510000,1370000,3210000,4020000,6650000,7460000)


def schedule(a,shapes,tick):
    case=a.case()
    events=t.schedule(case,shapes,tick)
    phase=a.mode not in ('base','access')
    out=[]
    for k,r,start,n,w in events:
        if phase and k=='R' and r[0]==9:
            _,entries=r
            _,up,lo,hi,pos=entries[0]
            if pos<8:
                # An access burst can finish before the feeder leaves.
                start=((2350000,4470000),(6210000,8300000))[pos-6][int(not up)]
                if a.mode in ('third','open','pace','relay','pulse','sync') and pos==6:
                    pairs=[(550000,980000)]
                    if a.mode in ('relay','pulse'):
                        pairs.extend([(3190000,3660000),(5210000,6900000)])
                    for j,pair in enumerate(pairs):
                        extra=tuple((e,d,x,y,14+j) for e,d,x,y,_ in entries)
                        out.append(('R',(9,extra),pair[int(not up)],1,w))
            else:
                # Six rounds as before. A four-turn exchange follows each
                # early feeder. Stage Wi-Fi between successive RF turns.
                start=CORE_STARTS[pos-8]
                start+=0 if up else 405000
        if a.mode=='sync' and k=='F' and r=='MR' and w<160000:
            start=LAST_MR
        out.append((k,r,start,n,w))
    if a.mode not in ('base','phase'):
        for i,at in enumerate((5500000,7000000)):
            out.append(('R',('fast','MR',i),at,1,3*WIDTH))
    return sorted(out,key=lambda e:e[2])


class Router(t.Router):
    """Radio turns can overlap, so a future RX must not block earlier staging."""
    def __init__(self,m):
        super().__init__(m)
        self.bookings=defaultdict(list)

    def turn(self,role,now,width):
        self.floor=now-40000
        super().turn(role,now,width)

    def local(self,at,cutoff,radio,site=-1,collector=False,dark=False):
        if not radio:
            return at
        self.c['bus_requests']+=1
        assert at>=self.floor
        slots=self.bookings[site]
        while slots and slots[0]+tr.WIFI_US<=self.floor:
            slots.pop(0)
        for attempt in range(3):
            for start in slots:
                if at+tr.WIFI_US<=start:
                    break
                at=max(at,start+tr.WIFI_US)
            if at+tr.WIFI_US>cutoff:
                self.c['bus_deadline']+=1
                break
            insort(slots,at)
            at+=tr.WIFI_US
            self.c['bus_tries']+=1
            self.c['bus_retries']+=attempt>0
            self.c['bus_us']+=tr.WIFI_US
            if not dark and (self.edge_rng if collector else self.bus_rng).random()>=tr.WIFI_LOSS:
                return at
        self.c['bus_missed']+=1
        return None


class Trial(t.Towers):
    def begin(self,a):
        self.policy_run=a
        self.router=Router(self)
        self.observed=Counter()
        self.group_time=Counter()
        return self

    def prepare(self,beat):
        super().prepare(beat)
        if self.policy_run.mode=='sync':
            key=next(k for k,v in self.dl_pos.items() if k[0]=='MR' and v==2)
            self.dl_pos['MR',LAST_MR]=self.dl_pos.pop(key)
        if self.policy_run.mode in ('open','pace','pulse'):
            # Reclaim quiet leases in the grant. Never inspect unseen queues.
            for site,assigned in self.allocated.items():
                for u in list(assigned):
                    if (self.policy_run.mode=='open' or
                            self.radio.estimate[u]>=6 or self.last[u]<self.tick-1):
                        del assigned[u]
                        self.dual.discard(u)

    def trunk(self,role,start,width):
        if role[0]!='fast':
            return super().trunk(role,start,width)
        for i in self.sites['MR']:
            slots=defaultdict(list)
            for u in sorted(self.pending[i]):
                if (u in self.sent or u in self.primary or u in self.fallback
                        or self.retry[u]>self.tick or not self.clean(u)
                        or not self.source[u] or self.source[u][0].born>start
                        or self.source[u][0].topic not in lc.sb.PRIVATE or not self.hears(u)):
                    continue
                slots[self.contend.randrange(3)].append(u)
            if slots:
                self.tune(i,3 if role[2]==0 else 5)
            for j,users in slots.items():
                for u in users:
                    self.observed['extra_attempts']+=1
                    self.upload(u,start+j*WIDTH,WIDTH,express_sf=8,collision=len(users)>1)

    def receive_down(self,d,pri,now,*args):
        p=d.post
        before=len(p.heard)
        super().receive_down(d,pri,now,*args)
        if p.topic=='regional' and START<=p.born<END:
            elapsed=now-p.born
            n=len(p.heard)-before
            self.group_time['regional10']+=n*(elapsed<=B)
            self.group_time['regional30']+=n*(elapsed<=3*B)
            self.group_time['regional60']+=n*(elapsed<=6*B)
            self.group_time['regional_same']+=n*(now//B==p.born//B)


def score(m,peer=None):
    if peer is None:
        c=t.score(m)
        c.update(m.observed)
        c.update(m.group_time)
    else:
        c=peer.c
    for group in m.groups:
        if not START<=group[0].born<END:
            continue
        close=group[0].born+H
        proofs=0
        for j,p in enumerate(group):
            src=m.home[p.sender]
            dst=next(iter(p.targets))
            scope='local' if src==dst else 'remote'
            keys=['all',scope,'reply' if j else 'first']
            if j:
                keys.append(scope+'_reply')
            if src==dst:
                keys.append('local_mr' if src in t.HUBS else 'local_sr')
            else:
                keys.append('across' if t.PARENT[src]!=t.PARENT[dst] else 'within')
                if src not in t.HUBS and dst not in t.HUBS:
                    keys.append('both_sr')
                if src in t.HUBS and dst in t.HUBS:
                    keys.append('core_only')
            if peer is None:
                born=p.born
                submitted=p in m.generated and born<close
                end=m.done.get(p.serial,close) if submitted else close
                proof=m.receipts.get(p)
                ack=m.done.get(proof.serial,close) if proof else close
                up=m.ups.get(p,close)
                at=getattr(p,'at_cell',close)
                if end<close:
                    assert born<up<=at<end and p.heard==set(p.targets[dst])
            else:
                born=peer.birth.get(p,close)
                submitted=born<close
                end=peer.done.get(p,close)
                ack=peer.ack.get(p,close)
                c['submitted']+=submitted
                proofs+=ack<close
            if ack<close:
                assert born<end<ack
            for key in keys:
                k='lag_'+key+'_'
                c[k+'n']+=1
                if not submitted:
                    continue
                if peer is None:
                    c[k+'up10']+=up<close and up-born<=B
                    c[k+'tower10']+=at<close and at-born<=B
                c[k+'proof10']+=ack<close and ack-born<=B
                c[k+'proof60']+=ack<close and ack-born<=6*B
                c[k+'proof']+=ack<close
                if end>=close:
                    continue
                elapsed=end-born
                assert elapsed>0
                c[k+'ok']+=1
                c[k+'same']+=end//B==born//B
                c[k+'ten']+=elapsed<=B
                c[k+'minute']+=elapsed<=6*B
                c[k+'s'+str((elapsed+S-1)//S)]+=1
                if peer is None:
                    c[k+'path']+=end//B==up//B
                    c[k+'access']+=up-born
                    c[k+'transit']+=at-up
                    c[k+'last']+=end-at
        if peer is not None:
            c['dialogs']+=1
            c['return6']+=proofs==6
    for k,x in (('n','planned'),('ok','delivered'),('proof','verified'),('ten','ten'),('minute','minute')):
        if peer is not None:
            c['all_'+x]=c['lag_all_'+k]
        assert c['lag_all_'+k]==c['all_'+x]
        assert c['lag_local_'+k]+c['lag_remote_'+k]==c['lag_all_'+k]
        assert c['lag_within_'+k]+c['lag_across_'+k]==c['lag_remote_'+k]
    assert c['regional10']<=c['regional30']<=c['regional60']<=c['regional_heard']
    return c


def build(a,seed):
    return lc.conv.scenario('dense','double',seed,simulation=Trial).region(a.case()).begin(a)


def simulate(a,seed):
    with t.model(a.case()),patch.object(lc,'timetable',lambda case,shapes,tick:schedule(a,shapes,tick)):
        m=build(a,seed)
        assert m.period==6 and m.radio.margin==m.radio.rx==0 and m.guard==30000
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
            r=json.loads(path.read_text())
            assert r['run']==vars(a) and r['seed']==seed
            return r
    if isinstance(a,mesh.Profile):
        peer=mesh.Mesh(a,seed)
        peer.run()
        c=score(peer.m,peer)
    else:
        c=simulate(a,seed)
    r=dict(run=vars(a),case=vars(a.case()),seed=seed,c=c)
    if cache:
        with path.open('x') as f:
            json.dump(r,f)
    return r


PANEL=(('field','split'),('event','town'),('solo','one'),('sensors','split'),
       ('busy','split'),('event','reserved'))


def study():
    for load,plan in PANEL:
        for mode in MODES:
            if mode in ('base','access','phase','chain','sync') or plan in ('town','one'):
                yield Run(mode,load,plan)
    # One shared comparison for all radio mixes of a load on the same graph.
    for load in dict.fromkeys(w for w,_ in PANEL):
        for mode in mesh.PHY:
            yield mesh.Profile(mode,load)


def sensitivity():
    for load in ('field','event'):
        for mode in mesh.PHY:
            for peers,ideal in ((True,False),(False,False),(True,True)):
                yield mesh.Profile(mode,load,peers=peers,ideal=ideal)


def backbones():
    for graph in t.ROUNDS:
        for load,mode,plan in (('field','chain','split'),('event','third','town')):
            yield Run(mode,load,plan,graph)
            for preset in mesh.PHY:
                yield mesh.Profile(preset,load,graph)


def holdout():
    for load,plan in (('sensors','split'),('event','town')):
        for mode in ('base','sync'):
            yield Run(mode,load,plan)


def quantile(c,k,p):
    # The denominator includes missed turns. An unattained target stays blank.
    need=math.ceil(c[k+'n']*p/100)
    if not need or c[k+'ok']<need:
        return None
    for sec in range(1,3601):
        need-=c[k+'s'+str(sec)]
        if need<=0:
            return sec
    raise AssertionError('missing latency')


def aggregate(a,rows):
    assert rows and len(rows)==len(set(r['seed'] for r in rows))
    cell=isinstance(a,Run)
    case=a.case()
    c=Counter()
    for r in rows:
        assert r['run']==vars(a) and r['case']==vars(case)
        c.update(r['c'])
    h=len(rows)*2
    assert c['all_planned']==6*c['dialogs']
    assert c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
    assert c['samples']==40*c['clients'] and c['fresh']<=c['landed']<=c['samples']
    assert c['group_heard']<=c['group_wanted'] and c['regional_heard']<=c['regional_wanted']
    assert c['alarm_n']==c['urgent_n']==(0 if a.load=='coastal' else 192*h)
    out=dict(network='loracell' if cell else 'meshcore' if a.mode=='us' else 'meshtastic',
             mode=a.mode,graph=a.graph,load=a.load,plan=a.plan if cell else 'single',
             seeds=' '.join(str(r['seed']) for r in rows),hours=h,full_hours=h*2,
             radios=case.boards if cell else mesh.CLIENT,clients=c['clients']//len(rows),
             target_h=case.target,peers=None if cell else a.peers,
             ideal_cad=None if cell else a.ideal,app_attempts=a.attempts if a.mode=='us' else None)
    for name,keys in (
        ('all_planned','submitted all_delivered all_verified all_ten all_minute'),
        ('dialogs','return6'),('samples','fresh landed'),('alarm_n','alarm_done'),
        ('urgent_n','urgent_verified'),('group_wanted','group_heard'),
        ('regional_wanted','regional_heard regional10 regional30 regional60 regional_same')):
        out[name]=c[name]
        for k in keys.split():
            out[k]=c[k]
            out[k+'_pct']=b.pct(c[k],c[name])
    out['blocked']=c['all_planned']-c['submitted']
    for k in ('all_planned','all_delivered','all_verified','submitted','samples','landed'):
        out[k+'_h']=round(c[k]/h,3)
    out['verified_per_radio_h']=round(c['all_verified']/(h*out['radios']),3)
    for name in SCOPES:
        k='lag_'+name+'_'
        den=c[k+'n']
        out[name+'_n']=den
        assert c[k+'same']<=c[k+'ten']<=c[k+'minute']<=c[k+'ok']<=den
        assert c[k+'proof10']<=c[k+'proof60']<=c[k+'proof']<=c[k+'ok']
        for v in ('ten','minute','proof','same','proof10','proof60','ok'):
            out[name+'_'+v+'_pct']=b.pct(c[k+v],den)
        for p in (50,90):
            out[name+'_p'+str(p)+'_s']=quantile(c,k,p)
        if name not in ('local','remote','across','both_sr','all'):
            continue
        for v in ('ten','minute','same','proof','ok'):
            out[name+'_'+v]=c[k+v]
        for v in ('up10','tower10','path'):
            out[name+'_'+v+'_pct']=b.pct(c[k+v],den) if cell else None
        for v in ('access','transit','last'):
            out[name+'_'+v+'_s']=round(c[k+v]/(S*c[k+'ok']),3) if cell and c[k+'ok'] else None
    detail=t.aggregate(case,rows) if cell else {}
    for k in ('peak_site_tx_s','peak_queue','wifi_fail','retry','sample_drops','receipt_drops',
              'town_landed_pct','quiet_landed_pct','branch60_pct','client_tx_s_h','ctrl_tx_s_h',
              'feeder_tx_s_h','backbone_tx_s_h','down_tx_s_h'):
        out[k]=detail.get(k)
    out['extra_attempts']=c['extra_attempts'] if cell else None
    for k in ('tx_frames','relay_tx','data_tx','ack_tx','sensor_tx','group_tx','collisions','defer','fallback'):
        out['mesh_'+k]=c[k] if not cell else None
    out['mesh_peak_relay_s_h']=None if cell else round(max(r['c']['peak_relay_us'] for r in rows)/(4*S),3)
    tx=sum(c[k+'_us'] for k in ('client','down','ctrl','feeder','triangle')) if cell else c['tx_us']
    out['network_tx_s_h']=round(tx/(2*h*S),3)
    out['license']='CC BY 4.0, Jonathan Yantis'
    return out


def summarize(cases,rows,seeds,per_seed=False):
    results=[]
    check={}
    for a in cases:
        group=[next(rows) for _ in seeds]
        assert [r['seed'] for r in group]==list(seeds)
        for r in group:
            c=r['c']
            key=(a.graph,a.load,r['seed'])
            counts=tuple(c[k] for k in ('all_planned','lag_local_n','lag_remote_n','samples',
                         'clients','group_wanted','regional_wanted','alarm_n','urgent_n'))
            assert check.setdefault(key,counts)==counts,(key,counts)
        if per_seed:
            results.extend(aggregate(a,[r]) for r in group)
        else:
            results.append(aggregate(a,group))
    return results


def main():
    from multiprocessing import Pool
    p=argparse.ArgumentParser(description=__doc__)
    block=p.add_mutually_exclusive_group()
    block.add_argument('--study',action='store_true')
    block.add_argument('--sensitivity',action='store_true',help='single-channel layout controls')
    block.add_argument('--backbones',action='store_true',help='parallel graph comparisons')
    block.add_argument('--holdout',action='store_true',help='LoraCell replication with 16 fresh seeds')
    p.add_argument('--mode',choices=MODES,default='third')
    p.add_argument('--load',choices=t.LOADS,default='event')
    p.add_argument('--plan',choices=t.PLANS,default='town')
    p.add_argument('--graph',choices=t.ROUNDS,default='ring')
    p.add_argument('--network',choices=('all','loracell',*mesh.PHY),default='all',
                   help='for a single scenario, include all comparisons by default')
    p.add_argument('--no-peers',action='store_true',help='force same-site mesh traffic via the relay')
    p.add_argument('--ideal-cad',action='store_true',help='mesh sensitivity with no hidden terminals')
    p.add_argument('--attempts',type=int,choices=range(1,6),default=3,help='MeshCore app attempt budget')
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',action='store_true')
    p.add_argument('--seeds',nargs='+',type=int)
    p.add_argument('--cache',type=Path,help='new or same-version working directory')
    args=p.parse_args()
    if not args.seeds:
        args.seeds=tuple(range(40201,40217)) if args.holdout else lc.SEEDS
    if args.workers<1 or len(args.seeds)!=len(set(args.seeds)):
        p.error('use a positive worker count and unique seeds')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    if args.holdout:
        cases=list(holdout())
    elif args.backbones:
        cases=list(backbones())
    elif args.study or args.sensitivity:
        cases=list(study() if args.study else sensitivity())
    else:
        cases=[]
        if args.network in ('loracell','all'):
            cases.append(Run(args.mode,args.load,args.plan,args.graph))
        for mode in mesh.PHY:
            if args.network in ('all',mode):
                cases.append(mesh.Profile(mode,args.load,args.graph,not args.no_peers,
                                          args.ideal_cad,args.attempts if mode=='us' else 3))
    jobs=[(a,s,args.cache) for a in cases for s in args.seeds]
    if args.workers==1:
        rows=map(job,jobs)
    else:
        with Pool(args.workers,maxtasksperchild=8) as pool:
            rows=iter(pool.map(job,jobs,chunksize=1))
    t.sp.sb.idle.write(summarize(cases,rows,args.seeds,args.per_seed))


if __name__=='__main__':
    main()
