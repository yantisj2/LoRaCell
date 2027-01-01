#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original CSV data CC BY 4.0.
"""Low-message mobility replay on the existing 24-site operator fixture."""
import argparse
import csv
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_operator as op

# Preserve the existing 24 visitor traces and background service in every row.
BASE = replace(op.CASES["compact-pending"], level="eighth", mode="healthy")
CASES = {
    "still": replace(BASE, interval=0),
    "hourly": BASE,
    "every15": replace(BASE, interval=15),
    "every5": replace(BASE, interval=5),
    "gap": replace(BASE, overlap=0),
    "no_history": replace(BASE, overlap=0, history=0, pending_history=0),
    "refresh": replace(BASE, refresh=5),
    "detour": replace(BASE, mode="repair"),
    "wait": replace(BASE, mode="wait"),
    "isolated": replace(BASE, mode="partition"),
    "drive": replace(BASE, interval=2, overlap=12),
    "drive_quick": replace(BASE, interval=2, overlap=12),
    "gap_quick": replace(BASE, overlap=0),
}


def quick_offer(self, move, site, now, width, address_size, sf):
    # Only use the existing same-wave offer/proof switch. Preserve SF8, trunk
    # schedule, control timing, loss and the two separate exchanges with home.
    if move.state == "offer":
        assert sf == 8 and sum(op.t.tr.rf(sf, n)+30000 for n in (64, 32)) <= width
        with patch.object(self, "scenario", replace(self.scenario, boost=True)):
            return CONTACT(self, move, site, now, width, address_size, sf)
    return CONTACT(self, move, site, now, width, address_size, sf)


CONTACT = op.Operator.contact_step


def run(job):
    case, seed = job
    fn = quick_offer if case.endswith("_quick") else CONTACT
    with patch.dict(op.CASES, CASES), patch.object(op.Operator, "contact_step", fn):
        return op.simulate((case, seed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--seeds", nargs="+", type=int, default=list(op.SEEDS))
    args = parser.parse_args()
    if (not __debug__ or args.workers < 1 or len(set(args.seeds)) != len(args.seeds)
            or len(set(args.cases)) != len(args.cases)):
        parser.error("Use assertions, positive workers and distinct seeds and cases")
    jobs = [(case, seed) for seed in args.seeds for case in args.cases]
    traces = {}
    with args.output.open("x", newline="") as out, Pool(args.workers, maxtasksperchild=4) as pool:
        for i, row in enumerate(pool.imap(run, jobs)):
            pair = tuple(row[k] for k in ("resident_trace", "guest_trace", "resident_planned",
                                         "guest_planned", "samples", "listeners", "alarms"))
            assert pair == traces.setdefault(row["seed"], pair), (row["case"], row["seed"])
            if not i:
                writer = csv.DictWriter(out, fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
            out.flush()


if __name__ == "__main__":
    main()
