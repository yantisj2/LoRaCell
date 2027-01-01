# Copyright (c) 2027 Jonathan Yantis. MIT.
from tempfile import TemporaryDirectory
from unittest import TestCase
from collections import Counter

import loracell_region1_upgrade as upgrade
from loracell_compat_primary import SERVICE, PRESETS
from loracell_pure import base


class Upgrade(TestCase):
    def test_guard_membership(self):
        for a in PRESETS:
            for b in PRESETS:
                active = upgrade.pairs(a, b)
                self.assertEqual([1, 2] if a == b else [], active[a])
                self.assertFalse(any(upgrade.pairs(a, b, True).values()))
                if a != b:
                    self.assertFalse(any(active.values()))

    def test_install(self):
        with TemporaryDirectory() as tmp:
            lib = upgrade.host(tmp)
            for n in (2, 3, 4):
                row = upgrade.bring_up(lib, 61305, n)
                self.assertEqual(1, row["ready"])
                self.assertLessEqual(row["pair_s"], row["last_s"])

    def test_exclusive_feeders(self):
        for b, trunk, late in ((2, 8, False), (2, 8, True), (3, 12, True), (4, 24, False)):
            seen = set()
            counts = Counter()
            for s in upgrade.branches(b, 2, 0, 2 * SERVICE, late):
                link = "access" if s.extra == 2 else "trunk"
                counts[link] += 1
                if s.extra == 2:
                    self.assertEqual(2, abs(s.src - s.dst))
                for node in (s.src, s.dst):
                    board = s.extra if b > 2 else 0
                    key = (node, board, s.at)
                    self.assertNotIn(key, seen)
                    seen.add(key)
                    if b == 2 or s.extra == 2:
                        self.assertGreaterEqual(s.at % SERVICE, 770000)
            self.assertEqual({"trunk": trunk * 2, "access": 8}, counts)

    def test_dual_protocol_scheduling(self):
        for split in (False, True):
            mask, order, calendar = upgrade.paired_trunks(split, 61305)
            self.assertEqual(2, len(mask))
            counts = Counter()
            air = set()
            for k, s in calendar:
                counts[k, s.src, s.at // SERVICE] += 1
                key = (s.at, base.center(s, order) if split else 0)
                self.assertNotIn(key, air)
                air.add(key)
            self.assertEqual(8, len(counts))
            self.assertEqual({6 if split else 3}, set(counts.values()))

    def test_symmetric_expansion(self):
        job = ("meshtastic", 2, "normal", 61305)
        a = upgrade.trial((*job, 0, 1, False, False))
        b = upgrade.trial((*job, 2, 1, False, False))
        c = upgrade.trial((job[0], 3, *job[2:], 2, 1, False, False))
        late = upgrade.trial((*job, 2, 1, False, True))
        self.assertEqual(b["trace"], late["trace"])
        self.assertEqual(b["trace"], c["trace"])
        self.assertNotEqual(a["trace"], b["trace"])
        self.assertEqual(a["remote"], b["remote"])
        self.assertGreater(b["dm_proof"], 0)
        self.assertLessEqual(b["dm_proof"], b["dm_got"])
        self.assertLessEqual(b["proof"], b["delivered"])

    def test_wifi_members_and_rollback(self):
        m = upgrade.members
        net, doc, _, _ = m.installation("meshcore")
        for spec in doc["nodes"].values():
            spec["home"] = "1/77"
        for auth, pps in [(True, False), (False, True)]:
            with self.assertRaises(ValueError):
                m.station(doc, net.root, 102, "backhaul", authorized=auth, pps=pps)
        for n, role in [(102, "backhaul"), (103, "access")]:
            doc = m.station(doc, net.root, n, role, authorized=True, pps=True)
            name = f"{role}-{n}"
            original = doc["nodes"][net.root]
            node = doc["nodes"][name]
            self.assertEqual((node["home"], node["site"]), ("1/77", original["site"]))
            self.assertFalse(any(i.startswith("backhaul ") for i in original["interfaces"]["lora0"]))
            for interface in ("tower-wifi", "lora0"):
                off = m.twin.interface_command(doc, name, interface, "shutdown")
                self.assertEqual(off, m.twin.interface_command(off, name, interface, "shutdown"))
                self.assertEqual(doc, m.twin.interface_command(off, name, interface, "no shutdown"))
