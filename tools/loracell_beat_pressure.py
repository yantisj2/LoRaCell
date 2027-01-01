# Copyright (c) 2026 Jonathan Yantis. MIT. Results CC BY 4.0.
"""Measure actual retry counts and regional listener latency under load."""
from collections import Counter
from itertools import product
from multiprocessing import Pool
from pathlib import Path
import argparse
from unittest.mock import patch

import loracell_beat_stress as stress
from loracell_windows import START, END, S
from loracell_default5_report import SEEDS
from loracell_beat_stress import five, ARMS, MODES

BASE = (('ten','stock'),('ten','ten'),('five','priority'))
ALL = BASE+(('five','sparePlusAuto'),)+tuple(product(ARMS,MODES))
BLIND = 'sparePlusAutoblind'


def run(job):
    root,load,arm,mode,seed = job
    w = five.w
    receive,measure = w.Service.receive_down,w.metrics
    delays = Counter()

    def down(self,delivery,pri,now,*args):
        p = delivery.post
        before = len(p.heard)
        result = receive(self,delivery,pri,now,*args)
        if p.topic=='regional' and START<=p.born<END and len(p.heard)>before:
            delays[(now-p.born+99999)//100000] += len(p.heard)-before
        return result

    def metrics(m):
        row = measure(m)
        c = row['counts']
        assert sum(delays.values())==c['regional_heard']
        row['hist']['regional'] = delays
        c['retries'] = m.router.c['retry']
        c['transmissions'] = m.router.c['rf_tx']
        for k in ('reopened','probes','cached_receipts'):
            c['timer_'+k] = m.opportunity[k]
        return row

    with patch.object(w.Service,'receive_down',down),patch.object(w,'metrics',metrics),\
            patch.dict(five.LOADS,{'pressure':'double'}):
        if arm in ARMS:
            return stress.run((root,arm,load,mode,'ring',seed))
        five.run((root/arm,load,mode,'ring',seed))
        return arm,load,mode,'ring',seed


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--workers',type=int,default=5)
    root = (args:=cli.parse_args()).folder
    for arm in ('ten','five',*ARMS):
        (root/arm/('runs' if arm in ARMS else '.')).mkdir(exist_ok=True,parents=True)
    jobs = [(root,'busy',arm,BLIND,SEEDS[0]) for arm in ('five',*ARMS)]
    jobs += [(root,l,a,m,s) for s in SEEDS for l in ('pressure','light','municipal')
             for a,m in ALL if l=='pressure' or m!='sparePlusAuto']
    with Pool(args.workers) as pool:
        for j,row in enumerate(pool.imap_unordered(run,jobs)):
            print(j+1,len(jobs),*row,flush=True)
