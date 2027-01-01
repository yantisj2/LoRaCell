#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation output CC BY 4.0.
"""Legacy-heavy demand with native clients. A mix of offers, never a priority override."""
import argparse
from collections import Counter,defaultdict,deque
import csv
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from random import Random
from unittest.mock import patch

import loracell_pure as pure
from loracell_pure import base, migration, S,H,B
from loracell_windows import B as CONTROL

assert B==CONTROL==10*S
FIRST,START,END,STOP = base.FIRST,base.START,base.END,base.STOP
SERVICE = B//2
PRESETS = {'meshcore':'us','meshtastic':'mediumfast'}
BOARDS = (2,3,4)
PROFILES = ('normal','surge','packed','event')
SEEDS = (61305,61319,61330,61342)


def center(slot,order):
    # Eight backbone positions and four independent access positions.
    # Adjacent time bands are disjoint, also when a TX straddles two bands.
    assert len(order)==31 and 0<=slot.src<4
    return order[(12*(slot.at//350000)+slot.src+4*slot.extra)%31]


def backbone(sites,boards,start,stop):
    if sites not in (2,4) or boards not in BOARDS:
        raise ValueError('Expected a direct pair or four-site ring and 2–4 radios per site')
    _,pattern = pure.layout(sites,'splitwide' if boards==4 else 'wide')
    assert base.rf(9,216)+base.GUARD<=410000
    for t in range(start,stop,B):
        for offset,x,y,extra,size in pattern:
            half,off=divmod(offset,SERVICE)
            # The initial 833 ms of each 5 s pass belongs to access in mixed mode.
            if boards==2:
                if off<SERVICE//6:
                    continue
                if sites==4 and half:
                    # Alternate the fifth pair between the two ring matchings.
                    x,y=(x+2)%4 if not x%2 else x,(y+2)%4 if not y%2 else y
            if t+offset<stop:
                yield base.Slot(t+offset,x,y,0,False,extra,size)


@dataclass(frozen=True)
class Native:
    born: int
    path: tuple
    kind: str
    serial: int


def offers(n,legacy,seed,start,end,stop):
    """One original for every 19 remote DMs and group posts. Ignore retries and beacons."""
    rng=Random(seed+104659)
    result=[]
    for lo,hi in ((start,START),(START,end),(end,stop)):
        count=sum(lo<=p.born<hi and p.scope in ('remote','group') for p in legacy)
        for k in range((count+9)//19):
            a=rng.randrange(n)
            b=(a+rng.randrange(1,n))%n
            route=base.path(a,b)
            kind='alert' if k%10==0 else 'dm' if k%10<=3 else 'sample'
            result.append(Native(rng.randrange(lo,hi),route,kind,len(result)))
    return result


class Mixed:
    """Only native endpoints retry. The legacy tunnel keeps its original six-byte label."""
    def setup(self,n,boards,seed,legacy,start,end,stop):
        self.boards=boards
        self.rng=Random(seed+97861)
        self.traffic=offers(n,legacy,seed,start,end,stop)
        self.inputs=sha256(repr((legacy,self.traffic)).encode()).hexdigest()
        self.got,self.proof,self.far={},{},{}
        self.lanes=defaultdict(lambda:[deque(),deque(),deque()])
        self.watch=defaultdict(deque)
        self.vol=Counter()
        self.begin,self.finish_time=start,stop
        self.end=end
        self.legacy_n=sum(START<=p.born<end and p.scope in ('remote','group') for p in legacy)
        for p in self.traffic:
            self.at(p.born,self.offer,p)
        for t in range(start,stop,SERVICE):
            self.at(t,self.access_window,n)
        for s in backbone(n,boards,start,stop):
            self.at(s.at,self.core_turn,s)

    def exit(self,x,p,ack):
        if not ack and p.dst>=0:
            self.far.setdefault(p.key-p.key%8,self.now)
        super().exit(x,p,ack)

    def offer(self,p):
        if p in self.proof or self.now>=p.born+180*S:
            return
        self.put(p,p.path,False,'up',self.now)
        if p.kind!='sample' and self.now+20*S<p.born+180*S:
            self.at(self.now+20*S,self.offer,p)

    def put(self,p,path,ack,leg,ready):
        lane=(leg,*path[:2]) if leg=='core' else (leg,path[0])
        queues=self.lanes[lane]
        level=0 if p.kind=='alert' else 1 if p.kind=='dm' else 2
        if sum(map(len,queues))>=(192 if level==0 else 184):
            self.c['native_drop']+=1
            return
        queues[level].append((ready,p,path,ack))

    def take(self,lane,at,limit):
        selected=[]
        for q in self.lanes[lane]:
            while q and q[0][0]<=at and len(selected)<limit:
                _,p,path,ack=q.popleft()
                if at<p.born+180*S:
                    selected.append((p,path,ack))
        return selected

    def book(self,s,us,access=False):
        ch=center(s,self.order)
        assert ch not in self.mask and self.in_use[ch]<=s.at and us<=400000
        self.in_use[ch]=s.at+us
        if self.desense:
            self.radio_blocked[s.src]=max(self.radio_blocked[s.src],s.at+us)
        board=s.src,0 if access and self.boards>2 else 1+int(s.extra) if self.boards>2 else 0
        self.vol[board]+=us
        w=self.watch[board]
        while w and w[0][0]<=s.at-H:
            self.vol[board]-=w.popleft()[1]
        w.append((s.at,us))
        self.c['peak_tx']=max(self.c['peak_tx'],self.vol[board])
        assert self.vol[board]<=1800*S

    def core_turn(self,s):
        items=self.take(('core',s.src,s.dst),self.now-40000,4)
        if not items:
            before=self.c['tunnel_us']
            super().turn(s)
            cost=self.c['tunnel_us']-before
            if cost:
                # The original tunnel already booked its hopping center.
                board=s.src,1+int(s.extra) if self.boards>2 else 0
                w=self.watch[board]
                while w and w[0][0]<=self.now-H:
                    self.vol[board]-=w.popleft()[1]
                self.vol[board]+=cost
                w.append((self.now,cost))
                self.c['peak_tx']=max(self.c['peak_tx'],self.vol[board])
                assert self.vol[board]<=1800*S
            return
        us=base.rf(9,24+48*len(items))
        assert us+base.GUARD<=410000
        self.book(s,us)
        self.c['native_core_us']+=us
        if self.rng.random()>=.03:
            for p,path,ack in items:
                self.at(self.now+us,self.arrive,p,path[1:],ack,self.now)

    def arrive(self,p,path,ack,rx_start):
        if self.desense and self.last_gateway[path[0]]>rx_start:
            self.c['lc_blocked']+=1
            return
        if self.rng.random()>=base.WIFI_LOSS:
            self.put(p,path,ack,'down' if len(path)==1 else 'core',self.now+base.WIFI_US)

    def access_window(self,n):
        for x in range(n):
            if (self.now-self.begin)%B==0:
                grant=base.rf(9,160)
                assert grant+base.GUARD<=350000
                self.book(base.Slot(self.now,x,x,0,False,2),grant,True)
                self.c['grant_us']+=grant
            for i in range(6):
                self.at(self.now+350000+i*70000,self.client_turn,x,'up' if i%2==0 else 'down')

    def client_turn(self,x,leg):
        items=self.take((leg,x),self.now,1)
        if not items:
            return
        (p,path,ack),=items
        us=base.rf(7,64)
        assert us+base.GUARD<=70000
        if leg=='down':
            self.book(base.Slot(self.now,x,x,0,False,2),us,True)
        self.c['native_access_us']+=us
        if self.rng.random()<.03:
            return
        if leg=='up':
            self.at(self.now+us,self.arrive,p,path,ack,self.now)
        elif ack:
            assert p in self.got
            self.proof.setdefault(p,self.now+us)
        else:
            self.got.setdefault(p,self.now+us)
            if p.kind!='sample':
                self.put(p,p.path[::-1],True,'up',self.now+us+30000)

    def summary(self):
        c=self.c
        result=dict(trace=self.inputs,legacy_n=self.legacy_n,legacy_us=c['tunnel_us'],
                    native_us=c['native_access_us']+c['native_core_us'],grant_us=c['grant_us'],
                    core_native_us=c['native_core_us'],peak_tx=c['peak_tx'],native_drop=c['native_drop'],
                    overflow=c['overflow'],expired=c['expired'],lost=c['link_lost'])
        result.update(legacy_edge_peak_us=self.c.get('peak_legacy_us',''),
                      duplicate_dm=self.c.get('duplicate_delivery',0),account_s=(self.finish_time-self.begin)//S)
        for kind in ('alert','dm','sample'):
            posts=[p for p in self.traffic if START<=p.born<self.end and p.kind==kind]
            result[kind+'_n']=len(posts)
            for label,times,seconds in [('got',self.got,180),('ten',self.got,10),('proof',self.proof,180)]:
                result[kind+'_'+label]=sum(times.get(p,STOP)-p.born<=seconds*S for p in posts)
        result['sample_proof']=''
        return result


class Edge(Mixed,migration.Migration):
    pass


class Pump(Mixed,pure.Ingress):
    pass


def trial(job):
    n,protocol,boards,load,seed=job[:5]
    blank=bool(job[5:]) and job[5]
    mode=PRESETS[protocol]
    with (patch.dict(base.SEGMENTS,{'local':pure.sites(n)}),patch.object(base,'center',center),
          patch.dict(migration.SCALE,{'event':16}),patch.object(base,'OUT',STOP+H)):
        if boards==0:
            if isinstance(load,int):
                raise ValueError('The existing route requires legacy handsets')
            m=migration.Migration(seed,mode,'local','parallel',load)
            c=m.finish()
            legacy_n=sum(START<=p.born<END and p.scope in ('remote','group') for p in m.offers)
            trace=sha256(repr((m.offers,offers(n,m.offers,seed,FIRST,END,STOP))).encode()).hexdigest()
            return dict(sites=n,protocol=protocol,boards=0,load=load,seed=seed,hours=2,
                        remote=c['remote'],delivered=c['remote_got'],proof=c['remote_verified'],
                        proof10=c['proof10'],listeners=c['listeners'],heard=c['heard'],
                        local=c['local'],local_proof=c['local_verified'],trace=trace,legacy_n=legacy_n,
                        legacy_radios=n+(n if n==4 else n-1),legacy_edge_peak_us=c['peak_legacy_us'])
        if isinstance(load,int):
            start,end=START-60*S,START+pure.WINDOW
            rng=Random(seed)
            posts=[]
            for at,length in ((start,60*S),(START,pure.WINDOW)):
                for _ in range(load*length//H):
                    a=rng.randrange(n)
                    b=(a+rng.randrange(1,n))%n
                    posts.append(base.Offer(len(posts),at+rng.randrange(length),10+64*a,10+64*b,
                                            rng.choice((16,16,16,32,64))))
            m=Pump(mode,pure.sites(n),'shared',seed)
            m.setup(n,boards,seed,posts,start,end,end+180*S)
            m.run(posts,())
            due=[p for p in posts if START<=p.born<end]
            delivered=sum(m.delivered.get(p.key,STOP)-p.born<=30*S for p in due)
            scores=dict(hours=.25,remote=len(due),far=delivered,delivered='',proof='',
                        proof10='',listeners='',heard='',local='',local_proof='')
        else:
            m=Edge(seed,mode,'local','shared',load)
            m.desense=blank
            m.setup(n,boards,seed,m.offers,FIRST,END,STOP)
            c=m.finish()
            far=sum(m.far.get(p.key,STOP)-p.born<=60*S for p in m.offers
                    if START<=p.born<END and p.scope=='remote')
            assert c['remote_verified']<=c['remote_got']<=far<=c['remote']
            scores=dict(hours=2,remote=c['remote'],far=far,delivered=c['remote_got'],
                        proof=c['remote_verified'],proof10=c['proof10'],listeners=c['listeners'],
                        heard=c['heard'],local=c['local'],local_proof=c['local_verified'])
    assert not m.c['unbound'] and not m.c['oversize']
    r=dict(sites=n,protocol=protocol,boards=boards,load=load,seed=seed,**scores,**m.summary())
    if blank:
        r.update(legacy_blocked=m.c['blocked_rx'],native_blocked=m.c['lc_blocked'])
    return r


def run(argv):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--protocol',choices=PRESETS,nargs='+',default=list(PRESETS))
    cli.add_argument('--sites',type=int,choices=(2,4),nargs='+',default=[4])
    cli.add_argument('--blank',action='store_true',
                     help='Stress complete co-site RX loss between legacy and native radios during TX')
    cli.add_argument('--before',action='store_true',help='Existing legacy route only, without LoRaCell')
    cli.add_argument('--boards',type=int,choices=BOARDS,nargs='+',default=BOARDS)
    g=cli.add_mutually_exclusive_group()
    g.add_argument('--load',choices=PROFILES,nargs='+',default=['surge'])
    g.add_argument('--ingress',type=int,nargs='+',choices=pure.RATES)
    cli.add_argument('--seeds',type=int,nargs='+',default=[61305])
    cli.add_argument('--output',type=Path)
    cli.add_argument('--workers',type=int,default=1)
    a=cli.parse_args(argv)
    if not __debug__ or a.workers<1:
        cli.error('Enable assertions and use positive worker counts')
    if a.blank and (a.ingress or a.before):
        cli.error('Co-site blanking requires both legacy and LoRaCell clients')
    if a.before and a.ingress:
        cli.error('--before needs legacy handsets')
    jobs=list(product(a.sites,a.protocol,[0] if a.before else a.boards,a.ingress or a.load,a.seeds,[a.blank]))
    if len(set(jobs))!=len(jobs):
        cli.error('Use unique scenarios')
    with Pool(a.workers) as pool:
        data=list(pool.imap(trial,jobs))
    seen={}
    for r in data:
        key=tuple(r[k] for k in ('sites','protocol','load','seed'))
        assert seen.setdefault(key,r['trace'])==r['trace']
    if a.output:
        with a.output.open('x',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=data[0],lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)
    elif a.before:
        for r in data:
            print(r['protocol'],r['sites'],'sites, existing legacy route',r['load'],r['seed'],
                  'DM confirmations within 60 s',r['proof'],'/',r['remote'])
    else:
        print('95% legacy demand. Legacy always uses spare capacity after native clients.')
        if a.blank:
            print('Complete co-site receiver blanking between legacy and native radios during TX.')
        for r in data:
            print(r['protocol'],r['sites'],'sites',r['boards'],'radios/site',r['load'],r['seed'],
                  'legacy at far GW',r['far'],'/',r['remote'],'DM proofs',r['proof'] if r['proof']!='' else 'n/a','native alerts',r['alert_got'],'/',r['alert_n'])
    return 0


if __name__=='__main__':
    run(None)
