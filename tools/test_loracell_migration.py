# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Invariants for operator cutovers and the shared R2 controller experiment."""
import csv
from dataclasses import replace
import io
from itertools import islice
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import loracell_migration as m

DOCS = Path(__file__).resolve().parents[1] / "docs"


def trial(plan="shared", mode="us", case="normal"):
    with patch.object(m.base,"workload",return_value=[]):
        return m.Migration(61305,mode,"mixed",plan,case)


class Cutover(unittest.TestCase):
    def setUp(self):
        self.p = m.base.Offer(8,m.FIRST,10,202,16)

    def test_selective_route_and_no_double_export(self):
        t = trial("shortcut")
        self.assertEqual(t.access, (0,3))
        self.assertTrue(t.migrated(self.p))
        self.assertFalse(t.migrated(replace(self.p,dst=74)))
        t.export(0,(3,),self.p,False)
        t.export(0,(3,),self.p,False)
        self.assertEqual(t.c["filtered"],1)
        t.advance(m.FIRST+m.S)
        t.turn(m.Slot(t.now,0,3,24,True))
        # Losing a shared parcel cannot create a tunnel retry. Only the
        # next client-originated attempt is eligible for a new export.
        t.advance(m.FIRST+2*m.S)
        t.turn(m.Slot(t.now,0,3,0,False))
        self.assertEqual((t.c["hop_copies"],t.c["link_lost"]), (1,1))
        self.assertFalse(t.confirmed)
        t.export(0,(3,),replace(self.p,key=9),False)
        self.assertEqual(t.c["exports"],2)
        self.assertEqual(len(t.queued[0,3]),1)
        with self.assertRaises(AssertionError):
            t.export(3,(0,),self.p,False)
        strict = trial(case="strict")
        for i in (8,9):
            strict.export(0,(3,),replace(self.p,key=i),False)
        self.assertEqual(strict.c["exports"],1)

    def test_oversize_does_not_block_compact_link(self):
        inside = replace(self.p,size=66)
        outside = replace(self.p,key=16,size=67)
        self.assertEqual(m.base.length("mediumfast",inside,False,1),98)
        for plan in ("isolated","isolated-paced","isolated-bundled","quickring"):
            with self.subTest(plan=plan):
                t = trial(plan,mode="mediumfast")
                with patch.object(t,"wifi_drop",return_value=False):
                    t.export(0,(3,),outside,False)
                    t.export(0,(3,),inside,False)
                if plan == "quickring":
                    self.assertEqual([r[2] for r in t.queued[0,3]],[99,98])
                    continue
                self.assertEqual(t.c["oversize"],1)
                self.assertEqual(t.c["exports"],1)
                self.assertEqual([r[2] for r in t.queued[0,3]],[98])
                self.assertEqual(len(t.entries[0]),1)

    def test_receipt_identity_and_late_proof(self):
        t = trial()
        t.limits[8] = m.timeout("us",self.p,2)
        self.assertEqual(t.limits[8],4202000)
        self.assertGreater(m.timeout("us",self.p,3),t.limits[8])
        self.assertEqual(m.timeout("mediumfast",self.p,3),5512000)
        t.births[8] = m.FIRST
        with self.assertRaises(AssertionError):
            t.hop(10,self.p,True,(10,))
        t.hop(202,self.p,False,(202,))
        t.now = m.FIRST+5*m.S
        t.hop(10,self.p,True,(10,))
        self.assertIn(8,t.confirmed)
        self.assertNotIn(8,t.on_time)
        retry = replace(self.p,key=9)
        t.births[9] = t.now
        t.hop(202,retry,False,(202,))
        t.now += m.S
        t.hop(10,retry,True,(10,))
        self.assertIn(8,t.on_time)
        self.assertNotIn(8,t.first)
        self.assertEqual(t.confirmed,{8:m.FIRST+5*m.S})
        self.assertEqual(t.c["duplicate_delivery"],1)

    def test_implicit_echo_is_never_proof(self):
        t = trial("parallel","mediumfast")
        t.decoded(10,self.p,False,(0,7,3,202),True,1)
        t.originate(self.p,2)
        self.assertIn(8,t.implicit)
        self.assertFalse(t.tried or t.confirmed or t.delivered)
        self.assertEqual(t.attempts,5)

    def test_dedicated_radios_are_half_duplex(self):
        for pair in (False,True):
            busy = {}
            n = 24 if pair else 48
            for s in islice(m.express(pair),n*2):
                for x in (s.src,s.dst):
                    self.assertGreaterEqual(s.at,busy.get(x,0))
                    busy[x] = s.at + m.WIDTH
                self.assertLessEqual(s.at%m.B + m.WIDTH,m.B)
            self.assertEqual(len(busy),2 if pair else 4)
            with patch.object(m,"FIRST",m.OUT), patch.object(m,"STOP",m.HEAL):
                self.assertFalse(any({s.src,s.dst}=={0,3} for s in m.express(pair)))

    def test_compiled_calendar_limits_legacy_traffic_per_site(self):
        with tempfile.TemporaryDirectory() as d:
            t = trial("shared-paced")
            t.controller = SimpleNamespace(lan={})
            t.lib = m.r2.library(m.r2.build(d))
            with patch.object(t,"wifi_drop",return_value=False):
                starts = [t.handoff(0) for _ in range(9)]
                self.assertEqual(starts[:8],[m.FIRST+3000+i*503000 for i in range(8)])
                self.assertIsNone(starts[8])
                self.assertEqual(t.c["pacing_drop"],1)
                self.assertEqual(t.handoff(3),starts[0])
            self.assertEqual(t.controller.lan[0].tx_peak,1)

    def test_compact_calendar_and_coalescing(self):
        for pair in (True,False):
            slots = list(islice(m.express(pair,True),40 if pair else 80))
            self.assertEqual(len({s.at for s in slots}),40)
            self.assertLessEqual(m.rf(9,128)+m.base.GUARD,250000)
            self.assertEqual({s.capacity for s in slots},{128})
            self.assertLess(slots[-1].at+m.rf(9,128)+m.base.GUARD,m.FIRST+m.B)
        with tempfile.TemporaryDirectory() as d:
            t = trial("isolated-bundled")
            t.controller = SimpleNamespace(lan={})
            t.lib = m.r2.library(m.r2.build(d))
            with patch.object(t,"wifi_drop",side_effect=[False,True,False]):
                self.assertIsNotNone(t.handoff(0,False,48))
                self.assertIsNone(t.handoff(0,False,48))
                for _ in range(3):
                    self.assertIsNone(t.handoff(0,False,48))
                self.assertIsNotNone(t.handoff(0,False,48))
                self.assertEqual(t.c["bundled"],3)

    def test_one_attempt_matches_first_study(self):
        # Old trunk routing and sizes stay identical when retries are off.
        t = m.Migration(61305,"us","mixed","parallel","single")
        c = t.finish()
        with (DOCS/"loracell-compat-seeds.csv").open() as f:
            old = next(r for r in csv.DictReader(f) if r["seed"]=="61305" and
                       (r["case"],r["mode"],r["segment"],r["plan"])==("normal","us","mixed","parallel"))
        for key in ("remote","remote_verified","heard","listeners","legacy_us"):
            self.assertEqual(c[key],int(old[key]))

    def test_saved_runs(self):
        rows = m.read_rows(DOCS/"loracell-migration-seeds.csv")
        control = {}
        with (DOCS/"loracell-outage-seeds.csv").open() as f:
            for row in csv.DictReader(f):
                if (row["home"],row["level"],row["option"])==("home4","plus","hybrid"):
                    control[int(row["seed"])] = row
        self.assertEqual(len(rows),1672)
        for row in rows:
            original = control[row["seed"]]
            self.assertEqual(row["trace"],original["resident_trace"])
            if row["engine"]=="replay" or row["plan"]=="parallel":
                self.assertEqual(row["outcome"],original["outcomes"])
            if row["engine"]=="joint" and row["plan"].endswith("-paced"):
                self.assertEqual(row["native_bus_missed"],0)
                self.assertEqual(row["lan_miss"],0)
        summary = list(m.summarize(rows))
        self.assertEqual(len(summary),258)
        for row in summary:
            self.assertEqual(row["runs"],8 if row["engine"]=="replay" else 4)
        stream=io.StringIO()
        m.base.write(stream,summary)
        self.assertEqual(stream.getvalue(),(DOCS/"loracell-migration.csv").read_text())


if __name__=="__main__":
    unittest.main()
