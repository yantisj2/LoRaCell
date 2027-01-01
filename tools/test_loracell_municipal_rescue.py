# Copyright (c) 2027 Jonathan Yantis. MIT.
"""Municipal fallback, single-receiver exclusion and paired workload checks."""
from collections import Counter, defaultdict
import csv
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import loracell_municipal_rescue as study
from loracell_fallback import Rescue


class Fallback(unittest.TestCase):
    def setUp(self):
        m = self.radio = object.__new__(study.PairedMap)
        m.a = SimpleNamespace(seed=9,control_loss=0)
        m.radio = SimpleNamespace(attenuation=0,estimate={2:-7,3:8})
        m.sites = {'SR':[18,19],'MR':[2,3]}
        m.authorized = {19:[1],2:[2],3:[3]}
        m.partner = {18:19,19:18,2:3,3:2}
        m.support = {2,18,19}
        m.forced,m.switched,m.mr_owners = set(),set(),set()
        m.variant_rx = SimpleNamespace(mode='stagger')
        m.cached,m.power2 = {1:19},{1:-70}
        m.peer_shadow = Mock(return_value=0)
        m.rescue_period,m.threshold,m.tick = 1,4,100
        m.early = m.staggered = m.quiet = True
        m.diag,m.attempts,m.missed = Counter(),Counter(),{}
        m.reps,m.mr_diversity,m.mr_limit = 3,True,-6
        m.failed_alerts,m.pending_pool,m.won = [],defaultdict(list),set()
        self.post = Mock(sender=1)

    def read(self,home):
        m = self.radio
        with (patch.object(Rescue,'map_heard',return_value=home),
              patch.object(study,'centers',side_effect=lambda i,k:[i]*6)):
            return m.map_heard(self.post,19,'SR',False)

    def test_single_receiver_does_not_see_both_maps(self):
        m = self.radio
        m.missed[1] = self.post,99,4
        m.power2[1] = -200
        self.assertFalse(self.read(True))  # the unmonitored home map was good
        m.tick += 1
        self.assertTrue(self.read(True))
        self.assertNotIn(1,m.missed)
        self.assertEqual(m.diag['peer_checks'],1)
        self.assertNotIn(self.post,m.switched)

    def test_clock_grant_is_one_opportunity(self):
        m = self.radio
        for _ in range(4):
            self.assertFalse(self.read(False))
            m.tick += 1
        self.assertTrue(self.read(False))
        self.assertIn(self.post,m.switched)
        self.assertFalse(self.read(False))
        self.assertEqual(m.diag['peer_checks'],1)

    def test_reset_gap_prior_tx_or_no_map(self):
        m = self.radio
        for previous,at in ((self.post,98),(Mock(),99)):
            m.missed[1] = previous,at,4
            self.assertFalse(self.read(False))
        m.attempts[self.post] = 1
        m.missed[1] = self.post,99,4
        self.assertFalse(self.read(False))
        m.attempts.clear()
        m.support.remove(18)
        m.missed[1] = self.post,99,4
        self.assertFalse(self.read(False))
        self.assertEqual(m.diag['peer_checks'],0)

    def test_mr_owner_is_fixed_before_traffic_and_loser_is_requeued(self):
        m = self.radio
        m.pending_pool['MR',3] = [self.post]
        def booked(*args):
            self.assertEqual(m.sites['MR'],[2])
            self.assertEqual(m.mr_owners,{2})
        with patch.object(study.w.Service,'trunk',side_effect=booked):
            m.trunk(('rescue','MR',2),0,1)
        self.assertEqual(m.sites['MR'],[2,3])
        self.assertEqual(m.failed_alerts,[self.post])
        self.assertFalse(m.mr_owners)
        with patch.object(study.w.Service,'trunk'):
            m.support.add(3)
            m.trunk(('rescue','MR',2),0,1)
            m.support.remove(3)
            m.radio.estimate[2] = -5
            m.trunk(('rescue','MR',2),0,1)
        self.assertEqual(m.diag['mr_rx'],1)

    def test_emergency_replacement_is_local_best_effort_only(self):
        p = study.peer
        def offer(kind,at=0,target=p.C):
            return p.Offer(kind,at,at,target,0)
        records = [offer('sample',2),offer('sample',1),offer('resident'),offer('group')]
        records += [offer('alert') for _ in range(190)]
        m = study.AlertQueue(records,policy=p.Municipal(True))
        for i in range(192):
            self.assertTrue(m.enqueue(p.A,(i,False),2))
        self.assertFalse(m.enqueue(p.A,(2,True),2))  # no replacement for a DM
        self.assertFalse(m.enqueue(p.A,(192,False),180*p.S))  # expired
        self.assertEqual(m.c['yielded'],0)
        self.assertTrue(m.enqueue(p.A,(192,False),3))
        self.assertNotIn((1,False),m.queue[p.A])
        self.assertIn((0,False),m.queue[p.A])
        self.assertEqual(len(m.queue[p.A]),192)
        self.assertEqual(m.c['yielded'],1)
        m.queue[p.B] = m.queue[p.A].copy()
        self.assertFalse(m.enqueue(p.B,(193,False),4))
        self.assertEqual(m.c['yielded'],1)
        self.assertTrue(m.enqueue(p.A,(193,False),4))
        self.assertFalse(m.enqueue(p.A,(1,False),5))
        for i in (2,3):
            self.assertIn((i,False),m.queue[p.A])
        self.assertEqual(m.c['queue_peak'],192)



class MunicipalEvidence(unittest.TestCase):
    def test_workload_receipts_and_fixed_queue(self):
        root = Path(__file__).resolve().parents[1]/'docs/capacity'
        with (root/'engineering/backup.csv').open() as f:
            published = {(r['mix'],r['seed']):r for r in csv.DictReader(f) if r['arm']=='priority'}
        with (root/'municipal-rescue.csv').open() as f:
            rows = list(csv.DictReader(f))
        controls = {(r['mix'],r['seed']):r for r in rows if r['policy']=='current'}
        self.assertEqual(len(published),24)
        self.assertEqual(len(controls),90)
        for key,baseline in published.items():
            self.assertEqual({k:controls[key][k] for k in baseline},baseline)

        unique = set()
        tested = set()
        workload = ('trace native_samples_trace native_priority_trace native_groups_trace native_all_planned '
                    'native_regional_wanted native_samples native_slots native_maps alert_n urgent_n '
                    'resident_n sample_n group_n').split()
        for r in rows:
            key = r['mix'],r['seed']
            arm = key+(r['policy'],r['draw'],r['alert_slots'],r['urgent_slots'])
            self.assertNotIn(arm,unique)
            unique.add(arm)
            if r['policy']=='reclaim' and r['alert_slots']=='32':
                tested.add(key)
            if int(r['yielded']):
                self.assertEqual((r['policy'],r['queue_peak']),('reclaim','192'))
            for k in workload:
                self.assertEqual(r[k],controls[key][k],(arm,k))
            for k in ('native_q_peak','native_dl_peak','queue_peak'):
                self.assertLessEqual(int(r[k]),192)
            self.assertEqual((r['share_spare'],r['routine_detour'],r['backup']),('0','0','1'))
            self.assertEqual(int(r['alert_n']),768)
            self.assertEqual(int(r['alert_proof180']),int(r['direct_proof180'])+int(r['transit_proof180']))
            self.assertLessEqual(int(r['alert_proof180']),int(r['alert_180']))
            self.assertLessEqual(int(r['alert_180']),int(r['alert_ready']))
            self.assertLessEqual(int(r['alert_ready']),2*int(r['native_alarm180']))
            self.assertLessEqual(int(r['native_peer_admits']),int(r['native_peer_checks']))
            if r['policy'] in ('current','quiet'):
                self.assertEqual(int(r['native_mr_rx']),0)
            if r['policy']=='current':
                self.assertEqual(int(r['native_peer_checks']),0)
        self.assertEqual(tested,controls.keys())
        final = [r for r in rows if r['policy']=='reclaim']
        self.assertEqual(len(final),90)
        self.assertEqual(sum(int(r['yielded']) for r in final),5)
        self.assertEqual(sum(int(r['alert_proof180']) for r in final),69120)
        self.assertEqual(sum(int(r['alert_proof180']) for r in controls.values()),69105)
        identities = [r for r in rows if r['policy']=='quiet' and r['seed']=='61330'
                      and r['mix']=='sensors']
        self.assertEqual({int(r['draw']) for r in identities},set(range(16)))
        self.assertTrue(all(r['alert_proof180']=='768' for r in identities))

    def test_published_cohort_regression(self):
        path = Path(__file__).resolve().parents[1]/'docs/capacity/municipal-rescue.csv'
        with path.open() as source:
            rows = [r for r in csv.DictReader(source) if int(r['seed']) in study.SEEDS and r['draw']=='0']
        for policy,limit,want in [('current','32',18430),('quiet','32',18432),('deficit','33',18432),('reclaim','32',18432)]:
            batch = [r for r in rows if r['policy']==policy and r['alert_slots']==limit]
            self.assertEqual(len(batch),24)
            self.assertEqual(sum(int(r['alert_proof180']) for r in batch),want)
            self.assertEqual(sum(int(r['native_all_verified']) for r in batch),189130)
            self.assertEqual(sum(int(r['native_regional_heard']) for r in batch),
                             152166 if policy=='current' else 152165)



if __name__=='__main__':
    unittest.main()
