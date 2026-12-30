#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated CSV data CC BY 4.0.
"""Validate and pool one complete matched peering sweep, preserving denominators."""
from collections import defaultdict
import csv
from itertools import product
from pathlib import Path
import sys
from loracell_peering import GRAPHS, SEEDS, POLICIES, FIELDS, SITES


def report(rows):
    if not __debug__:
        raise RuntimeError('Assertions required')
    groups=defaultdict(list)
    traces={}
    paired={}
    pending=set(product(SEEDS,GRAPHS,(24,28),POLICIES))
    for item in rows:
        r={k:v if k in ('policy','graph','load','trace','license') else int(v) for k,v in item.items()}
        q,g,n,s=(r[k] for k in ('policy','graph','radios','seed'))
        assert (s,g,n,q) in pending
        pending.remove((s,g,n,q))
        policy=POLICIES[q]
        assert r['hours']==2 and r['load']=='plus'
        assert r['applicants']==16*len(SITES) and r['admitted']==policy.seats*len(SITES)
        assert r['native_samples']==16640 and r['remote_samples']==policy.sensors*len(SITES)*40
        assert r['guest_planned']==r['admitted']*policy.dialogs*12
        assert r['alarms_done']<=r['alarms']==384 and r['peak_ms']<=1800000
        assert r['heard']<=r['listeners'] and r['received']<=r['subscribers']
        assert r['native_landed']<=r['native_samples'] and r['remote_landed']<=r['remote_samples']
        assert r['arrived']<=r['branches']==r['imports']*len(SITES)
        assert policy.groups or not r['imports']
        assert r['admitted'] or not r['crossed']
        assert r['border_ms']<=r['backhaul_ms']<=r['tower_ms']
        assert len(r['trace'])==64
        signature=(r['trace'],r['resident_planned'],r['listeners'])
        assert traces.setdefault(s,signature)==signature
        if policy.groups:
            assert paired.setdefault(s,r['imports'])==r['imports']
        for tag in ('guest','resident'):
            def value(k):
                return r[tag+'_'+k]
            assert value('10')<=value('60')<=value('delivered')<=value('sent')<=value('planned')
            assert 6*value('complete')<=value('verified')<=value('delivered')
        groups[n,q,g].append(r)
        groups[n,q,'all'].append(r)
    assert not pending, 'Missing %d trials'%len(pending)
    for (n,q,g),trials in sorted(groups.items()):
        total={k:sum(r[k] for r in trials) for k in FIELDS if k!='peak_ms'}
        assert total['resident_planned']==135096*(3 if g=='all' else 1)
        def passes(tag):
            if not total[tag+'_planned']:
                return ''
            return sum(100*r[tag+'_verified']>=99*r[tag+'_planned'] for r in trials)
        yield dict(radios=n,policy=q,graph=g,trials=len(trials),scored_hours=2*len(trials),
                   radio_hours=4*len(trials),admitted_per_run=trials[0]['admitted'],
                   resident_passes=passes('resident'),guest_passes=passes('guest'),
                   joint_passes=sum(all(100*r[k+'_verified']>=99*r[k+'_planned']
                                        for k in ('resident','guest')) for r in trials)
                                if total['guest_planned'] else '',
                   **total,peak_ms=max(r['peak_ms'] for r in trials),
                   license='CC BY 4.0, Jonathan Yantis')


if __name__=='__main__':
    path=Path(__file__).resolve().parents[1]/'docs/loracell-peering-seeds.csv'
    with path.open() as f:
        rows=list(report(csv.DictReader(f)))
    out=csv.DictWriter(sys.stdout,fieldnames=list(rows[0]),lineterminator='\n')
    out.writeheader()
    out.writerows(rows)
