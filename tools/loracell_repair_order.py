#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Sensitivity to the order of multiple repair records for one post."""
import argparse
import csv
from multiprocessing import Pool
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import loracell_service as service

ROOT=Path(__file__).resolve().parents[1]
NATIVE=service.PLANS[:4]
SENTINELS=(('ring','61305'),('line','61319'),('ring','61342'))
METRICS='all_planned all_verified dm10 landed alarm_done regional60 passed'.split()


class OrderedRepairs(set):
    """The frozen upload sorts by serial. Give equal serials a stable order."""
    def __iter__(self):
        return iter(sorted(super().__iter__(),key=lambda d:(
            d.post.serial,d.last,d.channel,d.copies,d.cold,getattr(d,'reopened',False),
            getattr(d,'optional',False),getattr(d,'held',False))))


class RepairOrder:
    def install(self):
        super().install()
        for inbox in self.request:
            assert not inbox
            inbox.default_factory=OrderedRepairs


class Small(RepairOrder,service.rec.Recovery):
    pass


class Wide(RepairOrder,service.Wide):
    pass


def replay(row):
    mix,plan,graph,load,seed=(row[k] for k in ('traffic','plan','graph','load','seeds'))
    with patch.object(service.rec,'Recovery',Small),patch.object(service,'Wide',Wide),tempfile.TemporaryDirectory() as path:
        trial=service.trial((plan,graph,load,int(seed),Path(path)),uniform=mix=='steady')
    c=trial['counts']
    assert trial['trace']==row['trace'] and c['all_planned']==int(row['all_planned'])
    out=dict(traffic=mix,plan=plan,graph=graph,load=load,seed=seed,trace=row['trace'])
    c['passed']=int(100*c['all_verified']>=99*c['all_planned'])
    for k in METRICS:
        out[k]=int(row[k])
        out['ordered_'+k]=c[k]
    out['license']='CC BY 4.0, Jonathan Yantis'
    return out


def selected(r):
    return (r['policy']=='service' and r['plan'] in NATIVE and
            (r['load']=='plus' or
             (r['traffic']=='steady' and r['plan']=='expanded' and r['load']=='triple'
              and (r['graph'],r['seeds']) in SENTINELS)))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ledger',type=Path,default=ROOT/'docs/loracell-refresh/loracell-service-seeds.csv')
    ap.add_argument('--workers',type=int,default=8)
    args=ap.parse_args()
    if not __debug__ or args.workers<1:ap.error('Require assertions and positive workers')
    with args.ledger.open() as file:
        cases=[r for r in csv.DictReader(file) if selected(r)]
    assert len(cases)==99
    with Pool(args.workers,maxtasksperchild=6) as pool:
        for index,row in enumerate(pool.imap(replay,cases)):
            if not index:
                writer=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()
