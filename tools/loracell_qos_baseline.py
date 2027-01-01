#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Audit who loses service under the existing source gate. No scheduling changes."""
import argparse
from collections import Counter
import csv
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_access_gate as gate
from loracell_windows import START, END, H, S

FIELDS = ('planned','admitted','delivered','ten','verified','proof60')


def counts(m):
    out = {'local':Counter(),'regional':Counter()}
    for group in m.groups:
        opener = group[0]
        if not START<=opener.born<END:
            continue
        stop = opener.born+H
        # Only the scorer sees both attachments. No targeting oracle for clients.
        local = m.home[opener.sender]==next(iter(opener.targets))
        accepted = opener in m.accepted_at
        c = out['local' if local else 'regional']
        for p in group:
            assert (m.home[p.sender]==next(iter(p.targets)))==local
            received = m.done.get(p.serial,stop) if p in m.generated else stop
            ack = m.receipts.get(p)
            proof = m.done.get(ack.serial,stop) if ack else stop
            if proof<stop:
                assert accepted and received<proof and ack.heard=={p.sender}
            c['planned'] += 1
            c['admitted'] += accepted
            c['delivered'] += received<stop
            c['ten'] += received<stop and received-p.born<=10*S
            c['verified'] += proof<stop
            c['proof60'] += proof<stop and proof-p.born<=60*S
    return out


def trial(ref):
    original = gate.account
    groups = {}
    def observe(m):
        groups.update(counts(m))
        return original(m)
    focus = () if ref['focus']=='all' else tuple(map(int,ref['focus'].split('-')))
    job = ('mixed',ref['level'],ref['graph'],int(ref['seed']),int(ref['interval']),30,6,focus)
    with patch.object(gate,'account',observe):
        result = gate.trial(job)
    assert {k:str(v) for k,v in result.items()}==ref,job
    for key in FIELDS:
        assert sum(c[key] for c in groups.values())==result[key],(job,key)
    meta = {k:ref[k] for k in ('level','graph','seed','interval','focus','hours','trace')}
    return [dict(**meta,scope=scope,**{k:c[k] for k in FIELDS}) for scope,c in groups.items()]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    args = p.parse_args()
    if not __debug__ or args.workers<=0:
        p.error('Use assertions and at least one worker')
    source = Path(__file__).resolve().parents[1]/'docs/capacity/gates.csv'
    with source.open() as stream:
        jobs = [r for r in csv.DictReader(stream) if r['service']=='mixed']
    assert len(jobs)==60
    totals = {}
    offered = {}
    with Pool(args.workers) as pool, args.out.open('x',newline='') as target:
        for j,pair in enumerate(pool.imap(trial,jobs)):
            if not j:
                writer = csv.DictWriter(target,fieldnames=pair[0],lineterminator='\n')
                writer.writeheader()
            for row in pair:
                k = row['seed'],row['graph'],row['scope']
                sig = row['trace'],row['planned']
                assert offered.setdefault(k,sig)==sig
                key = row['focus'],row['interval'],row['scope']
                c = totals.setdefault(key,Counter())
                c.update({k:int(row[k]) for k in (*FIELDS,'hours')})
                writer.writerow(row)
            target.flush()
    assert len(offered)==24 and len(totals)==10
    for key,c in totals.items():
        assert c['hours']==24
        print(*key,*(f'{k}={c[k]}' for k in FIELDS))


if __name__=='__main__':
    main()
