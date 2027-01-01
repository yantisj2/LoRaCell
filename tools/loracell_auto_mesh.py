#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Validate and simulate a prospective LoRaCell 2G private network offline."""
import argparse
import json
from pathlib import Path
import re
import tempfile

import loracell_region1 as sim
from loracell_config import require
from loracell_region1_air import Service


def unique(items):
    result = dict(items)
    require(len(result) == len(items), "Duplicate JSON field")
    return result


def read_case(path):
    spec = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    fields = {"schema", "region", "founder", "extensions", "shape", "plan",
              "mobile_percent", "load", "seeds"}
    require(type(spec) is dict and set(spec) == fields, "Expected exactly the template fields")
    require(type(spec["schema"]) is int and spec["schema"] == 1, "Expected schema 1")
    require(type(spec["region"]) is int and spec["region"] == sim.private.PRIVATE_REGION,
            "Only private Region 1 is modeled")
    require(type(spec["extensions"]) is list and 1 <= len(spec["extensions"]) <= 23,
            "Use one founder and 1–23 extensions")
    names = [spec["founder"], *spec["extensions"]]
    require(all(type(n) is str and re.fullmatch("[a-z][a-z0-9-]{0,31}", n) for n in names)
            and len(set(names)) == len(names), "Use unique short lowercase site aliases")
    seeds = spec["seeds"]
    require(type(seeds) is list and seeds and
            all(type(s) is int and 0 <= s < 2**31 for s in seeds) and len(set(seeds)) == len(seeds),
            "Use distinct nonnegative 31-bit integer seeds")
    require(type(spec["mobile_percent"]) is int, "Expected an integer mobile percentage")
    require(spec["plan"] in ("survey", "partial", "one-hop"), "Unsupported survey assumption")
    case = sim.Case(sites=len(names), shape=spec["shape"], plan=spec["plan"],
                    mobile=spec["mobile_percent"], load=spec["load"])
    return spec, names, case


def trial(case, names, seed, join, queues):
    mesh = sim.Mesh(join, case, seed).prepare()
    # Record the initial topology before service moves any eligible leaves.
    sites = []
    for i, alias in enumerate(names):
        parent = names[mesh.links[i][0]] if i in mesh.links else None
        sites.append(dict(alias=alias, role="extend" if i else "founder", parent=parent,
                          joined_s=mesh.live.get(i), neighbors=[names[j] for j in sorted(mesh.near[i])]))
    row = dict(seed=seed, sites=sites, requested=case.sites, installed=len(mesh.live),
               last_join_s=mesh.c["last_join_s"],
               admission={key: mesh.c[key] for key in ("access_full", "trunk_full", "hold", "unreached")})
    if queues is not None:
        scores = Service(mesh, queues).run(growth=True)
        row["growth"] = {key: scores[key] for key in (
            "dm_n", "dm_delivered", "dm_ok", "group_n", "group_ok", "sample_n", "sample_ok",
            "alert_n", "alert_ok", "moving_sites", "moves", "move_refused", "peak", "user_drop")}
    return row


def evaluate(path, growth=False):
    spec, names, case = read_case(path)
    with tempfile.TemporaryDirectory(prefix="lc-mesh-") as folder:
        join = sim.host(folder)
        queues = sim.r2.library(sim.r2.build(folder)) if growth else None
        rows = [trial(case, names, seed, join, queues) for seed in spec["seeds"]]
    return dict(model="LoRaCell 2G Region 1", arm="growth" if growth else "placement",
                license=sim.LICENSE, config=spec, runs=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--growth", action="store_true", help="score one hour of demand from startup")
    parser.add_argument("--out", type=Path, help="write JSON to a new file instead of stdout")
    args = parser.parse_args(argv)
    if not __debug__:
        parser.error("Keep model assertions enabled")
    try:
        result = evaluate(args.config, args.growth)
        text = json.dumps(result, indent=2, sort_keys=True)
        if args.out:
            with args.out.open("x", encoding="utf-8") as f:
                print(text, file=f)
        else:
            print(text)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
