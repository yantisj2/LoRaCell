#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""Check matched roaming cohorts and aggregate protected traffic and failures."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from random import Random

from loracell_region_scale import save
from loracell_roam_proof import FIELDS, PROFILES, op

METRICS = {
    "visitors": ("guest_verified", "guest_planned"),
    "within180": ("guest_proof180", "guest_planned"),
    "residents": ("resident_verified", "resident_planned"),
    "readings": ("landed", "samples"),
    "critical": ("alarms_done", "alarms"),
    "groups": ("heard", "listeners"),
    "groups60": ("g60", "listeners"),
    "moves": ("before_next", "scheduled"),
}
COUNTS = ("guest_planned guest_delivered guest_verified guest_proof180 guest_60 guest_10 guest_complete "
          "resident_planned resident_verified resident_10 resident_proof180 "
          "landed samples alarms alarms_done heard listeners scheduled before_next finished skipped "
          "roam_open copy_records binding_records backhaul_us tower_us access_client_us access_tower_us").split() + FIELDS
FRESH = range(81500, 81516)
HOLDOUT = range(82600, 82616)
SEEDS = {"matched": op.SEEDS, "fresh": FRESH, "holdout": HOLDOUT}
DURATION = dict(zip(PROFILES.values(), (2,3,5,1)))


def expected():
    for minutes in (2, 3, 5):
        for trial in ("base", "journal", "fast", "both", "travel", "mobile", "margin", "select", "rotate"):
            yield "matched", minutes, trial
    for trial in ("carry", "quick", "cold"):
        yield "matched", 2, trial
    yield "matched", 1, "select"
    for minutes in (2, 3, 5):
        for trial in ("travel", "select", "rotate"):
            yield "fresh", minutes, trial
    for trial in ("travel", "rotate"):
        yield "holdout", 2, trial


def load(paths):
    cohorts = defaultdict(dict)
    matched = {}
    for path in paths:
        with path.open(newline="") as stream:
            for r in csv.DictReader(stream):
                seed = int(r["seed"])
                cohort = next(name for name, seeds in SEEDS.items() if seed in seeds)
                k = cohort, DURATION[r["case"].removesuffix("-home")], r["trial"]
                assert seed not in cohorts[k], (k, seed)
                trace = tuple(r[col] for col in ("guest_trace", "resident_trace", "guest_planned",
                                                  "resident_planned", "samples", "alarms", "listeners"))
                assert matched.setdefault(seed, trace) == trace
                assert r["level"] == "ten" and int(r["radios"]) == 28 and int(r["visitors"]) == 24
                row = {key:int(r[key]) for key in COUNTS}
                assert row["scheduled"] == row["skipped"]+row["departed"]+row["finished"]+row["roam_open"]
                assert row["guest_planned"] == 576 and row["g60"] <= row["heard"] <= row["listeners"]
                assert row["guest_verified"] <= row["guest_delivered"] <= row["guest_planned"]
                assert (row["guest_verified"] + row["blocked"] +
                        sum(row[i] for i in FIELDS if i.endswith(("_source", "_link", "_down")))) == 576
                cohorts[k][seed] = row
    assert set(cohorts) == set(expected())
    for (group, _, _), data in cohorts.items():
        assert set(data) == set(SEEDS[group])
    return cohorts


def passing(row, kind):
    n, d = METRICS[kind]
    return 100*row[n] >= 99*row[d]


def summarize(cohorts):
    for group, minutes, trial in expected():
        rows = list(cohorts[group, minutes, trial].values())
        sums = {col:sum(r[col] for r in rows) for col in COUNTS}
        rates = {key+"_pct": round(100*sums[n]/sums[d], 4) for key,(n,d) in METRICS.items()}
        yield dict(cohort=group, minutes=minutes, trial=trial, runs=len(rows),
                   guest_pass=sum(passing(r, "visitors") for r in rows),
                   resident_pass=sum(passing(r, "residents") for r in rows),
                   joint_pass=sum(passing(r, "visitors") and passing(r, "residents") for r in rows),
                   backhaul_tx_s_h=round(sums["backhaul_us"]/4e6/len(rows), 2), **rates, **sums)


def seed_counts(cohorts):
    fields = ("guest_verified guest_delivered guest_planned weak_proved weak resident_verified "
              "resident_planned landed samples alarms_done alarms heard g60 listeners "
              "before_next scheduled blocked").split()
    for key in expected():
        group, minutes, trial = key
        for seed, row in sorted(cohorts[key].items()):
            yield dict(cohort=group, minutes=minutes, trial=trial, seed=seed,
                       **{k:row[k] for k in fields})


def differences(cohorts):
    # The same 16 seed indices are resampled for both policies, including all
    # correlated replies, group listeners and planned but blocked messages.
    rng = Random(81599)
    draws = [[rng.randrange(16) for _ in range(16)] for _ in range(5000)]
    for group, minutes, trial in expected():
        if trial not in ("both", "select", "rotate") or minutes == 1:
            continue
        base = "base" if trial == "both" else "travel"
        control = cohorts[group, minutes, base]
        cases = cohorts[group, minutes, trial]
        for metric, (n, d) in METRICS.items():
            deltas, counts = [], []
            for seed in sorted(cases):
                assert cases[seed][d] == control[seed][d]
                deltas.append(cases[seed][n]-control[seed][n])
                counts.append(control[seed][d])
            values = sorted(100*sum(deltas[i] for i in ids)/sum(counts[i] for i in ids)
                            for ids in draws)
            yield dict(cohort=group, minutes=minutes, trial=trial, control=base, metric=metric,
                       count_change=sum(deltas), denominator=sum(counts),
                       change_pp=round(100*sum(deltas)/sum(counts),4),
                       lower_pp=round(values[124],4), upper_pp=round(values[4874],4))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("ledgers", nargs="+", type=Path)
    a = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    rows = load(a.ledgers)
    a.output.mkdir()
    save(a.output/"summary.csv", summarize(rows))
    save(a.output/"paired.csv", differences(rows))
    save(a.output/"seeds.csv", seed_counts(rows))


if __name__ == "__main__":
    main()
