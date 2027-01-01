# MIT. Additional source traffic is measured separately from the matched policies.
"""Test a transition-triggered leader position in an otherwise idle message slot."""
import argparse
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_atak_burst import Edge, Pipeline, Overlap, m, w, S, STEP, SEEDS
from loracell_atak_holdout import SEEDS as EXTRA


class Refresh(Edge):
    def prepare(self,base):
        super().prepare(base)
        if base not in self.mob.crossings:
            return
        t = self.mob.crossings[base]
        for sec in (2*t,2*t+1):
            if m.field.assignment(sec,base//STEP,3,True)==0:
                continue
            # The planner knows this crossing. No advance position and no
            # duplicate frame identity. Ordinary fixes keep their original times.
            u = self.sections[sec][0]
            self.held_fix[u] = self.nodes[u].submit(w.FIX,m.ALL,base//S,base)
            self.c['extra_fix'] += m.START<=base<m.END


def run(job):
    root,v,scene,seed,blind,gap = job
    tag = 'refresh-gap-' if gap else 'refresh-'
    with patch.object(m,'Travel',m.Travel if gap else Overlap):
        m.run((root/(tag+v),2,scene,seed,'direct',True,blind),calendar=Pipeline(v),engine=Refresh)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--workers',type=int,default=6)
    ap.add_argument('--blind',action='store_true')
    ap.add_argument('--gap',action='store_true')
    a = ap.parse_args()
    if a.gap and a.blind:
        ap.error('Choose one control')
    tag = 'refresh-gap-' if a.gap else 'refresh-'
    if not __debug__:
        ap.error('Enable assertions')
    jobs=[]
    sets = [('negative',(61305,))] if a.blind else [('recovery',SEEDS),('holdout',EXTRA)]
    if a.gap:
        sets = [('recovery',SEEDS)]
    for name,seeds in sets:
        root = a.root/name
        for v in 'BC':
            (root/(tag+v)).mkdir()
        jobs.extend((root,v,x,s,a.blind,a.gap) for s in seeds for x in ('route','stress') for v in 'BC')
    with Pool(a.workers) as pool:
        pool.map(run,jobs,chunksize=1)
