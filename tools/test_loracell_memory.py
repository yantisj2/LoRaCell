# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Check the planning arithmetic and the coverage of the observer replay."""
import csv
from dataclasses import replace
import io
from pathlib import Path
from unittest import TestCase

import loracell_memory as budget
import loracell_memory_probe as observer

DOCS = Path(__file__).resolve().parents[1] / "docs"
K = budget.K


class Memory(TestCase):
    def test_limits(self):
        self.assertEqual(budget.REGION_IDS, 16_776_704)
        model = budget.Core(1, 1, 1, 0)
        self.assertEqual(model.external()["local_routes"], 0)
        self.assertEqual(model.external()["remote_routes"], 0)
        for key, bad in (("networks", 513), ("clients", 32768), ("clients", 0),
                         ("cells", 257), ("links", 1), ("padding", -1)):
            with self.assertRaises(ValueError):
                replace(model, **{key: bad})

    def test_cost_per_neighbor_and_prefix(self):
        model = budget.Core()
        total = lambda m: sum(m.external().values())
        self.assertEqual(total(model)-total(replace(model, links=7)), 25*K)
        self.assertEqual(total(model)-total(replace(model, networks=63)), 16+64)
        self.assertEqual(total(model)-total(replace(model, cells=31)), 8+64)
        self.assertEqual(total(model)-total(replace(model, clients=2047)), 64)
        full = budget.PROFILES["all_routes"].external()
        self.assertEqual(full["local_routes"]+full["remote_routes"], 10216)
        self.assertEqual(total(replace(model, padding=16))-total(model), 81*K)

    def test_non_fungible_pools(self):
        rows = {k: v.report(k) for k, v in budget.PROFILES.items()}
        row = rows["planning"]
        self.assertEqual(row["internal_left"], 104*K)
        self.assertEqual(row["helper_psram"], 232*K)
        self.assertEqual(row["psram_bytes"], 1_064_104)
        self.assertEqual(row["flash_bytes"], 7704*K)
        self.assertEqual(rows["planning_ble"]["internal_left"], 56*K)
        for profile in ("planning", "ring", "direct", "all_prefixes", "expanded", "all_routes"):
            self.assertTrue(rows[profile]["memory_margin"], profile)
        for profile in ("planning_ble", "planning_pressure", "flat_star",
                        "expanded_pressure", "all_home_ids"):
            self.assertFalse(rows[profile]["memory_margin"], profile)
        self.assertLess(rows["all_home_ids"]["psram_left"], 0)
        self.assertFalse(rows["flat_star"]["within_link_plan"])

    def test_reference_export(self):
        output = io.StringIO()
        budget.export(output)
        self.assertEqual(output.getvalue(), (DOCS/"loracell-memory.csv").read_text())

    def test_live_count(self):
        # Out-of-order delivery and adjacent intervals do not double count.
        self.assertEqual(observer.live_peak([(5, 1), (1, 1), (5, -1), (9, -1)]), 1)
        self.assertEqual(observer.live_peak([(5, 1), (1, 1), (6, -1), (9, -1)]), 2)

    def test_all_trials(self):
        with (DOCS/"loracell-memory-peaks.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        with (DOCS/"loracell-routes-seeds.csv").open(newline="") as f:
            controls = {(r["case"], int(r["seed"])): r for r in csv.DictReader(f)
                        if r["radios"] == "28"}
        wanted = {(c, s, p) for c in observer.CASES for s in observer.SEEDS
                  for p in observer.routes.PREFIX}
        self.assertEqual(len(rows), len(wanted))
        for r in rows:
            case, seed, prefix = r["case"], int(r["seed"]), int(r["prefix"])
            wanted.remove((case, seed, prefix))
            self.assertEqual(r["trial_dedup_peak"], controls[case, seed]["cache_peak"])
            self.assertLessEqual(int(r["live_dedup_peak"]), int(r["trial_dedup_peak"]))
            self.assertLessEqual(int(r["proof_hits"])+int(r["evicted_hits"]), int(r["probes"]))
            self.assertLessEqual(int(r["tx_backlog"]), int(r["tx_peak_bound"]))
            self.assertLessEqual(int(r["tx_custody"]), 8*int(r["neighbors"]))
            self.assertEqual(int(r["neighbors"]), 8 if case == "mesh-fail" else 7)
            for key, cap in (("largest_tx_queue", 256), ("dl_jobs", 2048),
                             ("dl_after_enqueue", 2048), ("feedback", 256),
                             ("receipts", 512), ("retry", 192), ("optional", 128),
                             ("trial_dedup_peak", 4096)):
                self.assertLessEqual(int(r[key]), cap, (key, case, seed, prefix))
        self.assertFalse(wanted)
        self.assertEqual([sum(int(r[k]) for r in rows) for k in
                          ("probes", "proof_hits", "evicted_hits")], [30196, 17023, 0])
        self.assertEqual([max(int(r[k]) for r in rows) for k in
                          ("live_proof_peak", "live_dedup_peak", "dl_after_enqueue")],
                         [677, 1294, 887])
