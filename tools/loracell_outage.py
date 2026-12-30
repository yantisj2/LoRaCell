#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original datasets CC BY 4.0.
"""Compare weak-link recovery in spare access time with the compiled R2 queues."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass, replace
from multiprocessing import Pool
import random
import sys
import tempfile
from unittest.mock import patch

import loracell_r2 as r2
from loracell_idle import B, H, MAP, S, lc, op, rf, t

measure_r2=r2.measure
PROFILE='tx5-500'
END_US=9700000
GUARD=30000
CHECK=tuple(range(92301,92309))
STAGES=('blocked_reply','dm_ul','dm_path','dm_dl','ack_ul','ack_path','ack_dl')


@dataclass(frozen=True)
class Option:
    tail:bool=False
    maps:bool=False
    extend:bool=False
    leaves:bool=False
    backoff:bool=False
    queue_first:bool=False
    age:int=3
    probe:tuple=(18,45,90)


OPTIONS={
    'base':Option(),
    'spread':Option(probe=(12,48,165)),
    'slot':Option(tail=True),
    'map':Option(tail=True,maps=True),
    'cover':Option(tail=True,maps=True,extend=True),
    'home':Option(tail=True,leaves=True),
    'jitter':Option(tail=True,leaves=True,backoff=True),
    'early':Option(tail=True,leaves=True,backoff=True,probe=(8,20,45)),
    'hybrid':Option(tail=True,leaves=True,maps=True),
    'drain':Option(tail=True,leaves=True,maps=True,queue_first=True),
}


def home_windows(m):
    # Four consecutive hub-to-home turns. Each leaf uses exactly one.
    # Listen on the opposite half, with a distinct access hop.
    turns=[e for e in m.events if e[0]=='R' and e[1][0]==7 and
           not e[1][1][0][1] and e[1][1][0][-1]<10]
    assert len(turns)==4
    first,unit=turns[0][2],turns[0][4]
    width=rf(10,64)+GUARD
    assert width<=2*unit
    groups=[[],[]]
    for j,(_,(_,entries),at,n,w) in enumerate(turns):
        assert at==first+j*unit and n==1 and w==unit
        for edge,up,lo,hi,_ in entries:
            x,y=m.router.edges[edge]
            assert not up and lo==hi==0 and y in t.HUBS
            groups[1-j//2].append(x)
    assert sorted(groups[0]+groups[1])==sorted(m.normal)
    for j,sites in enumerate(groups):
        at=first+2*j*unit
        # Exclude every non-feeder use of home radios in the whole block.
        for k,r,a,n,w in m.events:
            if a>=at+width or a+n*w<=at:
                continue
            if k=='R' and r[0] in (7,9):
                assert all(i not in sites for e,*_ in r[1] for i in m.router.edges[e])
            else:
                assert (k=='R' and r[0]=='town') or (r[1] if k=='R' else r)!='SR'
        yield ('R',(tuple(sorted(sites)),'SR','retry',10),at,1,width)


def schedule(m,beat):
    extra=[]
    for kind,role,sf in [('town','SR',10),('retry','MR',9)]:
        if role=='MR' and beat==9:
            continue
        width=rf(sf,64)+GUARD
        assert width-GUARD<=400000
        extra.append(('R',(kind,role,'retry',sf),END_US-width,1,width))
    events=sorted(m.events+extra,key=lambda e:e[2])
    op.shared.validate(m,events,m.frame['start_us'])
    if m.option.leaves:
        events=sorted(events+list(home_windows(m)),key=lambda e:e[2])
    return events


class Trial(r2.sim.Home):
    option=Option()

    def install(self):
        super().install()
        self.rescue_rng=random.Random(self.a.seed+740195)
        self.retry_slots={}
        self.extra=Counter()
        self.broadcast=set()
        self.weak_sites={i for i in (*t.HUBS,*self.hot)
                         if any(self.radio.estimate[u]<0 for u in self.talkers[i])}

    def prepare(self,beat):
        self.broadcast.clear()
        super().prepare(beat)
        self.extra['retry_peak']=max(self.extra['retry_peak'],*(len(x) for x in self.outstanding))
        if self.option.tail:
            key=(id(self.events),beat)
            if key not in self.retry_slots:
                self.retry_slots[key]=schedule(self,beat)
            self.events=self.retry_slots[key]

    def arrive(self,obj):
        # Suppress only an optional client query. Never drop a DM or its proof.
        if (self.option.queue_first and hasattr(obj,'inquiry') and self.source[obj.sender]):
            self.extra['suppressed']+=1
            return
        super().arrive(obj)

    def repeat_map(self,role,start,second=False):
        super().repeat_map(role,start,second)
        if self.option.extend and not second:
            for i in self.sites[role]:
                if i in self.weak_sites and i not in self.broadcast:
                    self.tune(i,4)
                    self.tx(i,MAP,'mgmt')
                    self.extra['new_maps']+=1

    def tx(self,i,us,key):
        if key=='mgmt' and us==MAP:
            self.broadcast.add(i)
        super().tx(i,us,key)

    def authorized_retry(self,u,i):
        if self.hears(u):
            self.audit(u)
            return True
        if (not self.option.maps or (self.option.leaves and i not in self.normal)
                or i not in self.broadcast or u in self.forced
                or self.cached[u]!=i or self.home[u]!=i or u not in self.check):
            return False
        # The same conditional timing assumption as the alarm overlay.
        # A current authenticated SF10 map authorizes this fixed slot only.
        old=self.radio.noise
        self.radio.noise=self.rescue_rng
        try:
            self.extra['map_rx']+=1
            ok=self.radio.pass_rf(u,10,False) and self.rescue_rng.random()>=self.a.control_loss
        finally:
            self.radio.noise=old
        self.extra['permissions']+=ok
        self.extra['relocks']+=ok and self.radio.no_timing[u]==self.tick
        return ok

    def trunk(self,role,start,width):
        if len(role)!=4 or role[2]!='retry':
            return super().trunk(role,start,width)
        key,r,_,sf=role
        homes=isinstance(key,tuple)
        assert (homes or start%B+width==END_US) and width==rf(sf,64)+GUARD
        for i in (key if homes else self.hot if r=='SR' else t.HUBS):
            contenders=[]
            for u in sorted(self.pending[i]):
                fifo=self.source[u]
                if not fifo or u in self.sent or self.radio.estimate[u]>=6:
                    continue
                p=fifo[0]
                if (p.topic not in lc.sb.PRIVATE or p.born+self.option.age*B>self.tick*B
                        or p.expires<=start+width or not self.authorized_retry(u,i)):
                    continue
                if not self.option.backoff or self.rescue_rng.randrange(2)==0:
                    contenders.append(u)
            if contenders:
                self.tune(i,5)
            for u in contenders:
                # Every contender transmits. No capture credit or collision oracle.
                before=self.stats['client_us']
                self.stats['client_us']+=width-GUARD
                self.sent.add(u)
                self.extra['tail_attempts']+=1
                self.extra['tail_us']+=width-GUARD
                collision=len(contenders)>1
                self.decoded=False
                if collision:
                    self.extra['collisions']+=1
                    self.stats['collision_attempts']+=1
                elif self.ul_ok(u,sf):
                    self.extra['tail_success']+=1
                    self.winners[i]+=1
                    self.accept_posts(u,[self.source[u].popleft()],False,start,width)
                else:
                    self.stats['uplink_loss']+=1
                self.record(u,'shared',before,collision)


def observe(m,name,seed):
    row=measure_r2(m,name,seed)
    c=m.extra
    cut=op.r.OUT
    end=cut+m.scenario.duration*60*S
    for g in m.groups:
        if not cut<=g[0].born<end:
            continue
        close=g[0].born+H
        for p in g:
            v=next(iter(p.targets.values()))[0]
            if 'weak' not in (m.radio.tier[p.sender],m.radio.tier[v]):
                continue
            crosses={t.PARENT[m.home[p.sender]],t.PARENT[m.home[v]]}=={0,3}
            c['cross_n']+=crosses
            if p not in m.generated or p.born>=close:
                c['blocked_reply']+=1
                continue
            got=m.done.get(p.serial,close)<close
            a=m.receipts[p] if got else p
            c['weak_arrived']+=got
            proof=m.done.get(a.serial,close)
            if proof<close:
                c['before_restore']+=proof<end
                c['cross_ok']+=crosses
                continue
            stage='ul' if m.ups.get(a,close)>=close else 'path' if getattr(a,'at_cell',close)>=close else 'dl'
            c[('ack_' if got else 'dm_')+stage]+=1
    assert sum(c[k] for k in STAGES)==row['cut_weak_planned']-row['cut_weak_verified']
    keys='tail_attempts tail_us tail_success collisions map_rx permissions relocks new_maps retry_peak weak_arrived before_restore cross_n cross_ok'
    return dict(**row,**{k:c[k] for k in (*STAGES,*keys.split())},
                probes=m.opportunity['probes']-c['suppressed'],reopened=m.opportunity['reopened'],
                overflow=m.opportunity['overflow'],site_peak_us=m.peak,client_us=m.stats['client_us'])


def run(job):
    home,level,seed,option,path=job
    policy=OPTIONS[option]
    configs=op.rec.POLICIES
    with (patch.object(r2.sim,'Home',Trial),patch.object(Trial,'option',policy),
          patch.object(r2,'measure',observe),
          patch.dict(configs,{'mask':replace(configs['mask'],probe=policy.probe)})):
        return dict(option=option,**r2.simulate((home,level,seed,PROFILE,path)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--cc',default='cc')
    parser.add_argument('--seeds',type=int,nargs='+',default=r2.SEEDS)
    parser.add_argument('--levels',choices=('ten','plus','double'),nargs='+',default=['plus','ten'])
    parser.add_argument('--options',choices=OPTIONS,nargs='+',default=list(OPTIONS))
    a=parser.parse_args()
    if not __debug__ or a.workers<1:
        parser.error('Use positive workers with assertions enabled.')
    with tempfile.TemporaryDirectory() as temp:
        path=r2.build(temp,a.cc)
        jobs=[(h,l,s,k,path) for l in a.levels for k in a.options for s in a.seeds for h in r2.sim.CASES]
        with Pool(a.workers,maxtasksperchild=6) as pool:
            w=None
            for row in pool.imap(run,jobs):
                if not w:
                    w=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row)
                sys.stdout.flush()


if __name__=='__main__':
    main()
