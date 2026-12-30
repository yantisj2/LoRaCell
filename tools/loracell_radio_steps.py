#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Paired hardware, feeder allocation and link loss controls for 24 sites."""
from argparse import ArgumentParser
from multiprocessing import Pool
from pathlib import Path
import sys
from unittest.mock import patch

from loracell_assigned import AssignedCase, LEVELS, pipe, lc, t, GRAPHS
from loracell_reliability import replay as job
from loracell_overload import report, write

# 'town' keeps original access with the same shared feeder allocation as
# the three-opportunity layout. Cache these separately from the old schedule.
STEPS = ('lean','split','reserved','wide','town')


def replay(args):
    run,seed,cache,loss=args
    if cache:
        cache=cache/(run.plan if not loss else f'{run.plan}-{loss}')
    erasure=t.erasure
    def stressed(*params):
        return min(100,erasure(*params)+loss)
    with patch.object(t,'erasure',stressed):
        if run.plan!='town':
            return job((run,seed,cache))
        with patch.object(t,'Case',AssignedCase):
            return job((run,seed,cache))


def tables(cases,results,seeds,individual):
    rows=report([a for a,_ in cases],iter(results),seeds,individual)
    for a,loss in cases:
        for _ in seeds if individual else [None]:
            row=next(rows)
            row['added_loss']=loss
            row['shared_feeders']='quiet' if a.plan=='town' else 'reserved' if a.plan=='reserved' else 'rotate'
            yield row
    assert next(rows,None) is None


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--cache',type=Path,help='fresh directory or same revision only')
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=['event','plus'])
    p.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    args=p.parse_args()
    if not __debug__ or args.workers<1:
        p.error('use assertions and positive workers')
    seeds=lc.SEEDS[:4]
    with patch.dict(t.LOADS,LEVELS):
        cases=[(pipe.Run('busy2',l,p,g),0) for l in args.levels for g in args.graphs for p in STEPS]
        if 'plus' in args.levels:
            cases.extend((pipe.Run(mode,'plus',plan,g),loss) for g in args.graphs
                         for mode,plan in [('busy2','reserved'),('triple','town'),('selective','town')] for loss in (10,20))
        if args.cache:
            for a,loss in cases:
                (args.cache/(a.plan if not loss else f'{a.plan}-{loss}')).mkdir(exist_ok=True,parents=True)
        jobs=[(a,s,args.cache,loss) for a,loss in cases for s in seeds]
        with Pool(args.workers,maxtasksperchild=6) as pool:
            results=pool.map(replay,jobs,chunksize=1)
        write(sys.stdout,tables(cases,results,seeds,False))
        if args.per_seed:
            with args.per_seed.open('w',newline='') as f:
                write(f,tables(cases,results,seeds,True))


if __name__=='__main__':
    main()
