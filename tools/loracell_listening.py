#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Aggregate adaptation CC BY 4.0.
"""Prospective listener selection on the public Antwerp 2019 LoRaWAN capture."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random

import loracell_gateway_trace as trace
from loracell_interregion import parcel

# Helper availability is hypothetical. A second listener never grants service.
CASES = {
    "strongest": ("strongest", 0, False),
    "sticky": ("twice6", 0, False),
    "quarter": ("twice6", .25, False),
    "half": ("twice6", .5, False),
    "all": ("twice6", 1, False),
    "close_half": ("twice6", .5, True),
    "close": ("twice6", 1, True),
    "hold": ("hold", 0, False),
}
SINGLE_US = parcel(48)[1]


def select(primary, observed, tight):
    eligible = [k for k in observed if k != primary]
    if not eligible:
        return None
    helper = min(eligible, key=lambda k: (-observed[k], k))
    if tight and observed[helper] < observed[primary]-6:
        return None
    return helper


def replay(radios, seed=72400):
    rng = random.Random(seed)
    stats = defaultdict(lambda: defaultdict(Counter))
    for series in radios:
        state = {}
        for a, b in zip(series, series[1:]):
            if b[1]-a[1] != 1 or not 20 <= b[0]-a[0] <= 45:
                state.clear()
                continue
            bands = ("all", trace.motion(a, b))
            free = rng.random()
            for policy in ("strongest", "twice6", "hold"):
                if policy not in state:
                    state[policy] = trace.choose(policy, (), None, a[2])
            # Commit the entire receiver plan before consulting the next reception.
            planned = {}
            for label, (policy, fraction, tight) in CASES.items():
                primary = state[policy][0][0]
                helper = select(primary, a[2], tight) if free < fraction else None
                planned[label] = primary, helper
            for policy, (prior, candidate) in state.items():
                state[policy] = trace.choose(policy, prior, candidate, b[2])
            for label, (primary, helper) in planned.items():
                next_primary = state[CASES[label][0]][0][0]
                first = primary in b[2]
                extra = helper is not None and helper in b[2]
                for band in bands:
                    c = stats[band][label]
                    c["pairs"] += 1
                    c["seconds"] += b[0]-a[0]
                    c["changes"] += primary != next_primary
                    c["extra_listens"] += helper is not None
                    c["heard"] += first or extra
                    c["rescues"] += extra and not first
                    c["duplicates"] += extra and first
                    c["one_hop_us"] += SINGLE_US*extra
    for group in stats.values():
        for c in group.values():
            assert c["rescues"]+c["duplicates"] <= c["extra_listens"] <= c["pairs"]
            assert c["one_hop_us"] == SINGLE_US*(c["rescues"]+c["duplicates"])
    return stats


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path, help="Zenodo 3904158 Antwerp 2019 JSON")
    p.add_argument("output", type=Path)
    a = p.parse_args()
    result = replay(trace.load(a.input))
    with a.output.open("x") as out:
        json.dump(dict(source="https://doi.org/10.5281/zenodo.3904158",
                       attribution="Aernouts et al., 2019. Adapted by Jonathan Yantis. CC BY 4.0.",
                       seed=72400, groups=result), out, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
