# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest

import loracell_roaming_capacity as capacity


class RoamingCapacityTests(unittest.TestCase):
    def test_motion_rounds_cumulative_time(self):
        case = capacity.Case(2, 100, 1000, 500)
        self.assertEqual(list(capacity.crossings(case, 0))[:6], [0, 4, 8, 11, 15, 18])
        self.assertEqual(case.dual_s, 18)
        self.assertEqual(list(capacity.crossings(capacity.Case(2, 0), 0)), [])

    def test_pause_counts_silence_and_ignores_stale_arrivals(self):
        self.assertEqual(capacity.longest_pause(0, 100, []), 100)
        self.assertEqual(capacity.longest_pause(0, 100, [(30, 25), (60, 20)]), 70)
        self.assertEqual(capacity.longest_pause(0, 100, [(90, 20), (95, 80)]), 90)

    def test_tuning_preserves_route_and_offer_counts(self):
        case = capacity.Case(2, 30, 1000, 100)
        baseline = capacity.run(case, 81500)
        latest = capacity.run(capacity.replace(case, latest_only=True), 81500)
        aligned = capacity.run(capacity.replace(case, fix_s=180, align=True), 81500)
        self.assertEqual(baseline.starts, latest.starts)
        self.assertEqual(baseline.starts, aligned.starts)
        self.assertEqual(baseline.issued, latest.issued)
        self.assertLess(len(latest.landed), len(baseline.landed))
        self.assertEqual(len(aligned.issued), 240)
        cycles = {(u, (time // capacity.B - aligned.first) // 18)
                  for u, time in aligned.issued}
        self.assertEqual(len(cycles), 240)
        with self.assertRaises(ValueError):
            capacity.replace(case, align=True)

    def test_saturated_burst(self):
        case = capacity.Case(16)
        model = capacity.run(case, 81500)
        row = capacity.summarize(case, [model])
        self.assertEqual((row["moves"], row["activated"], row["failed"]), (192, 11, 181))
        self.assertEqual((row["by60"], row["fixes"]), (0, 0))
        self.assertFalse(model.posts)

    def test_all_fixes_count_even_when_disconnected(self):
        case = capacity.Case(2, 130, 1000, 100)
        model = capacity.run(case, 81500)
        row = capacity.summarize(case, [model])
        self.assertEqual(row["fixes"], 24 * 60)
        self.assertEqual(row["by_overlap"], 0)
        self.assertLess(row["landed"], row["fixes"])
        self.assertGreater(row["silent"], 0)
        self.assertEqual(row["pause95_m"], 65000)
        self.assertEqual(row["moves"], row["activated"] + row["failed"])
        self.assertTrue(all(u in model.guests for u, _ in model.issued))


if __name__ == "__main__":
    unittest.main()
