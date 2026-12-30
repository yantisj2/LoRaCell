# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline peering boundary cases and repeatable admission checks."""
import csv
from dataclasses import replace
from pathlib import Path
from unittest import TestCase

import loracell_peering as p
import loracell_peering_entry as gate
import loracell_peering_report as report

ROOT=Path(__file__).resolve().parents[1]
AUTH=dict(home_ok=True,verified=True,old_stopped=True)
CURRENT=dict(current=True,pps=True,route=True)


class Addresses(TestCase):
    def test_local_scope_and_extended_form(self):
        for prefix in range(512):
            for client in (1,256,32767):
                key=p.address(prefix,client)
                self.assertEqual(len(key),3)
                self.assertEqual(p.identify(key,0),(prefix,client))
                short=p.address(None,client)
                self.assertEqual(len(short),2)
                self.assertEqual(p.identify(short,prefix),(prefix,client))
        for pair in ((0,0),(-1,1),(512,1),(10,32768),(None,0)):
            with self.assertRaises(ValueError):
                p.address(*pair)
        for blob in (b'',b'x',b'xxxx',bytes(3),bytes(2),b'\xff\xff'):
            with self.assertRaises(ValueError):
                p.identify(blob,0)

    def test_external_512_alternative(self):
        other=set(range(513))-{gate.HOST}
        self.assertEqual(len(other),512)
        with self.assertRaises(ValueError):
            gate.Directory(other,4)
        wide=gate.Directory(other,4,wide=True)
        self.assertEqual(len(wide.peers),512)
        with self.assertRaises(ValueError):
            gate.Directory(other|{513},4,wide=True)
        self.assertEqual(p.identify(p.address(512,16383,True),0,True),(512,16383))
        with self.assertRaises(ValueError):
            p.address(512,16384,True)

    def test_fencing_after_alias_reuse(self):
        a,b=(p.address(peer,14) for peer in (1,2))
        m=gate.Directory((1,2),1)
        for check in AUTH:
            self.assertIsNone(m.bind(a,0,0,**dict(AUTH,**{check:False})))
        self.assertIsNone(m.bind(p.address(3,14),0,0,**AUTH))
        old=m.bind(a,0,0,**AUTH)
        self.assertFalse(m.valid(old,0,**CURRENT))
        self.assertTrue(m.activate(old,0,confirmed=True,**CURRENT))
        self.assertIsNone(m.bind(b,1,0,**AUTH))
        self.assertIsNone(m.bind(a,1,0,**AUTH))
        m.withdraw(a)
        new=m.bind(b,2,0,**AUTH)
        self.assertEqual(new.alias,old.alias)
        self.assertTrue(m.activate(new,2,confirmed=True,**CURRENT))
        self.assertFalse(m.valid(old,3,**CURRENT))
        self.assertFalse(m.valid(replace(new,cell=20),3,**CURRENT))
        self.assertFalse(m.valid(new,new.expires,**CURRENT))
        for check in CURRENT:
            self.assertFalse(m.valid(new,3,**dict(CURRENT,**{check:False})))
        m.revoke(2)
        self.assertFalse(m.valid(new,3,**CURRENT))
        self.assertIsNone(m.bind(b,4,1,**AUTH))
        newer=m.bind(a,4,1,**AUTH)
        self.assertTrue(m.activate(newer,4,confirmed=True,**CURRENT))
        self.assertFalse(m.valid(old,5,**CURRENT))
        self.assertTrue(m.valid(newer,5,**CURRENT))

    def test_policy_intersection(self):
        dm=p.POLICIES['four']
        for service in ('dm','receipt'):
            self.assertTrue(dm.allows(p.HOME,service,3))
            self.assertFalse(dm.allows(p.HOME,service,4))
            self.assertFalse(dm.allows(p.HOST,service,1))
        for service in ('group','sensor','transit','priority','unknown'):
            self.assertFalse(dm.allows(p.HOME,service,1,'regional'))
        allow=p.POLICIES['select']
        self.assertFalse(allow.allows(p.HOME,'group',0,'weather'))
        self.assertTrue(allow.allows(p.HOME,'group',0,'regional'))
        self.assertTrue(allow.allows(p.HOME,'sensor',0))
        self.assertFalse(allow.allows(p.HOME,'sensor',1))
        with self.assertRaises(ValueError):
            p.Policy(17)

    def test_slot_cost_and_gate(self):
        self.assertEqual(gate.R(8,48),gate.R(8,49))
        self.assertEqual((216-24)//48,4)
        self.assertEqual((216-24)//49,3)
        closed,_=gate.trial(1000,36,1,4,'closed')
        self.assertEqual(closed['requests'],0)
        single,_=gate.trial(1000,36,1,4,'healthy')
        self.assertEqual(single['admitted'],4)
        slow,_=gate.trial(1000,36,16,16,'healthy')
        self.assertEqual(slow['admitted'],0)
        longer,_=gate.trial(1000,36,16,16,'long',48,32)
        self.assertGreater(longer['admitted'],0)


class Results(TestCase):
    def test_entry_export(self):
        with (ROOT/'docs/loracell-peering-entry.csv').open() as source:
            saved=list(csv.DictReader(source))
        self.assertEqual(saved,[{k:str(v) for k,v in r.items()} for r in gate.study()])

    def test_packet_export(self):
        with (ROOT/'docs/loracell-peering-seeds.csv').open() as source:
            rows=list(report.report(csv.DictReader(source)))
        with (ROOT/'docs/loracell-peering.csv').open() as source:
            saved=list(csv.DictReader(source))
        self.assertEqual(saved,[{k:str(v) for k,v in r.items()} for r in rows])
