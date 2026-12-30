"""Host-only invariants for the QK cell study. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest

import qk_cell as q


class Layout(unittest.TestCase):
    def test_airtime(self):
        self.assertEqual(q.QK[:2]+[q.QK[9]], [112768, 41536, 73856])
        self.assertEqual(sum(q.QK), 851200)
        self.assertEqual(q.rolling(q.QK, 367), 17385984)
        self.assertEqual([q.rf(sf, 40) for sf in (5, 6, 7)], [8208, 14112, 24640])
        self.assertEqual(q.PAGE, 148368)
        self.assertEqual(q.rolling(q.QK, 367)+3670000+21*(q.PAGE+q.EXTRA), 29211712)
        self.assertLessEqual(q.charge(8, 240), q.EXTRA)
        self.assertRaises(ValueError, q.rf, 9, 256)

    def test_all_templates_fit(self):
        self.assertEqual(q.optimize(q.MIXES['balanced']), q.BASE)
        for mix in q.MIXES.values():
            c = q.optimize(mix)
            self.assertTrue(all(a >= b for a, b in zip(c, mix)))
            s = list(q.slots(c))
            self.assertEqual(len(s), 32*sum(c))
            self.assertEqual(len({(lane, leg) for lane, leg, *_ in s}), len(s))
            self.assertTrue(all(a[-1] <= b[-2] for a, b in zip(s, s[1:])))
            for lane, leg, sf, start, end in s:
                self.assertTrue(0 <= lane < 512)
                self.assertIn(start//10000000, q.BEATS)
                self.assertGreaterEqual(start % 10000000, 1200000)
                self.assertLessEqual(end % 10000000, 8800000)
        self.assertRaises(ValueError, list, q.slots([0, 0, 0, 0, 32]))
        self.assertRaises(ValueError, list, q.slots([33, 0, 0, 0, 0]))

    def test_channels(self):
        key = b'public test only'
        for lane in range(4):
            last = set()
            for b in range(50):
                p = q.hops(key, lane, b)
                self.assertEqual(sorted(p), list(range(64)))
                for t in range(64):
                    new = {p[t], p[(t+32) % 64]}
                    self.assertTrue(last.isdisjoint(new))
                    last = new
        self.assertNotEqual(q.hops(key, 0, 0), q.hops(key, 1, 0))

    def test_initial_profile(self):
        self.assertEqual([q.select_sf(p, 12) for p in q.POWER], list(q.SFS))
        self.assertIsNone(q.select_sf(-112, 12))


class State(unittest.TestCase):
    def test_earliest_expiry(self):
        args = [101, 99, 779, 61, 5, True, True]
        self.assertTrue(q.eligible(*args))
        for i, value in [(1, 102), (1, 98), (1, None), (2, 780), (3, 62),
                         (4, 5.001), (4, None), (4, float('nan')), (5, False), (6, False)]:
            self.assertFalse(q.eligible(*args[:i], value, *args[i+1:]))

    def trace(self, n=8, arrivals=(0,), bad=(), pages_lost=(), policy='balanced'):
        rows = [(t in arrivals, t not in bad, True, t not in pages_lost, False, True)
                for t in range(n)]
        s, delay, ack = Counter(), [], []
        q.simulate(rows, 0, policy, n, s, delay, ack)
        return s, delay, ack

    def test_lost_receipt_no_resend(self):
        s, delay, ack = self.trace(pages_lost=(1, 2, 3, 4))
        self.assertEqual((s['tx'], s['gated'], delay, ack), (1, 2, [0], [5]))
        s, delay, ack = self.trace(pages_lost=(1, 2), policy='blind')
        self.assertEqual((s['duplicate_tx'], s['delivered']), (2, 1))

    def test_only_negative_moves(self):
        s, delay, ack = self.trace(bad=(0, 1, 2, 3), pages_lost=(1,))
        self.assertEqual((delay, ack), ([3], [4]))
        self.assertEqual((s['tx'], s['fallback'], s['alt_tx']), (3, 1, 1))

    def test_return_and_parity_wrap(self):
        s, delay, ack = self.trace(arrivals=(0, 3, 4), bad=(0, 1))
        self.assertEqual((s['fallback'], s['alt_tx'], s['probe']), (1, 2, 1))
        self.assertEqual((s['acked'], delay, ack), (3, [2, 0, 0], [3, 1, 1]))

    def test_coalescing_does_not_skip_inflight(self):
        s, delay, ack = self.trace(arrivals=(0, 1, 2), bad=(0, 1))
        self.assertEqual((s['coalesced'], s['acked'], delay), (1, 2, [2, 1]))

    def test_long_backoff(self):
        s, _, _ = self.trace(n=12, bad=range(12), policy='fixed')
        self.assertEqual((s['tx'], s['open'], s['acked']), (5, 1, 0))

    def test_join_accounting(self):
        for n in (1, 16, 256):
            s, delay = q.joins(n, 5, 'spread', 42)
            self.assertEqual(s['unfinished']+len(delay), n)
            self.assertLessEqual(s['grants'], 5*s['batches'])
            self.assertLessEqual(s['grant_us'], q.EXTRA*s['batches'])


if __name__ == '__main__':
    unittest.main()
