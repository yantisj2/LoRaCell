#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Offline same-region client selection, contention and tower admission. No RF access."""
import argparse
from collections import Counter,defaultdict
from dataclasses import dataclass
from math import ceil
import random

import qk_standby as sb
from qk_cell import rf

SEEDS=sb.s.SEEDS
BEATS=1440
SCENARIOS=('staggered','crowd','hot','outage')
ROLES=('MR','LR','SR')
UP={'SR':7,'MR':8,'LR':9}
POLICIES=('stay','strongest','neutral','prefer','limited','adaptive','slow','fast','return','ticket','queue')

@dataclass
class Client:
    home: str
    visits: tuple
    level: float
    inside: float
    sr: bool=False
    last: int=-100
    hits: int=0
    retry: int=0
    waiting: int=-1
    pending: int=-1
    generation: int=0
    fade: float=0.
    previous: float=0.
    first: int=-1
    served: bool=False


def desire(kind,sr,home,near):
    if kind=='stay':
        return False
    if kind=='strongest':
        return home>near if sr else near>home
    if kind in ('ticket','queue') and sr:
        return home>=4 and near<5
    if kind=='neutral':
        a,b=(home,near) if sr else (near,home)
        return a>=6 and (a-b>=6 or b<3)
    if sr:
        return home>=4 and near<4
    return near>=8 and (near>=home-3 or home<4)


def route(parent,mode,rng,c):
    # Home staging and return authorization. Each record has four custody
    # opportunities per leg. All routing fits ordinary scheduled turns by
    # assumption. Report incremental record airtime as standalone 48 B frames.
    if mode=='ip':
        return 1
    wait=1
    for sf in ([8,9,9,8] if parent=='MR' else [8,8]):
        for attempt in range(4):
            c['trunk_us']+=rf(sf,48)
            c['legs']+=1
            if rng.random()>=.05:
                break
            wait+=2
        else:
            return None
    return wait


def branch(case,kind,seed,area,mode='mixed',cap=112,pace=3):
    # 96 SR residents plus a visitor pool. Movers are a subset of the
    # existing 48 MR and 24 LR residents. Keep their home seats for returns.
    if pace<1:
        raise ValueError('positive number of beats required')
    if not 96<=cap<=128:
        raise ValueError('SR admission cap outside fixture')
    g=random.Random(seed*200+area)
    ctrl=random.Random(seed*200+area+100)
    pop=18 if case=='staggered' else 36
    clients=[]
    for u in range(pop):
        visits=[]
        for base in (0,720):
            start=base+(g.randrange(90,300) if case=='staggered' else 150+g.randrange(6))
            visits.append((start,start+(g.randrange(145,310) if case=='staggered' else 260)))
        clients.append(Client('LR' if u%3==0 else 'MR',visits,g.uniform(7,16),g.uniform(9,20)))
    c=Counter(branches=1,client_beats=pop*BEATS,visits=2*pop)
    waits=[]
    sr_free_at=0
    limited=kind in ('limited','adaptive','slow','fast','return','ticket','queue')
    period=6 if kind=='slow' else 1 if kind=='fast' else 3
    steer=kind in ('adaptive','slow','fast','return','neutral','prefer','strongest','ticket','queue')
    pressure=Counter()
    idle=Counter()
    managed=kind in ('ticket','queue')
    due=defaultdict(list)
    route_mode=('ip' if area%2==0 else 'ble') if mode=='mixed' else mode
    for tick in range(BEATS):
        phase=tick%720
        lost=case=='outage' and 145<=phase<205
        # A signed hold on discretionary arrivals during chat pressure.
        busy=case=='hot' and 140<=phase<275
        blocked=lost or busy
        tracks=[]
        for u,x in enumerate(clients):
            start,end=x.visits[tick//720]
            f=max(0,min(1,(tick-start+18)/18,(end+18-tick)/18))
            x.fade=.88*x.fade+g.gauss(0,1.0)
            x.previous=.88*x.previous+g.gauss(0,.8)
            home=x.level+x.previous-2*f
            near=-15+(x.inside+15)*f+x.fade
            # Draw the same noisy observations regardless of controller load.
            tracks.append((home,near,home+g.gauss(0,2),near+g.gauss(0,2),g.random()))
            if tick==start:
                x.first=tick
                x.served=False
            if tick==end:
                x.first=-1
        # Single atomic serving-generation switch in this admission model.
        # A failed transaction leaves service on the old binding.
        ready=defaultdict(list)
        for u in due.pop(tick,[]):
            x=clients[u]
            ready[x.home if x.sr else 'SR'].append(u)
        for dest,users in ready.items():
            for u in users[1:]:
                due[tick+1].append(u)
            u=users[0]
            x=clients[u]
            assert x.pending>=0
            x.pending=-1
            target=tracks[u][0 if x.sr else 1]
            if lost or (blocked and not x.sr) or target<0:
                x.retry=tick+ctrl.randint(1,5)
                c['aborted']+=1
                continue
            # Fresh authenticated admission and client confirmation. Old
            # context remains valid on failure. One control exchange per beat.
            c['access_us']+=rf(UP[dest]+1,64)
            if ctrl.random()<.06:
                c['aborted']+=1
                x.retry=tick+ctrl.randint(1,5)
                continue
            c['access_us']+=rf(UP[dest],32)
            if ctrl.random()<.10:
                c['aborted']+=1
                x.retry=tick+ctrl.randint(1,5)
                continue
            assert x.waiting>=0
            if not x.sr:
                waits.append((tick-x.waiting)*10)
                c['entries']+=1
            if tick-x.last<18:
                c['reversals']+=1
            x.last=tick
            x.sr=not x.sr
            x.generation+=1
            x.hits=0
            x.waiting=-1
            c['moves']+=1
            c['cutover_beats']+=1
        occupied=96+sum(x.sr or x.pending>=0 for x in clients)
        c['peak']=max(c['peak'],occupied)
        assert occupied<=cap
        attempts=defaultdict(list)
        # Home keeps a roster of away devices. The optional return
        # scheme offers one exclusive request each beat, cycling the roster.
        names=defaultdict(list)
        for u,x in enumerate(clients):
            if x.sr:
                names[x.home].append(u)
        for u,x in enumerate(clients):
            home,near,a,z,rx=tracks[u]
            # Count useful time only above the chosen target margin.
            if x.first>=0 and x.sr and not x.served:
                x.served=True
                c['served_visits']+=1
                c['by120']+=tick-x.first<=12
            if near>=8:
                c['opportunity']+=1
                c['offload']+=x.sr and tick!=x.last
                c[x.home+'_opportunity']+=1
                c[x.home+'_offload']+=x.sr and tick!=x.last
            c['below']+=(near if x.sr else home)<0
            if x.pending>=0 or kind=='stay':
                continue
            # Scan staggered, non-overlapping control windows. While leaving
            # the small cell, increase sampling on a degrading serving link.
            period_scan=1 if (x.sr and (z<6 or (kind=='return' and x.waiting>=0))) or (managed and x.waiting>=0) else period
            if (tick+u)%period_scan:
                continue
            dest=x.home if x.sr else 'SR'
            c['scan_us']+=rf(UP[dest],152 if dest=='SR' else 111)
            if rx<.05 or (home if x.sr else near)<0:
                x.hits=0
                continue
            if not desire(kind,x.sr,a,z):
                x.hits=0
                x.waiting=-1
                continue
            x.hits+=1
            if kind!='strongest' and (x.hits<2 or (tick-x.last<9 and (z if x.sr else a)>=3)):
                continue
            if x.waiting<0:
                x.waiting=tick
            if tick<x.retry:
                continue
            # Full, held or paced towers advertise a randomized retry interval
            # before clients transmit. Returns use their retained home seats.
            if limited and (lost or (not x.sr and (busy or occupied>=cap or tick<sr_free_at))):
                c['waits']+=1
                x.retry=tick+ctrl.randint(1,4)
                continue
            if kind=='queue' and not x.sr:
                # Piggyback intent on a pre-assigned home primary, one
                # opportunity per 180 s, with a staggered seat phase.
                # An entry request still consumes airtime and can be lost.
                if tick%18!=(u+area)%18 or a<0:
                    continue
                attempts['SR'].append(u)
                continue
            if x.sr and (kind=='return' or managed):
                if names[dest][tick%len(names[dest])]!=u:
                    continue
            elif steer and ctrl.random()>=2**(-pressure[dest]):
                c['deferred']+=1
                continue
            attempts[dest].append(u)
        # One grant field per tower. Adjust only from the last observed
        # access opportunity, never from knowledge of the contender count.
        for dst in ROLES:
            if managed:
                if lost or (dst=='SR' and (busy or occupied>=cap or tick<sr_free_at)):
                    continue
                if len(attempts.get(dst,()))>1:
                    pressure[dst]=min(5,pressure[dst]+1)
                    idle[dst]=0
                elif dst not in attempts:
                    idle[dst]+=1
                    if idle[dst]>=2:
                        pressure[dst]=max(0,pressure[dst]-1)
                        idle[dst]=0
                else:
                    idle[dst]=0
            elif len(attempts.get(dst,()))>1:
                pressure[dst]=min(5,pressure[dst]+1)
            elif dst not in attempts:
                pressure[dst]=max(0,pressure[dst]-1)
        for dest,users in attempts.items():
            if kind=='queue' and dest=='SR':
                # Distinct scheduled owners send independently. Model one
                # forwarded nomination per beat. Defer any excess applicants.
                ctrl.shuffle(users)
                for u in users[1:]:
                    x=clients[u]
                    c['requests']+=1
                    c['access_us']+=rf(UP[x.home],48)
                    x.retry=tick+1
                users=users[:1]
            c['requests']+=len(users)
            c['access_us']+=len(users)*rf(UP[clients[users[0]].home if kind=='queue' and dest=='SR' else dest],48)
            if len(users)>1:
                c['collisions']+=len(users)
            for u in users:
                x=clients[u]
                x.retry=tick+ctrl.randint(1,5)
                if len(users)>1 or ctrl.random()<.10:
                    continue
                if lost or (dest=='SR' and (busy or occupied>=cap)):
                    c['refusals']+=1
                    continue
                delay=route(x.home,route_mode,ctrl,c)
                if delay is None:
                    c['aborted']+=1
                    continue
                if dest=='SR' and limited:
                    sr_free_at=tick+pace
                x.pending=tick
                due[tick+delay].append(u)
        assert 96+sum(x.sr or x.pending>=0 for x in clients)<=cap
    assert sum(x.generation for x in clients)==c['moves']
    c['pending_end']=sum(x.pending>=0 for x in clients)
    return c,waits


def run(case,kind,seeds,mode='mixed',cap=112,pace=3):
    rows=[branch(case,kind,s,i,mode,cap,pace) for s in seeds for i in range(6)]
    c=sum((a for a,_ in rows),Counter())
    waits=sorted(t for _,w in rows for t in w)
    hours=4*c['branches']
    result=dict(case=case,policy=kind,backhaul=mode,cap=cap,pace_s=10*pace,seeds=' '.join(map(str,seeds)),
                peak=max(a['peak'] for a,_ in rows),branch_h=hours)
    for k in ('visits','served_visits','by120','entries','moves','reversals','waits','deferred','requests','refusals',
              'collisions','aborted','pending_end','opportunity','offload','MR_opportunity','MR_offload',
              'LR_opportunity','LR_offload','client_beats','below','cutover_beats','legs'):
        result[k]=c[k]
    for k in ('moves','reversals','requests','collisions'):
        result[k+'_h']=round(c[k]/hours,3)
    for k,den in [('by120','visits'),('served_visits','visits'),('offload','opportunity'),
                  ('MR_offload','MR_opportunity'),('LR_offload','LR_opportunity'),
                  ('below','client_beats'),('cutover_beats','client_beats')]:
        result[k+'_pct']=sb.b.pct(c[k],c[den])
    for key in ('access','trunk'):
        result[key+'_s_h']=round(c[key+'_us']/hours/1e6,4)
    result['scan_s_client_h']=round(c['scan_us']/1e6*360/c['client_beats'],3)
    for q in (.5,.95):
        result[f'entry_p{int(q*100)}_s']=waits[ceil(q*len(waits))-1] if waits else None
    result['license']=sb.idle.LICENSE
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    p.add_argument('--policy',nargs='+',choices=POLICIES,default=POLICIES)
    p.add_argument('--case',nargs='+',choices=SCENARIOS,default=SCENARIOS)
    p.add_argument('--backhaul',choices=('ip','ble','mixed'),default='mixed')
    p.add_argument('--cap',type=int,default=112)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--pace',type=int,default=3,help='minimum 10 s beats between gated SR authorizations')
    p.add_argument('--study',action='store_true',help='reproduce the standard grid')
    a=p.parse_args()
    jobs=[(case,policy,a.seeds,a.backhaul,a.cap,a.pace) for case in a.case for policy in a.policy]
    if a.study:
        jobs=[(case,policy,SEEDS) for case in SCENARIOS for policy in POLICIES]
        for case in ('staggered','crowd'):
            for mode,cap,pace in (('ip',112,3),('ble',112,3),('mixed',104,3),
                                  ('mixed',120,3),('mixed',112,1),('mixed',112,6)):
                jobs.append((case,'ticket',SEEDS,mode,cap,pace))
    if a.workers==1:
        rows=[run(*job) for job in jobs]
    else:
        from multiprocessing import Pool
        with Pool(a.workers) as pool:
            rows=pool.starmap(run,jobs,chunksize=1)
    sb.idle.write(rows)


if __name__=='__main__':
    main()
