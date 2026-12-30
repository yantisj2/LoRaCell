#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Matched 24-site overload replay with three assigned town opportunities."""
import argparse
from fractions import Fraction
import json
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_overload import DEMAND, GRAPHS, output, t, lc, pipe
from loracell_regional import Regional, Ledger, active

# Keep each site's count integral in six-message conversations over four hours.
def scaled(target):
    return tuple(Fraction(3*round(target*r/5568/1.5),2) for r in DEMAND['event'])


CHECKS = {k:scaled(n) for k,n in [('lower',7970),('upper',8080),('rising',8530),('edge',8720),('early',8900),
                                   ('middle',9100),('late',9280)]}
LEVELS = {**DEMAND,**CHECKS}


class AssignedCase(t.Case):
    def feeders(self,tick,pair):
        # Town access radios are occupied. As in the 36-site experiment,
        # rotate short shared exchanges over the four other children.
        assert self.plan=='town' and self.lanes==2
        for hub in t.HUBS:
            for lane in range(self.lanes):
                yield 4*(1+2*pair+lane)+hub,lane


def simulate(run,seed,beats=None):
    # The original active controller still runs at the 20 unchanged sites.
    a = active.Run('busy2',run.load,run.plan,run.graph)
    with patch.object(t,'Case',AssignedCase), t.model(a.case()), \
         patch.object(lc,'timetable',lambda _,s,k:pipe.schedule(a.sync(),s,k)), \
         patch.object(pipe,'Router',Ledger):
        with patch.object(active,'Trial',Regional):
            m = active.build(a,seed)
        m.install()
        assert m.hot==(4,5,6,7) and len(m.eligible_sr)==96 and len(m.air_by_board)==36
        assert m.guard==30000 and m.period==6 and m.radio.rx==m.radio.margin==0
        if beats:
            m.stop = m.first + beats
        with patch.object(lc.frame.packed,'grant_size',m.grant):
            m.run().summary()
        lc.audit(m)
        if beats:
            return m
        assert len(m.issued)==m.stats['samples']==416*80
        assert len(m.landed)==m.stats['sensor_core']
        assert len(m.groups)*6==4*a.case().target
        return pipe.score(m)


def job(args):
    run,seed,cache = args
    with patch.dict(t.LOADS,LEVELS):
        if cache:
            path = cache / f'{run.mode}-{run.graph}-{run.load}-{seed}.json'
            if path.exists():
                row = json.loads(path.read_text())
                assert row['run']==vars(run) and row['seed']==seed
                return row
        c = (active.simulate(active.Run(**vars(run)),seed) if run.mode=='busy2'
             else simulate(run,seed))
        row = dict(run=vars(run),case=vars(run.case()),seed=seed,c=c)
        if cache:
            with path.open('x') as f:
                json.dump(row,f)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--per-seed',type=Path)
    parser.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS[:4])
    parser.add_argument('--levels',nargs='+',choices=LEVELS,default=list(LEVELS))
    parser.add_argument('--modes',nargs='+',choices=('busy2','triple'))
    parser.add_argument('--graphs',nargs='+',choices=GRAPHS,default=GRAPHS)
    parser.add_argument('--cache',type=Path,help='use a new folder for each model revision')
    args = parser.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        parser.error('use assertions, positive worker count and distinct seeds')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    with patch.dict(t.LOADS,LEVELS):
        runs = [pipe.Run(mode,k,'town',g) for k in args.levels for g in args.graphs
                for mode in (args.modes or (('busy2','triple') if k in CHECKS else ('triple',)))]
        jobs = [(r,s,args.cache) for r in runs for s in args.seeds]
        if args.workers==1:
            output(runs,map(job,jobs),args.seeds,args.per_seed)
        else:
            with Pool(args.workers,maxtasksperchild=8) as pool:
                output(runs,pool.imap(job,jobs,chunksize=1),args.seeds,args.per_seed)


if __name__=='__main__':
    main()
