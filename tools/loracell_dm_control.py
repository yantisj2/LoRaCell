#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Replay the existing six-message conversations with no other application traffic."""
from argparse import ArgumentParser
from collections import Counter
from heapq import heapify
import json
from multiprocessing import Pool
from pathlib import Path
import sys
from unittest.mock import patch

import loracell_assigned as assigned
from loracell_reliability import Selective
from loracell_receiver import Airspace, MODES, mesh, write
from loracell_assigned import GRAPHS, LEVELS, pipe, lc, t

LEVEL_NAMES=('eighth','event','plus')
CELLS=('triple','selective')
FIELDS=('planned','submitted','delivered','confirmed','local','local_confirmed',
        'regional','regional_confirmed','ten','proof60','all_six')


class Chat(assigned.Regional):
    def install(self):
        super().install()
        starts={g[0] for g in self.groups}
        for batch in self.traffic.values():
            batch[:]=[p for p in batch if p in starts]
        assert sum(map(len,self.traffic.values()))==len(starts)
        # As in qk_causal, stop generating readings after assignment. Do
        # not change the frame, leases, grant listeners or access radios.
        self.enrolled=set()
        self.group_offer=[]
        self.urgent_posts.clear()
        self.alarms.clear()


class SelectiveChat(Chat,Selective):
    pass


def replay(mode,graph,level,seed):
    with patch.dict(t.LOADS,LEVELS):
        if mode in CELLS:
            run=pipe.Run(mode,level,'town',graph)
            with patch.object(assigned,'Regional',SelectiveChat if mode=='selective' else Chat):
                m=assigned.simulate(run,seed,beats=4*mesh.H//mesh.B)
            assert not m.issued and not m.landed and not m.stats['samples']
            peer=None
        else:
            peer=Airspace(mesh.Profile(mode,level,graph),seed,'open')
            m=peer.m
            starts={g[0] for g in m.groups}
            peer.events=[e for e in peer.events if e[2]==peer.submit and e[3][0] in starts]
            assert len(peer.events)==len(starts)
            heapify(peer.events)
            m.urgent_posts.clear()
            m.alarms.clear()
            m.group_offer=[]
            peer.c['samples']=0
            peer.run()
            assert not peer.traffic['sensor'] and not peer.traffic['group']
    c=Counter()
    for g in m.groups:
        if not mesh.START<=g[0].born<mesh.END:
            continue
        close=g[0].born+mesh.H
        proofs=0
        for p in g:
            route='local' if m.home[p.sender]==next(iter(p.targets)) else 'regional'
            if peer:
                born=peer.birth.get(p,close)
                end=peer.done.get(p,close)
                ack=peer.ack.get(p,close)
            else:
                born=p.born if p in m.generated else close
                end=m.done.get(p.serial,close) if p in m.generated else close
                proof=m.receipts.get(p)
                ack=m.done.get(proof.serial,close) if proof else close
            if ack<close:
                assert born<end<ack
            c['planned']+=1
            c[route]+=1
            c['submitted']+=born<close
            c['delivered']+=end<close
            c['ten']+=end<close and end-born<=mesh.B
            c['confirmed']+=ack<close
            c[route+'_confirmed']+=ack<close
            c['proof60']+=ack<close and ack-born<=6*mesh.B
            proofs+=ack<close
        c['all_six']+=proofs==6
    assert c['planned']>=c['submitted']>=c['delivered']>=c['confirmed']>=c['proof60']
    return {k:c[k] for k in FIELDS}


def job(args):
    mode,graph,level,seed,cache=args
    if cache:
        path=cache/f'{mode}-{graph}-{level}-{seed}.json'
        if path.exists():
            return json.loads(path.read_text())
    c=replay(mode,graph,level,seed)
    if cache:
        with path.open('x') as f:
            json.dump(c,f)
    return c


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--cache',type=Path,help='fresh folder or same revision only')
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=LEVEL_NAMES)
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    args=p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('use assertions and positive workers')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    groups=[(m,g,l) for l in args.levels for g in args.graphs for m in CELLS+MODES]
    seeds=lc.SEEDS[:4]
    jobs=[(*a,s,args.cache) for a in groups for s in seeds]
    singles=[]
    totals=[]
    demand={}
    with Pool(args.workers,maxtasksperchild=8) as pool:
        results=pool.imap(job,jobs,chunksize=1)
        for mode,g,l in groups:
            rows=[next(results) for _ in seeds]
            for seed,c in zip(seeds,rows):
                pop=c['local'],c['regional']
                assert demand.setdefault((l,seed),pop)==pop
            for s,c in list(zip(seeds,rows))+[(None,{k:sum(r[k] for r in rows) for k in FIELDS})]:
                row=dict(mode=mode,graph=g,load=l,seeds=str(s) if s else ' '.join(map(str,seeds)),
                         hours=2 if s else 2*len(seeds),clients=416,radios=36 if mode in CELLS else 24,
                         **c,license='CC BY 4.0, Jonathan Yantis')
                (singles if s else totals).append(row)
    write(sys.stdout,totals)
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            write(f,singles)


if __name__=='__main__':
    main()
