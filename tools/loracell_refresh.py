#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original datasets CC BY 4.0.
"""Rebuild comparisons in an empty work directory. Never replace a paper's inputs."""
import argparse
import csv
from pathlib import Path
import subprocess
import sys
import tempfile

from loracell_service import PLANS, LEVELS, SEEDS

TOOLS=Path(__file__).resolve().parent


def combine(work,dest):
    """One ledger of actual trials. Keep controls separate from the operating policy."""
    with (dest/'loracell-service-seeds.csv').open('x',newline='') as out:
        writer=None
        for f in ('loracell-service','main','steady','high','other'):
            with (work/(f+'-seeds.csv')).open() as src:
                for r in csv.DictReader(src):
                    control=f=='loracell-service' and r['plan'] in PLANS[:4]
                    mode='steady' if f in ('steady','other') else 'dynamic'
                    policy='control' if control else 'service'
                    row=dict(traffic=mode,policy=policy,**r)
                    if writer is None:
                        writer=csv.DictWriter(out,list(row),lineterminator='\n')
                        writer.writeheader()
                    writer.writerow(row)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path,help='a new directory')
    p.add_argument('--workers',type=int,default=10)
    args=p.parse_args()
    if not __debug__ or args.workers<=0:p.error('use assertions and positive worker count')
    dest=args.destination.resolve()
    dest.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        def invoke(out,module,*options):
            print('Simulating',out.name,flush=True)
            with out.open('x') as file:
                subprocess.run([sys.executable,'-B',str(TOOLS/f'loracell_{module}.py'),
                                *map(str,options)],stdout=file,check=True)
        cases=[
            ('loracell-service','delivery',PLANS,LEVELS),
            ('main','service',PLANS[:4],LEVELS),
            ('high','service',PLANS,('nine','eleven','fourteen','triple','quad')),
            ('steady','service',PLANS,('eighth','event','plus')),
            ('other','service',PLANS,('quarter','half','nine','ten','eleven','fourteen','double','triple','quad')),
        ]
        for name,script,plans,levels in cases:
            even=name in ('steady','other')
            folder=work/(name if even else 'raw')
            flags=['--steady'] if even else []
            invoke(work/(name+'.csv'),script,*flags,'--cache',folder,
                   '--workers',args.workers,'--plans',*plans,'--levels',*levels,'--seeds',*SEEDS,
                   '--per-seed',work/(name+'-seeds.csv'))
        combine(work,dest)
        with (dest/'loracell-service-seeds.csv').open() as f:
            cohort=[r for r in csv.DictReader(f) if r['load']=='plus' and r['policy']=='service']
        assert len(cohort)==168
        with (dest/'loracell-busy-seeds.csv').open('x',newline='') as f:
            writer=csv.DictWriter(f,list(cohort[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(cohort)
        for area in ('venues','regional','passes'):
            path=dest/f'loracell-air-{area}.csv'
            seeds=dest/f'loracell-air-{area}-seeds.csv'
            base=(area,'--cache',work/('area-'+area))
            if area=='regional':
                invoke(path,'areas',*base,'--workers',args.workers,'--per-seed',seeds)
            else:
                invoke(path,'areas',*base,'--workers',args.workers)
                invoke(seeds,'areas',*base,'--per-seed')


if __name__=='__main__':
    main()
