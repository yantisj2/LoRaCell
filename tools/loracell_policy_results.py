#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Aggregate CSV data CC BY 4.0.
"""Check full mobility sweeps and pool by opportunities, including blocked turns."""
import argparse
from collections import defaultdict
import csv
from itertools import product
from math import ceil
from pathlib import Path

import loracell_anchor as anchor
import loracell_corridor as road
import loracell_route_recovery as recovery
import loracell_trip as trip
from loracell_region_scale import save


def groups(files, keys, expected, seeds):
    buckets = defaultdict(dict)
    for path in files:
        with path.open(newline="") as source:
            for row in csv.DictReader(source):
                key = tuple(row[k] for k in keys.split())
                seed = int(row["seed"])
                assert seed not in buckets[key], (key, seed)
                buckets[key][seed] = row
    assert set(buckets) == {tuple(map(str, k)) for k in expected}
    for key, runs in buckets.items():
        assert set(runs) == set(seeds), key
        yield dict(zip(keys.split(), key)), list(runs.values())


def pool(rows, fields):
    return {k: sum(int(r[k]) for r in rows) for k in fields.split()}


def receipts(folder):
    expected = [(name+"-"+opt,) for name in anchor.PROFILES for opt in
                (("home", "offer") if name in ("three", "five", "busy3", "busy5") else
                 ("home",) if name in ("ten", "fifteen", "busy10", "busy15") else anchor.OPTIONS)]
    trace = {}
    for labels, rows in groups([folder/"packet.csv", folder/"boundary.csv", folder/"longer.csv"],
                               "case", expected, anchor.op.SEEDS):
        hits = 0
        duration = []
        for r in rows:
            key = r["seed"], r["level"]
            match = tuple(r[k] for k in ("resident_trace", "guest_trace", "resident_planned",
                                         "guest_planned", "listeners", "samples", "alarms"))
            assert trace.setdefault(key, match) == match
            assert int(r["scheduled"]) == int(r["finished"])+int(r["roam_open"])+int(r["skipped"])
            assert int(r["before_next"]) <= int(r["finished"])
            assert int(r["guest_verified"]) <= int(r["guest_delivered"]) <= int(r["guest_planned"])
            hits += all(100*int(r[g+"_verified"]) >= 99*int(r[g+"_planned"]) for g in ("guest", "resident"))
            duration.extend(map(int, r["setup_seconds"].split()))
        total = pool(rows, "guest_planned guest_delivered guest_verified guest_proof180 guest_60 guest_complete "
                     "resident_planned resident_verified samples landed alarms alarms_done listeners heard "
                     "scheduled before_next finished skipped roam_open timeouts backhaul_us tower_us")
        assert len(duration) == total["finished"]
        def passes(group):
            return sum(100*int(r[group+"_verified"]) >= 99*int(r[group+"_planned"]) for r in rows)

        yield dict(labels, runs=len(rows), both_99=hits, guest_99=passes("guest"),
                   resident_99=passes("resident"), setup_p95_s=sorted(duration)[ceil(.95*len(duration))-1],
                   **total, backhaul_s_h=round(total["backhaul_us"]/(4e6*len(rows)), 2))


def visits(folder):
    expected = product((16,64,256), (2,4), (120,300), trip.PLANS)
    for key, rows in groups([folder/"trip.csv"], "regions pairs dwell_s plan", expected, range(73000,73016)):
        totals = pool(rows, "trips visits active no_lease too_late usable total_beats grants granted setup lease access")
        assert totals["trips"] == 512
        assert totals["active"] + totals["too_late"] + totals["no_lease"] == totals["visits"]
        yield dict(key, **totals)


def groups_on_road(folder):
    expected = product((30,80), (1,4,8,12,16), (0,.2), road.PLANS, ("rotate","lottery"))
    for key, rows in groups([folder/"corridor.csv"], "kmh group overlap plan order", expected, range(75000,75016)):
        totals = pool(rows, "beats usable excluded started activated abandoned pending sr_started sr_activated tx_us")
        assert totals["activated"] + totals["pending"] + totals["abandoned"] == totals["started"]
        yield dict(key, runs=len(rows), **totals)


def restarts(folder):
    expected = product((1,2,4), (4,24), recovery.PLANS)
    for key, rows in groups([folder/"recovery.csv"], "every burst plan", expected, range(74000,74064)):
        totals = pool(rows, "withdrawn probe probe_ok probe30 withdraw_ok edit_ok snapshot snapshot_ok "
                      "pending_source older_filtered air_us")
        caught = [int(r["first_current_s"]) for r in rows if r["first_current_s"]]
        yield dict(key, runs=len(rows), peak=max(int(r["peak"]) for r in rows),
                   caught_up=len(caught), latest_first_current_s=max(caught, default=""),
                   ended_current=sum(int(r["stale_end"])==0 for r in rows), **totals)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="Fresh run ledgers")
    p.add_argument("output", type=Path, help="New directory for aggregate tables")
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    tables = {name: list(fn(args.folder)) for name, fn in
              (("confirmations", receipts), ("visits", visits), ("groups", groups_on_road), ("restarts", restarts))}
    args.output.mkdir()
    for name, rows in tables.items():
        save(args.output/(name+".csv"), rows)


if __name__ == "__main__":
    main()
