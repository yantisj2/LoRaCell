# Copyright (c) 2027 Jonathan Yantis. MIT.
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import loracell_auto_mesh as mesh


TEMPLATE = Path(__file__).resolve().parents[1] / "configs/auto-mesh/town.json"


class AutoMesh(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "case.json"
        self.example = json.loads(TEMPLATE.read_text())

    def case(self, **values):
        self.path.write_text(json.dumps(dict(self.example, **values)))
        return self.path

    def test_template_repeats(self):
        result = mesh.evaluate(TEMPLATE)
        self.assertEqual(result, mesh.evaluate(TEMPLATE))
        self.assertEqual([r["seed"] for r in result["runs"]], self.example["seeds"])
        for row in result["runs"]:
            self.assertEqual((row["requested"], row["installed"]), (4, 4))
            self.assertEqual(row["sites"][0]["joined_s"], 0)
            self.assertNotIn("growth", row)

    def test_unserved_sites_count(self):
        path = self.case(shape="islands", extensions=["far"], seeds=[61305])
        out = self.path.with_name("report.json")
        mesh.main([str(path), "--growth", "--out", str(out)])
        row = json.loads(out.read_text())["runs"][0]
        self.assertEqual((row["installed"], row["requested"]), (1, 2))
        self.assertIsNone(row["sites"][1]["joined_s"])
        scores = row["growth"]
        self.assertEqual(scores["dm_n"], 288)
        self.assertEqual(scores["sample_n"], 480)
        self.assertLessEqual(scores["dm_ok"], scores["dm_delivered"])
        self.assertLess(scores["dm_delivered"], scores["dm_n"])
        self.assertLessEqual(scores["peak"], 192)

    def test_prospective_road(self):
        path = self.case(shape="corridor", plan="partial", load="busy",
                         extensions=[f"s{i}" for i in range(7)], mobile_percent=25, seeds=[61306])
        scores = mesh.evaluate(path, True)["runs"][0]["growth"]
        self.assertEqual(scores["dm_n"], 8 * 360)
        self.assertEqual(scores["alert_n"], 8 * 24)

    def test_invalid_inputs(self):
        for change in (dict(region=True), dict(region=5), dict(schema=2), dict(founder="east"),
                       dict(extensions=[]), dict(extensions=["a", "a"]), dict(founder="x/y"),
                       dict(extensions=[f"a{i}" for i in range(24)]), dict(seeds=[1, 1]),
                       dict(seeds=[False]), dict(seeds=[]), dict(load="unknown"),
                       dict(mobile_percent=2), dict(plan="unknown"), dict(shape="unknown"),
                       dict(extra="unknown")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                mesh.read_case(self.case(**change))
        self.path.write_text('{"schema":1,"schema":1}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            mesh.read_case(self.path)
