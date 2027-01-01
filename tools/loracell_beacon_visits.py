# Copyright (c) 2026 Jonathan Yantis. MIT. Original tables CC BY 4.0.
"""Per-site public discovery budgets. No device access or change to the service calendar."""
from collections import Counter
from random import Random
import argparse
import csv
import sys

import loracell_site_beacons as air

HOUR = 3600 * air.SECOND
WINDOW = air.CLOSE - air.OPEN
# Each tuple is (beats per block, blocks per reserved listening visit).
# The radio chooses one TX per block. Scheduled RX uses a different position.
POLICIES = {'announce': (12, 6), 'balanced': (20, 1), 'quiet': (24, 1)}


def budget(profile):
    beats, rx_every = POLICIES[profile]
    tx = HOUR // (beats * air.BEAT)
    rx = tx // rx_every
    return dict(tx_h=tx, rx_h=rx, reserved_s_h=(tx + rx) * WINDOW / air.SECOND,
                rf_s_h=tx * air.AIR / air.SECOND)


def trial(seed, sites, profile, stride, loss=.05, *, heard=None):
    """One hour from a random phase. Site zero listens during scheduled RX only.

    For comparison a new, receive-only installer listens to all opportunities.
    Both observers face the same senders and the same per-window erasures.
    """
    beats, rx_every = POLICIES[profile]
    if sites < 2 or stride < 1 or beats % stride or beats // stride < 2 or not 0 <= loss <= 1:
        raise ValueError('invalid public calendar')
    count = beats // stride
    clock = Random(seed)
    start = clock.randrange(HOUR)
    draws = Random(seed + 1_000_000)
    noise = Random(seed + 2_000_000)
    listen = Random(seed + 3_000_000)
    pending = listen.randrange(rx_every)
    client = target = None
    neighbor, survey = {}, {}
    first = start // (air.BEAT * beats)
    for block in range(first, first + HOUR // (air.BEAT * beats) + 1):
        # Per-site random choices change each block. No shared secret required.
        slots = [draws.randrange(count) for _ in range(sites)]
        used = Counter(slots)
        rx = (slots[0] + 1 + listen.randrange(count-1)) % count if block % rx_every == pending else -1
        for pos in range(count):
            common, tower, mobile = noise.random(), noise.random(), noise.random()
            at = (block * beats + pos * stride) * air.BEAT + air.LAUNCH - start
            end = at + air.AIR
            if at < 0 or end > HOUR or common < loss or used[pos] != 1:
                continue
            src = slots.index(pos)
            if tower >= .10:
                survey.setdefault(src, end)
                if pos == rx:
                    # By construction site zero never transmits while receiving.
                    assert src != 0
                    neighbor.setdefault(src, end)
            if mobile >= .10 and at >= air.SWITCH:
                if heard is not None:
                    heard.setdefault(src, end)
                client = client or end
                if src == sites-1:
                    target = target or end
    return (client, target, [neighbor.get(i) for i in range(1, sites)],
            [survey.get(i) for i in range(sites)])


def hits(samples, seconds):
    return sum(t is not None and t <= seconds * air.SECOND for t in samples)


def rows(runs):
    for sites in (4, 8, 16):
        for name, (beats, _) in POLICIES.items():
            # Compare three public grids for each budget. Never hold all sites
            # quiet at unused candidate positions.
            for stride in (1, 2, 4):
                if beats % stride:
                    continue
                any_site, target, neighbor, survey = [], [], [], []
                for seed in range(air.SEED, air.SEED + runs):
                    any_t, specific, samples, seen = trial(seed, sites, name, stride)
                    any_site.append(any_t)
                    target.append(specific)
                    neighbor.extend(samples)
                    survey.extend(seen)
                yield dict(sites=sites, mode=name, every_beats=stride, **budget(name),
                           runs=runs, any60=hits(any_site,60), any300=hits(any_site,300),
                           target300=hits(target,300), neighbors=len(neighbor),
                           neighbor900=hits(neighbor,900), neighbor3600=hits(neighbor,3600),
                           survey300=hits(survey,300), survey_n=len(survey))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=1024)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('expected a positive run count')
    studies = rows(args.runs)
    first = next(studies)
    writer = csv.DictWriter(sys.stdout, fieldnames=first)
    writer.writeheader()
    writer.writerow(first)
    writer.writerows(studies)
