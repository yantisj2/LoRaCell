"""Offline frame regression checks. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest

import qk_cell as q
import qk_v1 as v
import qk_scenarios as s


class TrialLayout(unittest.TestCase):
    def test_turns(self):
        for plan, expected in [('start',8576), ('fast',13696)]:
            self.assertEqual(v.resources(plan)['primary_app_bytes'], expected)
            self.assertEqual(v.resources(plan)['min_guard_us'], 93728)
            for epoch in (0, 1):
                full = list(v.physical(plan, epoch, True))
                normal = list(v.physical(plan, epoch, False))
                self.assertEqual(len(full), 208)
                self.assertEqual(len(normal), 176)
                self.assertTrue(set(normal).issubset(full))
                self.assertEqual([l for _, l, *_ in full if l is not None], list(range(144)))
                self.assertEqual(Counter(u for u, l, *_ in full if l is None), Counter(range(64)))
                self.assertTrue(all(u%2 == epoch for u, l, *_ in normal if l is None))
                self.assertTrue(all(a[-1] <= b[-2] for a,b in zip(full, full[1:])))
                for u, lane, sf, size, start, end in full:
                    self.assertGreaterEqual(1000*(end-start)-q.rf(sf, size), 90000)
                    self.assertLessEqual(end % 10000, 8800)
                    if lane is None:
                        cls = int(v.layout(plan)[1][list(v.layout(plan)[0]).index(u)])
                        self.assertEqual(sf, v.PROFILES[plan][1][cls])

    def test_charge(self):
        for frame in s.FRAMES.values():
            cap = s.capacity(frame)
            self.assertTrue(cap['fits_study'])
            self.assertEqual(cap['mandatory_us'], 21*cap['page_us'])
            self.assertLessEqual(q.rf(9,64)+90000, s.QUIET_MS*1000)

    def test_exposure(self):
        for frame in s.FRAMES:
            result = s.exposure(frame, 4, 3200, 1, 1710, epochs=5)
            self.assertEqual(result['exposed_pct'], 0)
            self.assertEqual(result['probes'], 5*(s.capacity(s.FRAMES[frame])['lanes'] +
                                                 s.FRAMES[frame].polls))


class Traffic(unittest.TestCase):
    def run_case(self, name, *args):
        return s.simulate('sensor',name,s.arguments(['--hours','2','--trials','1',*args]))

    def test_rotation(self):
        baseline = self.run_case('wake','--loss','0','--page-loss','0')
        a = Counter(baseline['access'])
        self.assertEqual(a['custody'],128)
        self.assertEqual(a['colliding_tx'],0)
        self.assertEqual(a['attempts'],128)
        self.assertEqual(baseline['access_p95_min'],21)
        failed = self.run_case('wake','--loss','1')
        self.assertEqual(failed['access'].get('custody',0),0)
        self.assertEqual(failed['access']['expired'],128)
        blocked = self.run_case('wake','--page-loss','1')
        self.assertEqual(blocked['access'].get('attempts',0),0)

    def test_offers_and_proof(self):
        for kind in ('rotate','hybrid','random'):
            sample = self.run_case('balanced','--policy',kind,'--receipts','1')
            a = Counter(sample['access'])
            self.assertEqual(a['proof_offered'], a['message_offered'])
            self.assertEqual(a['offered'], sum(a[k] for k in ('overflow','expired','open','custody')))
            if kind == 'rotate':
                ref = a['offered']
            self.assertEqual(a['offered'],ref)
        fire = self.run_case('message','--receipts','0','--best-effort')
        self.assertIsNone(fire['proof_pct'])
        self.assertEqual(fire['downstream'].get('terminal_echo',0),0)
        self.assertEqual(fire['downstream'].get('proof_ul',0),0)

    def test_plan_rejection(self):
        with self.assertRaises(ValueError):
            self.run_case('wake','--park-cap','16')
        self.assertEqual(self.run_case('sensor','--down-ms','500')['status'], 'ok')

    def test_narrower_rotation(self):
        compact = self.run_case('sensor', '--loss', '0','--page-loss','0')
        sparse = self.run_case('sensor', '--loss', '0','--page-loss','0', '--park-cap','64')
        self.assertEqual(compact['released_ms'], 4720)
        self.assertEqual(compact['access']['offered'], sparse['access']['offered'])
        self.assertGreaterEqual(compact['quiet_pct'], sparse['quiet_pct'])


if __name__ == '__main__':
    unittest.main()
