#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Reproduce or verify both mobile planning tables, including resident controls."""
import argparse
import csv
from multiprocessing import Pool
from pathlib import Path

import loracell_capacity_ads as ads

h = ads.h
TRAIN = h.SEEDS
HELD = (61330,61342,61343,61353,81502,81503,82603,82604)
ROOT = Path(__file__).resolve().parents[1]/'docs'/'capacity'


def cases(table):
    assert len(TRAIN)==len(HELD)==8 and not set(TRAIN)&set(HELD)
    if table=='highway':
        for s in TRAIN:
            yield from h.cases(s)
        return
    for s in TRAIN:
        yield from ads.cases(s,['signal','load','guard'],ads.INTERVALS,['mixed'],12)
        yield from ads.cases(s,['signal','guard'],[10,20,30,60],['mixed'],16)
        yield from ads.cases(s,['steady'],[10,20,30],['mixed'],16)
    for s in HELD:
        yield from ads.cases(s,['signal','guard'],[10,20],['mixed','express','platoon'],16)
        yield from ads.cases(s,['guard'],[10],['express','platoon'],24)
        yield from ads.cases(s,['paced'],[10],['mixed','express','platoon'],16)
    for s in TRAIN+HELD:
        yield ads.Trial(s,'empty','three',120,cap=16,mode='guard',interval=10)


def identify(row):
    keys = 'seed policy layout speed spacing turns cap convoy penalty'.split()
    fields = [int(row[k]) if k not in ('policy','layout') else row[k] for k in keys]
    fields[7] = bool(fields[7])
    if 'mode' in row:
        return ads.Trial(*fields,int(row['interval']),row['mode'],row['traffic'])
    return h.Case(*fields)


def verify(table,rows):
    required = dict(h.settings(),shapes=18)
    for r in rows:
        for key,value in required.items():
            assert str(r.get(key))==str(value),(table,key,r.get(key),value)
        for done,total in (('guest_proof180','guest_verified'),('guest_verified','guest_delivered'),
                           ('resident_proof180','resident_verified'),('resident_verified','resident_planned'),
                           ('alarms_done','alarms'),('landed','samples'),('g60','heard'),('heard','listeners'),
                           ('down_used','down_slots'),('visitor_peak','cap'),('macro_peak_us','peak_us')):
            assert 0<=int(r[done])<=int(r[total]),(table,done,total)
    keys = [identify(r) for r in rows]
    assert len(keys)==len(set(keys)) and set(keys)==set(cases(table))
    if table=='highway':
        h.check(rows)
    else:
        for group in ('park','empty'):
            ads.check([r for r in rows if r['policy']==group])
    signatures = {}
    for r in rows:
        sig = tuple(r[k] for k in ('resident_trace','resident_planned','listeners','samples','alarms'))
        assert signatures.setdefault(r['seed'],sig)==sig
        assert int(r['macro_done'])<=int(r['macro_alarms'])==16*int(r['macros'])
        assert int(r['dedup_peak'])<=64 and int(r['peak_us'])<=1800*h.S
        assert int(r['guest_planned'])==(0 if r['policy']=='empty' else 576)
        assert int(r['samples'])==14080 and int(r['alarms'])==384
        if table!='highway':
            assert int(r['ads'])*int(r['interval'])==43200
            assert int(r['senders'])==(0 if r['policy']=='empty' else 20)
    print(table,len(keys),'matched runs')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--rerun',choices=['highway','capacity-ads'])
    p.add_argument('--workers',type=int,default=1)
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    for table in ([args.rerun] if args.rerun else ['highway','capacity-ads']):
        path = args.root/(table+'.csv')
        if args.rerun:
            if args.root.resolve()==ROOT.resolve():
                p.error('Supply a fresh local --root for generated results')
            args.root.mkdir(parents=True,exist_ok=True)
            run = h.run if table=='highway' else ads.run
            with path.open('x',newline='') as out, Pool(args.workers) as pool:
                for j,r in enumerate(pool.imap(run,cases(table))):
                    if not j:
                        w = csv.DictWriter(out,fieldnames=r,lineterminator='\n')
                        w.writeheader()
                    w.writerow(r)
                    out.flush()
        with path.open() as source:
            verify(table,list(csv.DictReader(source)))


if __name__=='__main__':
    main()
