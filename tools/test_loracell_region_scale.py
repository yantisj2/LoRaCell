# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Small regression checks for regional sensitivity experiments."""
from tempfile import TemporaryDirectory
import unittest

import loracell_gateway_trace as trace
import loracell_region_scale as scale
import loracell_visit_replay as replay


class Reliable:
    def random(self):
        return .99


class RegionalScale(unittest.TestCase):
    def test_topology_and_cut(self):
        for shape in ("tree", "ring", "grid"):
            edges = scale.topology(shape, 16)
            for node in range(16):
                colors = [c for (a, _), c in edges.items() if a == node]
                self.assertEqual(len(colors), len(set(colors)))
            self.assertEqual(len(scale.paths(16, edges, transit=False)), len(edges))
            paths, recovered, stats = scale.route_audit(16, edges)
            self.assertEqual(len(paths), 240)
            self.assertEqual(len(recovered)+stats['partitioned'], stats['affected'])
            self.assertEqual(not recovered, shape == "tree")
            cut = list(map(int, stats['cut'].split("-")))
            for route in recovered.values():
                self.assertEqual(len(set(route)), len(route))
                self.assertNotIn(cut, [sorted(x) for x in zip(route, route[1:])])

    def test_control_clock(self):
        # Four access attempts, four feeder and four direct border transfers.
        self.assertEqual(scale.visit([0], 1, 0, Reliable()), (120, 40, 8*scale.SINGLE_US))
        self.assertEqual(scale.visit([0, 0], 1, 0, Reliable())[0], 160)
        self.assertEqual(scale.visit([0], 1, 0, Reliable(), scale.fading_trace(1))[0], 120)

    def test_matching_routes(self):
        rows = list(scale.mobility("grid", 16, 100, [913]))
        for state in ("up", "repaired-only"):
            subset = [r for r in rows if r["state"] == state]
            self.assertEqual(len(subset), 3)
            for key in ("admit1", "admit4", "us"):
                self.assertEqual(len({r[key] for r in subset}), 1)
            for row in subset:
                self.assertLessEqual(row["safe4"], row["timely"])
                self.assertLessEqual(row["timely"], row["within300"])

    def test_saturated_queue(self):
        with TemporaryDirectory() as directory:
            lib = scale.r2.library(scale.r2.build(directory))
            full = scale.pressure(lib, "cold", 511, 1, 72000)
            self.assertEqual(full["update_drop"], 511-scale.r2.CAP)
            self.assertGreater(full["probe_drop"], 0)
            bound = scale.pressure(lib, "bounded", 511, 1, 72000)
            self.assertEqual(bound["probe_landed"], 60)
            self.assertGreater(bound["suppressed"], 0)
            self.assertLessEqual(bound["peak"], 9)
            paced = scale.pressure(lib, "paced", 511, 4, 72000)
            self.assertEqual(paced["backlog"] + paced["update"], 511)
            self.assertGreater(paced["backlog"], 0)

    def test_hysteresis(self):
        candidates = {"a": -94, "b": -88}
        first, pending = trace.choose("twice6", ("a",), None, candidates)
        self.assertEqual(first, ("a",))
        self.assertEqual(trace.choose("twice6", first, pending, candidates)[0], ("b",))
        self.assertEqual(trace.choose("hold", first, None, {"c": -109})[0], ("c",))

    def test_trace_gaps_and_no_lookahead(self):
        def sample(t, k, g):
            return t, k, g, 0, 0, 1
        series = [sample(0, 1, {"a": -90, "b": -98}), sample(30, 2, {"b": -97}),
                  sample(60, 4, {"b": -97}), sample(160, 5, {"b": -97})]
        stats = trace.replay([series])["all"]
        self.assertEqual(stats["pairs"], 1)
        self.assertEqual(stats["policies"]["strongest"]["heard"], 0)
        self.assertEqual(stats["policies"]["pair"]["heard"], 1)
        self.assertEqual(stats["policies"]["pair"].get("windows", 0), 0)

    def test_offer_policy_is_scoped(self):
        self.assertEqual(replay.CASES["drive_quick"], replay.CASES["drive"])
        self.assertFalse(replay.CASES["drive_quick"].boost)
        self.assertIs(replay.op.Operator.contact_step, replay.CONTACT)


if __name__ == "__main__":
    unittest.main()
