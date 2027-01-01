# Copyright (c) 2026 Jonathan Yantis. MIT. Generated tables CC BY 4.0.
"""Matched fixed-site service, optional native CoT, and bounded online retries."""
import argparse
from contextlib import ExitStack
from dataclasses import replace
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_quarter as quarter
import loracell_default5 as five
import loracell_residual as residual
import loracell_muni_tak as municipal
from loracell_windows import S, B, RECOVERY, shared, t
from loracell_default5_report import LOADS, SEEDS

GRAPHS = ('ring','star','line')
ARMS = ('quarter','fast5','fast25')
MODES = ('priority','sparePlusAuto')


def timers(step):
    def frames(offsets):
        return tuple((v*step+B-1)//B for v in offsets)
    return replace(RECOVERY,reopen=frames(RECOVERY.reopen),probe=frames(RECOVERY.probe))


class Quick(shared.GroupCustody):
    step = 5*S

    def due(self,cutoff):
        # Ordinary due first, then early groups and critical parcels.
        for delay,kind in ((2*self.step,None),(self.step,t.tr.GROUP),(self.step,'alarm')):
            for p in self.pending.values():
                if cutoff-p.sent<delay:
                    continue
                if kind is None or any(x[1]==kind or (kind=='alarm' and
                        getattr(x[-1],'topic',None)=='alarm') for x in p.items):
                    return p
        return None


def run(job):
    folder,arm,load,mode,graph,seed = job
    step = 5*S if arm=='fast5' else quarter.STEP
    with ExitStack() as stack:
        def use(obj,name,value):
            stack.enter_context(patch.object(obj,name,value))
        if step==quarter.STEP:
            use(five.w,'calendar',quarter.calendar)
            use(residual,'schedule',quarter.schedule)
        if arm!='quarter':
            use(Quick,'step',step)
            use(municipal,'Swift',Quick)
            use(residual,'Swift',Quick)
            use(five.w.Service,'recovery_config',timers(step))
            # Replace the delayed regional copy clock, preserving all copy limits.
            def enqueue(self,d,due,priority):
                if self.delayed and d.post.topic=='regional' and priority==1 and d.copies==3:
                    due=max(due,self.tick*B+9*step)
                return super(shared.Recovery,self).enqueue_dl(d,due,priority)
            use(shared.Recovery,'enqueue_dl',enqueue)
        row = five.run((folder/arm/'runs',load,mode,graph,seed))
        return arm,load,mode,graph,seed,row['counts']['all_verified']


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--arms',nargs='+',choices=ARMS,default=ARMS)
    cli.add_argument('--workers',type=int,default=8)
    cli.add_argument('--blind',action='store_true')
    a = cli.parse_args()
    for arm in a.arms:
        (a.folder/arm/'runs').mkdir(exist_ok=True)
    panel = (('busy',),('sparePlusAutoblind',),('ring',),SEEDS[:1]) if a.blind else (LOADS,MODES,GRAPHS,SEEDS)
    jobs = [(a.folder,arm,l,m,g,s) for g,s,l,arm,m in product(panel[2],panel[3],panel[0],a.arms,panel[1])]
    with Pool(a.workers) as pool:
        for i,result in enumerate(pool.imap_unordered(run,jobs)):
            print(i+1,len(jobs),*result,flush=True)
