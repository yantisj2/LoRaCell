#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Generated tables CC BY 4.0.
"""Pool Region 1 outcomes by original demand, including refused sites."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path


def write(path, rows):
    with path.with_suffix(".csv").open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def roll(path, keys):
    grouped = defaultdict(list)
    with path.with_suffix(".csv").open() as f:
        rows = csv.DictReader(f)
        if "leaves" in keys and "policy" in rows.fieldnames:
            keys = [*keys, "policy"]
        for r in rows:
            grouped[tuple(r[k] for k in keys)].append(r)
    for key, rs in grouped.items():
        if len({r["seed"] for r in rs}) != len(rs):
            raise ValueError(f"Repeated seeds in {key}")

        def total(k, rows=rs):
            return sum(int(r[k]) for r in rows)

        def pct(k, n, aggregate=total):
            return round(100 * aggregate(k) / aggregate(n), 4) if aggregate(n) else ""

        yield dict(zip(keys, key), runs=len(rs)), rs, total, pct


def report(source, out):
    out.mkdir(exist_ok=False)
    for name in ["places", "run"]:
        results = []
        for d, rs, total, pct in roll(
            source / name,
            "sites nets mobile shape plan load motion beacon border incident topology arm".split(),
        ):
            d.update(
                installed=round(total("installed") / len(rs), 3),
                complete=sum(r["installed"] == r["sites"] for r in rs),
                mean_last_s=round(total("last_join_s") / len(rs)),
                max_last_s=max(int(r["last_join_s"]) for r in rs),
                **{
                    k: total(k)
                    for k in "access_full trunk_full isolated unreached hold parent_changed".split()
                },
            )
            if name == "run":
                d.update(
                    **{
                        k: total(k)
                        for k in "peer_links ambiguous moving_sites moves resumed move_refused collision dm_n dm_ready dm_delivered dm_ok dm_10 peer_n peer_ok group_n group_ok sample_n sample_ok alert_n alert_ok".split()
                    },
                    max_pause=max(int(r["max_resume_s"]) for r in rs),
                    peak=max(int(r["peak"]) for r in rs),
                    confirmed=pct("dm_ok", "dm_n"),
                    delivered10=pct("dm_10", "dm_n"),
                    peer=pct("peer_ok", "peer_n"),
                    group=pct("group_ok", "group_n"),
                    sample=pct("sample_ok", "sample_n"),
                    alert=pct("alert_ok", "alert_n"),
                    pass_dm=sum(1000 * int(r["dm_ok"]) >= 999 * int(r["dm_n"]) for r in rs),
                    pass_both=sum(
                        1000 * int(r["dm_ok"]) >= 999 * int(r["dm_n"])
                        and 100 * int(r["group_ok"]) >= 99 * int(r["group_n"])
                        for r in rs
                    ),
                )
            results.append(d)
        write(out / name, results)

    for name in ["routes", "extensions"]:
        results = []
        for d, rs, total, pct in roll(
            source / "upgrade" / name,
            "sites protocol boards load blank".split()
            + (["leaves", "copies", "late"] if name == "extensions" else []),
        ):
            native = d["boards"] != "0"
            d.update(
                remote=total("remote"),
                hourly=total("remote") / total("hours"),
                received=total("delivered"),
                confirmed=total("proof"),
                arrived=pct("far", "remote") if native else "",
                delivered=pct("delivered", "remote"),
                receipt=pct("proof", "remote"),
                proof10=pct("proof10", "remote"),
                local=pct("local_proof", "local"),
                groups=pct("heard", "listeners"),
                overflow=total("overflow") if native else "",
            )
            for k in ["dm", "sample", "alert"]:
                d[k + "_n"] = total(k + "_n") if native else ""
                d[k + "_ok"] = total(k + ("_proof" if k == "dm" else "_got")) if native else ""
                d[k + "_pct"] = pct(k + ("_proof" if k == "dm" else "_got"), k + "_n") if native else ""
            d["dm_10"] = pct("dm_ten", "dm_n") if native else ""
            results.append(d)
        write(out / name, results)

    rows = []
    for d, _, total, pct in roll(source / "upgrade" / "dual", ["protocol", "boards", "load"]):
        d.update(
            remote=total("remote"),
            hourly=total("remote") / total("hours"),
            received=total("delivered"),
            confirmed=total("proof"),
            receipt=pct("proof", "remote"),
            proof10=pct("proof10", "remote"),
            groups=pct("heard", "listeners"),
            overflow=total("overflow"),
        )
        rows.append(d)
    write(out / "dual", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report(args.source, args.output)
