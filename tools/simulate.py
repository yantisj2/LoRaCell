#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Run LoRaCell 2G five-second service or compare earlier 24-site trials offline."""
import argparse
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from loracell_service import PLANS, SEEDS, trial

LEDGER = Path(__file__).resolve().parents[1] / "docs/loracell-refresh/loracell-service-seeds.csv"
GRAPHS = ("star", "line", "ring")
LOADS = ("eighth", "quarter", "half", "event", "nine", "ten", "eleven",
         "plus", "fourteen", "double", "triple", "quad")
NAMES = {
    "range": "LoRaCell 24", "range4": "LoRaCell 28",
    "faster": "LoRaCell 36", "expanded": "LoRaCell 48",
    "us": "MeshCore US", "mediumfast": "Meshtastic MediumFast",
    "longfast": "Meshtastic LongFast",
}


def saved_rows(traffic, load, graphs, seeds, plans):
    with LEDGER.open(newline="") as f:
        for r in csv.DictReader(f):
            if (r["policy"] == "service" and r["traffic"] == traffic and r["load"] == load
                    and r["graph"] in graphs and int(r["seeds"]) in seeds and r["plan"] in plans):
                yield r


def run_rows(traffic, load, graphs, seeds, plans):
    # Every invocation has a fresh cache. Never replay a different policy's output.
    with TemporaryDirectory() as work:
        for graph in graphs:
            for seed in seeds:
                for plan in plans:
                    print(f"Running {NAMES[plan]} · {graph} · {load} · seed {seed}", file=sys.stderr)
                    result = trial((plan, graph, load, seed, Path(work)), uniform=traffic == "steady")
                    yield dict(plan=plan, graph=graph, seeds=seed, trace=result["trace"],
                               hours=2, **result["counts"])


def summarize(rows, graphs, seeds, plans):
    """Pair workloads and pool counts, including planned replies that never started."""
    expected = {(plan, graph, seed) for plan in plans for graph in graphs for seed in seeds}
    offered = {}
    totals = {plan: [0] * 5 for plan in plans}
    for row in rows:
        plan, graph, seed = row["plan"], row["graph"], int(row["seeds"])
        key = plan, graph, seed
        if key not in expected:
            raise ValueError(f"Unexpected or duplicate trial {key}")
        expected.remove(key)
        planned, received, early, confirmed = (int(row[k]) for k in
            ("all_planned", "all_delivered", "proof60", "all_verified"))
        if not (planned > 0 and planned >= received >= confirmed >= early >= 0):
            raise ValueError(f"Inconsistent DM counts in {key}")
        signature = row["trace"], planned, int(row["hours"])
        if signature[2] <= 0 or not signature[0] or offered.setdefault(seed, signature) != signature:
            raise ValueError(f"Unmatched traffic in {key}")
        values = planned, received, early, confirmed, int(100 * confirmed >= 99 * planned)
        totals[plan] = [x + y for x, y in zip(totals[plan], values)]
    if expected:
        raise ValueError(f"Missing trial {min(expected)}")
    hours = sum(s[2] for s in offered.values()) * len(graphs)
    return hours, totals


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "coordinate":
        from loracell_coord import main as coordinate
        return coordinate(argv[1:])
    if argv and argv[0] == "auto-mesh":
        from loracell_auto_mesh import main as auto_mesh
        return auto_mesh(argv[1:])
    if argv and argv[0] == "region1-upgrade":
        from loracell_region1_upgrade import main as upgrade
        return upgrade(argv[1:])
    if argv and argv[0] == "region1":
        from loracell_region1 import main as region1
        return region1(argv[1:])
    if argv and argv[0] == "hotspot":
        from loracell_hotspot import main as hotspot
        return hotspot(argv[1:])
    if argv and argv[0] == "municipal":
        from loracell_qos_peering import main as municipal
        return municipal(argv[1:])
    if argv and argv[0] == "compatibility":
        from loracell_compat_primary import run as compatibility
        return compatibility(argv[1:])
    if argv and argv[0] == "legacy-backhaul":
        from loracell_pure import legacy_backhaul
        return legacy_backhaul(argv[1:])
    if argv and argv[0] == "booked":
        from loracell_booked import main as booked
        return booked(argv[1:])
    if argv and argv[0] == "feeders":
        from loracell_adapt import main as feeders
        return feeders(argv[1:])
    if argv and argv[0] == "express":
        from loracell_express import main as express
        return express(argv[1:])
    if argv and argv[0] == "waves":
        from loracell_waves import main as waves
        return waves(argv[1:])
    if argv and argv[0] == "groups":
        from loracell_groups import main as groups
        return groups(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__,
        epilog="Try auto-mesh --help, coordinate --help, region1 --help, region1-upgrade --help, hotspot --help, municipal --help, compatibility --help, legacy-backhaul --help, groups --help, waves --help, express --help, feeders --help or booked --help. See docs/simulator.md.")
    parser.add_argument("--saved", action="store_true", help="read the published trials without simulating")
    parser.add_argument("--graph", choices=(*GRAPHS, "all"), help="default star, or all for --saved")
    parser.add_argument("--load", choices=LOADS, help="default eighth, or plus for --saved")
    parser.add_argument("--seed", type=int, help="default 61305, or all four published seeds for --saved")
    parser.add_argument("--steady", action="store_true", help="keep the same four towns busy")
    parser.add_argument("--plans", nargs="+", choices=PLANS, help="default range and range4, or all for --saved")
    args = parser.parse_args(argv)
    if not __debug__:
        parser.error("Run without -O so the simulation checks stay enabled.")
    if args.saved and args.seed is not None and args.seed not in SEEDS:
        parser.error(f"Saved seeds are {SEEDS}. Omit --saved to run a new seed.")
    plans = args.plans or (PLANS if args.saved else PLANS[:2])
    if len(plans) != len(set(plans)):
        parser.error("Choose each plan once.")
    traffic = "steady" if args.steady else "dynamic"
    load = args.load or ("plus" if args.saved else "eighth")
    graph = args.graph or ("all" if args.saved else "star")
    graphs = GRAPHS if graph == "all" else (graph,)
    seeds = (args.seed,) if args.seed is not None else (SEEDS if args.saved else SEEDS[:1])
    source = saved_rows if args.saved else run_rows
    try:
        rows = source(traffic, load, graphs, seeds, plans)
        hours, totals = summarize(rows, graphs, seeds, plans)
    except (OSError, ValueError, KeyError) as err:
        parser.error(str(err))

    n = totals[plans[0]][0]
    runs = len(graphs) * len(seeds)
    print(f"{'Saved' if args.saved else 'Fresh'} simulation · 24 sites · 416 clients · {traffic} · {graph} · {load}")
    label = "run" if runs == 1 else "runs"
    print(f"{n/hours:,.2f} planned DMs/hour · {n:,} DMs over {runs} {label} per plan")
    print(f"{'Network / radios':<22} {'Delivered':>10} {'Proof ≤60s':>10} {'Confirmed':>10} {'≥99% runs':>10}")
    for plan, (n, delivered, early, confirmed, passed) in totals.items():
        print(f"{NAMES[plan]:<22} {delivered/n:>10.2%} {early/n:>10.2%} {confirmed/n:>10.2%} {passed:>7}/{runs}")
    print("Confirmed = recipient receipt back at the sender within one hour of the opener.")
    print("All planned replies count, including replies blocked by a missing message.")
    if set(plans).intersection(("us", "mediumfast", "longfast")):
        print("Mesh comparisons use simplified single-channel models with 24 radios.")


def dispatch(argv):
    """Use five-second service by default. Keep the published comparison explicit."""
    if not argv or argv[0] == "pilot":
        from loracell_pilot import main as pilot
        return pilot(argv[1:] if argv else ["run"])
    if argv[0] in ("--help", "-h"):
        print("Default: pilot run (5 s service). See pilot --help for ATAK and field setup.")
        print("Explicit comparison flags below use the original benchmark calendars.")
    return main(argv)


if __name__ == "__main__":
    sys.exit(dispatch(sys.argv[1:]))
