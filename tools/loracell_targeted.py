#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation results CC BY 4.0.
"""Selective tower upgrades under the same ranked traffic as the 24-site study."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
import json
import sys
from unittest.mock import patch

import loracell_dynamic as d
import loracell_shared as shared
from loracell_equal import (Fleet, Expanded, FEEDER, CORE, Ledger, active, pipe, t, lc, sr,
                            GRAPHS, LEVELS, Selective)


@dataclass(frozen=True)
class Design:
    towns:int       # Top k towns get a second board for the SF9 link.
    hubs:int        # Top h hubs have separate backbone and feeder boards.
    parallel:int    # Top p towns serve parallel private downlinks.
    separate:bool=False
    repair:bool=False
    def __post_init__(self):
        assert 0<=self.parallel<=self.towns<=4 and 0<=self.hubs<=4


PLANS={**{f'pair{k}':Design(k,0,min(1,k)) for k in range(1,5)},
       **{f'patch{k}':Design(k,0,1,repair=True) for k in range(2,5)},
       **{f'hub{k}':Design(4,k,1) for k in range(1,5)},
       **{f'wide{k}':Design(4,4,k,True) for k in range(1,5)},
       'plain':Design(4,0,0),'both':Design(4,0,2),'every':Design(4,0,4)}
# Leave room for all private downlinks in every variant of the town calendar.
SAFE=(0,1,2,3,4,6,7,8,9,10,11,12,13,15,16,17)
COMBINED=(0,1,6,7,12,13)


@dataclass(frozen=True)
class Placement(Fleet):
    def __post_init__(self):
        assert self.plan in PLANS and self.graph in GRAPHS and self.load in LEVELS

    @property
    def design(self):
        return PLANS[self.plan]

    @property
    def upgraded(self):
        return tuple(range(4,4+self.design.towns))

    @property
    def dual(self):
        return self.upgraded

    def dedicated(self,tick,pair):
        return tuple(i-4 for i in self.upgraded)

    def radios_at(self,i):
        if i in t.HUBS:
            return 2+int(i<self.design.hubs)
        return 1+int(i in self.upgraded)+int(self.design.separate and i<4+self.design.parallel)

    def feeders(self,tick,pair):
        for h in t.HUBS:
            choices=[i-4 for i in t.ORDER if t.PARENT[i]==h and i not in self.upgraded]
            for lane in range(2):
                yield choices[(4*tick+2*pair+lane)%len(choices)],lane


def schedule(a,shapes,tick):
    case=a.case()
    spec=case.design
    events=[e for e in pipe.schedule(a.sync(),shapes,tick) if e[0]!='R' or e[1][0]!=9]
    def link(at,entries):
        if entries:
            events.append(('R',(9,tuple(entries)),at,1,t.tr.rf(9,216)+sr.GUARD))
    # A three-board hub uses the full nine pairs or eight if its town
    # time-shares the link radio. Two-board hubs have three pairs.
    for j,at in enumerate(FEEDER):
        entries=[]
        for i in case.upgraded:
            slots=(COMBINED if i-4>=spec.hubs else
                   SAFE if i-4<spec.parallel and not spec.separate else range(len(FEEDER)))
            if j in slots:
                entries.append((i-4,slots.index(j)%2==0,1,1,20+j))
        link(at,entries)
    rounds=t.ROUNDS[case.graph]
    starts=CORE if spec.hubs==4 else [x for j,x in enumerate(FEEDER) if j not in COMBINED]
    for j,at in enumerate(starts):
        link(at,[(t.links(case).index((x,y)),j%2==0,case.radios_at(x)-1,
                  case.radios_at(y)-1,40+j) for x,y in rounds[j//2%len(rounds)]])
    return sorted(events,key=lambda e:e[2])


class Targeted(shared.Recovery,Expanded):
    def install(self):
        super().install()
        self.parallel=True
        self.delayed=self.test.design.repair
        self.repair_limit=6 if self.delayed else 4
        if self.delayed:
            self.a.copies=4
            for queue in self.router.up+self.router.down:
                queue.custody=shared.GroupCustody()
        self.side_board=2 if self.test.design.separate else 1
        self.side_sites=set(range(4,4+self.test.design.parallel))
        self.validated=set()

    def prepare(self,beat):
        super().prepare(beat)
        # The ordinary checker verifies every R event and board. Add the
        # implicit second carrier to that ledger, including local staging.
        if id(self.events) not in self.validated:
            intervals=[]
            for k,r,at,n,w in self.events:
                if k!='R':
                    continue
                if r[0]=='town' and r[2][0]=='local-d' and r[2][2] not in self.common:
                    intervals.append((at-12000,at+w))
            assert len(intervals)==6
            for k,r,at,n,w in self.events:
                if k=='R' and r[0] in (7,9):
                    for e,_,lo,hi,_ in r[1]:
                        for i,board in zip(self.router.edges[e],(lo,hi)):
                            if i in self.side_sites and board==self.side_board:
                                assert all(at+w<=x or y<=at for x,y in intervals)
            self.validated.add(id(self.events))

    def send_down(self,i,*args,**kw):
        fn=Expanded if i in self.side_sites else Selective
        return fn.send_down(self,i,*args,**kw)


def run_model(plan,g,l,seed,beats=None):
    a=active.Run('busy2',l,plan,g)
    with patch.object(t,'Case',Placement),t.model(a.case()),patch.object(pipe,'Router',Ledger), \
         patch.object(lc,'timetable',lambda _,s,k:schedule(a,s,k)):
        with patch.object(active,'Trial',Targeted):
            m=active.build(a,seed)
        m.install()
        if beats:
            m.stop=m.first+beats
        with patch.object(lc.frame.packed,'grant_size',m.grant):
            m.run().summary()
        lc.audit(m)
    assert m.guard==30000 and m.period==6 and m.radio.rx==m.radio.margin==0
    assert len(m.air_by_board)==m.test.boards
    assert sum(m.air_by_board.values())==sum(m.stats[k+'_us'] for k in ('grant','page','relay','mgmt','down'))
    return m


def job(args):
    plan,g,l,seed,folder=args
    if folder:
        f=folder/f'{plan}-{g}-{l}-{seed}.json'
        if f.exists():
            return json.loads(f.read_text())
    with patch.dict(t.LOADS,LEVELS),patch.object(lc.load,'demand',d.demand):
        model=shared.run_model if plan in shared.PLANS else run_model
        m=model(plan,g,l,seed)
        assert len(m.issued)==m.stats['samples']==416*80 and len(m.landed)==m.stats['sensor_core']
        assert len(m.groups)*6==4*m.test.target
        peak=m.board_peak if hasattr(m,'board_peak') else m.peak
        assert peak<=t.H//2 and max(m.air_by_board.values())<=2*t.H
        row=d.observe(m)
        row['peak_us']=peak
        row['boards']=[m.test.radios_at(i) for i in t.PARENT]
        row['tx_us']=sum(m.air_by_board.values())
    if folder:
        with f.open('x') as out:
            json.dump(row,out)
    return row


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--cache',type=Path,help='use a fresh directory after any model change')
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=['plus'])
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    p.add_argument('--plans',nargs='+',choices=PLANS.keys()|shared.PLANS.keys(),default=list(PLANS)+list(shared.PLANS))
    p.add_argument('--seeds',nargs='+',type=int,default=lc.SEEDS[:4])
    args=p.parse_args()
    seeds=args.seeds
    if not __debug__ or args.workers<1 or len(set(seeds))!=len(seeds):
        p.error('use assertions, positive worker count and unique seeds')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    runs=[(n,g,l) for l in args.levels for n in args.plans for g in args.graphs]
    jobs=[(*r,s,args.cache) for r in runs for s in seeds]
    trials=[]
    totals=[]
    reference={}
    with Pool(args.workers,maxtasksperchild=6) as pool:
        results=pool.imap(job,jobs,chunksize=1)
        for plan,g,l in runs:
            group=[next(results) for _ in seeds]
            boards=group[0]['boards']
            for seed,r in zip(seeds,group):
                assert r['boards']==boards
                signature=(r['trace'],*[r['counts'][k] for k in ('calm','busy','hot','rest','samples',
                           'lag_local_n','lag_remote_n','regional_wanted','alarm_n','urgent_n')])
                assert reference.setdefault((l,seed),signature)==signature
            for s,items in [*zip(seeds,[[x] for x in group]),(None,group)]:
                counts={k:sum(x['counts'][k] for x in items) for k in d.FIELDS}
                row=dict(plan=plan,graph=g,load=l,seeds=str(s) if s is not None else ' '.join(map(str,seeds)),
                         hours=2*len(items),clients=416,radios=sum(boards),**counts,
                         placement=' '.join(map(str,boards)),peak_board_s=round(max(x['peak_us'] for x in items)/1e6,3),
                         tower_tx_s_h=round(sum(x['tx_us'] for x in items)/(4e6*len(items)),3),
                         passed=sum(100*x['counts']['all_verified']>=99*x['counts']['all_planned'] for x in items),
                         trace=items[0]['trace'] if s is not None else '',license='CC BY 4.0, Jonathan Yantis')
                (trials if s is not None else totals).append(row)
    d.write(sys.stdout,totals)
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            d.write(f,trials)


if __name__=='__main__':
    main()
