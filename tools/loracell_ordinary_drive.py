#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Conservative home-approved roaming. Fixed departures, full challenge and proof."""
import argparse
import csv
from dataclasses import replace
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from random import Random
from unittest.mock import patch

import loracell_roam_sf10 as sf

SEEDS = (61305,61319,81500,81501,81504,82600,82601,82602,
         61330,61342,61343,61353,81502,81503,82603,82604)
DWELL = (120,160,180,240,300,360,400,480,600,720,900,1200)
SCORES = ('guest_planned guest_verified guest_proof180 weak weak_proved weak180 scheduled '
          'before_next weak_moves weak_activated resident_planned resident_verified '
          'alarms alarms_done listeners heard samples landed fast_requests').split()


def run(job):
    seed,dwell = job
    if dwell<=0 or 14400%dwell or dwell%10:
        raise ValueError('Use whole 10 s frames dividing the four-hour drive')
    policy = replace(sf.rp.POLICIES['rotate'],fast=False)
    # The anchor helper normally merges an SF8 offer and proof. Service
    # here uses the full sequence including separate SF10 offer and proof.
    with (patch.dict(sf.rp.POLICIES,{'rotate':policy}),
          patch.object(sf.a.Region,'contact_step',sf.a.replay.CONTACT)):
        r = sf.simulate((dwell//10,'fixed',seed))
    assert not r['fast_requests'] and r['dwell']==dwell and r['guest_planned']==576
    assert r['scheduled']==24*14400//dwell and not r['skipped']
    return dict(seed=seed,seconds=dwell,km_h=3600/dwell,overlap_s=min(12,dwell/10),
                **{k:r[k] for k in SCORES+['guest_trace','resident_trace']})



METRICS = {
    'confirmed': ('guest_verified','guest_planned'),
    'by180': ('guest_proof180','guest_planned'),
    'switched': ('before_next','scheduled'),
    'weak_confirmed': ('weak_proved','weak'),
    'weak_switched': ('weak_activated','weak_moves'),
    'residents': ('resident_verified','resident_planned'),
}


def passes(row, name):
    hits,total = METRICS[name]
    return row[total]>0 and row[hits]*100>=99*row[total]


def scores(rows):
    # Treat all outcomes from the same simulation as one cluster.
    # Keep the same resamples at each speed.
    rng = Random(66420)
    draws = [rng.choices(rows,k=len(rows)) for _ in range(5000)]
    def ratio(cohort,hits,total):
        denom = sum(a[total] for a in cohort)
        return 100*sum(a[hits] for a in cohort)/denom if denom else 0.
    def joint(a):
        return passes(a,'confirmed') and passes(a,'switched')
    def weak(a):
        return passes(a,'weak_confirmed') and passes(a,'weak_switched')
    d = rows[0]['seconds']
    out = dict(seconds=d,km_h=3600/d,trials=len(rows),joint=sum(map(joint,rows)),
               weak_joint=sum(map(weak,rows)),both_groups=sum(joint(a) and weak(a) for a in rows))
    for metric,(hits,total) in METRICS.items():
        out[metric+'_pct'] = round(ratio(rows,hits,total),4)
        if metric not in ('residents','by180'):
            bounds = sorted(ratio(group,hits,total) for group in draws)
            out[metric+'_lo'] = round(bounds[124],4)
            out[metric+'_hi'] = round(bounds[4874],4)
    out.update({key:sum(r[key] for r in rows) for key in SCORES})
    return out


def report(source, destination, seeds, dwell):
    rows = {}
    paired = {}
    with source.open() as f:
        for line in csv.DictReader(f):
            r = {k:int(line[k]) for k in SCORES+['seed','seconds']}
            seed,d = r['seed'],r['seconds']
            assert (seed,d) not in rows and not r['fast_requests']
            assert r['scheduled']==24*14400//d and r['guest_planned']==576
            for hits,total in METRICS.values():
                assert 0<=r[hits]<=r[total]
            assert r['weak_moves']*d==r['weak']*600
            sig = tuple(line[k] for k in ('guest_trace','resident_trace','guest_planned',
                                           'weak','resident_planned','samples','listeners','alarms'))
            assert paired.setdefault(seed,sig)==sig
            rows[seed,d] = r
    assert set(rows)==set(product(seeds,dwell))
    with destination.open('x',newline='') as f:
        for j,d in enumerate(dwell):
            row = scores([rows[s,d] for s in seeds])
            if not j:
                output = csv.DictWriter(f,fieldnames=row,lineterminator='\n')
                output.writeheader()
            output.writerow(row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    p.add_argument('--dwell',type=int,nargs='+',default=DWELL)
    p.add_argument('--report',type=Path,help='Read trial CSV and write pooled results to OUT')
    args = p.parse_args()
    if not __debug__ or len(set(args.seeds))!=len(args.seeds) or len(set(args.dwell))!=len(args.dwell):
        p.error('Require assertions and unique seeds and dwell times')
    if args.report:
        return report(args.report,args.out,args.seeds,args.dwell)
    traces = {}
    with args.out.open('x',newline='') as f, Pool(args.workers) as pool:
        for i,r in enumerate(pool.imap(run,product(args.seeds,args.dwell))):
            signature = tuple(r[k] for k in ('guest_trace','resident_trace','guest_planned',
                                                'weak','resident_planned','samples','listeners','alarms'))
            assert traces.setdefault(r['seed'],signature)==signature
            if not i:
                output = csv.DictWriter(f,fieldnames=r,lineterminator='\n')
                output.writeheader()
            output.writerow(r)
            f.flush()
            print(r['seed'],r['seconds'],r['guest_verified'],r['weak_proved'],
                  r['before_next'],r['scheduled'],flush=True)


if __name__=='__main__':
    main()
