#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Aggregate-only replay of public research radios. No network access or track output.

Input: Aernouts, Berkvens, Van Vlaenderen & Weyn, Zenodo 3904158 (CC BY 4.0),
lorawan_antwerp_2019_dataset.json.txt. The trace measures successful LoRaWAN
uplinks. A change of receiving gateway is not a LoRaCell handoff.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

DIGEST = "f2f1fbd478cdef2b76fb8e3aae33751d332b50fc8546684d8e73fdb1505451cb"
POLICIES = ("strongest", "margin6", "twice6", "hold", "pair")


def load(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Expected Zenodo 3904158 2019 LoRaWAN JSON")
    radios = defaultdict(list)
    for x in json.loads(data):
        stamp = min(datetime.fromisoformat(g["rx_time"]["time"]).timestamp()
                    for g in x["gateways"])
        received = {g["id"]: g["rssi"] for g in x["gateways"]}
        radios[x["dev_eui"]].append((stamp, x["counter"], received,
                                      x["latitude"], x["longitude"], x["hdop"]))
    for series in radios.values():
        series.sort(key=lambda row: row[0])
    return list(radios.values())


def motion(a, b):
    """Displacement only for aggregate sensitivity bands. Never used for selection."""
    if max(a[5], b[5]) > 2:
        return "uncertain"
    lat, lon = radians(a[3]), radians(a[4])
    end, east = radians(b[3]), radians(b[4])
    h = sin((end-lat)/2)**2 + cos(lat)*cos(end)*sin((east-lon)/2)**2
    speed = 2*6371*asin(sqrt(h))*3600/(b[0]-a[0])
    if speed > 120:
        return "uncertain"
    if speed <= 4:
        return "0-4"
    return "4-30" if speed <= 30 else "30-120"


def choose(policy, prior, candidate, observed):
    """Return listening set for the next observation and a possible challenger."""
    order = sorted(observed, key=lambda x: (-observed[x], x))
    best = order[0]
    if policy == "pair":
        # At most two physically different receivers. No extra client transmissions.
        keep = [x for x in prior if x in observed]
        return tuple((keep+[x for x in order if x not in keep])[:2]), None
    if not prior or policy == "strongest" or prior[0] not in observed:
        return (best,), None
    if policy != "hold" and observed[best] >= observed[prior[0]]+6:
        if policy == "margin6" or candidate == best:
            return (best,), None
        return prior, best
    return prior, None


def replay(radios, minimum=20, maximum=45):
    """Score choice at i against reception at i+1, reset on gaps, never fill gaps."""
    stats = defaultdict(Counter)
    selected = {policy: defaultdict(Counter) for policy in POLICIES}
    for series in radios:
        eligible = [b[1]-a[1] == 1 and minimum <= b[0]-a[0] <= maximum
                    for a, b in zip(series, series[1:])]
        state = {}
        for i, ok in enumerate(eligible):
            if not ok:
                state.clear()
                continue
            a, b = series[i:i+2]
            bands = ("all", motion(a, b))
            for band in bands:
                c = stats[band]
                c["pairs"] += 1
                c["seconds"] += b[0]-a[0]
                c["disjoint"] += not a[2].keys() & b[2].keys()
                c["multiple"] += len(a[2]) > 1
            for policy, buckets in selected.items():
                prior, pending = state.get(policy, ((), None))
                pick, candidate = choose(policy, prior, pending, a[2])
                state[policy] = pick, candidate
                new, _ = choose(policy, pick, candidate, b[2])
                for band in bands:
                    c = buckets[band]
                    c["heard"] += any(x in b[2] for x in pick)
                    c["primary_changes"] += pick[0] != new[0]
                    c["any_changes"] += set(pick) != set(new)
                    c["additions"] += len(set(new)-set(pick))
                    c["extra_listens"] += len(pick)-1
                    c["still_heard_changes"] += pick[0] != new[0] and pick[0] in b[2]
                    # Same initial selection over three subsequent recorded uplinks.
                    if i+3 < len(series) and all(eligible[i:i+3]):
                        c["windows"] += 1
                        c["continuous"] += all(any(x in row[2] for x in pick)
                                               for row in series[i+1:i+4])
    return {band: dict(counts, policies={p: dict(selected[p][band]) for p in POLICIES})
            for band, counts in stats.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    radios = load(args.input)
    print(json.dumps(dict(source="https://doi.org/10.5281/zenodo.3904158",
                          attribution="Aernouts et al., 2019. Adapted by Jonathan Yantis. CC BY 4.0.",
                          radios=len(radios), received=sum(map(len, radios)),
                          baseline=replay(radios), wider=replay(radios, 10, 60)), indent=2))


if __name__ == "__main__":
    main()
