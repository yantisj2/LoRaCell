#!/usr/bin/env python3
# MIT. Simulation outputs CC BY 4.0.
"""Run matched beat experiments, refusing to overwrite any existing observation."""
import argparse
import json
from itertools import product
from multiprocessing import Pool
from pathlib import Path
import loracell_windows as w

SEEDS = (61305,61319,61330,61342)
KEYS = ('trace','samples_trace','priority_trace','groups_trace','crew_trace','clients')

def check(rows):
    seen = {}
    for row in rows:
        key = row['workload'],row['graph'],row['seed']
        stamp = tuple(row[k] for k in KEYS)
        assert seen.setdefault(key,stamp)==stamp, (key, [k for k,x,y in zip(KEYS,seen[key],stamp) if x!=y])
        c = row['counts']
        profile = row['profile']
        if profile!='stock':
            assert c['slots']=={'5':23040,'10':11520,'30':7680,'30-single':3840}[profile]
        assert c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']

def run(task):
    job,folder=task
    row=w.trial(job)
    path=folder/('%s-%s-%s-%d.json'%job)
    with path.open('x') as f:
        json.dump(row,f,sort_keys=True)
    return row

def main():
    if not __debug__:
        raise SystemExit('Assertions required')
    a=argparse.ArgumentParser()
    a.add_argument('folder',type=Path)
    a.add_argument('--workloads',nargs='+',choices=w.LOAD,default=['light','busy','atak','spread'])
    a.add_argument('--profiles',nargs='+',choices=w.PROFILES,default=['5','10','30'])
    a.add_argument('--graphs',nargs='+',choices=('ring','line','star'),default=['ring'])
    a.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    a.add_argument('--workers',type=int,default=6)
    opt=a.parse_args()
    opt.folder.mkdir(exist_ok=True,parents=True)
    jobs=[((l,p,g,s),opt.folder) for s,g,l,p in product(opt.seeds,opt.graphs,opt.workloads,opt.profiles)]
    rows=[]
    with Pool(opt.workers) as pool:
        for row in pool.imap_unordered(run,jobs):
            rows.append(row)
            c=row['counts']
            print(len(rows),len(jobs),row['workload'],row['profile'],row['graph'],row['seed'],
                  c['all_verified'],c['all_planned'],c['landed'],c['samples'],flush=True)
    check(rows)

if __name__=='__main__':
    main()
