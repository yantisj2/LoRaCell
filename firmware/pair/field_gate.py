#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Offline, single-client diagnostic watch scorecard. Never certifies field service."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import carrier
import diagnostics as d
from loracell_config import require


def load(folder, target, client):
    doc = json.loads((folder / 'tower.json').read_bytes())
    replay = d.replay(doc, target)
    require(replay['transport'] in ('QKA','QFA'), 'Expected a field watch')
    if doc['origin'] == 'bench':
        require(all(type(t) is int and t > 0 for t, _ in doc['events']),
                'Bench watch lacks capture timestamps')
    if 'local_client' in doc:
        require(doc['local_client']['label'] == client, 'Different local client')
    return doc, replay


def offsets(plan, pulses, commands):
    by_sf, by_slot = defaultdict(list), defaultdict(list)
    outside, missing = [], []
    for n, fired in commands:
        at, sf, _, _, _, air, _ = carrier.layout(n, plan['order'], plan['pattern'])
        if not carrier.uplink(n, plan['pattern']):
            at += air + 30000
        sec, us = divmod(at, carrier.SECOND)
        width = (pulses[sec+1] - pulses[sec]) & 0xffffffff
        if not 15992000 <= width <= 16008000:
            missing.append(n)
            continue
        elapsed = (fired - pulses[sec]) & 0xffffffff
        error = elapsed * 1e9 / width - us * 1000
        by_sf[sf].append(error)
        by_slot[n % 30].append(error)
        if abs(error) > 5000:
            outside.append(dict(seq=n, signed_us=error/1000))

    def stats(groups):
        return {k: dict(signed_us=carrier.distribution([v/1000 for v in values]),
                        **carrier.summarize(values)) for k, values in groups.items()}

    return dict(commands=len(commands), by_sf=stats(by_sf), by_slot=stats(by_slot),
                outside_5us=outside, unscored_sequences=missing)


def witness_score(path, doc, target, plan, tower):
    # The operator label was appended after capture. load() checked its outer digest.
    raw = {k: v for k, v in doc.items() if k not in ('local_client', 'sha256')}
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    verified = d.verify(dict(raw, sha256=d.digest(raw)), target, path)
    require(verified['complete'], 'Incomplete USB witness')
    pulses, commands, failed = {}, [], []
    by_slot = [0] * 29
    for line in path.read_text().splitlines():
        _, side, msg = json.loads(line)
        if side != 'T' or not msg.startswith(('P ', 'L ')):
            continue
        tag, _, seq, *fields = msg.split()
        n, row = int(seq), list(map(int, fields))
        if tag == 'P':
            pulses[n] = row[0]
            continue
        up = carrier.uplink(n, plan['pattern'])
        h = tower['L', n]
        tx, rx = (row, h) if up else (h, row)
        require(tx[5] <= rx[5] <= rx[4] <= tx[4] and
                all(not flag or irq == expected for flag, irq, expected in
                    ((tx[4], tx[6], 1), (rx[4], rx[6], 2),
                     (rx[5], rx[7], 1), (tx[5], tx[7], 2))),
                'Inconsistent USB turn')
        if row[4 if up else 5]:
            commands.append((n, row[11]))
        if tx[5]:
            by_slot[n % 30 - 1] += 1
        else:
            reason = ('unsent' if not tx[4] else 'data missed' if not rx[4]
                      else 'receipt unsent' if not rx[5] else 'receipt missed')
            failed.append(dict(seq=n, reason=reason, sf=row[0], slot=n % 30))
    require(sum(by_slot) == verified['counts']['confirmed'], 'USB counts disagree')
    require(checksum == hashlib.sha256(path.read_bytes()).hexdigest(), 'Witness changed')
    return dict(sha256=checksum, by_slot=by_slot, failed=failed, counts=verified['counts'],
                tc_compare=offsets(plan, pulses, commands), pps=verified['pps'],
                unscored_pps=verified['unscored_pps'])


def threshold(confirmed, planned):
    return confirmed * 1000 > planned * 999


def score(folder, target, *, calendar, client, placement, issuer, following=None):
    require(all(x.strip() for x in (client, placement, issuer)), 'Missing operator labels')
    doc, result = load(folder, target, client)
    p, h, _ = d.events(doc, target)
    require(p.get('pattern') == calendar and calendar in carrier.PATTERNS,
            'Watch calendar mismatch')
    tower = result['tower']
    planned = tower['planned']
    require(tower['logged'] == planned, 'Missing tower turns')
    observed = result['reported_turns']
    gaps = []
    missing_reports = [w['beat'] for w in result['rows'] if w['status'] != 'observed']
    if missing_reports:
        gaps.append('missing client reports')
    closure = None
    if following:
        next_doc, _ = load(following, target, client)
        closure = d.closed_watch(doc, next_doc, target)
        closure['sha256'] = next_doc['sha256']
    path = folder / 'witness.jsonl'
    usb = witness_score(path, doc, target, p, h) if path.exists() else None
    if not usb:
        gaps.append('no independent TC PPS witness')
    elif usb['unscored_pps'] or usb['tc_compare']['unscored_sequences']:
        gaps.append('incomplete TC timing coverage')
    if usb and closure:
        require(usb['by_slot'] == closure['by_slot'], 'Closure differs from USB')
    proof = usb or closure
    confirmed = sum(proof['by_slot']) if proof else None
    if not proof:
        gaps.append('no full-watch sender receipt count, final beat uncovered')
    if doc['origin'] == 'virtual':
        gaps.append('virtual fixture')
    failed_slots = {j: p['beats'] - count for j, count in
                    enumerate(proof['by_slot'], 1) if count < p['beats']} if proof else None
    missed = [n for (tag, n), row in h.items() if tag == 'L' and not row[5]]
    return dict(operator=dict(client=client, placement=placement, issuer=issuer),
                origin=doc['origin'], session=p['id'], sha256=doc['sha256'],
                calendar=calendar, client_dbm=p.get('client_dbm'), binding=target,
                scheduled_rf_us=result['calendar']['busy_us'], busy_seconds=10*p['beats'],
                planned=planned, confirmed=confirmed, reported=observed,
                missing_reports=missing_reports,
                watch_above_999_per_1000=threshold(confirmed, planned)
                if proof and doc['origin'] == 'bench' else None,
                failed_by_slot=failed_slots, tower=tower, tower_missing_ul_or_dl_receipt=missed,
                report_exceptions=[dict(beat=w['beat'], **exc) for w in result['rows']
                                   for exc in w.get('exceptions', [])],
                usb=usb, closure=closure, gaps=gaps, field_service_qualified=False,
                timing_qualified=False, half_load_qualified=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('run', type=Path)
    cli.add_argument('--following', type=Path)
    cli.add_argument('--twin', type=Path, required=True)
    cli.add_argument('--manifest', type=Path)
    cli.add_argument('--generation', type=int, default=1)
    cli.add_argument('--plan-version', type=int, default=1)
    cli.add_argument('--calendar', choices=carrier.PATTERNS, required=True)
    for label in ('node', 'client', 'placement', 'issuer'):
        cli.add_argument('--' + label, required=True)
    a = cli.parse_args()
    try:
        target = d.binding(a.twin, a.node, a.generation, a.plan_version)
        d.desired_image(a.twin, target, a.manifest, a.plan_version)
        print(json.dumps(score(a.run, target, calendar=a.calendar, client=a.client,
                               placement=a.placement, issuer=a.issuer, following=a.following),
                         indent=2, allow_nan=False))
    except (AssertionError, ValueError, KeyError, IndexError, TypeError, OSError) as exc:
        cli.error(f'Invalid evidence ({type(exc).__name__}) {exc}')
