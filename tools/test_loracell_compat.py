# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Gateway model invariants and reproducibility of the published experiment."""
import csv
import io
from pathlib import Path
import unittest

import loracell_compat as lc


DOCS = Path(__file__).resolve().parents[1] / "docs"


class Gateway(unittest.TestCase):
    def setUp(self):
        self.t = lc.Trial("us", lc.SEGMENTS["sparse"], "shared", 61305)
        self.p = lc.Offer(1, lc.FIRST, 10, 202, 16)

    def test_reserve_one_carrier_and_skip_mask(self):
        for mode, offset, count in [("us", 8000, 1), ("mediumfast", 8400, 2)]:
            mask = lc.reserved(mode, offset)
            self.assertEqual(len(mask), count)
            order = lc.hop_order(1, mask)
            previous = set()
            for band in range(2 * len(order)):
                used = {lc.center(lc.Slot(350000*band, i, (i+1)%4, 0, False, extra), order)
                        for i in range(4) for extra in (False, True)}
                self.assertEqual(len(used), 8)
                self.assertFalse(used.intersection(mask) or used.intersection(previous))
                previous = used
        for mode in ("both", "longfast"):
            with self.assertRaises(ValueError):
                lc.reserved(mode)

    def test_bounded_binding_and_forwarding(self):
        self.assertEqual(lc.path(0, 3), (0, 3))
        self.assertEqual(lc.legs(0, (1, 2, 3), True), {0: (1,), 1: (2,), 2: (3,)})
        tag = lc.header(0, 3, 0, (3,), False, 1, 3, 186)
        self.assertEqual(len(tag), 6)
        for hops, size in ((0, 1), (3, 187)):
            with self.assertRaises(ValueError):
                lc.header(0, 3, 0, (3,), False, 1, hops, size)
        # Same label on an unauthorized edge or with no remaining transit hops.
        self.t.receive(3, 0, self.p, False, lc.FIRST+lc.TTL, tag)
        too_short = lc.header(0, 1, 0, (3,), True, 1, 1, 32)
        self.t.receive(0, 1, self.p, False, lc.FIRST+lc.TTL, too_short)
        self.assertEqual(self.t.c["unbound"], 2)
        self.assertFalse(self.t.events or self.t.queued)

    def test_loss_and_duplicate_do_not_create_retries_or_receipts(self):
        self.t.export(0, (3,), self.p, False)
        self.t.at(lc.FIRST + lc.S, self.t.export, 0, (3,), self.p, False)
        slots = [lc.Slot(lc.FIRST + 100000, 0, 3, 24, True),
                 lc.Slot(lc.FIRST + 2*lc.S, 0, 3, 0, False)]
        row = self.t.run([], slots)
        self.assertEqual((row["exports"], row["filtered"], row["hop_copies"]), (1, 1, 1))
        self.assertEqual((row["link_lost"], row["exits"], row["headers"]), (1, 0, 0))
        self.assertFalse(self.t.delivered or self.t.confirmed)

    def test_outage_detour_and_queue_expiry(self):
        self.t.now = lc.OUT + 6*lc.B
        self.t.export(0, (3,), self.p, False)
        self.assertEqual(list(self.t.queued), [(0, 1)])
        row = self.t.run([], [lc.Slot(self.t.now+lc.TTL, 0, 1, 0, False)])
        self.assertEqual((row["expired"], row["hop_copies"]), (1, 0))

    def test_policy_for_native_space(self):
        for plan, allowed in (("idle", (0,)), ("status", (0, 24)), ("shared", (0, 24, 96))):
            for used in (0, 24, 96, 200):
                trial = lc.Trial("us", lc.SEGMENTS["sparse"], plan, 61305)
                trial.export(0, (3,), self.p, False)
                trial.now += lc.S
                trial.turn(lc.Slot(trial.now, 0, 3, used, False))
                self.assertEqual(trial.c["hop_copies"], int(used in allowed))
                if used in allowed:
                    cost = lc.rf(9, max(24, used)+lc.LABEL+lc.length("us", self.p, hops=1))
                    self.assertEqual(trial.c["tunnel_us"], cost-(lc.rf(9, used) if used else 0))
                else:
                    self.assertEqual(trial.c["tunnel_us"], 0)

    def test_published_results(self):
        numeric_exceptions = {"segment", "case", "mode", "plan", "native_outcomes", "license"}
        with (DOCS / "loracell-compat-seeds.csv").open() as f:
            rows = [{k: v if k in numeric_exceptions else int(v) for k, v in r.items()}
                    for r in csv.DictReader(f)]
        with (DOCS / "loracell-outage-seeds.csv").open() as f:
            baseline = {int(r["seed"]): r for r in csv.DictReader(f)
                        if (r["home"], r["option"], r["level"]) == ("home4", "hybrid", "plus")}
        self.assertEqual(len(rows), 576)
        for r in rows:
            base = baseline[r["seed"]]
            self.assertEqual(r["native_outcomes"], base["outcomes"])
            self.assertEqual(r["native_receipts"], int(base["resident_verified"]))
            self.assertEqual(r["native_backhaul_us"], int(base["backhaul_us"]))
            self.assertLessEqual(r["max_burst_us"], 400000)
            self.assertLessEqual(r["native_peak_us"] + r["rolling_us"], lc.H//2)
            self.assertLessEqual(r["queue_peak"], lc.QUEUE)
            self.assertLessEqual(r["dedup_peak"], 256)
            self.assertEqual(r["label_bytes"], lc.LABEL*r["hop_copies"])
            self.assertLessEqual(r["remote_verified"], r["remote_got"])
            if r["plan"] != "mirror":
                self.assertEqual(r["control_hops"], 0)
            if r["plan"] == "parallel":
                self.assertEqual(r["tunnel_us"], 0)
        combined = list(lc.summary(rows))
        self.assertEqual(len(combined), 72)
        output = io.StringIO()
        lc.write(output, combined)
        self.assertEqual(output.getvalue(), (DOCS / "loracell-compat.csv").read_text())


if __name__ == "__main__":
    unittest.main()
