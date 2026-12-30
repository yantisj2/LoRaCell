#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Load-test QK private traffic against unchanged dense sensors and group traffic."""
import argparse
from collections import Counter
import csv
import random
import sys

import qk_beats as b
import qk_conversations as c


def multiply(sim,factor):
    """Repeat the same route mix with independent offsets inside each epoch."""
    rng = random.Random(sim.a.seed+40633)
    posts = [p for batch in sim.traffic.values() for p in batch]
    serial = max(p.serial for p in posts)
    for p in posts:
        if p.topic not in ('local','routed'):
            continue
        for _ in range(int(factor)-1+int(rng.random()<factor-int(factor))):
            at = p.born//b.EPOCH*b.EPOCH+rng.randrange(b.EPOCH)
            serial += 1
            copy = b.Post(at,p.sender,p.topic,p.targets,serial,p.expires+at-p.born)
            sim.traffic[at//b.BEAT].append(copy)
    # Sequence numbers stay contiguous on the replayed timeline.
    if factor!=1:
        for serial,p in enumerate(sorted((p for group in sim.traffic.values() for p in group),
                                        key=lambda p:(p.born,p.serial)),1):
            p.serial = serial


def trial(label,seed,factor):
    sim = c.scenario('dense',label,seed)
    multiply(sim,factor)
    received = {}
    down = sim.receive_down
    def delivery(d,pri,t,*args):
        down(d,pri,t,*args)
        if d.post.topic in ('local','routed') and d.post.heard:
            received.setdefault(d.post.serial,t)
    sim.receive_down = delivery
    r = c.measure(sim)
    pop = Counter()
    start,end = 18*3600*b.SECOND,20*3600*b.SECOND
    for p in sim.posts:
        if p.topic not in ('local','routed'):
            continue
        when = received.get(p.serial)
        role = sim.cells[sim.home[p.sender]]['role']
        for key in ('net',role,p.topic):
            if when and start<=when<end:
                pop[key+'_served'] += 1
            if start<=p.born<end:
                pop[key+'_want'] += 1
                if when:
                    pop[key+'_got'] += 1
                    for limit in (10,60):
                        pop[key+'_in'+str(limit)] += when-p.born<=limit*b.SECOND
    assert len(received)==sum(r['metrics'][k]['delivered'] for k in ('local','routed'))
    return pop,r


def summarize(label,seeds,factor):
    counts = Counter()
    reports = []
    for seed in seeds:
        pop,r = trial(label,seed,factor)
        counts.update(pop)
        reports.append(r)
    t = c.combine('dense',label,reports)
    row = dict(layout=label,factor=factor,seeds=t['seeds'],hours=t['hours'],peak_site_s=t['peak_site_s'])
    for key in ('net','local','routed',*b.ROLES):
        cells = {'SR':6,'LR':6,'MR':12}.get(key,1)
        wanted = counts[key+'_want']
        row[key+'_offered_h'] = round(wanted/len(seeds)/2/cells,2)
        row[key+'_served_h'] = round(counts[key+'_served']/len(seeds)/2/cells,2)
        row[key+'_within10_pct'] = b.pct(counts[key+'_in10'],wanted)
        row[key+'_within60_pct'] = b.pct(counts[key+'_in60'],wanted)
        row[key+'_pct'] = b.pct(counts[key+'_got'],wanted)
        row[key+'_wanted'] = wanted
        row[key+'_delivered'] = counts[key+'_got']
    for key in ('sensor_pct','weak_sensor_pct','regional_pct','weak_private_pct','source_overflow',
                'relay_reading_drop','sensor_overwritten','venue_within_10','venue_pct'):
        row[key] = t[key]
    row['relay_chat_drop'] = sum(r['counts'].get('relay_chat_drop',0) for r in reports)
    row['license'] = t['license']
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',nargs='+',choices=tuple(c.CASES),default=['forward','double'])
    p.add_argument('--seeds',type=int,nargs='+',default=c.sweep.SEEDS)
    p.add_argument('--factors',type=float,nargs='+',default=[1,1.25,1.5,2,3])
    a = p.parse_args()
    if any(not 1<=f<=10 for f in a.factors):
        p.error('use a private traffic multiplier between 1 and 10')
    writer = None
    for label in a.cases:
        for factor in a.factors:
            row = summarize(label,a.seeds,factor)
            if not writer:
                writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()


if __name__=='__main__':
    main()
