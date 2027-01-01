#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original CSV data CC BY 4.0.
"""Bounded visits and finite delegations on the existing slotted border grids."""
import argparse
from collections import Counter
from math import isqrt
from pathlib import Path
import random

import loracell_region_scale as base

HOUR = 360       # ten-second beats
CLOCK = 12       # one request/answer round trip
PLANS = {
    "home": (0, False), "offer": (0, False), "cold15": (90, False),
    "warm15": (90, True), "warm30": (180, True), "warm60": (360, True)
}


def edge_slots(path, edges, pairs):
    return tuple(edges[x, y] // pairs for x, y in zip(path, path[1:]))


def hop(now, slot, cycle, rng, counts, tag, until):
    """A lost hop waits for the next appointment. Never continue beyond expiry."""
    while now < until:
        if slot is not None:
            now += (slot-now) % cycle
        if now >= until:
            break
        counts[tag] += 1
        now += 1
        if rng.random() >= .03:
            return now
    return None


def exchange(now, slots, cycle, rng, counts, tag, until, feeder=True):
    seq = (None,)+slots if feeder else slots
    for slot in seq+seq[::-1]:
        now = hop(now, slot, cycle, rng, counts, tag, until)
        if now is None:
            return None
    return now


def contact(now, uplink, rng, counts, until, quick=False, down=.06):
    # Offer/proof may share one SR access wave. Retrying the proof needs another.
    if quick and rng.random() >= .10:
        counts["access"] += 1
        return now
    if quick:
        counts["access"] += 1
    while now < until:
        now += 1
        counts["access"] += 1
        if rng.random() >= (.10 if uplink else down):
            return now
    return None


def admission(now, end, cycle, slots, early, randoms, c):
    """Time to activate. Timeout or missing the departure counts as a failed visit."""
    t = contact(now, True, randoms[0], c, end)
    if t is None:
        return None
    t = exchange(t, () if early else slots, cycle, randoms[1], c, "setup", min(end, t+CLOCK))
    if t is None:
        return None
    t = contact(t, False, randoms[2], c, end)
    if t is None:
        return None
    t = contact(t, True, randoms[3], c, end, quick=True)
    if t is None:
        return None
    t = exchange(t, slots, cycle, randoms[4], c, "setup", min(end, t+CLOCK))
    if t is None:
        return None
    return contact(t, False, randoms[5], c, end, down=.05)


def lease_windows(plan, slots, cycle, token, c):
    """Single exclusive, preassigned authority. Late renewal cannot extend expiry.
    Refreshes use separately budgeted management turns in this isolated screen.
    """
    duration, prebook = PLANS[plan]
    if not duration:
        return [(0, HOUR)]
    windows = []
    for k, start in enumerate(range(0, HOUR, duration)):
        issue = start-30 if prebook else start
        rng = random.Random(token+10000+k)
        # One management request and answer per fixed period, with a 5 min timeout.
        c["grants"] += 1
        done = exchange(issue, slots, cycle, rng, c, "lease", issue+30, feeder=False)
        if done is not None:
            c["granted"] += 1
            begin = max(start, done)
            # Renewal by the same sponsor needs no new move when authority never lapses.
            if windows and windows[-1][1] == begin:
                begin = windows.pop()[0]
            windows.append((begin, start+duration))
    return windows


def trips(size, samples, seeds):
    edges = base.topology("grid", size)
    paths = base.paths(size, edges)
    side = isqrt(size)
    for seed in seeds:
        draw = random.Random(seed)
        traces = []
        for _ in range(samples):
            anchor = draw.randrange(1, side-1)*side + draw.randrange(1, side-1)
            district = [anchor+dy*side+dx for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
            home = draw.choice([i for i in range(size) if i not in district])
            stop = draw.choice(district)
            stops = [stop]
            for i in range(29):
                stop = draw.choice([j for j in district if (stop, j) in edges])
                stops.append(stop)
            traces.append((anchor, home, stops, draw.getrandbits(48)))
        for pairs in (2, 4):
            cycle = 4//pairs
            for span in (12, 30):
                for plan in PLANS:
                    c = Counter()
                    for anchor, home, stops, token in traces:
                        h = edge_slots(paths[anchor, home], edges, pairs)
                        windows = lease_windows(plan, h, cycle, token, c)
                        who = anchor if PLANS[plan][0] else home
                        for i, start in enumerate(range(0, HOUR, span)):
                            c["visits"] += 1
                            stop = stops[i]
                            path = paths[stop, who] if stop != who else (stop,)
                            slots = edge_slots(path, edges, pairs)
                            end = start+span
                            # No silent fallback on failed preauthorization. A late
                            # grant may be used legally for the remainder of this stop.
                            window = next(((a,b) for a,b in windows if b > start and a < end), None)
                            if window is None:
                                c["no_lease"] += 1
                                continue
                            a, b = window
                            rngs = [random.Random(token+10*i+k) for k in range(6)]
                            done = admission(max(a, start), min(b, end), cycle, slots,
                                             plan != "home", rngs, c)
                            if done is None or done >= min(b, end):
                                c["too_late"] += 1
                            else:
                                c["active"] += 1
                                c["usable"] += min(b, end)-done
                                c["within60"] += done-start <= 6
                    assert c["visits"] == c["active"]+c["too_late"]+c["no_lease"]
                    yield dict(seed=seed, regions=size, pairs=pairs, dwell_s=span*10, plan=plan,
                               trips=samples, total_beats=HOUR*samples,
                               **{k:c[k] for k in ("visits", "active", "usable", "no_lease", "too_late",
                                                    "within60", "grants", "granted", "setup", "lease", "access")})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--trips", type=int, default=32, help="hour-long trips per seed per grid")
    p.add_argument("--seeds", type=int, default=16)
    args = p.parse_args()
    if min(args.trips, args.seeds) < 1 or not __debug__:
        p.error("Use positive counts with assertions enabled")
    base.save(args.output, (r for n in (16, 64, 256)
                            for r in trips(n, args.trips, range(73000, 73000+args.seeds))))


if __name__ == "__main__":
    main()
