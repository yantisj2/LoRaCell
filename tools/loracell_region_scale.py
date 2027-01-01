#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original CSV data CC BY 4.0.
"""Quiet regional route, mobility and control-queue sensitivities. Offline only."""
import loracell_private as private
import argparse
from collections import Counter, defaultdict, deque
import csv
from math import ceil, isqrt
from pathlib import Path
import random
from tempfile import TemporaryDirectory

import loracell_interregion as ir
import loracell_peering_entry as entry
import loracell_r2 as r2

LICENSE = "CC BY 4.0, Jonathan Yantis"
BEAT = 10
SINGLE_US = ir.parcel(48)[1]
TURN_US = ir.parcel(48, 48, 48, 48)[1] + 30_000
assert TURN_US - 30_000 <= 400_000


def percentile(data, p=95):
    return sorted(data)[ceil(len(data) * p / 100) - 1] if data else ""


def public_region(index):
    # Graph indices are dense. Managed wire IDs skip the private region.
    return index + int(index >= private.PRIVATE_REGION)


def topology(shape, size):
    """One border per region. Equal colors are pairwise disjoint radio appointments."""
    side = isqrt(size-1)+1
    if size not in (4, 16, 64, 255) or shape not in ("ring", "tree", "grid"):
        raise ValueError("Unknown geometry")
    edges = {}
    colors = [set() for _ in range(size)]
    for i in range(size):
        if shape == "ring":
            links = [((i+1) % size, 2 if size%2 and i==size-1 else i % 2)]
        elif shape == "grid":
            y, x = divmod(i, side)
            links = []
            if x+1 < side and i+1<size:
                links.append((i+1, x % 2))
            if i+side<size:
                links.append((i+side, 2+y % 2))
        else:
            links = []
            for j in range(3*i+1, min(3*i+4, size)):
                color = next(c for c in range(4) if c not in colors[i])
                colors[i].add(color)
                links.append((j, color))
        for j, color in links:
            colors[i].add(color)
            colors[j].add(color)
            edges[i, j] = edges[j, i] = color
    assert all(len(colors[i]) == sum(x == i for x, _ in edges) for i in range(size))
    dense = {color: i for i, color in enumerate(sorted(set(edges.values())))}
    return {pair: dense[color] for pair, color in edges.items()}


def paths(size, edges, cut=(), transit=True):
    """Explicit bidirectional grants. Never infer a default for a missing region."""
    adj = [[] for _ in range(size)]
    for x, y in sorted(edges):
        if tuple(sorted((x, y))) != cut:
            adj[x].append(y)
    routes = {}
    for start in range(size):
        queue = deque([(start,)])
        seen = {start}
        while queue:
            route = queue.popleft()
            for v in adj[route[-1]]:
                if v not in seen:
                    seen.add(v)
                    new = route+(v,)
                    routes[start, v] = new
                    if transit:
                        queue.append(new)
    return routes


def route_audit(size, edges):
    primary = paths(size, edges)
    hops = Counter(tuple(sorted(edge)) for p in primary.values() for edge in zip(p, p[1:]))
    cut = min(hops, key=lambda e: (-hops[e], e))
    alt = paths(size, edges, cut)
    affected = [k for k, p in primary.items() if set(cut) <= set(p)
                and abs(p.index(cut[0])-p.index(cut[1])) == 1]
    assert len(affected) == hops[cut] and len(primary) == size*(size-1)
    # Test the actual lookup helper at both ends of every failed-path appointment.
    # Retain explicit alternate next hops for this particular failure only.
    neighbors = defaultdict(set)
    for a, b in edges:
        if tuple(sorted((a, b))) != cut:
            neighbors[a].add(b)
    for (u, v), p in primary.items():
        live = neighbors[u]
        selected = alt.get((u, v))
        choices = (p[1],) + ((selected[1],) if selected else ())
        allowed = {selected[1]} if selected else set()
        hop = private.lookup(ir.Domain(public_region(u), 0), ir.Domain(public_region(v), 0), border=True,
                        defaults=(), networks={}, regions={public_region(v): choices},
                        live=live, allowed=allowed)
        assert hop == (selected[1] if selected else None)
        if hop is not None and hop != v:
            assert len(alt[hop, v]) == len(selected)-1
    stats = dict(pairs=len(primary), direct=len(edges), p95_hops=percentile(
        [len(p)-1 for p in primary.values()]), diameter=max(map(len, primary.values()))-1,
        cut="-".join(map(str, cut)), affected=len(affected), partitioned=len(primary)-len(alt),
        restored=sum(k in alt for k in affected))
    return primary, {k: alt[k] for k in affected if k in alt}, stats


def visit(phases, cycle, start, rng, access=None):
    """Isolated, one-hop-per-beat sensitivity. No queue, interference or setup flood.
    Follow the whole setup even beyond the timer, to expose the required overlap.
    """
    now = start
    air = 0
    longest = 0

    def attempt(baseline, phase=None):
        nonlocal now, air
        while True:
            loss = baseline
            if phase is not None:
                if phase >= 0:
                    now += (phase-now) % cycle
                air += SINGLE_US
            elif access is not None:
                loss = access((now-start)*BEAT, loss)
            now += 1
            if rng.random() >= loss:
                return

    # One scheduled feeder joins the new SR to its border. Home is on the far border.
    # A negative phase is a dedicated feeder that runs every beat.
    for uplink_loss, downlink_loss in ((.10, .06), (.10, .05)):
        attempt(uplink_loss)
        begin = now
        attempt(.03, -1)
        for color in phases:
            attempt(.03, color)
        for color in reversed(phases):
            attempt(.03, color)
        attempt(.03, -1)
        longest = max(longest, now-begin)
        attempt(downlink_loss)
    return (now-start)*BEAT, longest*BEAT, air


def fading_trace(seed):
    """DaRe §5.3 car fit. The shared access state advances even between contacts."""
    rng = random.Random(seed)
    bad = rng.random() < .25/.46
    phase = rng.random()*15
    step = 0

    def loss(seconds, baseline):
        nonlocal step, bad
        while (step+1)*15 <= seconds+phase:
            step += 1
            if rng.random() < (.21 if bad else .25):
                bad = not bad
        return .85 if bad else 0

    return loss


def exposure(trials, seeds):
    """One border hop with a pair every beat. Replace mobile losses only."""
    for seed in seeds:
        for mode in ("base", "asymmetric", "independent", "burst"):
            times = []
            for i in range(trials):
                token = (seed << 32) + i
                access = None
                if mode == "asymmetric":
                    # Only the offer and activation are downlinks in this sensitivity.
                    access = lambda t, p: .30 if p < .10 else p
                elif mode == "independent":
                    access = lambda t, p: .85*.25/.46
                elif mode == "burst":
                    access = fading_trace(token ^ 0x51AD)
                times.append(visit([0], 1, 0, random.Random(token), access)[0])
            yield dict(seed=seed, model=mode, trials=len(times), median=percentile(times, 50),
                       p95=percentile(times), p99=percentile(times, 99),
                       **{f"within{t}": sum(x <= t for x in times) for t in (120, 180, 300, 600)})


def mobility(shape, size, trials, seeds):
    edges = topology(shape, size)
    healthy, repaired, stats = route_audit(size, edges)
    slots = 1+max(edges.values())
    for state, routes in (("up", healthy), ("repaired-only", repaired)):
        if not routes:
            continue
        options = list(routes.values())
        for seed in seeds:
            draw = random.Random(seed)
            trace = [(draw.choice(options), draw.randrange(slots), draw.getrandbits(48))
                     for _ in range(trials)]
            for turns in (1, 2, 4):
                if turns > slots:
                    continue
                delays = []
                c = Counter()
                for route, start, token in trace:
                    phases = [edges[a, b]//turns for a, b in zip(route, route[1:])]
                    delay, rtt, air = visit(phases, ceil(slots/turns), start, random.Random(token))
                    delays.append(delay)
                    c["us"] += air
                    c["within180"] += delay <= 180
                    c["within300"] += delay <= 300
                    c["timer"] += rtt > 120
                    c["timely"] += delay <= 300 and rtt <= 120
                    for k in (1, 2, 3, 4):
                        if len(phases) <= k:
                            c[f"admit{k}"] += 1
                            c[f"safe{k}"] += delay <= 300 and rtt <= 120
                yield dict(shape=shape, regions=size, state=state, seed=seed, **stats,
                           pairs_per_beat=turns, reserved_us=2*turns*TURN_US, trials=trials,
                           median=percentile(delays, 50), p95=percentile(delays), p99=percentile(delays, 99),
                           **{k: c[k] for k in ("within180", "within300", "timer", "timely", "us")},
                           **{f"{name}{k}": c[f"{name}{k}"] for k in range(1, 5)
                              for name in ("admit", "safe")})


def namespace():
    """Walk every remote network ID with the same client number. No provisioning traffic."""
    home = ir.Domain(0, 0)
    for regions, networks in ((4, 16), (16, 64), (64, 256), (255, 512)):
        local = {n: (n % 4,) for n in range(1, networks)}
        remote = {public_region(r): (4+r % 4,) for r in range(1, regions)}
        count = 0
        for r in range(regions):
            for n in range(networks):
                domain = ir.Domain(public_region(r), n)
                if domain == home:
                    continue
                client = ir.Client(domain, 1207)
                kind, wire = ir.encode(client, home)
                assert ir.decode(kind, wire, home) == client
                hop = private.lookup(home, domain, border=True, defaults=(), networks=local,
                                regions=remote, live=range(8), allowed=range(8))
                assert hop == (4+r%4 if r else n%4)
                count += 1
        assert count == networks*regions-1
        rows = len(local)+len(remote)
        yield dict(regions=regions, networks=networks, destinations=count, route_rows=rows,
                   hierarchy_bytes=rows*(ir.ROUTE+ir.POLICY), flat_bytes=count*(ir.ROUTE+ir.POLICY))


def pressure(lib, policy, prefixes, every, seed):
    """One outbound neighbor queue, 1 h plus drain. No lost records hidden by retries."""
    q, b = r2.Queue(), r2.Batch()
    lib.lc_init(q)
    c = Counter()
    random_loss = random.Random(seed)
    records = {}
    retry = []
    delays = []

    def put(kind, urgent):
        token = len(records)
        c[kind] += 1
        records[token] = (kind, tick)
        r = r2.Record(ready=tick, expires=tick+12, kind=r2.tr.DATA, token=token)
        if lib.lc_put(q, r, int(urgent)) < 0:
            c[kind+"_drop"] += 1

    for tick in range(384):
        good = random_loss.random() >= .03
        if tick < 360:
            # Compared on unchanged probe clocks. Deltas test one real edit per 5 min.
            if policy in ("refresh", "priority", "bounded"):
                for _ in range(tick % 30, prefixes, 30):
                    # Never let soft periodic refreshes fill the queue. This
                    # shedding rule cannot be used for withdrawals or critical changes.
                    if policy == "bounded" and q.used >= 8:
                        c["suppressed"] += 1
                    else:
                        put("update", False)
            elif policy == "delta" and tick % 30 == 0:
                put("update", False)
            elif policy in ("cold", "paced"):
                n = prefixes if policy == "cold" and tick == 0 else 0
                if policy == "paced" and tick % every == 0:
                    n = min(3, prefixes-c["update"])
                for _ in range(n):
                    put("update", False)
            if tick % 6 == 0:
                put("probe", policy in ("priority", "bounded", "paced", "delta"))
        if tick % every:
            continue
        fresh = []
        for key in retry:
            name, ready = records[key]
            if tick-ready >= 12:
                c[name+"_expired"] += 1
            else:
                fresh.append(key)
        retry = fresh
        if not retry:
            lib.lc_pack(q, tick, tick, False, b)
            for i in b.expired[:b.discarded]:
                c[records[q.records[i].token][0]+"_expired"] += 1
            retry = [q.records[i].token for i in b.taken[:b.n]]
            assert b.bytes == 24 + len(retry)*48
        if retry:
            c["us"] += ir.parcel(*([48]*len(retry)))[1]
            if good:
                for key in retry:
                    name, ready = records[key]
                    assert tick-ready < 12
                    c[name+"_landed"] += 1
                    if name == "probe":
                        delays.append(10*(tick-ready+1))
                    else:
                        c["last_update"] = 10*(tick+1)
                retry = []
    assert not q.used and not retry
    for k in ("update", "probe"):
        assert c[k] == sum(c[k+s] for s in ("_drop", "_expired", "_landed"))
    if policy in ("refresh", "priority", "bounded"):
        assert c["update"] + c["suppressed"] == 12*prefixes
    fields = ("suppressed update update_drop update_expired update_landed last_update probe probe_drop "
              "probe_expired probe_landed us").split()
    backlog = prefixes-c["update"] if policy == "paced" else 0
    return dict(policy=policy, prefixes=prefixes, every=every, seed=seed, peak=q.peak, backlog=backlog,
                **{k: c[k] for k in fields}, p95=percentile(delays), within30=sum(x<=30 for x in delays))


def arrival_study(seeds):
    """Existing direct admission test. Independent cells do not share an RF calendar here."""
    for active in (1, 2, 4, 8):
        for arrivals, seats in ((2, 2), (8, 2), (8, 8), (24, 16)):
            for seed in seeds:
                c, delays = entry.trial(seed, arrivals, active, seats, "healthy",
                                        initial=1 if arrivals <= 2 else 8)
                yield dict(active=active, arrivals=arrivals, seats=seats, seed=seed,
                           admitted=c["admitted"], pending=c["pending"], timeouts=c["timeouts"],
                           in180=sum(t <= 180 for t in delays), in300=sum(t <= 300 for t in delays),
                           p95=percentile(delays), requests=c["requests"], collisions=c["collided"])


def save(path, rows):
    with path.open("x", newline="") as out:
        for i, row in enumerate(rows):
            if not i:
                writer = csv.DictWriter(out, fieldnames=[*row, "license"])
                writer.writeheader()
            writer.writerow(dict(row, license=LICENSE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--samples", type=int, default=512, help="isolated moves per geometry per seed")
    parser.add_argument("--seeds", type=int, default=16, help="number of consecutive seeds from 72000")
    args = parser.parse_args()
    if not __debug__ or min(args.samples, args.seeds) < 1:
        parser.error("Use assertions and positive sample counts")
    args.out.mkdir(parents=True, exist_ok=False)
    seeds = range(72000, 72000+args.seeds)
    save(args.out/"prefixes.csv", namespace())
    save(args.out/"entry.csv", arrival_study(seeds))
    save(args.out/"exposure.csv", exposure(args.samples, seeds))
    with TemporaryDirectory() as tmp:
        lib = r2.library(r2.build(tmp))
        save(args.out/"queue.csv", (pressure(lib, policy, n, every, seed)
             for seed in seeds for every in (1, 2, 4) for n in (16, 32, 64, 96, 128, 256, 511)
             for policy in ("refresh", "priority", "bounded", "delta", "cold", "paced")))
    save(args.out/"routes.csv", (row for size in (4, 16, 64, 255)
         for shape in ("ring", "grid", "tree")
         for row in mobility(shape, size, args.samples, seeds)))


if __name__ == "__main__":
    main()
