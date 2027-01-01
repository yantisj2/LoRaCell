# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Boundaries of the roaming, listener, convoy and recovery experiments."""
from collections import Counter
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import loracell_anchor as anchor
import loracell_corridor as road
import loracell_listening as listen
import loracell_route_recovery as recovery
import loracell_trip as trip


class Authority(unittest.TestCase):
    def test_offer_cannot_commit(self):
        site = 4
        for plan in anchor.OPTIONS:
            expected = anchor.REGIONAL if plan in ("anchor", "combined") else anchor.HOME
            for step in ("commit", "ready", "release"):
                self.assertEqual(anchor.authority(plan, site, step), expected)
            first = 0 if plan in ("offer", "combined") else expected
            self.assertEqual(anchor.authority(plan, site, "check"), first)
            self.assertEqual(anchor.authority(plan, site, "grant"), first)
        self.assertEqual(anchor.between(1, 1, False), (1,))
        self.assertEqual(len(anchor.between(anchor.HOME, anchor.REGIONAL, False)), 3)

    def test_stale_and_repeated_commit(self):
        move = SimpleNamespace(key=(7, 2), state="commit", new=4, old=5)
        m = SimpleNamespace(moving={7: move}, option="anchor", log_roam=Counter(),
                            directory={7: 5}, generation=Counter(), delegated=True,
                            history={7: []}, issue=Mock())
        for epoch in (1, 2, 2):
            n = anchor.op.Notice("binding", (7, epoch), "commit", 4)
            anchor.Region.notice(m, n, anchor.REGIONAL, 0)
        self.assertEqual(m.log_roam["late_control"], 1)
        self.assertEqual(m.directory[7], 4)
        self.assertEqual(m.generation[7], 2)
        self.assertEqual([args[0][1] for args in m.issue.call_args_list],
                         ["ready", "release", "ready"])

    def test_departure_and_timeout(self):
        c = Counter()
        good = [Mock(random=lambda: .9)]*6
        self.assertEqual(trip.admission(0, 8, 1, (), True, good, c), 7)
        self.assertEqual((c["access"], c["setup"]), (4, 4))
        self.assertIsNone(trip.admission(0, 6, 1, (), True, good, c))
        self.assertIsNone(trip.admission(0, 30, 1, (0,)*6, False, good, c))
        self.assertEqual(trip.admission(0, 30, 1, (0,)*2, True, good, c), 11)

    def test_no_silent_extension(self):
        c = Counter()
        self.assertEqual(trip.lease_windows("warm15", (0,), 1, 42, c), [(0, 360)])
        self.assertEqual((c["grants"], c["granted"]), (4, 4))
        cold = trip.lease_windows("cold15", (0,), 1, 42, Counter())
        self.assertEqual(len(cold), 4)
        self.assertGreater(cold[1][0], cold[0][1])
        self.assertEqual(trip.lease_windows("warm30", (0,)*16, 1, 42, Counter()), [])


class Radio(unittest.TestCase):
    def test_next_observation_only(self):
        def row(t, i, seen):
            return (t, i, seen, 0, 0, 1)
        series = [row(0, 0, {1: -90, 2: -96}), row(30, 1, {2: -91}),
                  row(60, 2, {3: -77}), row(130, 4, {1: -81, 2: -88}),
                  row(160, 5, {2: -75})]
        data = listen.replay([series])["all"]
        self.assertEqual(data["sticky"]["pairs"], 3)
        self.assertEqual(data["sticky"]["heard"], 0)
        self.assertEqual(data["close"]["extra_listens"], 1)
        self.assertEqual(data["close"]["rescues"], 1)
        self.assertEqual(data["all"]["rescues"], 2)
        self.assertEqual(data["all"]["one_hop_us"], 2*listen.SINGLE_US)

    def test_sticky_and_loss(self):
        f = listen.trace.choose
        seen = {1: -95, 2: -89}
        prior, pending = f("twice6", (1,), None, seen)
        self.assertEqual((prior, pending), ((1,), 2))
        self.assertEqual(f("twice6", prior, pending, seen), ((2,), None))
        self.assertEqual(f("twice6", prior, pending, {3:-107}), ((3,), None))

    def test_no_seat_creation_or_instantaneous_sr(self):
        for order in ("rotate", "lottery"):
            d = road.run(30, 12, .2, "chase", 75000, order)
            self.assertGreater(d["sr_started"], 0)
            self.assertEqual(d["sr_activated"], 0)
            e = road.run(30, 12, .2, "split", 75000, order)
            self.assertEqual(e["sr_started"], 0)
            self.assertEqual(e["usable"], e["MR"]+e["LR"])
            self.assertLessEqual(e["MR_peak"], 8)
            self.assertLessEqual(e["LR_peak"], 4)
            self.assertGreater(e["usable"], d["usable"])


class Restart(unittest.TestCase):
    def test_scope_and_spare_bit(self):
        values = [0, 255, 256, 510]
        self.assertEqual([i for item in recovery.masks(values+values)
                          for i in recovery.unpack(*item)], values)
        for i in (-1, 511):
            with self.assertRaises(ValueError):
                list(recovery.masks([i]))
        for block, bits in [(1, bytes(31)), (1, (1<<255).to_bytes(32, "big")), (2, bytes(32))]:
            with self.assertRaises(ValueError):
                recovery.unpack(block, bits)

    def test_compiled_packing_and_generation_order(self):
        with TemporaryDirectory() as tmp:
            lib = recovery.r2.library(recovery.r2.build(tmp))
            slow = recovery.run(lib, "durable", 4, 24, 74000)
            safe = recovery.run(lib, "durable-mask", 4, 24, 74000)
            cold = recovery.run(lib, "paced-mask", 1, 24, 74000)
        self.assertLess(slow["withdrawn"], 24)
        self.assertEqual((safe["withdrawn"], safe["withdraw_ok"]), (24, 2))
        self.assertEqual((safe["probe_ok"], safe["stale_end"]), (60, 0))
        self.assertGreaterEqual(cold["older_filtered"], 24)
        self.assertEqual((cold["snapshot_ok"], cold["stale_end"]), (511, 0))


if __name__ == "__main__":
    unittest.main()
