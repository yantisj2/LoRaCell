# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Stress the actual HTV4 regional queue against an independent list model."""
from collections import Counter
import random
import tempfile
import unittest

import loracell_r2 as r2
from loracell_pools import board
from loracell_qos_native import Queue, LOCAL, REGIONAL, GATEWAY, OUTSIDE, PROTECTED, COPY


class QoSQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.lib = board.library(board.build(tmp.name))

    def setUp(self):
        self.q = Queue(self.lib)

    def test_default_regional_packer_reserves_fast_lane_for_every_kind(self):
        q = self.q.pool
        for i in range(184):
            self.assertEqual(self.lib.lc_put(q, r2.Record(kind=i % 4), 0), i)
        for k in range(4):
            self.assertEqual(self.lib.lc_put(q, r2.Record(kind=k), 0), -1)
        for i in range(8):
            self.assertEqual(self.lib.lc_put(q, r2.Record(kind=0), 1), 184 + i)
        self.assertEqual(q.used, 192)
        self.assertEqual(self.lib.lc_take(q, 4), 184)
        self.assertEqual(self.lib.lc_put(q, r2.Record(kind=1), 0), -1)
        self.assertEqual(self.lib.lc_put(q, r2.Record(kind=1), 1), 184)

    def test_originals_outrank_copies_and_borrow_unused_slots(self):
        q = self.q
        self.assertFalse(q.put(300, OUTSIDE, 0, 40, COPY))
        for i in range(8):
            self.assertTrue(q.put(i, PROTECTED, 0, 40, COPY))
        self.assertFalse(q.put(301, PROTECTED, 0, 40, COPY))
        for i in range(8, 184):
            self.assertTrue(q.put(i, LOCAL, 0, 40))
        for service in (LOCAL, REGIONAL, GATEWAY, OUTSIDE):
            self.assertFalse(q.put(302, service, 0, 40))
        for i in range(184, 192):
            self.assertTrue(q.put(i, PROTECTED, 0, 40))
        self.assertFalse(q.put(303, PROTECTED, 0, 40))
        self.assertEqual(q.pack(1, 1), ([184, 185, 186, 187], []))
        self.assertEqual(q.pack(2, 2), ([188, 189, 190, 191], []))
        self.assertEqual(q.pack(3, 3, limit=104), ([0], []))
        self.assertEqual(q.phase, 0)
        self.assertEqual(q.pack(40, 40, blocked=True), ([], list(range(8, 184)) + list(range(1, 8))))
        for i in range(192):
            self.assertTrue(q.put(i, PROTECTED, 40, 41))
        self.assertEqual(q.pack(41, 41), ([], list(range(192))))
        self.assertEqual(q.pool.used, 0)

    def test_contested_floor_survives_alerts_blockage_and_lending(self):
        q = self.q
        for i in range(184):
            self.assertTrue(q.put(i, i % 4, 0, 10000))
        owners = Counter()
        for t in range(1000):
            if t % 5 == 2:
                self.assertTrue(q.put(200, PROTECTED, t, t+1))
                self.assertEqual(q.pack(t, t, blocked=True), ([], []))
                self.assertEqual(q.pack(t, t, limit=72), ([200], []))
                self.assertEqual(q.phase, 2)
            (token,), expired = q.pack(t, t, limit=72)
            self.assertFalse(expired)
            owners[token % 4] += 1
            self.assertTrue(q.put(token, token % 4, t, 10000))
        self.assertEqual(owners, {LOCAL: 800, REGIONAL: 200})
        self.assertEqual(q.pool.used, 184)
        q.pack(10000, 10000)
        for i in range(5):
            self.assertTrue(q.put(i, OUTSIDE, 10000, 10100))
            self.assertEqual(q.pack(10000, 10000), ([i], []))
        self.assertEqual(q.phase, 0)

    def test_randomized_parity(self):
        # Compare every admission, expiry, unpacked token and phase. Include
        # future records, partial parcels, blocked service and saturation.
        rng = random.Random(61305)
        q = self.q
        costs = (48, 48, 48, 24, 80)
        rows = {}
        phase = token = refusals = 0
        for t in range(1000):
            ordinary = sum(s != PROTECTED or k == COPY for s, k, _, _ in rows.values())
            copies = sum(k == COPY for _, k, _, _ in rows.values())
            for _ in range(rng.randrange(12)):
                token += 1
                service = rng.randrange(5)
                kind = rng.randrange(5 if service == PROTECTED else 4)
                ready = t + rng.randrange(10)
                expires = ready + rng.randrange(1, 100)
                original = service == PROTECTED and kind != COPY
                accept = (len(rows) < 192 and (original or ordinary < 184)
                          and (kind != COPY or copies < 8))
                self.assertEqual(q.put(token, service, ready, expires, kind), accept)
                if accept:
                    ordinary += not original
                    copies += kind == COPY
                    rows[token] = service, kind, ready, expires
                else:
                    refusals += 1
            cutoff = max(0, t - rng.randrange(3))
            blocked = rng.random() < .12
            limit = rng.choice((48, 72, 104, 152, 216))
            expired = sorted((i for i in rows if rows[i][3] <= t), key=lambda i: rows[i][0])
            for i in expired:
                del rows[i]
            eligible = [i for i, (_, k, ready, _) in rows.items()
                        if not blocked and ready <= cutoff and costs[k] + 24 <= limit]
            services = {rows[i][0] for i in eligible}
            order = [PROTECTED, LOCAL, REGIONAL, GATEWAY, OUTSIDE]
            if len(services) >= 2 and PROTECTED not in services:
                if phase == 2:
                    order[1:3] = [REGIONAL, LOCAL]
                phase = (phase + 1) % 5
            eligible.sort(key=lambda i: (order.index(rows[i][0]), rows[i][1] == COPY))
            taken = []
            size = 24
            for i in eligible:
                n = costs[rows[i][1]]
                if size + n <= limit:
                    taken.append(i)
                    size += n
                    del rows[i]
            self.assertEqual(q.pack(t, cutoff, blocked, limit), (taken, expired))
            self.assertEqual((q.batch.bytes, q.phase, q.pool.used), (size, phase, len(rows)))
        self.assertGreater(refusals, 0)
        self.assertEqual(q.pool.peak, 192)
