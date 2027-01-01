# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Isolated admission accounting and cutoff checks."""
import unittest

from loracell_admission_capacity import trial


class AdmissionCapacity(unittest.TestCase):
    def test_committed_without_return(self):
        for role in ('SR', 'MR'):
            first = trial(role, 'booked', 61305, 0, 1, 10)
            self.assertEqual((first['committed'], first['done'], first['pending']), (1, 0, 1))
            self.assertIsNone(first['p95_s'])
            second = trial(role, 'booked', 61305, 0, 1, 20)
            self.assertEqual(second['all_s'], 20)
            self.assertEqual(second['feeder_records'], 2 if role == 'SR' else 0)

    def test_booked_limit_and_open_fragments(self):
        busy = trial('MR', 'booked', 61305, 0, 500)
        self.assertEqual((busy['done'], busy['completed_per_s']), (360, .1))
        self.assertIsNone(busy['p95_s'])
        single = trial('SR', 'open', 61305, 0, 1)
        self.assertEqual((single['attempts'], single['feeder_records']), (3, 11))
        self.assertEqual(single['total_tx_us'], sum(single[k] for k in
                         ('client_us', 'grant_us', 'signal_us', 'feeder_us')))

    def test_fence_and_missed_grant(self):
        early = trial('MR', 'restart', 61305, 0, 48, 70)
        self.assertEqual((early['committed'], early['done']), (48, 0))
        late = trial('MR', 'restart', 61342, .05, 48)
        self.assertEqual((late['by80'], late['done'], late['all_s']), (47, 48, 100))
        with self.assertRaises(ValueError):
            trial('SR', 'restart', 61305, 0, 25)

    def test_closed_and_staggered(self):
        out = trial('SR', 'open', 61305, 1, 24)
        self.assertEqual((out['done'], out['pending']), (0, 24))
        active = trial('SR', 'stagger', 61305, .05, 1024)
        self.assertEqual((active['done'], active['p95_s']), (1024, 100))
        self.assertEqual(active['seconds'], 30 * 86400)


if __name__ == '__main__':
    unittest.main()
