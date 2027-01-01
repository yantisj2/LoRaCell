#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Shared weak-client rescue on the LoRaCell 2G weighted regional schedule."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import random
from unittest.mock import patch

import loracell_priority as pr
import loracell_spare as sp
from loracell_spare import B, S, START, END, HOUR, b, sb, lc

AIR=lc.trunk.rf(10,64)
SLOT=AIR+30000
STARTS={'SR':(3570000,4150000,6760000),'MR':(1960000,3690000,5200000),
        'LR':(1570000,3140000,4260000)}
BEACON={'SR':8020000,'MR':8900000,'LR':8540000}
MAP=lc.trunk.rf(10,96)
CONTROL=MAP+90000
PERIOD={'grant':1,'sync30':3,'sync10':1,'early':1,'sparse':3,'dual':1}
EARLY={'MR':1950000,'LR':1570000}
TRAIN={'SR':(4150000,6760000,8040000),'MR':(3690000,5200000,6220000),
       'LR':(2040000,3140000,4260000)}


def paired_bursts(m):
    """Keep both clients and every original, merge adjacent alarm times only."""
    by_site=defaultdict(list)
    for p in m.alarms:
        by_site[m.home[p.sender]].append(p)
    for events in by_site.values():
        events.sort(key=lambda p:p.born)
        for x,y in zip(events[::2],events[1::2]):
            assert x.sender!=y.sender and x.born//HOUR==y.born//HOUR
            m.traffic[y.born//B].remove(y)
            y.born,y.expires=x.born,x.expires
            m.traffic[y.born//B].append(y)


@lru_cache(maxsize=65536)
def centers(site,tick):
    """Six distinct keyed reserve centers for the largest overlay."""
    s=b.profiles.fixture_schedule(site)
    avoid=set(s.slots(tick))|{s.qk(tick-1),s.qk(tick+1)}
    if tick%2:
        avoid.update(centers(site,tick-1))
        avoid.update(centers(site,tick+1))
    order=b.profiles.qk_dwell.rank(s.plan,b'fallback',tick)
    selected=tuple(x for x in order if x not in avoid)[:6]
    assert len(selected)==6
    return selected


def overlay(events,role,starts,beacon=False,early=False,dual=False):
    """Insert RX appointments only where every access radio of that class is idle."""
    occupied=[]
    for k,r,t,n,w in events:
        if k=='R':
            if r[0]=='return':
                r=r[1]
            elif r[0]==7:
                # Conservatively block every access radio during a feeder turn.
                r=role
        if r==role:
            occupied.append((t,t+n*w))
    out=[]
    def insert(kind,t,width,index):
        assert t+width<=9700000 and all(t+width<=a or t>=z for a,z in occupied)
        occupied.append((t,t+width))
        out.append(('R',(kind,role,index),t,1,width))
    if early:
        # SR management and data beats have different gaps. This is part
        # of the repeating calendar and does not require the missed grant.
        if role=='SR':
            z=max(t for t,_ in occupied if t<starts[0] and
                  all(t-CONTROL>=end or t<=a for a,end in occupied))
            at=z-CONTROL
        else:
            at=EARLY[role]
        assert at+CONTROL<=starts[0]
        insert('map',at,CONTROL,0)
    for index,t in enumerate(starts):
        insert('rescue',t,SLOT,index)
    if beacon and not early:
        insert('map',BEACON[role],CONTROL,0)
        insert('late',BEACON[role]+CONTROL,SLOT,0)
    if dual and role!='SR':
        insert('map',BEACON[role],CONTROL,1)
        insert('late',BEACON[role]+CONTROL,SLOT,0)
    return out


@dataclass(frozen=True)
class Run:
    policy:str='base'
    episodes:int=8
    loss:int=5
    work:str='busy'
    service:str='full'

    def event(self):
        return sp.Event(self.work,service=self.service,loss=self.loss,episodes=self.episodes)


class Rescue(pr.Priority):
    def configure_rescue(self,a):
        self.study=a
        self.strategy=a.policy.split('-')[-1]
        if a.policy.startswith('pair-'):
            paired_bursts(self)
        if a.policy.startswith('long-'):
            for p in self.alarms:
                p.expires=p.born+1800*S
        self.traces={u:bytearray() for pair in self.authorized.values() for u in pair
                     if self.radio.tier[u]=='weak'}
        self.diag=Counter()
        self.attempts=Counter()
        self.won=set()
        self.extra_calendar={}
        self.extra_rng=random.Random(self.a.seed+963273)
        self.control_rng=random.Random(self.a.seed+963274)
        self.rescue_period=PERIOD.get(self.strategy,0)
        self.early=self.strategy in ('early','sparse','dual')
        self.reps=3 if self.early else {'double':2,'triple':3}.get(self.strategy,2 if self.rescue_period else 1)
        self.support={i for i,pair in self.authorized.items() if any(self.radio.estimate[u]<6 for u in pair)}
        return self

    def prepare(self,beat):
        super().prepare(beat)
        # Passive audit only. Never call hears() here or change link draws.
        for u,log in self.traces.items():
            log.append(3 if u in self.online else 2 if u in self.forced else
                       1 if self.radio.no_timing[u]==self.tick else 0)
        if self.strategy!='base':
            self.plan_rescue(beat)

    def plan_rescue(self,beat):
        key=id(self.events)
        if key not in self.extra_calendar:
            positions=TRAIN if self.early else STARTS
            added=[e for role in b.ROLES for e in overlay(
                self.events,role,positions[role][:self.reps],self.rescue_period,self.early,
                self.strategy=='dual')]
            self.extra_calendar[key]=sorted(self.events+added,key=lambda e:e[2])
        self.events=self.extra_calendar[key]
        self.pending_pool=defaultdict(list)
        self.extra_centers=defaultdict(set)
        self.late=defaultdict(list)
        self.one_shot=set()
        for i,pair in self.authorized.items():
            role=self.cells[i]['role']
            for index,u in enumerate(pair):
                if self.strategy=='rotate' and index!=self.tick%2:
                    continue
                # No transmission decision depends on the simulation's tier label.
                # Use local estimated margin or a pending alarm at least 20s old.
                p=self.held_alerts.get(u)
                if p is None:
                    p=next((x for x in self.source[u] if x in self.alarms),None)
                if p not in self.alarms or not p.born<=self.tick*B<p.expires:
                    continue
                if self.radio.estimate[u]>=6 and self.tick*B-p.born<2*B:
                    continue
                # Two of every six beats give previous failures disjoint
                # retries. No device can tell a collision from an RF loss.
                if self.attempts[p] and (self.strategy=='split' or self.tick%6 in (2,3)) and index!=self.tick%2:
                    continue
                if not self.hears(u):
                    if self.rescue_period and i in self.support and self.tick%self.rescue_period==0:
                        self.late[role,i].append(p)
                    continue
                if u in self.held_alerts:
                    assert self.held_alerts.pop(u) is p
                else:
                    self.source[u].remove(p)
                self.pending_pool[role,i].append(p)

    def map_heard(self,p,site,role,second):
        old=self.radio.noise
        self.radio.noise=self.control_rng
        try:
            return (self.radio.pass_rf(p.sender,10,False)
                    and self.control_rng.random()>=self.a.control_loss)
        finally:
            self.radio.noise=old

    def repeat_map(self,r,start,second=False):
        # A tower has no knowledge of a terminal waiting to report an alarm.
        # Transmit on a predetermined cadence at every site with a marginal pair.
        if self.tick%self.rescue_period:
            return
        for i in self.sites[r]:
            if i not in self.support:
                continue
            if second:
                # A later map only helps a sender that missed the first one.
                # Never condition an extra attempt on unreported RF success.
                self.late[r,i]=[p for p in self.late[r,i] if p not in self.one_shot]
            self.tune(i,4+int(second))
            self.tx(i,MAP,'mgmt')
            self.diag['map_us']+=MAP
            self.diag['maps']+=1
            for p in self.late.get((r,i),()):
                u=p.sender
                if (u in self.forced or self.cached[u]!=i or self.home[u]!=i
                        or p not in self.source[u] or start+CONTROL>=p.expires):
                    continue
                if self.strategy=='grant' and self.radio.no_timing[u]==self.tick:
                    continue
                # This sensitivity case requires a qualified time observation
                # from the signed SF10 packet itself if regular QK was missed.
                if self.map_heard(p,i,r,second):
                    self.source[u].remove(p)
                    self.one_shot.add(p)
                    if self.early and not second:
                        self.pending_pool[r,i].append(p)
                    self.diag['late_permissions']+=1
                    self.diag['late_relocks']+=self.radio.no_timing[u]==self.tick

    def tune(self,site,index):
        channel=centers(site,self.tick)[index]
        assert channel not in self.extra_centers[site]
        self.extra_centers[site].add(channel)

    def trunk(self,role,start,width):
        if role[0]=='map':
            return self.repeat_map(role[1],start,role[2])
        if role[0] not in ('rescue','late'):
            return super().trunk(role,start,width)
        kind,r,j=role
        late=kind=='late'
        assert width==SLOT and AIR<=400000
        for i in self.sites[r]:
            pending=([p for p in self.late.get((r,i),()) if p in self.one_shot]
                     if late else self.pending_pool.get((r,i)))
            if not pending:
                continue
            active=[p for p in pending if start<p.expires]
            if active:
                self.tune(i,3 if late else j)
            for p in active:
                u=p.sender
                assert u in self.authorized[i]
                if late or p in self.one_shot:
                    assert p in self.one_shot and u not in self.forced and self.cached[u]==i
                else:
                    assert self.hears(u)
                    self.audit(u)
                self.attempts[p]+=1
                self.diag['pool_tx']+=1
                self.diag['pool_us']+=AIR
                before=self.stats['client_us']
                self.stats['client_us']+=AIR
                self.sent.add(u)
                if len(active)>1:
                    self.diag['pool_collisions']+=1
                    self.stats['collision_attempts']+=1
                    self.decoded=False
                    self.record(u,'shared',before,True)
                    continue
                # Each scheduled repetition goes out regardless of the previous
                # result. Only the tower suppresses duplicate uploads.
                old=self.radio.noise
                self.radio.noise=self.extra_rng
                self.decoded=(self.extra_rng.random()>=self.a.access_loss
                              and self.radio.pass_rf(u,10,True))
                self.radio.noise=old
                if self.decoded:
                    if p not in self.won:
                        self.won.add(p)
                        if p in self.one_shot:
                            self.diag['late_hits']+=1
                        self.route(p,i,(),start+width)
                    else:
                        self.diag['pool_duplicate']+=1
                else:
                    self.stats['uplink_loss']+=1
                self.record(u,'shared',before,False)
            if late or j==self.reps-1:
                for p in pending:
                    if p not in self.won:
                        self.failed_alerts.append(p)


def report(m):
    c=pr.score(m)
    c.update(m.diag)
    for p in m.alarms:
        if not START<=p.born<END:
            continue
        u=p.sender
        i=m.home[u]
        got=p in m.alarm_done
        if m.study.policy.startswith('long-'):
            for limit in (180,300,600,900,1800):
                c['under_'+str(limit)]+=got and m.alarm_done[p]-p.born<limit*S
        up=m.ups.get(p,p.expires)<p.expires
        assert not got or up
        keys=[m.cells[i]['role'], 'estimated' if m.radio.estimate[u]<6 else 'other']
        if u in m.traces:
            # Count *any* TX eligibility even in the two partly usable beats.
            # This deliberately optimistic ceiling assumes zero forwarding time.
            first=p.born//B-m.first
            last=(p.expires-1)//B-m.first
            trace=m.traces[u][first:last+1]
            assert len(trace)==last-first+1
            valid=trace.count(3)
            if not valid:
                c['no_gate']+=1
                c['no_time']+=all(x in (1,2) for x in trace)
            c['single_gate']+=valid==1
            c['weak_failed_up']+=not up
            c['weak_failed_route']+=up and not got
            if not got and valid:
                c['miss_with_gate']+=1
        for k in keys:
            c[k+'_alarms']+=1
            c[k+'_collected']+=got
        c['tried']+=m.attempts[p]>0
        c['won']+=p in m.won
        c['air_success']+=p in m.won and got
        c['tries']+=m.attempts[p]
    return c


def simulate(a,seed):
    event=a.event()
    assert a.service in ('full','economy')
    m=lc.conv.scenario('dense','double',seed,simulation=Rescue).scenario(event.case())
    m.setup_spare(event).events_setup(event.service,event.episodes).configure_rescue(a)
    assert m.period==6
    assert not (m.radio.margin or m.radio.rx) and m.radio.steps is not None
    with patch.object(lc.frame.packed,'grant_size',pr.priority_grant):
        m.run().summary()
    lc.audit(m)
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    assert len(m.landed)==m.stats['sensor_core']
    return report(m)


def job(args):
    a,seed,folder=args
    if folder:
        path=Path(folder)/('-'.join(map(str,(*vars(a).values(),seed)))+'.json')
        if path.exists():
            row=json.loads(path.read_text())
            assert row['run']==vars(a) and row['seed']==seed
            return row
    event=a.event()
    row=dict(run=vars(a),trial=vars(event),case=vars(event.case()),seed=seed,c=simulate(a,seed))
    if folder:
        with path.open('x') as f:
            json.dump(row,f)
    return row


POLICIES=('base','rotate','pool','double','triple','split',*PERIOD,
          'pair-base','pair-rotate','pair-pool','pair-split','pair-early',
          'long-double','long-early')


def study():
    for n in (8,30):
        for name in ('base','rotate','pool','double','triple','sync10','sparse','early','dual'):
            yield Run(name,n),8
    for name in ('grant','long-double','long-early'):
        yield Run(name),8
    for name in ('base','pool','early'):
        yield Run(name,8,15),8
        yield Run(name,work='resident'),4
        yield Run(name,30,service='economy'),4
    for name in ('base','rotate','pool','split','early'):
        yield Run('pair-'+name),4


def aggregate(a,rows):
    assert all(r['run']==vars(a) for r in rows)
    ref=sp.aggregate(a.event(),rows)
    c=Counter()
    for r in rows:
        c.update(r['c'])
    hours=4*len(rows)
    n=c['alarm_n']
    assert c['tries']<=c['pool_tx'] and c['pool_us']==c['pool_tx']*AIR
    assert c['map_us']==c['maps']*MAP
    assert c['won']<=c['tried']<=n
    assert c['weak_failed_up']+c['weak_failed_route']==c['edge_alarm_n']-c['edge_alarm_done']
    assert sum(c[k+'_collected'] for k in b.ROLES)==c['alarm_done']
    name=a.policy.split('-')[-1]
    long=a.policy.startswith('long-')
    if name not in PERIOD:
        assert c['no_gate']<=n-c['alarm_done']
    out=dict(policy=a.policy,work=a.work,service=a.service,episodes_h=a.episodes,
             trunk_loss_pct=a.loss,seeds=ref['seeds'],scored_h=ref['scored_hours'],
             full_run_h=hours,ttl_s=1800 if long else 180,radios=ref['radios'],clients=ref['clients'],
             new_time_source=name in PERIOD and name!='grant')
    for k in ('alarm_n','alarm_10','alarm_30','alarm_60','alarm_180','alarm_up','alarm_done',
              'edge_alarm_n','edge_alarm_60','edge_alarm_180','edge_alarm_done',
              'urgent_n','urgent_60','urgent_done','urgent_verified'):
        out[k]=c[k]
        if not k.endswith('_n'):
            out[k+'_pct']=ref[k+'_pct']
    out['missed_180']=n-c['alarm_180']
    out['miss_budget_999']=n//1000
    out['needed_for_999']=max(0,out['missed_180']-n//1000)
    out['no_ordinary_gate']=c['no_gate']
    out['no_ordinary_timing_or_forced']=c['no_time']
    out['normal_gate_ceiling_pct']=b.pct(n-c['no_gate'],n)
    out['alarm_missed_access']=n-c['alarm_up']
    out['alarm_missed_forwarding']=c['alarm_up']-c['alarm_done']
    out['alarm_180_min_pct']=min(b.pct(r['c']['alarm_180'],r['c']['alarm_n']) for r in rows)
    out['alarm_180_max_pct']=max(b.pct(r['c']['alarm_180'],r['c']['alarm_n']) for r in rows)
    for t in (300,600,900,1800):
        out['alarm_'+str(t)+'_pct']=b.pct(c['under_'+str(t)],n) if long else None
    for k in ('weak_failed_up','weak_failed_route','miss_with_gate','tried','won','air_success',
              'tries','estimated_alarms','estimated_collected','other_alarms','other_collected'):
        out[k]=c[k]
    for role in b.ROLES:
        for key in ('alarms','collected'):
            out[role+'_'+key]=c[role+'_'+key]
    for k in ('pool_tx','pool_collisions','pool_duplicate','maps','late_permissions','late_relocks','late_hits'):
        out[k]=c[k]
    out['added_client_tx_s_h']=round(c['pool_us']/S/hours,4)
    out['added_map_tx_s_h']=round(c['map_us']/S/hours,4)
    for k in ('priority_share_pct','all_planned','submitted','all_delivered','all_verified',
              'all_delivered_h','all_verified_h','all_ten_pct','all_minute_pct','all_delivered_pct',
              'all_verified_pct','all_verified_submitted_pct','p50_s','p90_s','samples','fresh_pct',
              'landed_pct','group_pct','client_tx_s_h','ctrl_tx_s_h','feeder_tx_s_h',
              'triangle_tx_s_h','down_tx_s_h','peak_tx_s','license'):
        out[k]=ref[k]
    return out


def main():
    from multiprocessing import Pool
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',action='store_true')
    parser.add_argument('--policy',choices=POLICIES,default='pool')
    parser.add_argument('--episodes',type=int,default=8)
    parser.add_argument('--work',choices=('busy','resident','light','quiet'),default='busy')
    parser.add_argument('--loss',type=int,default=5)
    parser.add_argument('--service',choices=('full','economy'),default='full')
    parser.add_argument('--seeds',type=int,nargs='+')
    parser.add_argument('--per-seed',action='store_true')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--cache',type=Path,help='fresh directory or matching model runs')
    args=parser.parse_args()
    if not 1<=args.episodes<=60 or not 0<=args.loss<=100 or args.workers<1:
        parser.error('choose 1..60 episodes, 0..100 loss and positive workers')
    if args.policy.startswith('pair-') and args.episodes%2:
        parser.error('paired events need an even number of episodes')
    if args.seeds and len(args.seeds)!=len(set(args.seeds)):
        parser.error('duplicate seed')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    a=Run(args.policy,args.episodes,args.loss,args.work,args.service)
    cases=list(study()) if args.study else [(a,8)]
    trials={a:args.seeds or lc.SEEDS[:n] for a,n in cases}
    assert len(trials)==len(cases)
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
    sb.idle.write(results)


if __name__=='__main__':
    main()
