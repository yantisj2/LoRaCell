#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Reproduce the paired client hotspot planning study without hardware."""
import argparse
import csv
from itertools import product
from pathlib import Path
import tempfile

import loracell_hotspot as hs

SEEDS=(61305,61319,61330,61342,61343,61353,61356,61359)
BANDS=(7,9,10)


def study(lib):
    def run(label,clients,bands=BANDS,cap=4,slot=300,dm=60,samples=24,outage=0,allowed=True,seeds=SEEDS):
        for n,sf,seed in product(clients,bands,seeds):
            policy=hs.Policy(allowed,cap,sf,slot,outage=outage)
            for mode in ('single','batch'):
                r=hs.trial(lib,policy,n,dm,samples,seed,mode)
                assert r['joined']+r['denied']==2*n
                if not r['joined']:
                    assert r['tx']==0
                yield dict(scenario=label,**r)
    yield from run('denied',[4],[7],allowed=False,seeds=SEEDS[:1])
    yield from run('mixed',[1,4,8],cap=8)
    yield from run('heavy',[4,8],cap=8,dm=120)
    yield from run('outage',[4,8],cap=8,outage=30)
    yield from run('short',[4],slot=120)
    yield from run('gated',[8])
    yield from run('quiet',[4],dm=0,samples=0)
    yield from run('near',[4],[7],slot=120,dm=120)
    yield from run('medium',[4],[9],slot=240,dm=120)
    yield from run('distant',[2],[10],cap=2,slot=280,dm=120)
    yield from run('wide',[2,4],[10],slot=360,dm=120)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error('enable assertions')
    with tempfile.TemporaryDirectory() as temp:
        rows=list(study(hs.build(temp)))
    with args.output.open('x',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(f'{len(rows)} trials saved to {args.output}')


if __name__=='__main__':
    main()
