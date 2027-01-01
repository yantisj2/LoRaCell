#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""LoRaCell 2G. Cooperative reception of SF10 alarms over a scheduled LoRa backbone."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
import json
import math
from pathlib import Path
import random
from unittest.mock import patch

import loracell_fallback as fb
from loracell_fallback import S,START,END,b,lc,pr,sp
import qk_coverage as rf

tr=lc.trunk
COPY=len(tr.COST)
MODES=('off','aligned','stagger','extra','retry')
POLICIES=('triple','early','pair-early','dual')


@contextmanager
def packet_types():
    """One additional regional record type, visible only inside this trial."""
    assert COPY==len(tr.COST)==len(tr.NAMES)
    with patch.object(tr,'COST',tr.COST+(80,)),patch.object(tr,'NAMES',tr.NAMES+('copy',)):
        yield


def paired_links(m):
    """Reconstruct the discarded second path from the original coverage fixture."""
    rng=random.Random(m.a.seed+700)
    for _ in m.radio.original:
        rng.gauss(0,4)
    power={}
    peer={}
    for role,sites in m.sites.items():
        for left,right in zip(sites[::2],sites[1::2]):
            peer[left],peer[right]=right,left
            ref=rf.q.THRESH[m.cells[left]['sf']]+12
            for i in (left,right):
                for u in m.net.seats[i]:
                    assert m.radio.original[u]==i
                    radius=max(.04,math.sqrt(rng.random()))
                    angle=2*math.pi*rng.random()
                    alt=math.hypot(1.30-radius*math.cos(angle),radius*math.sin(angle))
                    def path(x):
                        z=rng.gauss(0,4)
                        loss=12 if rng.random()<.20 else 0
                        return ref-10*rf.SLOPE[role]*math.log10(x)+z-loss
                    home,other=path(radius),path(alt)
                    for _ in range(6):
                        rng.gauss(0,2)
                    if m.home[u]!=i:
                        assert m.home[u]==peer[i]
                        home,other=other,home
                    assert abs(home-m.radio.power[u])<1e-9
                    power[u]=other
    assert len(power)==len(m.home)
    return peer,power


@dataclass(frozen=True)
class Copy:
    post:b.Post
    listener:int


class Router(pr.Router):
    def forward(self,site,t,kind,expiry,targets,body):
        if kind==COPY:
            if t>=min(expiry,self.end):
                self.c['copy_expired']+=1
                return
            p=body.post
            home=self.m.home[p.sender]
            assert p in self.m.alarms and body.listener==self.m.partner[home]
            assert tuple(targets)==(home,) and expiry==p.expires
            if site==home:
                assert p not in self.m.remote
                self.m.remote[p]=t
                self.m.accept_home(p,home,t,True)
                return
            self.m.listen_stats['copy_hops']+=1
        super().forward(site,t,kind,expiry,targets,body)


def stagger(events,r,starts):
    # No two local radios are assumed. Block all ordinary positions,
    # return appointments, maps and SF7 feeder turns, including idle turns.
    occupied=[]
    for k,role,t,n,w in events:
        if k=='R':
            role=r if role[0]==7 else role[1] if isinstance(role[0],str) else None
        if role==r:
            occupied.append((t,t+n*w))
    end=starts[0]+fb.SLOT
    secondary=[]
    for t,z in sorted(occupied)+[(9700000,9700000)]:
        while end+fb.SLOT<=t and len(secondary)<len(starts):
            secondary.append(end)
            end+=fb.SLOT
        end=max(end,z)
    assert len(secondary)==len(starts)
    return [('R',('guest',r,j),t,1,fb.SLOT) for j,t in enumerate(secondary)]


@dataclass(frozen=True)
class Case:
    mode:str='off'
    policy:str='early'
    episodes:int=8
    loss:int=5
    rho:int=50
    service:str='full'

    def __post_init__(self):
        if self.mode not in MODES or self.policy not in POLICIES:
            raise ValueError('unknown listening mode or rescue policy')
        if self.policy=='dual' and self.mode not in ('off','extra'):
            raise ValueError('the second MR/LR map has no paired late RX window')
        if not 0<=self.rho<=100 or not 0<=self.loss<=100 or not 1<=self.episodes<=60:
            raise ValueError('choose 1..60 incidents and 0..100 loss and correlation')
        if self.policy.startswith('pair-') and self.episodes%2:
            raise ValueError('paired events need an even number of episodes')

    def run(self):
        return fb.Run(self.policy,self.episodes,self.loss,service=self.service)


class Diversity(fb.Rescue):
    def setup_diversity(self,a):
        self.variant_rx=a
        self.emitted=set()
        self.good_air=set()
        self.direct={}
        self.remote={}
        self.copied={}
        self.first_via_peer=set()
        self.listen_stats=Counter()
        self.partner,self.power2=paired_links(self)
        self.side={i:int(i>j) for i,j in self.partner.items()}
        self.cache_rx={}
        self.router=Router(self)
        self.fast_noise=random.Random(self.a.seed+710312)
        self.slow_noise={u:random.Random((self.a.seed+710315)*10000+u)
                         for pair in self.authorized.values() for u in pair}
        self.shadow2={}
        self.rho=a.rho/100
        self.staggered=a.mode in ('stagger','retry','aligned')
        self.first_heard={}
        return self

    def urgent(self,p):
        return isinstance(p,Copy) or super().urgent(p)

    def plan_rescue(self,beat):
        super().plan_rescue(beat)
        if self.staggered:
            key=id(self.events)
            if key not in self.cache_rx:
                starts=fb.TRAIN if self.early else fb.STARTS
                extra=[e for r in b.ROLES for e in stagger(self.events,r,starts[r][:self.reps])]
                self.cache_rx[key]=sorted(self.events+extra,key=lambda e:e[2])
            self.events=self.cache_rx[key]

    def peer_shadow(self,u):
        # Share the slow component only, keep both original median powers.
        rng=self.slow_noise[u]
        if u not in self.shadow2:
            self.shadow2[u]=(self.first,rng.gauss(0,4))
        t,x=self.shadow2[u]
        for _ in range(self.tick-t):
            x=self.radio.decay*x+rng.gauss(0,self.radio.innovation)
        self.shadow2[u]=self.tick,x
        return self.rho*self.radio.shadow[u]+math.sqrt(1-self.rho**2)*x

    def hear_peer(self,u):
        slow=self.peer_shadow(u)
        fast=self.fast_noise.gauss(0,4)
        notch=12 if self.fast_noise.randrange(32)==0 else 0
        return (self.fast_noise.random()>=self.a.access_loss and
                self.power2[u]-3+slow+fast-notch>=rf.q.THRESH[10])

    def listen_peer(self,p,site,start,width):
        if p in self.copied or not self.hear_peer(p.sender):
            return
        listener=self.partner[site]
        assert listener!=site and site==self.home[p.sender]
        t=start+width
        # A second train is evidence the client is still trying. Never look
        # at the home decode or a transmitter's private retry counter.
        if self.variant_rx.mode=='retry' and self.first_heard.setdefault(p,self.tick)==self.tick:
            return
        if self.variant_rx.mode=='extra':
            t=self.router.local(t,min(t+100000,p.expires),1,listener)
            if t is None:
                self.listen_stats['local_miss']+=1
                return
        if t>=p.expires:
            return
        self.copied[p]=t
        self.listen_stats['copies_sent']+=1
        self.router.forward(listener,t,COPY,p.expires,(site,),Copy(p,listener))

    def route(self,p,site,targets,now):
        if p in self.alarms:
            assert site==self.home[p.sender]
            self.direct.setdefault(p,now)
            return self.accept_home(p,site,now,False)
        return super().route(p,site,targets,now)

    def accept_home(self,p,site,now,via_peer):
        assert site==self.home[p.sender]
        if now>=p.expires or p in self.ups:
            return
        if via_peer:
            self.first_via_peer.add(p)
        super().route(p,site,(),now)

    def trunk(self,role,start,width):
        if role[0] not in ('rescue','guest','late'):
            return super().trunk(role,start,width)
        kind,r,j=role
        sites=self.sites[r]
        if self.staggered and kind!='late':
            self.sites[r]=[i for i in sites if self.side[i]==int(kind=='guest')]
        if kind=='guest':
            role=('rescue',r,j)
        try:
            for site in self.sites[r]:
                pending=(self.pending_pool.get((r,site),()) if role[0]=='rescue' else
                         [p for p in self.late.get((r,site),()) if p in self.one_shot])
                active=[p for p in pending if start<p.expires]
                self.emitted.update(active)
                if self.variant_rx.mode not in ('off','aligned'):
                    self.listen_stats['listens']+=1
                if len(active)==1:
                    self.good_air.add(active[0])
                    if self.variant_rx.mode not in ('off','aligned'):
                        if self.variant_rx.mode=='extra':
                            index=3 if kind=='late' else j
                            if fb.centers(site,self.tick)[index]==fb.centers(self.partner[site],self.tick)[index]:
                                self.listen_stats['same_center']+=1
                                continue
                        self.listen_peer(active[0],site,start,width)
            return super().trunk(role,start,width)
        finally:
            self.sites[r]=sites


def score(m):
    c=fb.report(m)
    c.update(m.listen_stats)
    for p in m.alarms:
        if not START<=p.born<END:
            continue
        ok=p in m.alarm_done
        home=p in m.ups and m.ups[p]<p.expires
        if ok:
            assert home and p.born<m.ups[p]<=m.alarm_done[p]<p.expires
        assert (p in m.emitted)==bool(m.attempts[p])
        c['out_home']+=home
        c['direct']+=p in m.direct
        c['home60']+=home and m.ups[p]-p.born<=60*S
        c['relayed']+=p in m.copied
        c['relay_home']+=p in m.remote
        c['peer_first']+=p in m.first_via_peer
        c['peer_only']+=home and p not in m.direct
        c['via_only']+=ok and p not in m.direct
        c['silent']+=not home and p not in m.emitted
        c['collision_only']+=not home and p in m.emitted and p not in m.good_air
        c['miss_air']+=not home and p in m.good_air
        c['miss_core']+=home and not ok
        c['weak_home']+=home and m.radio.tier[p.sender]=='weak'
    assert c['out_home']==c['alarm_up']
    assert c['silent']+c['collision_only']+c['miss_air']+c['out_home']==c['alarm_n']
    return c


def build(a,seed):
    run=a.run()
    e=run.event()
    m=lc.conv.scenario('dense','double',seed,simulation=Diversity).scenario(e.case())
    return m.setup_spare(e).events_setup(e.service,e.episodes).configure_rescue(run).setup_diversity(a)


def simulate(a,seed):
    with packet_types():
        m=build(a,seed)
        assert m.period==6 and m.radio.margin==m.radio.rx==0 and m.radio.steps
        with patch.object(lc.frame.packed,'grant_size',pr.priority_grant):
            m.run().summary()
    lc.audit(m)
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    assert len(m.landed)==m.stats['sensor_core']
    return score(m)


def job(args):
    a,seed,folder=args
    if folder:
        path=Path(folder)/('-'.join(map(str,(*vars(a).values(),seed)))+'.json')
        if path.exists():
            row=json.loads(path.read_text())
            assert row['rx']==vars(a) and row['seed']==seed
            return row
    run=a.run()
    event=run.event()
    row=dict(rx=vars(a),run=vars(run),trial=vars(event),case=vars(event.case()),
             seed=seed,c=simulate(a,seed))
    if folder:
        with path.open('x') as f:
            json.dump(row,f)
    return row


def study():
    for n in (8,30):
        for mode in MODES:
            yield Case(mode,'early',n),8
    for mode in ('off','stagger'):
        yield Case(mode,'triple'),8
        yield Case(mode,'early',8,15),8
        yield Case(mode,'pair-early'),4
    for mode in ('off','extra'):
        yield Case(mode,'dual'),8
    for rho in (0,90):
        yield Case('stagger',rho=rho),8


def aggregate(a,rows):
    assert all(row['rx']==vars(a) for row in rows)
    assert len({r['seed'] for r in rows})==len(rows)
    c=Counter()
    for row in rows:
        c.update(row['c'])
    ref=fb.aggregate(a.run(),rows)
    n=c['alarm_n']
    hours=ref['full_run_h']
    assert c['miss_core']==c['out_home']-c['alarm_done']
    assert c['via_only']<=c['peer_only']<=c['peer_first']<=c['relay_home']<=c['relayed']<=c['tried']
    assert c['silent']+c['miss_air']+c['collision_only']+c['miss_core']==n-c['alarm_done']
    assert c['out_home']==c['alarm_up'] and c['alarm_done']==c['alarm_180']
    assert c['weak_home']==c['edge_alarm_n']-c['weak_failed_up']
    listening=a.mode in ('stagger','extra','retry')
    assert c['listens']==hours*360*(72+18*(a.policy=='dual'))*listening
    out=dict(mode=a.mode,rho_pct=a.rho if listening else None)
    for k in ('policy','episodes_h','trunk_loss_pct','service','seeds','scored_h','full_run_h',
              'clients','ttl_s','new_time_source','priority_share_pct'):
        out[k]=ref[k]
    out['radios']=ref['radios']+24*(a.mode=='extra')
    out['alarm_n']=n
    for k in ('home60','out_home','weak_home'):
        out[k]=c[k]
        out[k+'_pct']=b.pct(c[k],c['edge_alarm_n'] if k=='weak_home' else n)
    for k in ('alarm_60','alarm_60_pct','alarm_180','alarm_180_pct','edge_alarm_n',
              'edge_alarm_180','edge_alarm_180_pct','alarm_180_min_pct','alarm_180_max_pct',
              'missed_180','miss_budget_999','needed_for_999','no_ordinary_gate',
              'no_ordinary_timing_or_forced','miss_with_gate','tried','tries',
              'SR_alarms','SR_collected','MR_alarms','MR_collected','LR_alarms','LR_collected'):
        out[k]=ref[k]
    for k in ('relayed','relay_home','peer_first','peer_only','via_only','silent',
              'collision_only','miss_air','miss_core'):
        out[k]=c[k]
    out['perfect_listener_ceiling_pct']=b.pct(n-c['silent']-c['collision_only'],n)
    out['copies_sent_h']=round(c['copies_sent']/hours,4)
    out['copy_hops_h']=round(c['copy_hops']/hours,4)
    out['same_center_skips']=c['same_center']
    out['local_miss']=c['local_miss']
    out['listen_s_site_h']=round(c['listens']*fb.SLOT/S/(24*hours),4)
    for k in ('pool_tx','pool_collisions','added_client_tx_s_h','added_map_tx_s_h',
              'urgent_n','urgent_done_pct','urgent_verified_pct','all_planned','submitted',
              'all_delivered','all_verified','all_delivered_h','all_verified_h','all_ten_pct',
              'all_minute_pct','all_delivered_pct','all_verified_pct','samples','fresh_pct',
              'landed_pct','group_pct','client_tx_s_h','ctrl_tx_s_h','feeder_tx_s_h',
              'triangle_tx_s_h','down_tx_s_h','peak_tx_s','license'):
        out[k]=ref[k]
    return out


def main():
    from multiprocessing import Pool
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',action='store_true')
    parser.add_argument('--mode',choices=MODES,default='stagger')
    parser.add_argument('--policy',choices=POLICIES,default='early')
    parser.add_argument('--episodes',type=int,default=8)
    parser.add_argument('--loss',type=int,default=5,help='trunk erasure percentage')
    parser.add_argument('--rho',type=int,default=50,help='slow fade correlation in percent')
    parser.add_argument('--service',choices=('full','economy'),default='full')
    parser.add_argument('--seeds',type=int,nargs='+')
    parser.add_argument('--per-seed',action='store_true')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--cache',type=Path,help='fresh directory or matching model runs')
    args=parser.parse_args()
    if args.workers<1 or (args.seeds and len(args.seeds)!=len(set(args.seeds))):
        parser.error('use positive worker count and distinct seeds')
    try:
        selected=Case(args.mode,args.policy,args.episodes,args.loss,args.rho,args.service)
    except ValueError as err:
        parser.error(str(err))
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    cases=list(study()) if args.study else [(selected,8)]
    trials={a:args.seeds or lc.SEEDS[:n] for a,n in cases}
    jobs=[(a,s,args.cache) for a,seeds in trials.items() for s in seeds]
    if args.workers==1:
        rows=map(job,jobs)
    else:
        with Pool(args.workers,maxtasksperchild=5) as pool:
            rows=iter(pool.map(job,jobs,chunksize=1))
    results=[]
    for a,seeds in trials.items():
        group=[next(rows) for _ in seeds]
        if args.per_seed:
            results.extend(aggregate(a,[row]) for row in group)
        else:
            results.append(aggregate(a,group))
    sp.sb.idle.write(results)


if __name__=='__main__':
    main()
