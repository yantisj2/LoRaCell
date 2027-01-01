#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original CSV data CC BY 4.0.
"""Synthetic moving groups with finite MR/LR seats and no optimistic late activation."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import random

from loracell_region_scale import save
from qk_cell import rf

LENGTH = {"MR": 3000, "LR": 9000}
SEATS = {"SR": 16, "MR": 8, "LR": 4}
SF = {"SR": 8, "MR": 9, "LR": 10}
PLANS = ("chase", "sticky", "MR", "LR", "split")
# Local contact or direct authenticated feeder to the one delegated authority.
STEPS = (("request", 50, .10), ("check", 72, .03), ("grant", 72, .03),
         ("offer", 64, .06), ("proof", 32, .10), ("commit", 72, .03),
         ("ready", 72, .03), ("activate", 64, .05))
FEEDER = {"check", "grant", "commit", "ready"}


def reachable(site, metres, overlap):
    if site is None:
        return False
    kind, region = site
    if kind == "SR":
        return abs(metres-region*1000) <= 60
    length = LENGTH[kind]
    return region*length <= metres < (region+1+overlap)*length


def zone(kind, metres):
    return kind, int(metres//LENGTH[kind])


@dataclass
class Rider:
    serving: tuple = None
    pending: tuple = None
    seen: tuple = None
    step: int = 0
    start: int = 0
    last_pocket: int = -1


def choose(rider, metres, plan, seats):
    """Do not infer the rider's future position. Compare observed coverage only."""
    pocket = ("SR", int((metres+500)//1000))
    visible = reachable(pocket, metres, 0)
    # A deliberately favorable SR pocket is always at least 6 dB stronger.
    enter = plan == "chase" or (plan == "sticky" and rider.seen == pocket)
    rider.seen = pocket if visible else None
    if rider.pending:
        return None
    if visible and enter and rider.last_pocket != pocket[1]:
        rider.last_pocket = pocket[1]
        return pocket
    if rider.serving:
        kind, _ = rider.serving
        if kind == "SR" or zone(kind, metres) == rider.serving:
            return None
        # Keep the present tier across a boundary where a seat is available.
        order = (kind, "MR" if kind == "LR" else "LR") if plan == "split" else (kind,)
    else:
        order = ("LR", "MR") if plan == "split" else ("LR" if plan == "LR" else "MR",)
    for kind in order:
        dest = zone(kind, metres)
        if seats[dest] < SEATS[kind]:
            return dest
    return False


def run(speed, group, overlap, plan, seed, order='lottery'):
    assert plan in PLANS and group > 0
    assert order in ('rotate', 'lottery')
    rng = random.Random(seed)
    draws = random.Random(seed+50000)
    # One convoy, 300 m spread. Match initial positions and per-beat losses.
    offsets = [rng.random()*300 for _ in range(group)]
    riders = [Rider() for _ in offsets]
    uptime = [0]*group
    seats, used, next_request = Counter(), Counter(), Counter()
    c = Counter()
    for tick in range(360):
        distance = [x+tick*speed*10/3.6 for x in offsets]
        errors = [[rng.random() for _ in STEPS] for _ in riders]
        # Retire all unreachable ownership before offering freed positions.
        for user, rider in enumerate(riders):
            if rider.serving and not reachable(rider.serving, distance[user], overlap):
                seats[rider.serving] -= 1
                rider.serving = None
            if rider.pending and (not reachable(rider.pending, distance[user], overlap)
                                  or tick-rider.start >= 30):
                seats[rider.pending] -= 1
                rider.pending = None
                c["abandoned"] += 1
        work = defaultdict(list)
        # Compare a fixed rotation to independent draws for simultaneous requests.
        # Keep RF draws independent of arbitration. The lottery assumes that
        # preassigned clients can take turns without a random-access collision.
        contenders = [(tick+i) % group for i in range(group)]
        if order == 'lottery':
            draws.shuffle(contenders)
        for u in contenders:
            r = riders[u]
            dest = choose(r, distance[u], plan, seats)
            if dest is False:
                c["no_seat"] += 1
            elif dest:
                if next_request[dest] > tick or seats[dest] >= SEATS[dest[0]]:
                    c["paced"] += 1
                else:
                    seats[dest] += 1
                    next_request[dest] = tick+3
                    r.pending, r.step, r.start = dest, 0, tick
                    c["started"] += 1
                    c["sr_started"] += dest[0] == "SR"
            if r.pending:
                work[r.pending].append(u)
        blocked = set()
        # One exchange leg per site per beat. A local offer can carry a fast proof.
        for target, queue in work.items():
            u = min(queue, key=lambda j: riders[j].start)
            r = riders[u]
            wave = 0
            while True:
                label, size, loss = STEPS[r.step]
                sf = 9 if label in FEEDER else SF[target[0]]
                cost = rf(sf, size)
                assert cost <= 400_000
                wave += cost+30_000
                assert wave <= 500_000
                if label not in FEEDER:
                    blocked.add(u)
                c["tx_us"] += cost
                used[target] += cost+30_000
                if errors[u][r.step] < loss:
                    break
                r.step += 1
                if label == "commit" and r.serving:
                    seats[r.serving] -= 1
                    r.serving = None
                if label == "activate":
                    assert not r.serving
                    r.serving, r.pending = target, None
                    c["activated"] += 1
                    c["sr_activated"] += target[0] == "SR"
                if label != "offer":
                    break
        for i, r in enumerate(riders):
            if r.serving and i not in blocked:
                uptime[i] += 1
                c[r.serving[0]] += 1
        counted = Counter(site for r in riders for site in (r.serving, r.pending) if site)
        assert counted == seats
        for (kind, _), value in seats.items():
            assert 0 <= value <= SEATS[kind]
            c[kind+"_peak"] = max(c[kind+"_peak"], value)
    c["pending"] = sum(bool(r.pending) for r in riders)
    assert c["activated"]+c["pending"]+c["abandoned"] == c["started"]
    return dict(seed=seed, kmh=speed, group=group, overlap=overlap, plan=plan, order=order,
                beats=360*group, usable=sum(uptime), worst=min(uptime), excluded=uptime.count(0),
                peak_service_us=max(used.values(), default=0),
                **{k:c[k] for k in ("started", "activated", "pending", "abandoned", "sr_started",
                                    "sr_activated", "no_seat", "paced", "tx_us",
                                    "SR", "MR", "LR", "SR_peak", "MR_peak", "LR_peak")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    save(args.output, (run(speed, n, overlap, plan, seed, order)
                       for seed in range(75000, 75016) for speed in (30, 80)
                       for n in (1, 4, 8, 12, 16) for overlap in (0, .2) for plan in PLANS
                       for order in ('rotate', 'lottery')))


if __name__ == "__main__":
    main()
