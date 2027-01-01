# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Admission, movement, control and time accounting for the corridor study."""
import unittest
from unittest.mock import patch

import loracell_vehicle as v


class VehicleTests(unittest.TestCase):
    def test_entitlement_cannot_override_policy_or_capacity(self):
        valid = [True, True, 1, 2, True, 30, 29]
        self.assertTrue(v.permitted(*valid))
        for i,value in [(0,False),(1,False),(2,-1),(2,2),(4,False),(6,30)]:
            args = valid.copy()
            args[i] = value
            self.assertFalse(v.permitted(*args))
        with self.assertRaises(ValueError):
            v.Case('prepared',130,81500,limit=7)

    def test_fresh_proof_for_current_target_and_lease(self):
        grant = v.Permit(9,1,7,100)
        for args in [(8,1,7,5,8,True),(9,0,7,5,8,True),(9,1,8,5,8,True),
                     (9,1,7,5,8,False),(9,1,7,10,8,True),(9,1,7,98,100,True)]:
            self.assertFalse(grant.accept(*args))
        self.assertTrue(grant.accept(9,1,7,5,8,True))
        grant.until = 150
        self.assertFalse(grant.accept(9,1,7,5,20,True))
        self.assertFalse(grant.accept(9,1,7,4,20,True))
        self.assertTrue(grant.accept(9,1,7,20,21,True))
        grant.revoked = True
        self.assertFalse(grant.accept(9,1,7,22,24,True))

    def test_motion_and_serial_slots(self):
        self.assertEqual(v.visits(0,60,120*v.S,1000),(0,60*v.S))
        self.assertEqual(v.visits(100,130,3*v.S,1000),(2769231,))
        self.assertEqual(v.visits(100,0,3*v.S,1000),())
        self.assertEqual([v.sector(10,i) for i in range(4)],[10,8,9,10])
        for p in v.PLANS.values():
            if p.slots:
                cycle = [j for k in range(p.quota//p.slots)
                         for j in v.assigned(k,p.slots,p.quota)]
                self.assertEqual(cycle,list(range(p.quota)))

    def test_shared_appointments_and_full_denominators(self):
        rows = v.run(v.Case('edge3x',130,81500,seats=4))
        a,b = rows
        self.assertEqual((a['requested'],a['admitted'],a['denied']),(48,8,40))
        self.assertEqual((a['moves'],a['fixes']),(520,480))
        self.assertEqual(a['reserved_us'],12*360*341568)
        self.assertEqual(a['id_us']+a['check_records']+a['ready_records'],0)
        self.assertEqual(a['lease_records'],48)
        self.assertGreater(a['activation_us'],0)
        self.assertTrue(0<b['switches']<=b['moves']<=a['moves'])
        self.assertTrue(0<a['overlap_ok']<=a['switches']<=a['moves'])
        self.assertTrue(0<a['fix10']<=a['fix60']<=a['fixes'])

    def test_unfunded_and_expired_service(self):
        with patch.object(v.old,'DRIVE',60):
            closed = v.run(v.Case('local5',60,81500,limit=0))[0]
            self.assertEqual(closed['denied'],24)
            self.assertFalse(any(closed[k] for k in v.CONTROL))
            # Model a restart that discarded the delegated rights.
            def missing(fleet,t):
                for item in fleet.leases.values():
                    item.until = 0
            with patch.object(v.Fleet,'refresh',missing):
                lost = v.run(v.Case('prepared',130,81500))[0]
            self.assertGreater(lost['expired'],0)
            self.assertEqual((lost['switches'],lost['fix60'],lost['ul_us']),(0,0,0))

    def test_public_scan_is_separate_from_access(self):
        cold = v.public_trial(130,81500,200)
        fast = v.public_trial(130,81500,5)
        self.assertEqual(cold['moves'],fast['moves'])
        self.assertEqual(cold['held_us_h'],3600000)
        self.assertEqual(fast['held_us_h'],72000000)
        self.assertLess(cold['in_overlap'],fast['in_overlap'])
        self.assertLess(fast['in_overlap'],fast['heard'])



    def test_forward_only_cannot_claim_a_switch(self):
        with patch.object(v.old,'DRIVE',60):
            row = v.run(v.Case('forward9',130,81500))[0]
            self.assertGreater(row['fix60'],0)
            self.assertEqual(row['activation_us']+row['switches'],0)

    def test_no_shortcut_in_ordinary_study(self):
        import loracell_ordinary_drive as standard
        sf = standard.sf

        class Stop(Exception):
            pass

        def inspect(job):
            self.assertEqual(job,(30,'fixed',81504))
            self.assertFalse(sf.rp.POLICIES['rotate'].fast)
            self.assertTrue(sf.rp.POLICIES['rotate'].strict)
            self.assertIs(sf.a.Region.contact_step,sf.a.replay.CONTACT)
            raise Stop
        with patch.object(sf,'simulate',inspect), self.assertRaises(Stop):
            standard.run((81504,300))
        self.assertTrue(sf.rp.POLICIES['rotate'].fast)
        self.assertFalse(standard.passes(dict(weak_proved=0,weak=0),'weak_confirmed'))
        self.assertTrue(standard.passes(dict(weak_proved=99,weak=100),'weak_confirmed'))


if __name__=='__main__':
    unittest.main()
