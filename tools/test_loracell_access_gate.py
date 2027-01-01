# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Client-side admission cannot edit an offer, admit a stale grant, or block a reply."""
from collections import defaultdict
import unittest

from loracell_access_gate import Gate, Budget, B, S, w


class Radio:
    burst = 99  # Unrelated control-loss fixture.

    def install(self):
        self.first = w.t.b.Post(1, 0, 'local', {0:(1,)}, 0, B*360)
        self.groups = [[self.first]]
        self.home = [0]
        self.cells = [{}]
        self.traffic = defaultdict(list)
        self.received = []
        self.ups = {}
        self.tick = 0
        self.valid = True

    def prepare(self, beat):
        self.check = set()

    def hears(self, u):
        return self.valid

    def arrive(self, post):
        self.received.append(post)

    def route(self, post, cell, targets, now):
        self.ups[post] = now


class TestCell(Gate, Radio):
    interval = 20
    gate_burst = 1


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.m = TestCell()
        self.m.install()
        self.m.prepare(0)

    def test_debt_survives_the_frame(self):
        b = Budget(20, 1)
        self.assertTrue(b.grant())
        b.accept()
        b.accept()
        self.assertEqual([b.grant() for _ in range(4)], [False, False, False, True])

    def test_no_duplicate_charge_or_cross_frame_permission(self):
        m = self.m
        m.arrive(m.first)
        for _ in range(2):
            m.route(m.first, 0, (), 10)
        self.assertEqual(m.budgets[0].credit, 0)
        self.assertTrue(m.allow[0])
        m.tick += 1
        m.prepare(1)
        self.assertFalse(m.allow[0])

    def test_missing_grant_and_no_timer_reset(self):
        m = self.m
        m.valid = False
        m.arrive(m.first)
        self.assertFalse(m.received)
        self.assertEqual(m.traffic[1], [m.first])
        m.valid = True
        m.tick += 1
        m.prepare(1)
        self.assertIn(0, m.check)
        m.arrive(m.traffic[1][0])
        self.assertEqual((m.first.born, m.first.expires), (1, B*360))
        self.assertEqual(m.accepted_at[m.first], B)
        self.assertFalse(m.pending_start)

    def test_bounded_wait_and_reply_exemption(self):
        m = self.m
        m.valid = False
        m.wait = 30
        m.arrive(m.first)
        reply = object()
        m.arrive(reply)
        for tick in (1, 2, 3):
            m.tick = tick
            m.prepare(tick)
            m.arrive(m.traffic[tick][0])
        self.assertEqual(m.received, [reply])
        self.assertEqual(m.blocked, {m.first})
        self.assertFalse(m.pending_start or m.traffic[4])

    def test_one_pending_opener_per_client(self):
        m = self.m
        m.allow[0] = False
        other = w.t.b.Post(S, 0, 'local', {0:(1,)}, 0, B*360)
        m.openers.add(other)
        m.arrive(m.first)
        m.arrive(other)
        self.assertEqual(m.blocked, {other})
        self.assertIs(m.pending_start[0], m.first)


if __name__ == '__main__':
    unittest.main()
