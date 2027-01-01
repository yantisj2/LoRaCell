# Copyright (c) 2027 Jonathan Yantis. MIT.
import loracell_private as policy
import tempfile
from unittest import TestCase
from dataclasses import replace

import loracell_region1 as sim
import loracell_region1_air as traffic
import loracell_region_scale as scale
import loracell_border_plan as border
from loracell_config import book
from loracell_region1 import Case, Mesh, bootstrap, ir


class Private(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.lib = sim.host(tmp.name)
        cls.q = sim.r2.library(sim.r2.build(tmp.name))

    def test_private_identity(self):
        self.assertEqual(1, policy.PRIVATE_REGION)
        self.assertEqual(set(range(256)) - {1}, {scale.public_region(i) for i in range(255)})
        for shape in ("tree", "grid", "ring"):
            edges = scale.topology(shape, 255)
            self.assertTrue(all(max(x, y) < 255 for x, y in edges))
        self.assertEqual(sim.prefix(511, {511}), 0)
        self.assertIsNone(sim.prefix(0, range(512)))
        self.assertEqual(ir.Domain(1, 17), ir.dial("1/17/33", ir.Domain(5, 17)).home)

    def test_no_transit_or_default_route(self):
        private, other, public = ir.Domain(1, 17), ir.Domain(1, 19), ir.Domain(8, 34)
        args = dict(
            defaults=("default",),
            border=True,
            live={"a", "default"},
            allowed={"a", "default"},
            networks={19: ("a",)},
            regions={1: ("a",), 8: ("a",)},
        )
        for a, z in [(private, other), (private, public), (public, private)]:
            self.assertIsNone(policy.lookup(a, z, **args))
            direct = {z: ("a",)}
            for kind in ("dm", "receipt"):
                self.assertEqual(policy.lookup(a, z, **args, direct=direct, service=kind), "a")
            for reject in ({"crossed": 1}, {"service": "alert"}, {"service": "group"}, {"service": "roam"}):
                self.assertIsNone(policy.lookup(a, z, **args, direct=direct, **reject))
            self.assertIsNone(policy.lookup(a, z, **dict(args, border=False), direct=direct))
            self.assertIsNone(policy.lookup(a, z, **args, direct={z: ("expired",)}))
        self.assertIsNone(policy.lookup(public, ir.Domain(8, 0), **args, private_origin=True))
        a, z = border.pairings(book()[1]["peered"])[0]
        self.assertEqual(border.grants(replace(a, home=private), z), {"dm-home"})

    def test_boot_intent_and_partial_write(self):
        self.assertEqual(bootstrap(7, 1, stored=True), ("recover", 0))
        self.assertEqual(bootstrap(7, 1, present=True, authorized=False), ("wait", 0))
        self.assertEqual(bootstrap(7, 1, mode="extend", present=True, deaf=True), ("wait", 0))
        self.assertEqual(bootstrap(7, 1, mode="extend"), ("wait", 0))
        self.assertEqual(bootstrap(7, 1, mode="peer", present=True), ("peer", 1))
        self.assertEqual(bootstrap(7, 2, deaf=True), ("create", 2))
        self.assertTrue(sim.commit(self.lib, 4, 3, 1, 15))
        self.assertFalse(sim.commit(self.lib, 4, 3, 1, 15, readback=False))
        self.assertFalse(sim.commit(self.lib, 4, 3, 1, 15, authorized=False))

    def test_advertisement_stays_compact(self):
        m = Mesh(self.lib, Case(8, 2), 61305)
        raw = m.public(0, True)
        self.assertEqual((len(raw), sim.b.offers(raw), sim.b.pressure(raw)), (18, (True, True), 0))
        self.assertEqual(sim.b.decode(raw)[0][:2], (1, m.home[0].network))
        self.assertEqual(sim.b.request(raw, "invite", None, 0, 0), 0)
        with self.assertRaises(ValueError):
            sim.b.decode(raw[:2] + bytes([raw[2] | 128]) + raw[3:])

    def test_no_silent_reseeding(self):
        m = Mesh(self.lib, Case(24, shape="islands"), 61305).prepare()
        self.assertEqual(m.c["isolated"], 12)
        self.assertEqual(len(m.live), 12)
        self.assertEqual(m.roots, {0})

    def test_physical_limits_and_readback(self):
        for shape in sim.SHAPES:
            m = Mesh(self.lib, Case(24, shape=shape, plan="flex"), 61307).prepare()
            if shape == "dense":
                self.assertLessEqual(len(m.live), 8)
            self.assertEqual(
                sum(m.c[k] for k in ("access_full", "trunk_full", "installed", "hold", "unreached")), 24
            )
            used = set()
            for a, (z, slot) in m.links.items():
                self.assertLess(m.live[z], m.live[a])
                self.assertLess(slot, 16)
                for x in (a, z):
                    self.assertNotIn((x, slot // 4), used)
                    used.add((x, slot // 4))
                self.assertTrue(all(m.seats[y] != m.seats[a] for y in m.conflict[a] & m.live.keys()))

    def test_border_reselection(self):
        case = Case(24, 4)
        auto = Mesh(self.lib, case, 61305).prepare()
        fixed = Mesh(self.lib, replace(case, border="pinned"), 61305).prepare()
        self.assertEqual(auto.live, fixed.live)
        self.assertEqual(len(auto.peers), 3)
        self.assertLess(len(fixed.peers), len(auto.peers))
        service = traffic.Service(auto, self.q)
        service.active = set(auto.live)
        service.peered = set(auto.peers)
        service.refresh()
        self.assertNotIn((0, 12), service.path)

    def test_receipts_and_movement(self):
        case = Case(8, 2, 25, plan="flex")
        for growth in (False, True):
            mesh = Mesh(self.lib, case, 61305).prepare()
            c = traffic.Service(mesh, self.q).run(growth=growth)
            self.assertEqual(c["dm_n"], 8 * 144)
            self.assertEqual(c["sample_n"], 8 * 240)
            self.assertLessEqual(c["dm_ok"], c["dm_delivered"])
            self.assertGreater(c["moves"], 0)
            self.assertLessEqual(c["resumed"], c["moves"])
            self.assertGreater(c["alert_ok"], 0)
            if growth:
                self.assertLess(c["dm_ready"], c["dm_n"])

    def test_all_demands_include_unsupported_sites(self):
        m = Mesh(self.lib, Case(12, shape="dense"), 61305).prepare()
        c = traffic.Service(m, self.q).run()
        self.assertLess(c["dm_ready"], c["dm_n"])
        self.assertLessEqual(c["dm_ok"], c["dm_ready"])
        self.assertEqual(c["alert_n"], 12 * 12)
        self.assertLessEqual(c["alert_ok"], m.c["installed"] * 12)
