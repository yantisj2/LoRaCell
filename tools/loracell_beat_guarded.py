# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Try early service only after ordinary work. No accelerated end-to-end probes."""
from contextlib import ExitStack
from itertools import product
from multiprocessing import Pool
from pathlib import Path
import argparse
from unittest.mock import patch

import loracell_beat_pressure as pressure
from loracell_beat_stress import quarter, residual, five, S, SEEDS, MODES, t

GUARDED = ('guard5','guard25')
LOADS = ('light','municipal','pressure')


def spare(q,now,cut,c,step,regular):
    packet = regular(q,now,cut,c)
    if packet:
        return packet
    for item in q.custody.pending.values():
        kinds = {x[1] for x in item.items if x[2]>now}
        delay = step if t.tr.GROUP in kinds else 2*step
        if kinds-{t.tr.SENSOR} and cut-item.sent>=delay:
            return item
    return None


def spread(m,i):
    out = []
    for k,r,at,n,d in quarter.schedule(m,i):
        _,site,kind,index = r
        if kind!='fan':
            # One fix and one message opportunity in every pass. Keep the same
            # per-client offer time and the same number of occupied windows.
            j = (at-quarter.UP)//quarter.STEP
            pos = (at-quarter.UP-j*quarter.STEP)%quarter.F
            kind = 'fix' if pos==0 else 'mail'
            r = ('residual',site,kind,j)
        out.append((k,r,at,n,d))
    return out


def run(job):
    step = 5*S if job[2]=='guard5' else quarter.STEP
    regular = five.w.next_packet
    with ExitStack() as stack:
        stack.enter_context(patch.object(five.w,'next_packet',
            lambda q,now,cut,c:spare(q,now,cut,c,step,regular)))
        if step==quarter.STEP:
            stack.enter_context(patch.object(five.w,'calendar',quarter.calendar))
            stack.enter_context(patch.object(residual,'schedule',spread))
        return pressure.run(job)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--workers',type=int,default=4)
    args = parser.parse_args()
    jobs = [(args.folder,'busy',a,pressure.BLIND,SEEDS[0]) for a in GUARDED]
    jobs += [(args.folder,l,a,m,s) for s,l,a,m in product(SEEDS,LOADS,GUARDED,MODES)]
    with Pool(args.workers) as pool:
        for j,row in enumerate(pool.imap_unordered(run,jobs)):
            print(j+1,len(jobs),*row,flush=True)
