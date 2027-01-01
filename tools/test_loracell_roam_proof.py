# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Receipt routing, single authority and departure boundaries."""
from collections import Counter
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import loracell_roam_proof as sim


def packet(sender, ident, expires=2000):
    return sim.op.t.b.Post(0, sender, "routed", {4:(7,)}, ident, expires*sim.S)


class ProofTest(unittest.TestCase):
    def test_manifest_only_lists_pending_for_this_client(self):
        posts = [packet(7, i) for i in (9, 2, 4)]
        posts += [packet(8, 1), packet(7, 3, 10)]
        self.assertEqual(sim.manifest(7, posts, 10*sim.S), (2, 4))
        self.assertEqual(sim.manifest(7, posts, 2000*sim.S), ())

    def test_no_duplicate_or_expired_copy(self):
        j = sim.ReceiptJournal()
        first, second = packet(8, 100), packet(8, 101, 100)
        j.remember(0, 7, first)
        j.remember(0, 8, second)
        self.assertEqual(j.select(0, [7, 7, 19], set()), [first])
        self.assertEqual(j.select(0, [7, 8], {first}), [second])
        self.assertEqual(j.select(100*sim.S, [8], set()), [])
        j.remember(899*sim.S, 7, first)
        self.assertEqual(j.select(900*sim.S, [7], set()), [])

    def test_bounded_home_cache(self):
        j = sim.ReceiptJournal()
        for i in range(10):
            j.remember(i, i, packet(9, 100+i))
        self.assertEqual(list(j.entries), list(range(2, 10)))
        self.assertEqual(j.evictions, 2)
        self.assertFalse(j.select(20, [0, 1], set()))

    def test_reauthentication_and_denials(self):
        self.assertEqual(sim.admission(True, True, True, 3, 2), "commit")
        self.assertEqual(sim.admission(True, False, True, 3, 2), "check")
        for args in ((False, True, True, 3, 2), (True, True, False, 3, 2),
                     (True, True, True, 1, 2), (True, False, True, 2, 2)):
            self.assertEqual(sim.admission(*args), "deny")

    def test_retries_cannot_commit_twice(self):
        move = sim.op.Move(7, 5, 4, 0, 2, "commit")
        state = SimpleNamespace(moving={7:move}, gen=Counter({7:2}), directory={7:4},
                                issue=Mock(), commit_visit=Mock())
        n = sim.op.Notice("binding", (7, 2), "commit", 4)
        sim.Trial.notice(state, n, sim.a.HOME, 100)
        state.issue.assert_called_once_with(move, "ready", 100)
        state.commit_visit.assert_not_called()

    def test_next_stop_keeps_deadline(self):
        t = object.__new__(sim.Trial)
        t.tick, t.handoff_plan = 12, sim.SELECT
        t.move_plan, t.moving = {12:[7]}, {7:sim.op.Move(7, 8, 9, 0, 1)}
        t.position_on_route, t.epochs = {7:9}, Counter({7:1})
        t.offline, t.block, t.waiting = set(), set(), {7:[1]}
        t.home, t.guests, t.study = {7:8}, {7:1}, Counter()
        t.log_roam = Counter(moves=1)
        with patch.object(sim.a.Region, "prepare"), patch.object(
                sim.Trial, "scenario", SimpleNamespace(overlap=12)):
            t.prepare(0)
        self.assertEqual((t.moving[7].new, t.moving[7].epoch), (10, 2))
        self.assertEqual((t.study["departed"], t.study["unavailable"]), (1, 1))
        self.assertFalse(t.waiting)
        self.assertEqual(t.home[7], 8)

    def test_rotation_reuses_one_existing_turn(self):
        t = object.__new__(sim.Trial)
        t.tick, t.handoff_plan = 1, sim.POLICIES["rotate"]
        t.move_plan, t.guests = {}, {7:1, 8:2}
        t.moving = {u:sim.op.Move(u, 8, 9, 0, 1) for u in t.guests}
        t.contact = {9:t.moving[7]}
        t.position_on_route, t.study = {7:9, 8:9}, Counter()
        t.offline, t.block = set(), {7}
        with patch.object(sim.a.Region, "prepare"), patch.object(
                sim.Trial, "scenario", SimpleNamespace(overlap=12)):
            t.prepare(0)
        self.assertEqual(list(t.moving), [8, 7])
        self.assertEqual(list(t.contact), [9])
        self.assertEqual(t.offline, {7, 8})

    def test_complete_snapshot_only_filters_known_receipts(self):
        dm, ack = packet(7, 55), packet(8, 56)
        m = sim.op.Move(7, 8, 9, 0, 1)
        m.complete, m.snapshot, m.ids = True, 20, ()
        for stamp, complete, pending, expected in ((10, True, (), 0), (10, False, (), 1),
                                                   (10, True, (55,), 1), (21, True, (), 1)):
            m.complete, m.ids = complete, pending
            state = SimpleNamespace(directory={7:8}, issue=Mock(), study=Counter(),
                                    scenario=sim.a.replay.BASE, handoff_plan=sim.SELECT,
                                    router=Mock(), originals={ack:dm},
                                    history={7:[(stamp, sim.op.t.tr.RECEIPT, ack, False)]})
            sim.Trial.commit_visit(state, m, 30)
            self.assertEqual(state.router.control.call_count, expected)
            self.assertEqual(state.directory[7], 9)


if __name__ == "__main__":
    unittest.main()
