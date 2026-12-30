#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Observe storage demand on the four routing hubs. No radio model changes."""
from argparse import ArgumentParser
from collections import Counter
import csv
from multiprocessing import Pool
from pathlib import Path
import sys
from unittest.mock import patch

import loracell_routes as routes


ROOT = Path(__file__).resolve().parents[1]
CASES = ("downlink-one", "downlink-two", "downlink-four", "dense", "outage", "mesh-fail")
SEEDS = routes.rec.MATCHED + routes.FRESH


def live_peak(events):
    """Count overlapping [accepted, expiry) intervals in radio time order."""
    n = peak = 0
    for _, delta in sorted(events):
        n += delta
        peak = max(n, peak)
    assert n == 0
    return peak


def probe(job):
    name, seed, expected = job
    original = routes.Region.prepare
    enqueue = routes.Region.enqueue_dl
    route = routes.Region.route
    deliver = routes.RegionalRouter.deliver
    score = routes.p.score
    peaks = [Counter() for _ in routes.t.HUBS]
    accepted = [[] for _ in peaks]
    proofs = [{} for _ in peaks]
    outbound = []
    for c in peaks:
        c.update(probes=0, proof_hits=0, evicted_hits=0)

    def observe_enqueue(m, d, due, priority):
        result = enqueue(m, d, due, priority)
        i = d.site
        if i in routes.t.HUBS:
            n = len(m.dl[i]) + len(m.scheduled[i]) + len(m.robust_dl[i])
            peaks[i]["dl_after_enqueue"] = max(peaks[i]["dl_after_enqueue"], n)
            original_post = m.originals.get(d.post)
            if original_post is not None and m.proof_cache[i].get(original_post) is d.post:
                proofs[i][original_post] = d.post
        return result

    def observe_route(m, post, site, targets, now):
        if site in routes.t.HUBS and hasattr(post, "inquiry"):
            peaks[site]["probes"] += 1
            ack = proofs[site].get(post.inquiry)
            if ack is not None and ack.at_cell <= now < ack.expires:
                key = "proof_hits" if post.inquiry in m.proof_cache[site] else "evicted_hits"
                peaks[site][key] += 1
        return route(m, post, site, targets, now)

    def observe_delivery(router, item, up, i, now):
        x, y = router.edges[i]
        if not up:
            x, y = y, x
        if routes.network(x) == routes.network(y):
            return deliver(router, item, up, i, now)
        key = item[-1].body.serial
        seen = router.seen[y]
        new = key not in seen
        result = deliver(router, item, up, i, now)
        if new and key in seen:
            accepted[y].extend(((now, 1), (seen[key], -1)))
        return result

    def sample(m):
        if not outbound:
            for i in routes.t.HUBS:
                outbound.append([q for (src, _), q in m.router.routes.items() if src == i])
        for i, queues in enumerate(outbound):
            c = peaks[i]
            c["neighbors"] = len(queues)
            c["tx_backlog"] = max(c["tx_backlog"], sum(q.n for q in queues))
            c["tx_custody"] = max(c["tx_custody"], sum(len(q.custody.pending) for q in queues))
            c["dl_jobs"] = max(c["dl_jobs"], len(m.dl[i])+len(m.scheduled[i])+len(m.robust_dl[i]))
            c["feedback"] = max(c["feedback"], len(m.feedback[i]))
            c["retry"] = max(c["retry"], len(m.outstanding[i]))
            c["optional"] = max(c["optional"], len(m.books[i]))
            c["receipts"] = max(c["receipts"], len(m.proof_cache[i]))
            c["dedup_sample"] = max(c["dedup_sample"], len(m.router.seen[i]))

    def prepare(m, beat):
        sample(m)
        return original(m, beat)

    def finish(m):
        sample(m)
        for i, queues in enumerate(outbound):
            peaks[i]["largest_tx_queue"] = max(q.peak for q in queues)
            peaks[i]["tx_peak_bound"] = sum(q.peak for q in queues)
            peaks[i]["live_dedup_peak"] = live_peak(accepted[i])
            peaks[i]["live_proof_peak"] = live_peak([
                event for ack in proofs[i].values() if ack.at_cell < ack.expires
                for event in ((ack.at_cell, 1), (ack.expires, -1))])
        return score(m)

    with (patch.object(routes.Region, "prepare", prepare),
          patch.object(routes.Region, "enqueue_dl", observe_enqueue),
          patch.object(routes.Region, "route", observe_route),
          patch.object(routes.RegionalRouter, "deliver", observe_delivery),
          patch.object(routes.p, "score", finish)):
        row, _ = routes.simulate((name, "range4", seed))
    # Verify the observer against all original columns, including failures.
    if {k: str(v) for k, v in row.items()} != expected:
        raise ValueError((name, seed, "observer changed the control", [
            k for k in row if str(row[k]) != expected[k]]))
    return [dict(case=name, seed=seed, prefix=routes.PREFIX[i], **c,
                 trial_dedup_peak=row["cache_peak"], license=row["license"])
            for i, c in enumerate(peaks)]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    parser.add_argument("--seeds", nargs="+", type=int, choices=SEEDS, default=SEEDS)
    a = parser.parse_args()
    if not __debug__ or a.workers < 1:
        parser.error("Enable assertions and use a positive worker count")
    with (ROOT/"docs/loracell-routes-seeds.csv").open(newline="") as f:
        control = {(r["case"], int(r["seed"])): r for r in csv.DictReader(f) if r["radios"] == "28"}
    jobs = [(name, seed, control[name, seed]) for seed in a.seeds for name in a.cases]
    writer = None
    with Pool(a.workers, maxtasksperchild=5) as pool:
        for group in pool.imap(probe, jobs):
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=list(group[0]), lineterminator="\n")
                writer.writeheader()
            writer.writerows(group)


if __name__ == "__main__":
    main()
