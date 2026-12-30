#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Receiver and direct-path sensitivity for the 24-site load comparison."""
import argparse
from collections import Counter
import json
from multiprocessing import Pool
from pathlib import Path
import random
import sys
from unittest.mock import patch

from loracell_assigned import LEVELS
from loracell_overload import DEMAND, GRAPHS, lc, pipe, t, write
from loracell_overlap import Overlap, mesh

STUDY = ('event','plus','double','quad')
CASES = ('open','split','relay','receiver')
MODES = ('us','mediumfast','longfast')


class Airspace(Overlap):
    """Keep concurrent transmitter identities until both decodes finish."""
    continue_after_goal=True

    def __init__(self,a,seed,reach='open',*,overlap=1/3,routers=False):
        super().__init__(a,seed,overlap=overlap,routers=routers)
        self.reach = reach
        self.client_groups = {}
        rng = random.Random(seed+74380)
        for users in self.m.talkers:
            users = sorted(users)
            rng.shuffle(users)
            for j,u in enumerate(users):
                self.client_groups[u+mesh.CLIENT] = j%2 if reach=='split' else 0
        self.active = [[] for _ in self.near]
        self.own = Counter()
        self.cad_start = {}
        # Two symbols of detection time is a sensitivity assumption.
        sf,bw,_ = mesh.PHY[a.mode]
        self.blind = (2<<sf)*mesh.S//bw

    def direct(self,u,v):
        return self.a.peers and self.client_groups[u+mesh.CLIENT]==self.client_groups[v+mesh.CLIENT]

    def audible(self,src,client):
        i = self.site(client)
        if src<mesh.CLIENT:
            return i==src or self.backup.get(client)==src
        return self.site(src)==i and self.client_groups[src]==self.client_groups[client]

    def frame_airtime(self,x,hops):
        # Plain text ACK carries six payload bytes plus header and path length.
        if self.us and self.reach!='receiver' and x.kind=='ack':
            return mesh.air('us',8+2*hops)
        return super().frame_airtime(x,hops)

    def sensed(self,src,i,span):
        if self.a.ideal or self.reach=='receiver':
            return super().sensed(src,i,span)
        if self.now<self.own[src]:
            return self.own[src]
        end = max((end for other,start,end,_ in self.active[i]
                   if start+self.blind<=self.now<end and
                   (src<mesh.CLIENT or self.audible(other,src))),default=0)
        if self.us and end>self.now:
            # Approximate one dispatcher's busy timer. Never transmit over self.
            if self.now-self.cad_start.setdefault(src,self.now)<=4*mesh.S:
                return end
            self.c['forced_tx']+=1
            return 0
        return end

    def defer_until(self,x,free):
        # Perfect sensing is an oracle control. It knows the busy interval
        # and uses the shared receiver wait rule, with no forced dispatch.
        if self.us and self.reach!='receiver' and not self.a.ideal:
            return self.now+120000*self.rng.randrange(1,4)
        return super().defer_until(x,free)

    def on_air(self,src,span,until,lost):
        if self.a.ideal:assert not lost
        assert self.own[src]<=self.now
        self.own[src]=until
        self.cad_start.pop(src,None)
        # Mark both directions. Use a tuple to distinguish an interfering
        # transmitter from a failed repeater index in the parent model.
        for j in span:
            live = self.active[j] = [f for f in self.active[j] if f[2]>self.now]
            for other,_,_,prior in live:
                lost.add((other,))
                prior.add((src,))
            live.append((src,self.now,until,lost))

    def hear(self,src,dst,lost):
        if dst>=mesh.CLIENT:
            if not self.audible(src,dst):
                return False
            if any(isinstance(k,tuple) and self.audible(k[0],dst) for k in lost):
                self.c['client_conflicts']+=1
                return False
        return super().hear(src,dst,lost)


def job(args):
    mode,level,graph,reach,seed,cache = args
    with patch.dict(t.LOADS,LEVELS):
        a = mesh.Profile(mode,level,graph,peers=reach!='relay')
        if cache:
            path = cache/f'{mode}-{level}-{graph}-{reach}-{seed}.json'
            if path.exists():
                row=json.loads(path.read_text())
                assert row['run']==vars(a) and row['reach']==reach and row['seed']==seed
                return row
        peer=Airspace(a,seed,reach)
        peer.run()
        c=pipe.score(peer.m,peer)
        c['direct_planned']=sum(peer.direct(p.sender,next(iter(p.targets.values()))[0])
            for g in peer.m.groups if mesh.START<=g[0].born<mesh.END for p in g
            if peer.m.home[p.sender]==next(iter(p.targets)))
        row=dict(run=vars(a),case=vars(a.case()),reach=reach,seed=seed,c=c)
        if cache:
            with path.open('x') as f:
                json.dump(row,f)
        return row


def summary(items,seeds,results,singles):
    for mode,level,graph,reach in items:
        rows=[next(results) for _ in seeds]
        assert [r['seed'] for r in rows]==list(seeds)
        for group in [[r] for r in rows]+[rows]:
            r=pipe.aggregate(mesh.Profile(**group[0]['run']),group)
            r['reach']=reach
            for k in ('client_conflicts','forced_tx','direct_planned','regional_relays','no_progress',
                      'listener_dupes','relay_dupes','later_rx','cancelled','echo_stop'):
                r[k]=sum(t['c'].get(k,0) for t in group)
            r['regional_posts']=r['regional_wanted']//103
            # Each scheduled weather post has 104 recipients. A district
            # post reaches 26 subscribers minus its sender. Regional posts
            # have 103 intended listeners. Count offers, including failures.
            weather=4*r['hours']
            district=r['group_wanted']-r['regional_wanted']-104*weather
            assert district>=0 and district%25==0
            r['group_posts']=r['regional_posts']+weather+district//25
            r['receipts_per_submitted_pct']=t.b.pct(r['all_verified'],r['submitted'])
            if group is rows:
                yield r
            else:
                singles.append(r)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--modes',nargs='+',choices=MODES,default=MODES)
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=list(DEMAND))
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--cache',type=Path)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--reach',choices=CASES,nargs='+')
    p.add_argument('--opening',action='store_true',help='replay the original three eight-seed scenarios')
    args=p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('use assertions and positive worker count')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    seeds=lc.SEEDS if args.opening else lc.SEEDS[:4]
    if args.opening:
        args.levels=['field','solo','event']
        args.reach=['open']
    items=[(m,l,g,r) for l in args.levels for g in args.graphs for m in args.modes
           for r in (args.reach or (CASES if m=='us' and l in STUDY else ('open',)))]
    jobs=[(*item,s,args.cache) for item in items for s in seeds]
    singles=[]
    with patch.dict(t.LOADS,LEVELS),Pool(args.workers,maxtasksperchild=10) as pool:
        write(sys.stdout,summary(items,seeds,pool.imap(job,jobs,chunksize=1),singles))
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            write(f,singles)


if __name__=='__main__':
    main()
