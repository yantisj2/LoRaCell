#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation tables CC BY 4.0.
"""Offline, synthetic fixes only. Replay ordinary access arrivals and meter a tower map."""
import argparse
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random
from struct import Struct
from unittest.mock import patch

import loracell_recovery as rec
from loracell_repair_order import Small
from loracell_tiers import Case, PARENT, links, next_hop, START, END, H
from qk_cell import rf, quantile

SECOND=1_000_000
ENTRY=Struct('!III8sI')  # global ID, admission epoch, fix time, fix, LRU stamp
SITES=tuple(PARENT)
CAPACITY=100


def trace(graph,level,seed):
    """Real simulator timestamps at the source tower. No inferred RF reception."""
    events=[]
    collect=rec.Recovery.collected
    def sensor(m,reading,site,now):
        if START<=now<END:
            events.append(((now-START)//SECOND,site,reading[0],-1))
        return collect(m,reading,site,now)
    measure=rec.measure
    def observe(m,peer,heard):
        for group in m.groups:
            for p in group:
                now=m.ups.get(p,END)
                if START<=now<END:
                    events.append(((now-START)//SECOND,m.home[p.sender],p.sender,next(iter(p.targets))))
        return measure(m,peer,heard)
    # Match the repository's ordered-repair replay for equal-time retries.
    with (patch.object(rec,'Recovery',Small),patch.object(Small,'collected',sensor),
          patch.object(rec,'measure',observe)):
        row=rec.job(('room','range4',graph,level,seed,None))
    c=row['counts']
    return dict(graph=graph,level=level,seed=seed,
                service={k:c[k] for k in ('samples','all_planned','all_verified','regional_wanted','regional_heard')},
                events=sorted(events))


def fix(lat,lon,moving=False,age=0):
    """8 bytes including mode and age. Round age up in tens of seconds."""
    if type(age)!=int or not 0<=age<=2540 or type(moving)!=bool:
        raise ValueError('invalid fix')
    def coord(value,limit):
        if not -limit<=value<=limit:
            raise ValueError('invalid coordinate')
        return round((value+limit)*0xffffff/(2*limit)).to_bytes(3,'big')
    return bytes([0x10+moving,(age+9)//10])+coord(lat,90)+coord(lon,180)


def decode(raw):
    if len(raw)!=8 or raw[0] not in (16,17) or raw[1]==255:
        raise ValueError('invalid fix')
    def angle(buf,limit):
        return int.from_bytes(buf,'big')*(2*limit)/0xffffff-limit
    return angle(raw[2:5],90),angle(raw[5:],180),bool(raw[0]&1),raw[1]*10


@dataclass(frozen=True)
class Policy:
    enabled:bool=True
    capacity:int=CAPACITY
    stationary:int=3600
    mobile:int=30

    def __post_init__(self):
        if (type(self.enabled)!=bool or any(type(x)!=int for x in
                (self.capacity,self.stationary,self.mobile)) or not 1<=self.capacity<=100 or
                not 1<=self.stationary<=10800 or not 1<=self.mobile<=60):
            raise ValueError('invalid cache limit or cadence')


class Cache:
    """One cache per physical site. Authenticated admission supplies the current binding."""
    def __init__(self,policy=Policy()):
        self.policy=policy
        self.items=OrderedDict()
        self.evictions=0

    def purge(self,now):
        for uid,(epoch,t,raw) in list(self.items.items()):
            if now-t>=(60 if raw[0]==17 else 10800):
                del self.items[uid]

    def accept(self,uid,epoch,now,raw,*,authorized,share):
        if authorized is not True or not self.policy.enabled:
            return False
        if share is not True:
            self.items.pop(uid,None)
            return False
        _,_,mobile,age=decode(raw)
        if age>=(60 if mobile else 10800):
            return False
        observed=now-age
        old=self.items.get(uid)
        if old and epoch==old[0] and observed<=old[1]:
            return False
        if uid not in self.items and len(self.items)>=self.policy.capacity:
            self.purge(now)
            if len(self.items)>=self.policy.capacity:
                self.items.popitem(last=False)
                self.evictions+=1
        self.items[uid]=(epoch,observed,raw)
        self.items.move_to_end(uid)
        return True

    def attach(self,uid,epoch,now,*,requested,allowed):
        if not (requested is True and allowed is True and self.policy.enabled and uid in self.items):
            return None
        saved,t,raw=self.items[uid]
        age=now-t
        if epoch!=saved or age<0:
            return None
        if age>=(60 if raw[0]==17 else 10800):
            del self.items[uid]
            return None
        self.items.move_to_end(uid)
        return raw[2:],t  # preserve the observation time, even on a cache hit


def evaluate(trace,policy=Policy(),*,share=.8,available=.9,request=.1,room=.8,
             fresh=0.98,moving=.1,dm_only=False):
    """Two hours of first source-tower arrivals. No extra client wakes."""
    if not all(0<=v<=1 for v in (share,available,request,room,fresh,moving)):
        raise ValueError('invalid proportion')
    streams={}
    cache=[Cache(policy) for _ in SITES]
    c=Counter()
    ages=[]
    last={}
    load=Counter()
    route=next_hop(Case(graph=trace['graph']),False)
    traits={}
    sweep=60
    for now,site,u,dest in trace['events']:
        if now>=sweep:
            for x in cache:
                x.purge(now)
            sweep=(now//60+1)*60
        if u not in traits:
            rng=streams[u]=Random((trace['seed']+845)*65536+u)
            traits[u]=(rng.random()<share,rng.random()<available,rng.random()<moving)
        rng=streams[u]
        willing,gnss,mobile=traits[u]
        valid,ask,space=[rng.random() for _ in range(3)]
        if dest<0 and dm_only:
            continue
        dm=dest>=0
        attach=dm and ask<request
        c['requests']+=attach
        c['messages']+=dm
        if not willing or not gnss:
            c['ineligible']+=attach
            continue
        key=(site,u)
        uid=(1<<24)|(1<<15)|(u+1)
        epoch=1
        store=cache[site]
        if attach:
            c['eligible']+=1
            c['mobile_wanted' if mobile else 'static_wanted']+=1
        # The age is based on the observation, never the time of last use.
        period=policy.mobile if mobile else policy.stationary
        due=now-last.get(key,-10800)>=period
        # A sender can include a new fix with the message if it has no
        # recent upload. A tower eviction cannot be known to the sender.
        if policy.enabled and due and space<room and valid<fresh:
            raw=fix(35+site*.002,-82+(now%600)*.00001 if mobile else -82,mobile)
            if store.accept(uid,epoch,now,raw,authorized=True,share=willing):
                last[key]=now
                c['fixes']+=1
                c['mobile_fixes' if mobile else 'static_fixes']+=1
                # Charge marginal symbols. Conservative access estimate at SF9.
                size=64 if dm else 40
                delta=rf(9,size+8)-rf(9,size)
                c['client_us']+=delta
                load[site]+=delta
        if not attach:
            continue
        result=store.attach(uid,epoch,now,requested=True,allowed=True)
        if not result:
            continue
        age=now-result[1]
        ages.append(age)
        c['mobile_hit' if mobile else 'static_hit']+=1
        c['hit']+=1
        c['reused']+=age>0
        # 6 coordinate bytes and a 4-byte fix time, outside the DM body.
        # Meter the requested route, even if the DM ultimately fails.
        hop=site
        while hop!=dest:
            delta=rf(9,90)-rf(9,80)
            load[hop]+=delta
            c['forward_us']+=delta
            hop=route[hop,dest]
        delta=rf(9,74)-rf(9,64)
        c['forward_us']+=delta
        load[dest]+=delta
    assert c['requests']==c['eligible']+c['ineligible']
    return dict(c,peak_site_us=max(load.values(),default=0),
                entries=max(len(x.items) for x in cache),evictions=sum(x.evictions for x in cache),
                age95_s=quantile(ages,.95))


def pressure(n,*,seed=61305,seconds=7200,capacity=100):
    """All willing, valid stationary fixes, 90 s reports per device. Isolate cache size."""
    rng=Random(seed)
    store=Cache(Policy(capacity=capacity))
    c=Counter()
    raw=fix(35,-82)
    last={}
    for start in range(0,seconds,90):
        users=list(range(1,n+1))
        rng.shuffle(users)
        for uid in users:
            if start-last.get(uid,-3600)>=3600:
                store.accept(uid,1,start,raw,authorized=True,share=True)
                last[uid]=start
        for _ in range(n):
            uid=rng.randint(1,n)
            c['queries']+=1
            c['hit']+=bool(store.attach(uid,1,start,requested=True,allowed=True))
    return dict(c,population=n,entries=len(store.items),evictions=store.evictions)


def maps(graph,seed,*,period=1800,page=120,loss=.05,miss=.10,busy=0.,
         duration=7200,boot_repeat=120,lanes=1,aligned=False,repair=False):
    """One authorized network. Directed regional tree per site. One page per site."""
    if (not 1<=duration<=7200 or lanes not in (1,2,3,4) or page%10 or period%10 or
            min(period,page)<10 or not all(0<=v<=1 for v in (loss,miss,busy))):
        raise ValueError('invalid map parameters')
    case=Case(graph=graph)
    next_step=next_hop(case,False)
    children=defaultdict(list)
    for source in SITES:
        for i in SITES:
            if i!=source:
                children[source,next_step[i,source]].append(i)
    owners=[i for i in SITES for _ in range(case.clients_at(i))]
    local=defaultdict(list)
    for n,site in enumerate(owners):
        local[site].append(n)
    plan,link,client,idle=[Random(seed+i*90123) for i in range(4)]
    slots=[10*plan.randrange(page//10) for _ in SITES]
    phases=[0 if aligned else 10*plan.randrange(period//10) for _ in SITES]
    retry=set()
    pending=defaultdict(dict)
    towers=[{} for _ in SITES]
    views=[{} for _ in owners]
    filled=[None]*len(views)
    air=Counter()
    reserved=Counter()
    count=Counter()
    seen={}
    peers={(x,y) for a,b in links(case) for x,y in ((a,b),(b,a))}
    def install(site,origin,stamp):
        if towers[site].get(origin,-1)>=stamp:
            return
        towers[site][origin]=stamp
        for dst in children[origin,site]:
            retry.discard((site,dst,origin))
            pending[site,dst][origin]=stamp
    def meter(k,src,length,dst=None):
        # 24 bytes of framing and 10 per tower (site, mode, 6 coordinate,
        # 2 age). Each transport is assumed to authenticate the entire page.
        duration_us=rf(9,24+10*length)
        air[src]+=duration_us
        reserved[src]+=duration_us+30000
        if dst is not None:
            reserved[dst]+=duration_us+30000
        count[k+'_us']+=duration_us
        count[k+'_frames']+=1
    for now in range(0,duration,10):
        for i in SITES:
            if now==0 or now==boot_repeat or (now-phases[i])%period==0:
                install(i,i,now)
        # Use spare turns only. One half-duplex backhaul operation per
        # site per pass. Newer copies of the same site replace pending ones.
        # Repeated passes use distinct turns, never parallel use of one radio.
        for lane in range(lanes):
            used=set()
            for a,b in sorted([edge for edge in pending if pending[edge]],
                              key=lambda e:(e[0] not in pending[e],min(pending[e].values()))):
                if a in used or b in used or idle.random()<busy:
                    continue
                updates=pending[a,b]
                order=sorted(updates,key=lambda k:(k!=a,updates[k]))
                batch=[(k,updates.pop(k)) for k in order[:6]]
                meter('link',a,len(batch),b)
                used.update((a,b))
                failed=link.random()<loss
                for origin,stamp in batch:
                    key=(a,b,origin)
                    if failed and repair and key not in retry:
                        updates[origin]=stamp
                        retry.add(key)
                        count['repairs']+=1
                    else:
                        retry.discard(key)
                        if not failed:
                            install(b,origin,stamp)
        for i in SITES:
            if now==0:
                # The first valid site fix goes out at the first local boot
                # opportunity. Never expose it in the open discovery hint.
                meter('page',i,1)
                for n in local[i]:
                    if client.random()>=miss:
                        views[n][i]=0
                continue
            if now%page!=slots[i] or idle.random()<busy:
                continue
            # A separate access turn after backhaul. Include this site on
            # its first page, then walk a stable ordering of four pages.
            group=((now-slots[i])//page)%4
            payload={origin:stamp for origin,stamp in towers[i].items()
                     if now-stamp<7200 and (origin-i)%24//6==group}
            if not payload:
                continue
            meter('page',i,len(payload))
            for n in local[i]:
                if client.random()<miss:
                    continue
                views[n].update(payload)
                if len(views[n])==24 and filled[n] is None:
                    filled[n]=now
        if now+10 in (60,300,900,1800,3600,duration):
            seen[now+10]=dict(peer=sum(a in towers[b] for a,b in peers),
                serving=sum(owners[n] in v for n,v in enumerate(views)),
                known=sum(len(v) for v in views),full=sum(len(v)==24 for v in views))
    return dict(count,seen=seen,peers=len(peers),clients=len(views),peak_us=max(air.values(),default=0),
                peak_reserved_us=max(reserved.values(),default=0),filled=[v for v in filled if v is not None],
                pending=sum(map(len,pending.values())))


def summarize(traces):
    results={}
    for name,policy,opts in [('off',Policy(enabled=False),{}),
             ('slack_only',Policy(),dict(room=.5)),
             ('hour',Policy(),{}),('15min',Policy(stationary=900),{}),
             ('always',Policy(stationary=1,mobile=1),{}),
             ('dm_only',Policy(),dict(dm_only=True)),('tight',Policy(),dict(room=.25))]:
        rows=[evaluate(t,policy,**opts) for t in traces]
        totals=Counter()
        for row in rows:
            totals.update({k:v for k,v in row.items() if k not in ('age95_s','peak_site_us','entries')})
        results[name]=dict(totals,peak_site_us=max(r['peak_site_us'] for r in rows),
                           entries=max(r['entries'] for r in rows),age95_max_s=max(
                               (r['age95_s'] for r in rows if r['age95_s'] is not None),default=None))
    return results


def map_summary(rows):
    reports={}
    for name,opts in [
            ('simple',dict(lanes=1,boot_repeat=-1)),
            ('batched',dict(lanes=2,aligned=True,repair=True)),
            ('spare',dict(lanes=4,aligned=True,repair=True)),
            ('busy',dict(lanes=4,aligned=True,repair=True,busy=.50)),
            ('fast',dict(lanes=4,aligned=True,repair=True,page=60)),
            ('quiet',dict(lanes=4,aligned=True,repair=True,page=240)),
            ('slow',dict(lanes=2,aligned=True,repair=True,page=240,period=3600)),
            ('filtered',dict(lanes=2,aligned=True,repair=True,busy=.5))]:
        group=[maps(graph,seed,**opts) for graph,seed in rows]
        times=group[0]['seen']
        seen={sec:{key:sum(r['seen'][sec][key] for r in group) for key in ('peer','full','serving','known')}
              for sec in times}
        reports[name]=dict(seen=seen,clients=sum(r['clients'] for r in group),
            peers=sum(r['peers'] for r in group),peak_us=max(r['peak_us'] for r in group),
            reserved_us=max(r['peak_reserved_us'] for r in group),
            p95_complete_s=quantile([v for r in group for v in r['filled']],.95),
            frames=sum(r['link_frames']+r['page_frames'] for r in group),
            max_pending_end=max(r['pending'] for r in group))
    return reports


def study(traces):
    settings=sorted(set((t['graph'],t['seed']) for t in traces))
    result={'origin':'simulated','cache_bytes':ENTRY.size*CAPACITY,
            'service':[dict(graph=t['graph'],level=t['level'],seed=t['seed'],**t['service']) for t in traces],
            'maps':map_summary(settings),'pressure':[pressure(n) for n in (48,100,128,150,200,500)]}
    for level in sorted(set(t['level'] for t in traces)):
        group=[t for t in traces if t['level']==level]
        result[level]=dict(hours=2*len(group),scenarios=summarize(group))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graphs',nargs='+',choices=('ring','star','line'),default=['ring'])
    parser.add_argument('--levels',nargs='+',choices=('plus','eighth'),default=['plus'])
    parser.add_argument('--seeds',nargs='+',type=int,default=[61305])
    parser.add_argument('--workers',type=int,default=1)
    args=parser.parse_args()
    from multiprocessing import get_context
    import os
    from itertools import product
    jobs=list(product(args.graphs,args.levels,args.seeds))
    if not __debug__ or args.workers<1 or len(set(jobs))!=len(jobs):
        parser.error('use assertions, unique jobs and positive workers')
    # Isolate each trace from process-wide state in the service fixture.
    os.environ['PYTHONHASHSEED']='0'
    with get_context('spawn').Pool(args.workers,maxtasksperchild=1) as pool:
        runs=pool.starmap(trace,jobs,chunksize=1)
    print(json.dumps(study(runs),indent=2))
