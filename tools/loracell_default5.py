#!/usr/bin/env python3
# MIT. Copyright (c) 2026 Jonathan Yantis. Simulation data CC BY 4.0.
"""Evaluate optional TAK reservations on the municipal outer service calendar."""
import argparse, json, tempfile
from collections import Counter,defaultdict
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import loracell_windows as w
import loracell_native_tak as native
from loracell_windows_run import SEEDS
from loracell_windows import START,END,S,H,B,t

LOADS={'light':'eighth','busy':'plus','sensors':'eighth','municipal':'plus','event':'event'}
DEFAULT=['light','busy','sensors','municipal']

def run(job):
    folder,load,mode,graph,seed=job
    path=folder/f'{load}-{mode}-{graph}-{seed}.json'
    assert not path.exists()
    workload='spread' if load in ('sensors','municipal') else load
    interval={'stock':'stock','ten':'10'}.get(mode,'5')
    with patch.dict(w.LOAD,{workload:LOADS[load]}):
        if mode=='priority':
            from loracell_muni_tak import Swift
            with patch.object(w.shared,'GroupCustody',Swift):
                row=w.trial((workload,interval,graph,seed))
        elif mode in ('stock','ten','five'):
            row=w.trial((workload,interval,graph,seed))
        else:
            if mode.startswith('spare'):
                from loracell_residual import evaluate
            else:
                from loracell_muni_tak import evaluate
            row=evaluate((workload,interval,graph,seed),mode,folder.parent)
    row.update(load=load,mode=mode)
    with path.open('x') as f:
        json.dump(row,f,sort_keys=True)
    return row

if __name__=='__main__':
    if not __debug__:raise SystemExit('Assertions required')
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--loads',nargs='+',choices=LOADS,default=DEFAULT)
    p.add_argument('--modes',nargs='+',choices=(
        'stock','ten','five','priority','admitted','spare','sparePlus','sparePlusLeads',
        'sparePlusAuto','sparePlusAutoblind','sparePlusAutoAll'),default=['stock','ten','five'])
    p.add_argument('--graphs',nargs='+',default=['ring','star','line'])
    p.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    p.add_argument('--workers',type=int,default=8)
    a=p.parse_args()
    a.folder.mkdir(parents=True,exist_ok=True)
    jobs=[(a.folder,l,m,g,s) for g,s,l,m in product(a.graphs,a.seeds,a.loads,a.modes)]
    with Pool(a.workers) as workers:
        for k,r in enumerate(workers.imap_unordered(run,jobs)):
            c=Counter(r['counts'])
            print(k+1,len(jobs),r['load'],r['mode'],r['graph'],r['seed'],c['alarm180'],c['proof60'],
                  c['all_verified'],c['all_planned'],c['tak_60'],c['tak_ack'],round(100-100*c['worst60_gap']/(END-START),2),
                  c['point60'],c['point_all'],flush=True)
