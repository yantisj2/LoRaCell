# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Differential and boundary checks of the host-compiled radio controller."""
from collections import Counter
import csv
import io
import random
import tempfile
import unittest
from unittest.mock import patch

import loracell_r2 as r
import loracell_r2_report as report


class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.path=r.build(cls.tmp.name)
        cls.lib=r.library(cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_capacity_guard_and_reuse(self):
        q=r.Link(self.lib,lambda obj:obj=='urgent')
        c=Counter()
        for j in range(184):
            q.put((0,3,100,None,j),c)
        q.put((0,3,100,None,'routine'),c)
        self.assertEqual(c['sample_drop'],1)
        for j in range(7):
            q.put((0,1,100,None,j),c)
        q.put((0,3,100,None,'urgent'),c)
        self.assertEqual((q.n,q.peak,q.fast),(192,192,1))
        q.put((0,0,100,None,9),c)
        self.assertEqual(c['post_drop'],1)
        batch=q.next_packet(0,0,c)
        self.assertEqual(batch.items[0][-1],'urgent')
        self.assertLessEqual(batch.size,216)
        q.next_packet(100,100,c)
        self.assertEqual((q.pool.used,q.n),(0,0))
        for j in range(192):
            q.put((0,0,500,None,j),c)
        self.assertEqual(q.peak,192)
        self.assertEqual(q.next_packet(500,500,c),None)
        self.assertEqual(c['post_expired'],192)
        self.assertFalse(any(q.refs))

    def test_randomized_reference_packer(self):
        rng=random.Random(91563)
        native=r.Link(self.lib,bool)
        python=r.sim.op.rec.Queue(bool)
        a,b=Counter(),Counter()
        # Include expired and future objects, expedited records, retries and
        # cumulative confirmations. Stay below the changed admission threshold.
        for step in range(1800):
            now=(step+1)*3000000
            for j in range(rng.randrange(6)):
                item=(now+rng.randrange(-3,4)*10000,rng.randrange(4),
                      now+rng.randrange(0,6)*3000000,(step,j),rng.random()<.12)
                native.put(item,a)
                python.put(item,b)
            self.assertLess(native.n,184)
            packet=native.next_packet(now,now-40000,a)
            ref=r.sim.op.pack(python,now,now-40000,b)
            self.assertEqual(packet,ref)
            self.assertEqual(native.n,python.n)
            self.assertEqual(a,b)
            if ref:
                ok=rng.random()>.16
                confirm=rng.random()>.2
                for link,p in ((native,packet),(python,ref)):
                    p.sent=now
                    if ok:
                        link.custody.hear(p,now)
                    if confirm:
                        link.custody.confirm(link.custody.report(now))

    def test_fifth_transfer_and_out_of_order_reservations(self):
        w=r.Wifi()
        self.assertTrue(self.lib.lc_wifi_init(w,3000,40000,4,6))
        book=self.lib.lc_reserve
        self.assertEqual(book(w,0,9000,12000),12000)
        self.assertEqual([book(w,0,0,40000) for _ in range(3)],[3000,6000,9000])
        self.assertEqual(book(w,0,0,40000),0)
        self.assertEqual((w.tx_peak,w.rx_peak,w.blocked),(4,4,1))
        self.assertEqual(book(w,0,0,46000),46000)
        self.assertEqual(book(w,46000,45000,50000),0)
        self.assertFalse(w.overflow)
        # A future reservation does not block a disjoint earlier interval.
        self.assertTrue(self.lib.lc_wifi_init(w,3000,0,4,6))
        self.assertEqual(book(w,0,40000,43000),43000)
        self.assertEqual(book(w,0,0,3000),3000)
        self.assertEqual(book(w,0,0,5999),0)

    def test_calendar_against_exhaustive_search(self):
        rng=random.Random(61721)
        for tx,rx in ((1,3),(4,6),(6,2)):
            for _ in range(20):
                w=r.Wifi()
                self.lib.lc_wifi_init(w,3,8,tx,rx)
                slots=[]
                for _ in range(24):
                    t=rng.randrange(80)
                    stop=t+rng.randrange(1,21)
                    def legal(i):
                        if any(abs(i-u)<3 for u in slots):
                            return False
                        return all(sum(u<=j<u+11 for u in slots)<min(tx,rx)
                                   for j in range(i,i+11))
                    first=next((i for i in range(t,stop-2) if legal(i)),None)
                    expected=0 if first is None else first+3
                    self.assertEqual(self.lib.lc_reserve(w,0,t,stop),expected)
                    if first is not None:
                        slots.append(first)

    def test_controller_in_live_model(self):
        original=r.sim.op.shared.run_model
        with (patch.object(r.sim.op.shared,'run_model',lambda *a:original(*a,beats=45)),
              patch.object(r,'measure',lambda m,n,s:m)):
            a,b=(r.simulate(('home4','plus',61378,profile,self.path)) for profile in ('python','r2'))
        self.assertTrue(all(isinstance(link,r.Link) for link in b.router.routes.values()))
        self.assertTrue(all(any(link.pool.peak for link in links)
                            for links in (b.router.up,b.router.down)))
        self.assertEqual(len(b.router.lan),4)
        self.assertGreater(b.router.c['bus_requests'],0)
        self.assertEqual(a.router.c,b.router.c)
        self.assertEqual(a.done,b.done)
        self.assertEqual(a.landed,b.landed)

    def test_replayed_outages_and_link_budgets(self):
        with (report.DOCS/'loracell-r2-seeds.csv').open() as f:
            rows=list(csv.DictReader(f))
        index=report.validate(rows)
        for level in ('ten','plus'):
            for profile in ('r2','retained','stalled','tx5-500'):
                summary=report.summarize(index,level,profile)
                self.assertEqual(summary['identical'],32)
                self.assertEqual(summary['drops']+summary['bus_missed'],0)
        with self.assertRaises(AssertionError):
            report.validate(rows[:-1])
        with self.assertRaises(AssertionError):
            report.validate(rows+[rows[-1]])
        output=io.StringIO()
        with (report.DOCS/'loracell-r2-seeds.csv').open() as f:
            report.report(f,output)
        self.assertEqual(output.getvalue(),(report.DOCS/'loracell-r2.csv').read_text())
        for tx,free in ((4,100),(5,98)):
            budget=report.capacity(tx)
            self.assertTrue(budget['passes'])
            self.assertEqual(budget['internal_free'],free*1024)
            self.assertFalse(report.capacity(tx,pressure=32+free-95)['passes'])
