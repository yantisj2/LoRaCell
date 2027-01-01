# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest

import loracell_beacon_visits as visits


class Visits(unittest.TestCase):
    def test_budget(self):
        for profile in visits.POLICIES:
            with self.subTest(profile=profile):
                b = visits.budget(profile)
                self.assertLessEqual(b['reserved_s_h'], 3.6)
                self.assertLessEqual(b['rf_s_h'], b['reserved_s_h'])
        self.assertEqual(visits.budget('balanced'), {
            'tx_h': 18, 'rx_h': 18, 'reserved_s_h': 3.6, 'rf_s_h': .499968})

    def test_blackout(self):
        self.assertEqual(visits.trial(3, 4, 'balanced', 2, loss=1),
                         (None, None, [None]*3, [None]*4))
        with self.assertRaises(ValueError):
            visits.trial(3, 4, 'balanced', 20)

    def test_observation(self):
        for seed in range(48):
            any_site, target, peers, survey = visits.trial(seed, 8, 'balanced', 2)
            if target is not None:
                self.assertLessEqual(any_site, target)
            for i, contact in enumerate(peers, 1):
                if contact is not None:
                    self.assertLessEqual(survey[i], contact)
        self.assertEqual(list(visits.rows(2)), list(visits.rows(2)))


if __name__ == '__main__':
    unittest.main()
