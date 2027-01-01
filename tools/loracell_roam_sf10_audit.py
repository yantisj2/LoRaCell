#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Replay fixed-SF10 visits and score weak conversations after a missed assignment."""
import argparse
from collections import Counter, defaultdict
import csv
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_roam_sf10 as sf
from loracell_region_scale import save

FIELDS = ("weak_clients activated weak_moves contacts missed recovered retimed first_missed "
          "first_recovered activated_after_miss missed_visits activated_after_any "
          "weak weak_proved after_miss after_proved after180").split()


def audit(seed):
    counts = Counter()
    first, lost = {}, {}
    activated = set()
    arrivals = defaultdict(list)
    score = sf.score

    class Observe(sf.Fallback):
        def install(self):
            super().install()
            for tick, group in sorted(self.move_plan.items()):
                for u in group:
                    arrivals[u].append(tick*sf.B)

        def switch(self, move, now):
            if move.u in self.weak_visitors:
                assert move.key not in activated
                activated.add(move.key)
            super().switch(move, now)

        def handoff_wave(self, i, now, *args):
            m = self.contact.get(i)
            if not m or m.u not in self.weak_visitors:
                return super().handoff_wave(i, now, *args)
            c = self.sf10_counts
            before = c["gate_miss"], c["cue_ok"], c["cue_reclock"]
            result = super().handoff_wave(i, now, *args)
            fail = c["gate_miss"]-before[0]
            catch = c["cue_ok"]-before[1]
            timing = c["cue_reclock"]-before[2]
            assert 0 <= timing <= catch <= fail <= 1
            assert arrivals[m.u][m.epoch-1] == m.start
            counts["contacts"] += 1
            counts["missed"] += fail
            counts["recovered"] += catch
            counts["retimed"] += timing
            if fail:
                lost.setdefault(m.key, now+sf.CUE)
            if m.key not in first:
                first[m.key] = fail
                counts["first_missed"] += fail
                counts["first_recovered"] += catch
            return result

    def observe(m, case, number):
        row = score(m, case, number)
        counts["weak_clients"] = len(m.weak_visitors)
        counts["weak_moves"] = row["weak_moves"]
        counts["activated"] = len(activated)
        assert counts["activated"] == row["weak_activated"]
        counts["activated_after_miss"] = sum(first[key] for key in activated)
        counts["missed_visits"] = len(lost)
        counts["activated_after_any"] = len(activated & lost.keys())
        for posts in m.pairings:
            start = posts[0].born
            u = sf.op.visitor(posts[0], m.guests)
            if u not in m.weak_visitors or not sf.op.START <= start < sf.op.END:
                continue
            # Count every turn, including blocked replies, by the opener's
            # current visit. Future misses cannot select this conversation.
            epoch = sum(t <= start for t in arrivals[u])
            after = lost.get((u, epoch), start+1) <= start
            for p in posts:
                ack = m.receipts.get(p)
                end = start+sf.rp.H
                proof = m.done.get(ack.serial, end) if ack else end
                counts["weak"] += 1
                counts["weak_proved"] += proof < end
                if after:
                    counts["after_miss"] += 1
                    counts["after_proved"] += proof < end
                    counts["after180"] += proof < end and proof-p.born <= 180*sf.S
        assert counts["weak"] == row["weak"] and counts["weak_proved"] == row["weak_proved"]
        return row

    with patch.object(sf, "Fallback", Observe), patch.object(sf, "score", observe):
        row = sf.simulate((12, "fixed", seed))
    return row, dict(seed=seed, **{k:counts[k] for k in FIELDS})


def checked(pool, source):
    for row, data in pool.imap(audit, sf.SEEDS):
        original = source[data["seed"]]
        assert all(str(row[k]) == v for k,v in original.items())
        yield data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("input", type=Path)
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    if not __debug__ or args.workers < 1:
        p.error("Enable assertions and use a positive worker count")
    with args.input.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["policy"] == "fixed" and r["dwell"] == "120"]
    source = {int(r["seed"]):r for r in rows}
    assert len(rows) == len(source) and set(source) == set(sf.SEEDS)
    with Pool(args.workers, maxtasksperchild=4) as pool:
        save(args.output, checked(pool, source))
