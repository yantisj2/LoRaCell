# Copyright (c) 2027 Jonathan Yantis. MIT.
import csv
from pathlib import Path
from unittest import TestCase
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock

import loracell_coord as sim
from loracell_coord import SERVICE, STEP, base, expansion


class Coordination(TestCase):
    def test_two_extensions_use_coordinated_feedback_by_default(self):
        protocol = next(iter(expansion.PRESETS))
        job = (protocol, 3, "event", 61500, 2, 6, True, True)
        row = expansion.scheduled_trial(job)
        self.assertEqual(row["policy"], "link3")
        self.assertEqual(row["radios"], 8)
        self.assertTrue(row["blank"])
        self.assertGreater(row["avoided"], 0)
        self.assertEqual(row["sample_n"], row["from2"] + row["from3"])
        self.assertGreater(row["from2"] * row["from3"], 0)
        self.assertEqual(sim.rollup([row])[0]["paired"], 0)

    def test_published_validation_counts_all_directions_and_receipts(self):
        root = Path(__file__).resolve().parents[1]
        data = root / "docs/region1/data"
        with (data / "validation.csv").open() as source:
            rows = [
                {k: int(v) if v.isdecimal() else v for k, v in r.items()}
                for r in csv.DictReader(source)
            ]
        sim.validate(rows)
        self.assertEqual(len(rows), 2 * 3 * 24)
        self.assertEqual({r["seed"] for r in rows}, set(range(61500, 61524)))
        counts = sim.rollup(rows)
        with (data / "validation-summary.csv").open() as summary:
            self.assertEqual(
                list(csv.DictReader(summary)),
                [{k: str(v) for k, v in r.items()} for r in counts],
            )
        adopted = [r for r in counts if r["policy"] == sim.ADOPTED_POLICY]
        self.assertEqual({r["protocol"] for r in adopted}, {"meshcore", "meshtastic"})
        for r in adopted:
            self.assertEqual((r["runs"], r["paired"], r["above99"]), (24, 24, 48))
            self.assertEqual(r["dm_proof"], r["dm_n"])
            self.assertEqual(r["lc_blocked"], 0)
            self.assertLess(r["mean_delta_pp"], 0)  # Preserve the legacy receipt cost.

    def test_default_is_late_without_more_airtime(self):
        for boards in (2, 3, 4):
            late = list(expansion.branches(boards, 2, 0, SERVICE))
            before = list(expansion.branches(boards, 2, 0, SERVICE, False))
            self.assertEqual(len(late), len(before))
            self.assertEqual([5 * SERVICE // 6 + STEP] * 2, [s.at for s in late if s.dst >= 2])
            self.assertEqual([SERVICE // 6 + STEP] * 2, [s.at for s in before if s.dst >= 2])
            # Same number of actual turns as before, also with rephasing.
            self.assertEqual(len(late), len(list(sim.calendar(boards, 0, SERVICE))))

    def test_no_simultaneous_tx_and_rx(self):
        for boards in (2, 3, 4):
            for x, windows in sim.protected(boards).items():
                slots = [s.at for s in sim.calendar(boards, 0, SERVICE) if s.src == x]
                slots.append(0 if x == 1 else STEP)
                for t in slots:
                    self.assertFalse(any(t < end and t + STEP > start for start, end in windows))
                for t in range(0, 2 * SERVICE, 17297):
                    for length in (82432, 260000, 400000):
                        at = sim.free_time(windows, t, length)
                        self.assertGreaterEqual(at, t)
                        self.assertLess(at, t + SERVICE)
                        for tick in (0, SERVICE, 2 * SERVICE, 3 * SERVICE):
                            self.assertFalse(
                                any(
                                    at < tick + end and at + length > tick + start for start, end in windows
                                )
                            )

    def test_fit_after_busy_deferral(self):
        for delay, size in sim.CAP.items():
            self.assertLessEqual(delay + base.rf(9, size) + base.GUARD, STEP)
            if size < 216:
                self.assertGreater(delay + base.rf(9, size + 1) + base.GUARD, STEP)
        self.assertEqual(sim.CAP[150000], 147)
        self.assertEqual(sim.CAP[225000], 93)

    def test_overlap_while_in_flight_erases_the_whole_frame(self):
        s = base.Slot(1000, 0, 1, 0, False)
        for end in (1000, 1001):
            edge = SimpleNamespace(
                c=Counter(), last_gateway={1: end}, radio_blocked=Counter(), desense=True, arrive=Mock()
            )
            ready = []
            sim.Edge.frame_end(
                edge, s, [("sample", (0, 1, 3), False)], ["data", "receipt"], False, 1000, [], ready
            )
            if end == 1000:
                self.assertEqual(ready, ["data", "receipt"])
                edge.arrive.assert_called_once()
            else:
                self.assertEqual(ready, [])
                edge.arrive.assert_not_called()
                self.assertEqual(edge.c["tunnel_blank"], 2)
                self.assertEqual(edge.c["native_blank"], 1)

    def test_feedback_is_one_hop_only(self):
        p = sim.primary.Native(0, (2, 0, 1, 3), "sample", 19)
        obj = SimpleNamespace(pending={(19, 0, 1)}, sent=Counter(), c=Counter(), put=Mock(), now=SERVICE)
        sim.Edge.check_link(obj, p, (0, 1, 3), ("core", 0, 1))
        obj.put.assert_called_once_with(p, (0, 1, 3), False, "core", SERVICE)
        # A received token cancels only this sender's pending copy.
        obj.put.reset_mock()
        obj.pending.add((19, 1, 3))
        sim.Edge.check_link(obj, p, (0, 1, 3), ("core", 0, 1))
        obj.put.assert_not_called()
        self.assertEqual(obj.pending, {(19, 1, 3)})

    def test_reference_and_real_receipts(self):
        job = ("meshcore", 3, "normal", 61305)
        reference = expansion.trial((*job, 2, 6, False, True))
        rows = [sim.trial((*job, 6, k)) for k in ("isolated", "strict", "control", "link3", "patient")]
        for k in ("trace", "proof", "dm_proof", "sample_got", "peak_tx", "legacy_us", "native_us"):
            self.assertEqual(rows[0][k], reference[k])
        sim.validate(rows)
        self.assertGreater(rows[1]["tunnel_blank"], 0)
        self.assertGreater(rows[1]["legacy_blocked"], 0)
        self.assertEqual(rows[3]["native_blocked"], 0)
        self.assertGreater(rows[3]["avoided"], 0)
        self.assertGreater(rows[3]["link_ids"], 0)
        self.assertLess(rows[4]["feedback_only"], rows[3]["feedback_only"])
        self.assertEqual(rows[4]["native_blocked"], 0)
        self.assertEqual(rows[3]["sample_proof"], "")
        self.assertGreater(rows[3]["sample_got"], rows[2]["sample_got"])
        self.assertEqual(sim.rollup(rows)[-1]["paired"], 1)
        with self.assertRaises(AssertionError):
            sim.validate([rows[0], dict(rows[1], trace="unmatched")])
