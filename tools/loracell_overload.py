#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Fixed hardware, proportional DM demand on each of the three 24-site graphs."""
import argparse
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import sys

from loracell_stories import GRAPHS, job, lc, pipe, report, t
from loracell_cadence import write

# Multiples of 1.5 DMs/h per site keep six-message conversations integral in four hours.
DEMAND = {
    'eighth': (18,150,Fraction(3,2)), 'quarter': (36,300,3), 'half': (72,600,6),
    'event': (144,1200,12), 'nine': (162,1350,Fraction(27,2)), 'ten': (180,1500,15),
    'eleven': (198,1650,Fraction(33,2)), 'plus': (216,1800,18),
    'fourteen': (252,2100,21), 'double': (288,2400,24),
    'triple': (432,3600,36), 'quad': (576,4800,48),
}


def run_one(args):
    with patch.dict(t.LOADS,DEMAND):
        return job(args)


def scenarios(levels,graphs):
    for level in levels:
        for graph in graphs:
            yield pipe.Run('busy2',level,'town',graph)
            for mode in ('us','mediumfast','longfast'):
                yield pipe.mesh.Profile(mode,level,graph)


def output(runs,results,seeds,per_seed):
    rows = list(results)
    write(sys.stdout,report(runs,iter(rows),seeds,False))
    if per_seed:
        with per_seed.open('w',newline='') as f:
            write(f,report(runs,iter(rows),seeds,True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--per-seed',type=Path)
    parser.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS[:4])
    parser.add_argument('--levels',nargs='+',choices=DEMAND,default=list(DEMAND))
    parser.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    parser.add_argument('--cache',type=Path,help='use a new folder for each model revision')
    args = parser.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        parser.error('use assertions, positive worker count and distinct seeds')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    with patch.dict(t.LOADS,DEMAND):
        runs = list(scenarios(args.levels,args.graphs))
        jobs = [(r,s,args.cache) for r in runs for s in args.seeds]
        if args.workers==1:
            output(runs,map(run_one,jobs),args.seeds,args.per_seed)
        else:
            with Pool(args.workers,maxtasksperchild=8) as pool:
                output(runs,pool.imap(run_one,jobs,chunksize=1),args.seeds,args.per_seed)


if __name__=='__main__':
    main()
