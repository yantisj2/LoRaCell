#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""Account for schedule availability before RF attempts by synthetic traveler."""
import argparse
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import loracell_roam_proof as rp
from loracell_region_scale import save
import qk_cell as q


def run(seed, profile, trial):
    counters = {}
    base = rp.Trial
    score = rp.score

    class Audit(base):
        def wave(self, i, now, n, width, occupied):
            move = self.contact.get(i)
            if move:
                c = counters.setdefault(move.u, Counter())
                c["opportunities"] += 1
                first = c["attempts"]
            result = super().wave(i, now, n, width, occupied)
            if move and first == c["attempts"]:
                c["missed_gate"] += 1
            return result

        def contact_step(self, move, *args):
            counts = counters[move.u]
            counts["attempts"] += 1
            state = move.state
            result = super().contact_step(move, *args)
            counts["lost_"+state] += move.state == state
            return result

    def observe(m, case, number):
        row = score(m, case, number)
        for u in m.guests:
            c = counters[u]
            c["activations"] = len(m.switches[u])-1
            c["tier"] = m.radio.tier[u]
            c["sf7_margin_db"] = round(m.radio.power[u]-q.THRESH[7], 1)
        for posts in m.pairings:
            if not rp.op.START <= posts[0].born < rp.op.END:
                continue
            stop = posts[0].born+rp.H
            c = counters[rp.op.visitor(posts[0], m.guests)]
            for p in posts:
                ack = m.receipts.get(p)
                c["turns"] += 1
                c["missed"] += not (ack and m.done.get(ack.serial, stop) < stop)
        assert sum(c["missed"] for c in counters.values()) == row["guest_planned"]-row["guest_verified"]
        return row

    with patch.object(rp, "Trial", Audit), patch.object(rp, "score", observe):
        rp.simulate((profile, trial, seed))
    fields = ("tier sf7_margin_db turns missed opportunities missed_gate attempts "
              "lost_request lost_activate activations").split()
    for i, u in enumerate(sorted(counters)):
        c = counters[u]
        assert c["opportunities"] == c["attempts"]+c["missed_gate"]
        yield dict(seed=seed, profile=profile, trial=trial, traveler=i,
                   **{k:c[k] for k in fields})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--seed", type=int, default=81504)
    p.add_argument("--profile", choices=rp.PROFILES, default="two")
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    save(args.output, (row for name in ("select", "rotate") for row in run(args.seed, args.profile, name)))
