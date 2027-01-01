#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Generated tables CC BY 4.0.
"""Replay existing legacy traffic while extending a private network over LoRa."""

import argparse
import csv
from dataclasses import replace
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import loracell_compat_primary as primary
import loracell_members as members
import loracell_pure as pure
from loracell_region1 import Case, Mesh, host
from tempfile import TemporaryDirectory
from loracell_pure import base, job as hub_trial, rollup
from loracell_compat_primary import SERVICE, PRESETS, SEEDS, BOARDS

ORDINARY = primary.offers
TRUNK = primary.backbone
assert SERVICE == 5 * base.S


def pairs(left, right, same_zone=False, *, net=None):
    """After admission, only active owners can forward a raw legacy service."""
    net = net or SimpleNamespace(home="1.7", root="A", parent={"B": "A"})
    nodes = [
        members.Member(
            i,
            site,
            net.home,
            protocol,
            *members.profiles()[protocol],
            1,
            "A" if same_zone else site,
            True,
            True,
        )
        for i, (site, protocol) in enumerate(zip("AB", (left, right)), start=1)
    ]
    return {k: members.membership(nodes, net, k)["active"] for k in PRESETS}


def write(path, rows):
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def run_hubs(pool, loads, seeds, out):
    jobs = list(product(["edges"], [3], PRESETS.values(), ["parallel", "wide", "splitwide"], loads, seeds))
    rows = pool.map(hub_trial, jobs)
    write(out / "hub.csv", rows)
    write(out / "hub-summary.csv", list(rollup(rows)))


def branches(boards, leaves, start, stop, late=True):
    """A mixed board yields two trunk turns. Move one, never add airtime."""
    up = SERVICE // 6
    down = (5 * SERVICE // 6 if late else up) + 410000
    for s in TRUNK(2, boards, start, stop):
        offset = (s.at - start) % SERVICE
        if boards == 2 and offset in (up, down):
            continue
        yield s
    for t in range(start, stop, SERVICE):
        for x in range(leaves):
            for turn, (a, b) in enumerate(((2 + x, x), (x, x + 2))):
                at = t + (down if turn else up)
                if at < stop:
                    yield base.Slot(at, a, b, 0, False, 2, 216)


def extended(legacy, seed, start, end, stop, leaves, copies):
    """Same legacy originals. One in 20 native, or six native streams per 19 legacy."""
    result = []
    for stream in range(copies):
        for p in ORDINARY(2, legacy, seed + stream * 9011, start, end, stop):
            a, b = p.path
            route = ((2 + a,) if a < leaves else ()) + p.path + ((2 + b,) if b < leaves else ())
            result.append(replace(p, path=route, serial=len(result)))
    return result


def trial(job):
    protocol, boards, load, seed, leaves, copies, blank, late = job
    if leaves not in (0, 1, 2) or copies not in (1, 6) or boards not in BOARDS:
        raise ValueError("Unsupported extension")
    assert pairs(protocol, protocol)[protocol] == [1, 2]

    class Edge(primary.Edge):
        def access_window(self, n):
            super().access_window(n + leaves)

        def book(self, s, us, access=False):
            # The added sites use one LoRaCell board each. A dedicated
            # trunk leaves the access board available for feeder turns.
            super().book(s, us, access or s.extra == 2)

    def offers(n, legacy, seed, start, end, stop):
        assert n == 2
        return extended(legacy, seed, start, end, stop, leaves, copies)

    def layout(n, boards, start, stop):
        assert n == 2
        return branches(boards, leaves, start, stop, late) if leaves else TRUNK(n, boards, start, stop)

    with (
        patch.object(primary, "Edge", Edge),
        patch.object(primary, "offers", offers),
        patch.object(primary, "backbone", layout),
    ):
        result = primary.trial((2, protocol, boards, load, seed, blank))
    result.update(leaves=leaves, copies=copies, blank=blank, late=late, radios=2 * boards + leaves)
    return result


def bring_up(lib, seed, n):
    """Install A--B first, then the two extensions C--A and B--D."""
    mesh = Mesh(lib, Case(n, shape="corridor", plan="flex"), seed).prepare()
    # Admission can fail. Do not count a rejected extension as served.
    admitted = {x: y for x, (y, slot) in mesh.links.items()}
    expected = {x: max(0, x - 2) for x in range(1, n)}
    net = SimpleNamespace(
        home=mesh.home[0], root="A", parent={chr(65 + x): chr(65 + y) for x, y in admitted.items()}
    )
    active = all(pairs(k, k, net=net)[k] == [1, 2] for k in PRESETS)
    return dict(
        seed=seed,
        sites=n,
        installed=len(mesh.live),
        ready=int(admitted == expected and active),
        pair_s=mesh.live.get(1, ""),
        last_s=max(mesh.live.values()),
        requests=mesh.c["requests"],
    )


def paired_trunks(split, seed):
    """Two distinct subscriptions and RF masks. Allocate whole duplex turns."""
    mask = tuple(sorted(set(base.reserved("us", 4000)) | set(base.reserved("mediumfast", 8000))))
    order = base.hop_order(seed, mask)
    assert len(order) == 30
    calendar = []
    occupied = set()
    for s in pure.turns(2, "splitwide" if split else "wide", 0, base.B):
        # Offsets round down to integer microseconds, so index the
        # forward and reverse turns by their common rounded start.
        i = int(s.extra) if split else ((s.at + 1) * 12 // base.B) % 2
        ch = base.center(s, order)
        assert (s.at, ch) not in occupied and ch not in mask
        occupied.add((s.at, ch))
        calendar.append((i, s))
    return mask, order, calendar


def dual(job):
    """Two matching GW pairs. Each legacy service gets an exclusive queue and time share."""
    split, load, seed = job
    mask, order, calendar = paired_trunks(split, seed)
    result = []
    with (
        patch.dict(base.SEGMENTS, {"local": pure.sites(2)}),
        patch.object(base, "OUT", base.STOP + base.H),
        patch.dict(primary.migration.SCALE, {"event": 16}),
    ):
        for i, (protocol, mode) in enumerate(PRESETS.items()):
            m = primary.migration.Migration(seed + i * 13, mode, "local", "shared", load)
            m.mask, m.order = mask, order
            for t in range(base.FIRST, base.STOP, base.B):
                for owner, s in calendar:
                    if owner == i:
                        slot = replace(s, at=t + s.at)
                        m.at(slot.at, m.turn, slot)
            c = m.finish()
            assert not c["oversize"] and not c["unbound"]
            result.append(
                dict(
                    protocol=protocol,
                    boards=3 + int(split),
                    load=load,
                    seed=seed,
                    hours=2,
                    remote=c["remote"],
                    delivered=c["remote_got"],
                    proof=c["remote_verified"],
                    proof10=c["proof10"],
                    heard=c["heard"],
                    listeners=c["listeners"],
                    overflow=c["overflow"],
                    expired=c["expired"],
                )
            )
    return result


def commissioning(out, seeds):
    with TemporaryDirectory() as tmp:
        lib = host(tmp)
        rows = [
            bring_up(lib, seed, n)
            for seed in sorted(set(range(61305, 61433)) | set(seeds))
            for n in (2, 3, 4)
        ]
    write(out / "commissioning.csv", rows)
    if any(r["seed"] in seeds and not r["ready"] for r in rows):
        raise RuntimeError("An extension failed admission. See commissioning.csv before testing capacity.")
    assert all(not any(pairs(a, b).values()) for a, b in product(PRESETS, repeat=2) if a != b)
    assert all(not any(pairs(k, k, True).values()) for k in PRESETS)


def scheduled_trial(job):
    """Only the two-branch layout moves native users off both gateway sites."""
    protocol, boards, load, seed, leaves, copies, blank, late = job
    if leaves != 2:
        return dict(trial(job), policy="late" if leaves else "trunk")

    # Imported here because the comparison study shares our route and traffic builders.
    import loracell_coord as coord

    assert blank and late
    assert pairs(protocol, protocol)[protocol] == [1, 2]
    row = coord.trial((protocol, boards, load, seed, copies, coord.ADOPTED_POLICY))
    coord.validate([row])
    return dict(row, leaves=leaves, blank=blank, late=late, radios=2 * boards + leaves)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="New directory for paired trials")
    cli.add_argument("--load", choices=primary.PROFILES, nargs="+", default=["surge", "packed", "event"])
    cli.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    cli.add_argument(
        "--compare-early", action="store_true", help="Replay the historical early/late study instead of the coordinated default"
    )
    cli.add_argument("--workers", type=int, default=4)
    args = cli.parse_args(argv)
    if (
        not __debug__
        or args.workers < 1
        or len(set(args.seeds)) != len(args.seeds)
        or len(set(args.load)) != len(args.load)
    ):
        cli.error("Require assertions, distinct loads and seeds, and positive worker count")
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    commissioning(out, args.seeds)
    with Pool(args.workers) as pool:
        double = pool.map(dual, product([False, True], args.load, args.seeds))
        write(out / "dual.csv", [r for rows in double for r in rows])
        run_hubs(pool, args.load, args.seeds, out)
        originals = list(product([2, 4], PRESETS, [0, *BOARDS], args.load, args.seeds, [False]))
        if "event" in args.load:
            originals.extend(product([2, 4], PRESETS, BOARDS, ["event"], args.seeds, [True]))
        baseline = {}
        reference = []
        for job, r in zip(originals, pool.imap(primary.trial, originals), strict=True):
            key = (r["sites"], r["protocol"], r["load"], r["seed"])
            assert baseline.setdefault(key, r["trace"]) == r["trace"]
            r["blank"] = job[-1]
            reference.append(r)
        write(out / "routes.csv", reference)
        arms = list(product(PRESETS, BOARDS, args.load, args.seeds, [0, 1, 2], [1, 6], [False]))
        if args.compare_early and "event" in args.load:
            arms.extend(product(PRESETS, BOARDS, ["event"], args.seeds, [2], [1], [True]))
        if args.compare_early:
            jobs = [(*job, late) for job in arms for late in ([False, True] if job[4] else [False])]
            rows = list(pool.imap(trial, jobs))
        else:
            jobs = [
                (protocol, boards, load, seed, leaves, copies, leaves == 2, leaves > 0)
                for protocol, boards, load, seed, leaves, copies, _ in arms
            ]
            rows = list(pool.imap(scheduled_trial, jobs))
        paired = {}
        for r in rows:
            key = tuple(r[k] for k in ("protocol", "load", "seed", "leaves", "copies"))
            assert paired.setdefault(key, r["trace"]) == r["trace"]
            if not r["leaves"] and r["copies"] == 1:
                assert baseline[2, *key[:3]] == r["trace"]
            assert r["dm_proof"] <= r["dm_got"] <= r["dm_n"]
        write(out / "extensions.csv", rows)
        print(
            f"{len(reference)} route trials, {len(rows)} native service trials, {6 * len(args.seeds) * len(args.load)} hub trials, {len(double)} dual-service trials"
        )


if __name__ == "__main__":
    main()
