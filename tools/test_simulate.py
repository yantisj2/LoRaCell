# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Public simulator commands must separate saved and fresh results."""
import contextlib
import io
import unittest
from unittest.mock import patch

import simulate as sim


class SimulatorCLI(unittest.TestCase):
    def test_public_comparison(self):
        with patch.object(sim, "trial", side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()) as out:
            sim.main(["--saved"])
        summary = out.getvalue()
        self.assertIn("8,439.00 planned DMs/hour", summary)
        self.assertIn("202,536 DMs over 12 runs per plan", summary)
        self.assertIn("LoRaCell 28 99.51% 77.62% 99.18% 9/12", " ".join(summary.split()))
        self.assertIn("LoRaCell 36 91.39% 73.10% 89.11% 0/12", " ".join(summary.split()))
        self.assertIn("Meshtastic MediumFast", summary)

    def test_fresh_trial_does_not_use_ledger(self):
        def run(args, uniform):
            plan, graph, load, seed, folder = args
            self.assertTrue(folder.is_dir())
            self.assertEqual((plan, graph, load, seed), ("us", "ring", "half", 13))
            self.assertTrue(uniform)
            return dict(trace="test", counts=dict(all_planned=6, all_delivered=5, proof60=1, all_verified=3))

        with patch.object(sim, "trial", run), patch.object(sim, "LEDGER", None), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            sim.main("--graph ring --load half --seed 13 --plans us --steady".split())
        self.assertIn("MeshCore US 83.33% 16.67% 50.00% 0/1", " ".join(out.getvalue().split()))
        self.assertIn("1 run per plan", out.getvalue())

    def test_weighted_by_messages(self):
        a = dict(plan="range", graph="star", seeds=1, trace="a", hours=2,
                 all_planned=6, all_delivered=6, proof60=5, all_verified=6)
        b = dict(a, seeds=2, trace="b", all_planned=18, all_delivered=16, all_verified=15)
        hours, counts = sim.summarize([a, b], ["star"], [1, 2], ["range"])
        self.assertEqual(hours, 4)
        self.assertEqual(counts["range"], [24, 22, 10, 21, 1])

    def test_reject_bad_comparisons(self):
        a = dict(plan="range", graph="star", seeds=1, trace="a", hours=2,
                 all_planned=6, all_delivered=6, proof60=5, all_verified=6)
        b = dict(a, plan="us")
        for rows in ([a], [a,a], [a,dict(b,trace="other")], [a,dict(b,proof60=7)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                sim.summarize(rows, ["star"], [1], ["range", "us"])

    def test_unknown_saved_seed_and_repeated_plans(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (["--saved", "--seed", "13"], ["--plans", "us", "us"]):
                with self.assertRaises(SystemExit) as error:
                    sim.main(args)
                self.assertEqual(error.exception.code, 2)
