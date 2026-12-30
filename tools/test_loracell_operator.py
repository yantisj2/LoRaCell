# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline checks of locators, controlled route exports and paired observations."""
import csv
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import loracell_operator as op
import loracell_operator_report as report

DOCS=Path(__file__).resolve().parents[1]/'docs'


class OperatorTests(TestCase):
    def test_region_and_sponsor_are_independent_of_serving_cell(self):
        self.assertEqual(op.DOMAINS[0].network,op.DOMAINS[2].network)
        self.assertNotEqual(op.DOMAINS[0],op.DOMAINS[2])
        domains=set()
        for i in op.LEAVES:
            for j in range(4):
                domain=op.delegated(i,j,4)
                self.assertEqual(op.sponsor(domain),op.t.PARENT[i])
                self.assertTrue(op.owns(i,domain,4))
                self.assertFalse(op.owns(i,domain,j))
                self.assertFalse(op.owns(i+4,domain,4))
                domains.add(domain)
        self.assertEqual(len(domains),64)
        self.assertTrue(domains.isdisjoint(op.DOMAINS))
        self.assertIsNone(op.sponsor(op.ir.Domain(5,390)))
        self.assertFalse(op.owns(8,op.delegated(8,1,2),1))

    def test_no_foreign_transit_for_domestic_pairs(self):
        for x in op.t.HUBS:
            for y in op.t.HUBS:
                if x==y:
                    continue
                for cut in (True,False):
                    route=op.path(x,y,cut)
                    self.assertEqual(route,op.path(y,x,cut)[::-1])
                    self.assertEqual(len(set(route)),len(route))
                    if x and y:
                        self.assertNotIn(0,route)
                    for a,b in zip(route,route[1:]):
                        self.assertTrue((a,b) in op.EDGES or (b,a) in op.EDGES)
                        if cut:
                            self.assertNotEqual({a,b},{0,3})

    def test_control_repair_preserves_feeder_and_cannot_loop(self):
        c=op.Notice('binding',(10,2),'ready',8)
        down=op.r.Leg(c,(3,0,8),0)
        up=op.r.Leg(c,(8,0,3),1)
        for leg,expected in [(down,(3,2,1,0,8)),(up,(0,1,2,3))]:
            new=op.repair(leg,op.CUT)
            self.assertEqual(new.path,expected)
            self.assertIsNone(op.repair(new,op.CUT))
            self.assertIsNone(op.repair(leg,op.Case()))

    def test_claims_need_exact_local_ownership(self):
        m=SimpleNamespace(log_roam=Counter(),scenario=op.CASES['filter'],export=Mock())
        for domain in (op.delegated(12,0,4),op.ir.Domain(8,300),op.DOMAINS[0],op.delegated(8,0,4)):
            op.Operator.notice(m,op.Notice('routing',domain,'submit',8),0,0)
        self.assertEqual(m.log_roam['filtered'],3)
        m.export.assert_called_once()

    def test_stale_commit_cannot_move_the_client(self):
        move=op.Move(1,8,9,0,3,state='commit')
        m=SimpleNamespace(log_roam=Counter(),moving={1:move},directory={1:8},issue=Mock())
        op.Operator.notice(m,op.Notice('binding',(1,2),'commit',9),3,0)
        self.assertEqual(m.directory[1],8)
        self.assertEqual(m.log_roam['late_control'],1)
        m.issue.assert_not_called()

    def test_extended_replay_needs_missing_proof(self):
        case=op.CASES['compact-pending']
        obj=object()
        cache=[(0,op.t.tr.DATA,obj,False)]
        op.mark_proof(cache,object())
        self.assertTrue(op.retained(case,op.t.tr.DATA,470*op.S,cache[0][-1]))
        self.assertFalse(op.retained(case,op.t.tr.RECEIPT,470*op.S,False))
        self.assertFalse(op.retained(case,op.t.tr.DATA,900*op.S,False))
        op.mark_proof(cache,obj)
        self.assertFalse(op.retained(case,op.t.tr.DATA,470*op.S,cache[0][-1]))
        self.assertTrue(op.retained(case,op.t.tr.DATA,120*op.S,cache[0][-1]))

    def test_independent_check(self):
        cases=report.read(DOCS/'loracell-operator-holdout.csv',holdout=True)
        self.assertTrue(set(report.HOLDOUT).isdisjoint(op.SEEDS))
        self.assertEqual(set(cases),set(report.COMPARISON))
        for seed,row in cases['compact-room'].items():
            other=cases['compact-pending'][seed]
            for key in ('resident_trace','guest_trace','resident_planned','guest_planned'):
                self.assertEqual(row[key],other[key])

    def test_short_run_charges_all_control_paths(self):
        base=op.shared.run_model
        def sample(m,name,seed):
            self.assertEqual(m.test.boards,28)
            self.assertGreater(m.log_roam['access_tower_us'],0)
            self.assertGreater(m.log_roam['access_client_us'],0)
            self.assertGreater(m.router.c['feed_control_us'],0)
            self.assertGreater(m.router.c['core_control_us'],0)
            self.assertTrue(any(len(v)>1 for v in m.switches.values()))
            self.assertEqual(len(set(m.names.values())),len(m.names))
            for u in m.guests:
                self.assertEqual(m.names[u].home,op.DOMAINS[op.HOME])
                self.assertIn(u,m.users[m.home[u]])
        with (patch.object(op.shared,'run_model',lambda *args:base(*args,beats=75)),
              patch.object(op,'measure',sample)):
            op.simulate(('mix-boost',61305))

    def test_paired_results(self):
        cases=report.read(DOCS/'loracell-operator-seeds.csv')
        with (DOCS/'loracell-operator.csv').open(newline='') as f:
            self.assertEqual(list(csv.DictReader(f)),
                             [{k:str(v) for k,v in row.items()} for row in report.report(cases)])
        # Enabling a static prefix must not add an invisible RF transaction.
        for seed in op.SEEDS:
            a,b=cases['home'][seed],cases['sponsored'][seed]
            self.assertEqual({k for k in a if a[k]!=b[k]},{'case','prefixes'})
            self.assertEqual(cases['filter'][seed]['core_control_us'],0)
            self.assertGreater(cases['spread'][seed]['core_control_us'],0)
            self.assertEqual(cases['cut'][seed]['resident_trace'],cases['closed'][seed]['resident_trace'])

    def test_existing_no_visitor_control(self):
        cases=report.read(DOCS/'loracell-operator-seeds.csv')
        with (DOCS/'loracell-routes-seeds.csv').open(newline='') as f:
            old=[r for r in csv.DictReader(f) if r['case']=='closed' and r['radios']=='28']
        self.assertEqual(len(old),len(op.SEEDS))
        for reference in old:
            row=cases['closed'][int(reference['seed'])]
            for k in ('resident_planned','resident_verified','resident_delivered','resident_10',
                      'resident_60','resident_complete','listeners','heard','resident_trace'):
                self.assertEqual(str(row[k]),reference[k])
            for k in ('tower','backhaul','border'):
                self.assertEqual(round(row[k+'_us']/1000),int(reference[k+'_ms']))
