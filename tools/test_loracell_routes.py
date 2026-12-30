# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Check path authorization, outage isolation and the paired result export."""
from collections import Counter, OrderedDict
import csv
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import loracell_routes as r
import loracell_routes_report as report

DOCS=Path(__file__).resolve().parents[1]/'docs'


class Routes(TestCase):
    def test_same_serial_jobs_use_first_notification_order(self):
        post=SimpleNamespace(serial=1)
        first,second=(r.t.b.Delivery(post,0) for _ in range(2))
        jobs=r.GapSet()
        jobs.add(second)
        jobs.add(first)
        jobs.add(second)
        self.assertEqual(sorted(jobs,key=lambda d:d.post.serial),[second,first])
        jobs.difference_update([second])
        self.assertEqual(list(jobs),[first])
        jobs.discard(first)
        self.assertFalse(jobs)

    def test_authorization(self):
        self.assertEqual(len(set(r.PREFIX)),4)
        self.assertEqual(Counter(map(r.network,r.t.PARENT)),Counter({n:6 for n in r.PREFIX}))
        self.assertEqual(r.CASES['deny'].path(1),())
        self.assertEqual(r.CASES['deny'].path(0,True),())
        self.assertEqual(r.CASES['deny'].path(2),(2,3))
        for s in r.CASES.values():
            edges={frozenset(e) for pairs in r.t.ROUNDS[s.graph] for e in pairs}
            for host in range(3):
                for alt in (True,False):
                    path=s.path(host,alt)
                    if not path:
                        self.assertFalse(s.transit)
                        continue
                    self.assertEqual((path[0],path[-1]),(host,r.HOME))
                    self.assertEqual(len(path),len(set(path)))
                    for x,y in zip(path,path[1:]):
                        self.assertIn(frozenset((x,y)),edges)
                        if alt and s.mode in ('repair','new'):
                            self.assertFalse(s.broken(x,y,r.OUT))

    def test_partition_leaves_every_feeder_connected(self):
        for name in ('partition','outage','suspend'):
            s=r.CASES[name]
            for site,h in r.t.PARENT.items():
                if site!=h:
                    self.assertFalse(s.broken(h,site,r.OUT))
                    self.assertFalse(s.broken(site,h,r.OUT))
            self.assertTrue(s.broken(0,3,r.OUT))
            self.assertTrue(s.broken(3,2,r.OUT))
            self.assertFalse(s.broken(0,1,r.OUT))
            self.assertFalse(s.alternate(r.OUT+10*r.B))

    def test_repair_and_stability(self):
        s=r.CASES['repair']
        self.assertFalse(s.broken(0,3,r.OUT-1))
        self.assertTrue(s.broken(3,0,r.OUT))
        self.assertFalse(s.broken(3,0,r.HEAL))
        self.assertFalse(s.alternate(r.OUT+6*r.B-1))
        self.assertTrue(s.alternate(r.OUT+6*r.B))
        self.assertTrue(s.alternate(r.HEAL+12*r.B-1))
        self.assertFalse(s.alternate(r.HEAL+12*r.B))
        for path,pos,expected in [((1,0,3),1,(0,1,2,3)),((3,0,1),0,(3,2,1)),
                                  ((3,0),0,(3,2,1,0)),((0,3),0,(0,1,2,3))]:
            leg=r.Leg(object(),path,pos)
            new=r.repaired(leg,s)
            self.assertEqual(new.path,expected)
            self.assertIs(new.body,leg.body)
            self.assertIsNone(r.repaired(replace(leg,switches=1),s))
            self.assertIsNone(r.repaired(leg,replace(s,transit=False)))
            self.assertIsNone(r.repaired(leg,r.CASES['new']))
        self.assertIsNone(r.repaired(r.Leg(object(),(2,3),0),s))

    def test_duplicate_border_delivery_and_expiry(self):
        router=object.__new__(r.RegionalRouter)
        router.edges=[(0,3),(2,3)]
        router.c=Counter()
        router.seen=[OrderedDict() for _ in r.t.HUBS]
        body=SimpleNamespace(serial=17)
        original=(0,r.t.tr.DATA,100,(7,),r.Leg(body,(0,3),0))
        detour=(*original[:-1],r.Leg(body,(0,1,2,3),2,1))
        with patch.object(r.shared.Ledger,'forward') as deliver:
            router.deliver(detour,True,1,50)
            router.deliver(original,True,0,99)
            router.deliver(original,True,0,100)
            deliver.assert_called_once_with(3,50,r.t.tr.DATA,100,(7,),body)
        self.assertEqual(router.c['duplicates'],1)
        self.assertEqual(router.c['stale'],1)

    def test_feeder_priority_preserves_queue_and_receipts(self):
        q=r.rec.Queue(lambda item:False)
        visitor=object()
        q.visitors={visitor}
        counts=Counter()
        for kind in (r.t.tr.DATA,r.t.tr.RECEIPT):
            q.put((0,kind,10*r.B,(3,),visitor),counts)
        parcel=r.prefer_local(q,r.B,r.B,counts)
        self.assertEqual([item[1] for item in parcel.items],[r.t.tr.RECEIPT])
        self.assertEqual(q.n,1)
        q.put((r.B,r.t.tr.SENSOR,10*r.B,(3,),object()),counts)
        parcel=r.prefer_local(q,3*r.B,3*r.B-1,counts)
        self.assertEqual([item[1] for item in parcel.items],[r.t.tr.DATA,r.t.tr.SENSOR])
        self.assertEqual(q.n,0)

    def test_downlink_policy_only_yields_visitor_data(self):
        m=object.__new__(r.Region)
        m.scenario=r.CASES['downlink-two']
        foreign,receipt,domestic=object(),object(),object()
        m.visitor_posts={foreign}
        with patch.object(r.p.Region,'enqueue_dl') as deliver:
            for post,priority,expected in [(foreign,0,0.5),(receipt,0,0),(domestic,0,0),
                                           (foreign,1,1),(foreign,2,2),(domestic,-2,-2)]:
                job=r.t.b.Delivery(post,0)
                m.enqueue_dl(job,100,priority)
                deliver.assert_called_with(job,100,expected)


class Results(TestCase):
    def test_data_and_summary(self):
        rows=report.read(DOCS/'loracell-routes-seeds.csv')
        expected=[{k:str(v) for k,v in row.items()} for row in report.summary(rows)]
        with (DOCS/'loracell-routes.csv').open(newline='') as file:
            self.assertEqual(list(csv.DictReader(file)),expected)
        local=report.operators(DOCS/'loracell-routes-operators-seeds.csv',rows)
        with (DOCS/'loracell-routes-operators.csv').open(newline='') as file:
            self.assertEqual(list(csv.DictReader(file)),[{k:str(v) for k,v in r.items()} for r in local])
        for row in rows.values():
            if row['case']=='deny':
                self.assertEqual((row['admitted'],row['host1_n'],row['via']),(32,0,0))
            if row['case']=='outage':
                self.assertEqual(row['opening_verified'],0)
            if row['case']=='partition':
                self.assertGreater(row['failed_tx'],0)
            if row['case']=='repair':
                self.assertTrue(row['alternate'])
