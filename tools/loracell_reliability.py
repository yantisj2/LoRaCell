#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""99% confirmation probes and optional warm-client echo policies, 24 sites."""
from argparse import ArgumentParser
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_assigned as a
from loracell_assigned import pipe, lc, t

PROBES = dict(zip(('approach','approachhigh','steady','dense','crest','beyond'),
                  map(a.scaled,(6550,6750,7130,7330,7500,7810))))
LEVELS = {**a.LEVELS,**PROBES}


class Selective(a.Regional):
    """Skip the eager second copy only. Existing gap repair remains available."""
    policy='selective'
    def extra_copy(self,d):
        if (d.site in self.hot and d.copies==1 and not d.cold and
            not getattr(d,'optional',False) and d.post.topic in lc.sb.PRIVATE and
            not self.urgent(d.post) and d.post not in self.originals and
            self.radio.estimate[lc.sb.target(d)]>=6 and
            (self.policy=='selective' or not self.enabled[d.site])):
            return False
        return super().extra_copy(d)


def replay(args):
    run,seed,cache=args
    with patch.dict(t.LOADS,LEVELS):
        if run.mode in ('selective','pressure'):
            with patch.object(a,'Regional',Selective),patch.object(Selective,'policy',run.mode):
                return a.job(args)
        return a.job(args)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--per-seed',type=Path)
    p.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS[:4])
    p.add_argument('--levels',nargs='+',choices=LEVELS,default=list(PROBES))
    p.add_argument('--modes',nargs='+',choices=('busy2','triple','selective','pressure'),default=['busy2','triple'])
    p.add_argument('--graphs',nargs='+',choices=a.GRAPHS,default=a.GRAPHS)
    p.add_argument('--cache',type=Path,help='fresh directory or same revision only')
    args=p.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        p.error('use assertions, distinct seeds and positive workers')
    if args.cache:
        args.cache.mkdir(exist_ok=True,parents=True)
    with patch.dict(t.LOADS,LEVELS):
        cases=[pipe.Run(mode,level,'town',g) for level in args.levels for g in args.graphs for mode in args.modes]
        jobs=[(run,s,args.cache) for run in cases for s in args.seeds]
        with Pool(args.workers,maxtasksperchild=6) as pool:
            a.output(cases,pool.imap(replay,jobs,chunksize=1),args.seeds,args.per_seed)


if __name__=='__main__':
    main()
