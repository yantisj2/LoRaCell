# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import Counter
from contextlib import redirect_stderr
from io import StringIO
from types import SimpleNamespace as NS
import unittest

import loracell_qos as q
import loracell_pilot as pilot


class Congestion(unittest.TestCase):
    def test_acl(self):
        self.assertEqual(q.DEFAULT.hubs,())
        for hubs in [(1,1),(-1,),(4,),(True,)]:
            with self.assertRaises(ValueError):
                q.Policy(hubs)
        for opts in (['--archive-control'],['--alert-hubs','1','1'],['--alert-hubs','3','4']):
            if opts==['--archive-control']:
                opts += ['--alert-hubs','1']
            with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
                pilot.main(['run',*opts])

    def test_pressure(self):
        p=q.Pressure()
        self.assertEqual(p.step(100,100,0,0),q.OPEN)
        self.assertEqual(p.step(85,100,1,1),q.OPEN)
        self.assertEqual(p.step(85,100,1,1),q.GUARD)
        self.assertFalse(p.allow(True,True,False,20))
        self.assertTrue(p.allow(False,False,False,20))
        self.assertEqual(p.step(95,100,2,2),q.PROTECT)
        self.assertFalse(p.allow(False,False,True,20))
        self.assertEqual(sum(p.allow(False,False,False,20) for _ in range(20)),4)
        self.assertEqual(p.step(100,100,3,3),q.LIMIT)
        self.assertEqual(sum(p.allow(False,True,False,20) for _ in range(12)),6)
        for _ in range(17):
            p.step(6,10,0,0)
        self.assertEqual(p.state,q.GUARD)
        self.assertEqual(p.step(6,10,0,0),q.OPEN)
        self.assertEqual([j for j in range(10) if q.Pressure(phase=j).regional(20)],[2,7])

    def test_no_spill_into_reserve(self):
        queue=NS(n=184,fast=[],urgent=lambda p:p=='alarm')
        accepted=[]
        def put(_,item,c):
            accepted.append(item[-1])
        for name in ('normal','alarm'):
            q.bounded(queue,(0,0,name),Counter(),put)
        queue.n=192
        q.bounded(queue,(0,0,'alarm'),Counter(),put)
        self.assertEqual(accepted,['alarm'])

    def test_shed_repeat_preserves_urgent_and_first_transmissions(self):
        class Base:
            def enqueue_dl(self,d,due,pri):
                self.dl[0].append((due,0,pri,d))
        class Cell(q.Managed,Base):
            def urgent(self,p):
                return p=='alarm'
        cell=Cell()
        cell.tick=q.w.START//q.B
        cell.books=[{}]
        cell.scheduled=[[]]
        cell.qcounts=Counter()
        cell.dl=[[(i,i,0,NS(site=0,post='first',copies=0)) for i in range(184)]]
        cell.dl[0][0][-1].post='alarm'
        cell.dl[0][0][-1].copies=1
        cell.dl[0][2][-1].copies=1
        cell.enqueue_dl(NS(site=0,post='new',copies=0),0,0)
        self.assertEqual(cell.qcounts['shed_repeat'],1)
        self.assertEqual(cell.dl[0][0][-1].post,'alarm')
        self.assertEqual(len(cell.dl[0]),184)
        cell.enqueue_dl(NS(site=0,post='new',copies=0),0,0)
        self.assertEqual(cell.qcounts['dl_drop'],1)
        for _ in range(9):
            cell.enqueue_dl(NS(site=0,post='alarm',copies=0),0,-2)
        self.assertEqual(len(cell.dl[0]),192)
        self.assertEqual(cell.qcounts['dl_urgent_drop'],1)

    def test_patch_scope(self):
        orig=q.w.trial
        with q.service(),self.assertRaises(ValueError):
            q.w.trial(('busy','10','ring',1))
        self.assertIs(q.w.trial,orig)
