#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original tables CC BY 4.0.
"""Run the existing paired venue traffic fixture from reviewed topology fields."""
import argparse
from multiprocessing import Pool
from pathlib import Path

from loracell_config import book, setup, site
from loracell_core_sync import save
import loracell_twin as twin

NAMES=('dedicated','double','dense','fast','parallel','maximum')
SEEDS=(61305,61319,61330,61342)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--workers',type=int,default=4)
    cli.add_argument('--twin',type=Path)
    args=cli.parse_args()
    if not __debug__ or args.workers<1:
        cli.error('Enable assertions and use positive workers')
    _,plans=twin.read(args.twin) if args.twin else book()
    names=list(plans) if args.twin else NAMES
    setups=[setup(plans[n]) for n in names]
    with Pool(args.workers,maxtasksperchild=3) as pool:
        runs=pool.imap(site.job,[(a,seed,None) for a in setups for seed in SEEDS])
        rows=list(site.report(setups,SEEDS,runs,True))
    assert len(rows)==len(names)*len(SEEDS)
    for j,r in enumerate(rows):
        r['plan']=names[j//len(SEEDS)]
        del r['license']
    save(args.output, rows)


if __name__=='__main__':
    main()
