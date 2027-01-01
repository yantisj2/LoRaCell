# Copyright (c) 2026 Jonathan Yantis. MIT.
from copy import deepcopy
from dataclasses import replace
import tempfile
from pathlib import Path
import unittest

from loracell_discovery import (ROOT, Network, Proof, Trial, audit_channels, binary, check_claims,
                                export, gateway_check, read, simulate, twin)
import loracell_buildings as buildings


class Commissioning(unittest.TestCase):
    def setUp(self):
        self.base,self.claims,self.paths=[read(ROOT/(k+'.json')) for k in ('ridge','expansion','paths')]
        self.data=self.base,self.claims,self.paths

    def test_authority(self):
        net=Network(self.base,self.claims)
        proof=Proof(201,net.root,net.home,1,3,True,True)
        self.assertTrue(net.accept('office',net.root,proof,3))
        for change in ({'node':301},{'verified':False},{'sponsor':'other'},{'beat':2},
                       {'home':'5/17'},{'epoch':0},{'pps':False}):
            self.assertFalse(net.accept('office',net.root,replace(proof,**change),3))
        self.assertFalse(net.accept('unknown',net.root,proof,3))
        pending=net.propose('office',net.root,proof,3)
        self.assertNotIn('office',net.desired['nodes'])
        with self.assertRaises(ValueError):
            net.finish(pending)

    def test_no_escalation(self):
        for claim in ({'id':101,'role':'tower'},{'id':201,'role':'tower'},
                      {'id':601,'role':'gateway'},{'id':601,'role':'directory'},
                      {'id':601,'role':'peering'},{'id':601,'role':'tower','key':'forbidden'}):
            with self.assertRaises(ValueError):
                check_claims(self.base,self.claims|{'extra':claim})
        unpaired=deepcopy(self.base)
        del unpaired['nodes']['ridge-copy']
        with self.assertRaises(ValueError):
            check_claims(unpaired,self.claims)

    def test_expansion(self):
        trial,rows=simulate(*self.data,61305,'staged')
        self.assertEqual([r['confirmed'] for r in rows],[2,2])
        self.assertEqual(trial.net.parent,{'office':'ridge-local','hall':'ridge-local',
                                          'east':'ridge-local','park':'east'})
        cases=[self.base]+trial.revisions
        for before,after in zip(cases,cases[1:]):
            prior,applied=before['nodes'],after['nodes']
            new,=applied.keys()-prior.keys()
            self.assertEqual([k for k in prior if prior[k]!=applied[k]],[trial.net.parent[new]])
            self.assertEqual(applied[new]['features'],['loracell'])
            self.assertEqual(applied[new]['router'],[])
            self.assertEqual(applied['ridge-mc'],self.base['nodes']['ridge-mc'])
            self.assertEqual(applied['ridge-copy'],self.base['nodes']['ridge-copy'])
            twin.compile_plan(after)
        self.assertEqual(gateway_check(trial.net)['import_group'],40)
        self.assertEqual(audit_channels(),24)

    def test_no_legacy_service_by_default(self):
        del self.base['nodes']['ridge-mc']
        trial,_=simulate(*self.data,61305,'staged')
        self.assertIsNone(gateway_check(trial.net))

    def test_one_way_or_full(self):
        trial,rows=simulate(*self.data,61305,'one-way')
        self.assertNotIn('park',trial.net.parent)
        self.assertEqual(rows[0]['reason'],'timeout')
        self.assertEqual(len(trial.net.parent),3)
        trial,rows=simulate(*self.data,61305,'fifth')
        self.assertNotIn('west',trial.net.parent)
        self.assertEqual((rows[-1]['reason'],rows[-1]['tx_frames']),('capacity',0))

    def test_heard_another_parent(self):
        self.paths['hall']['ridge-local']=[0,100]
        trial=Trial(*self.data,61305)
        self.assertEqual(trial.window({'east','hall'})['confirmed'],2)
        self.assertEqual(trial.net.parent['hall'],'east')
        self.assertNotIn('hall',trial.net.sponsors())

    def test_missing_confirmation(self):
        trial,rows=simulate(*self.data,61305,'no-report')
        self.assertEqual(rows[0]['reason'],'reconcile')
        self.assertEqual(trial.hold,'park')
        self.assertNotIn('park',trial.net.parent)
        self.assertIn('park',trial.pending.doc['nodes'])
        with self.assertRaises(ValueError):
            trial.window({'park'},start=60)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'candidate'
            export(trial,out)
            self.assertIn('park',read(out/'quarantine.json')['nodes'])
            self.assertFalse((out/'park.cfg').exists())
            self.assertEqual(binary.plan_file(out/'expansion.plan')[1],
                             twin.read(out/'review/twins/expansion.json')[1])

    def test_precommit_expiry(self):
        self.paths['office']['ridge-local']=[0,0]
        trial=Trial(*self.data,61305)
        result=trial.window({'office'},beats=1)
        self.assertEqual(result['reason'],'timeout')
        self.assertEqual(trial.net.desired,self.base)
        self.assertIsNone(trial.pending)
        self.assertEqual(trial.window({'office'},start=60)['confirmed'],1)

    def test_legacy_branch_is_separate(self):
        trial,_=simulate(*self.data,61305,'staged')
        edges=buildings.topology(trial.net)
        rows=[buildings.trial(61305,edges,n,self.paths) for n in (1,2)]
        self.assertEqual(rows[0]['remote'],rows[1]['remote'])
        self.assertEqual(rows[0]['listeners'],rows[1]['listeners'])
        for r in rows:
            self.assertEqual(r['unbound'],0)
            self.assertLessEqual(r['remote_verified'],r['remote_got'])
            self.assertLessEqual(r['remote_got'],r['remote'])
        self.assertEqual(len(trial.net.desired['nodes']),7)


if __name__=='__main__':
    unittest.main()
