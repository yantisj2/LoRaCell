# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Mixed gateway authorization, backpressure and paired radio replay."""
import csv
from dataclasses import replace
from pathlib import Path
import unittest

import loracell_gateway_qos as qos
from loracell_gateway import Contact, Gateway, Service
from loracell_gateway_sim import PEOPLE, HOME, S, SEEDS


class Policy(unittest.TestCase):
    def setUp(self):
        self.key = b'x'*32
        self.peers = [Gateway(Service('ridge',m,HOME,1,('ch','room'),True),
                              [Contact(self.key,3,frozenset([PEOPLE[0]]))])
                      for m in ('us','mediumfast')]
        self.mc,self.mt = self.peers
        self.link = qos.GatewayLink(self.peers)

    def offer(self,g,n,now=0,**kw):
        return self.link.submit(now,g,'from_legacy',self.key,n,'@1200 hello',**kw)

    def test_acl_and_forged_priority(self):
        with self.assertRaises(PermissionError):
            self.link.submit(0,self.mc,'from_legacy',b'x'*31,1,'@1200 help',priority='alert')
        with self.assertRaises(PermissionError):
            self.link.submit(0,self.mc,'from_legacy',self.key,1,'@1201 help',priority='alert')
        self.assertFalse(self.offer(self.mc,1,relayed=True))
        self.assertFalse(self.link.submit(0,self.mc,'group','legacy','ch',None,1,'[MC] echo'))
        self.assertTrue(self.offer(self.mc,1,priority='alert'))
        self.assertFalse(self.offer(self.mc,1))
        self.assertEqual(self.link.service_class,'regional-best-effort')
        self.assertEqual(self.link.pack(0,72,100000,locked=True),((),0))
        self.assertEqual(self.link.pack(5*S,216,100000,locked=False),((),0))
        self.assertEqual(self.link.pack(10*S,168,21503,locked=False),((),0))
        batch,air = self.link.pack(15*S,168,21504,locked=False)
        self.assertEqual((len(batch),air),(1,21504))
        with self.assertRaises(ValueError):
            self.link.pack(15*S,168,21504,locked=False)

    def test_map(self):
        row = qos.Rule(self.mc.service,kind='dm',contact=3,expires_us=5*S)
        for rules in ([row,row],[row,qos.Rule(self.mc.service)],
                      [replace(row,contact=99)],[replace(row,service=replace(row.service,epoch=2))]):
            with self.assertRaises(ValueError):
                qos.GatewayLink(self.peers,rules)
        for changes in [dict(weight=0),dict(weight=True),dict(refill_us=-1),dict(direction='alarm')]:
            with self.assertRaises(ValueError):
                replace(row,**changes)
        self.link = qos.GatewayLink(self.peers,[row])
        self.assertFalse(self.offer(self.mt,3))
        self.assertFalse(self.link.submit(0,self.mc,'group','legacy','ch',None,2,'Hi'))
        self.assertFalse(self.link.submit(0,self.mc,'from_lc',PEOPLE[0],3,3,'hi'))
        self.assertTrue(self.link.submit(0,self.mc,'from_legacy',self.key,4,'@1200!42 hi'))
        self.assertTrue(self.mc.pending)
        self.assertEqual(self.link.pack(5*S,24,90000,locked=False),((),0))
        self.assertFalse(self.mc.pending)
        self.assertFalse(self.offer(self.mc,5,now=5*S))
        self.assertEqual(self.link.count['us','stale'],1)

    def test_fairness_and_lending(self):
        self.link = qos.GatewayLink(self.peers,
            [qos.Rule(self.mc.service,weight=2),qos.Rule(self.mt.service)])
        for n in range(4):
            for g in self.peers:
                self.assertTrue(self.offer(g,n))
        result = [self.link.pack(i*5*S,168,22000,locked=False)[0][0].ref[1] for i in range(6)]
        self.assertEqual(result,['us','us','mediumfast']*2)
        self.assertEqual(self.link.pack(30*S,24,90000,locked=False),((),0))
        self.assertEqual(self.link.count['mediumfast','expired'],2)
        self.assertTrue(self.offer(self.mt,9,now=31*S))
        self.assertEqual(len(self.link.pack(35*S,168,22000,locked=False)[0]),1)

    def test_limits(self):
        self.link = qos.GatewayLink(self.peers,[qos.Rule(self.mt.service,burst_us=21504,refill_us=10752)])
        self.assertTrue(all(self.offer(self.mt,i) for i in range(16)))
        self.assertFalse(self.offer(self.mt,16))
        self.assertEqual(self.link.count['mediumfast','overflow'],1)
        self.assertEqual([self.link.pack(i*5*S,168,22000,locked=False)[1] for i in range(3)],
                         [21504,0,21504])
        self.assertEqual(self.link.count['mediumfast','air_us'],43008)

    def test_group_and_outbound(self):
        self.assertTrue(self.link.submit(0,self.mc,'group','legacy','ch',None,1,'Hi'))
        self.assertTrue(self.link.submit(0,self.mt,'from_lc',PEOPLE[0],2,3,'hi'))
        batch,air = self.link.pack(0,0,60000,locked=False)
        self.assertEqual({(t.side,t.kind) for t in batch},{('lc','group'),('legacy','dm')})
        self.assertEqual(air,qos.rf(7,120))


class Evidence(unittest.TestCase):
    def test_gateway_stress(self):
        with (Path(__file__).resolve().parents[1]/'docs/capacity/qos-interop.csv').open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows),len(SEEDS)*12)
        for row in rows:
            self.assertEqual(int(row['alert']),144)
            self.assertEqual(int(row['native']),1152)
            self.assertEqual(int(row['retry']),144)
            if row['scenario']=='full' or row['policy']=='off':
                self.assertEqual((row['packed'],row['extra_us']),('0','0'))
            elif row['load']=='2400':
                self.assertGreater(int(row['packed']),800)
                self.assertGreater(int(row['us_packed']),0)
                self.assertGreater(int(row['mediumfast_packed']),0)
        first = [{k:str(v) for k,v in r.items()} for r in qos.sweep(SEEDS[:1])]
        self.assertEqual(rows[:12],first)


if __name__ == '__main__':
    unittest.main()
