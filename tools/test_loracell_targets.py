# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Reliability gates count planned work, without rounding or empty passes."""
import unittest

import loracell_targets as targets
from loracell_delivery_times import deadline


class Targets(unittest.TestCase):
    def test_three_nines(self):
        self.assertEqual(targets.meets(999,1000,999),1)
        self.assertEqual(targets.meets(998,999,999),0)
        self.assertEqual(targets.meets(9994,10005,999),0)

    def test_two_nines(self):
        self.assertEqual(targets.meets(99,100,990),1)
        self.assertEqual(targets.meets(98,99,990),0)
        self.assertEqual(targets.meets(0,0,990),'')
        with self.assertRaises(ValueError):
            targets.meets(104,103,990)

    def test_time_to_three_nines_keeps_undelivered_turns_in_denominator(self):
        hist = {134: 499, 45: 500}
        self.assertEqual(deadline(hist, 1000, 500), '4.5')
        self.assertEqual(deadline(hist, 1000, 999), '13.4')
        self.assertEqual(deadline(hist, 1001, 999), '')
        self.assertEqual(deadline({}, 0, 999), '')

    def test_probe_offsets_keep_the_same_limits(self):
        default,trial=targets.POLICIES['default'],targets.POLICIES['repair']
        self.assertFalse(default.replay)
        self.assertTrue(trial.replay)
        self.assertEqual(default.records,trial.records)
        for schedule in (trial.probe,trial.reopen,targets.POLICIES['late'].probe,targets.POLICIES['late'].reopen):
            self.assertEqual(tuple(sorted(set(schedule))),schedule)
            self.assertGreater(schedule[0],0)
            self.assertLess(schedule[-1]*targets.w.B,targets.w.H)


if __name__=='__main__':
    unittest.main()
