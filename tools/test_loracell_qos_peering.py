# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Small deterministic peer paths, including negative controls."""
import csv
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import loracell_qos_peering as p
from loracell_qos_peering import A, B, C, D, S, Offer, Network


class Peering(unittest.TestCase):
    def test_missing_native_ingress_still_counts(self):
        alarms = [Mock(sender=i,born=i,expires=180*S) for i in range(3)]
        m = SimpleNamespace(case=SimpleNamespace(sink='district'),
                            alarms=alarms,home=[0,1,2],authorized=[[0],[1],[2]],
                            router=SimpleNamespace(parent=[0,1,2]),issued=set(),
                            alarm_done={alarms[0]:10,alarms[1]:20},regional_done={})
        # First local, second missing a real branch, third missing at home.
        self.assertEqual([o.ready for o in p.source(m)],[10,10,None,None,None,None])

    def test_default_deny(self):
        for kind,dst in [('control',B),('alert',D),('sample',B),('guest',C)]:
            m = Network([Offer(kind,0,0,dst,1)],'backup')
            self.assertFalse(m.enqueue(A,(0,False),0))
        self.assertFalse(p.permitted('group',C,True))
        self.assertFalse(p.permitted('sample',C,True))
        self.assertTrue(p.permitted('alert',C,True))

    def test_lost_feedback_and_real_receipt(self):
        m = Network([Offer('alert',0,0,C,1)],'burst')
        self.assertTrue(m.enqueue(A,(0,False),0))
        m.turn(A,B,0,True,False)
        self.assertIn(0,m.handoff)
        self.assertFalse(m.arrival or m.proof)
        m.turn(B,C,S,True,True)
        self.assertIn(0,m.arrival)
        self.assertFalse(m.proof)
        m.turn(A,B,5*S,True,True)
        self.assertFalse(m.queue[B])
        m.turn(C,B,6*S,True,True)
        m.turn(B,A,7*S,False,True)
        self.assertFalse(m.proof)
        m.turn(B,A,12*S,True,True)
        self.assertGreater(m.proof[0],m.arrival[0])
        self.assertFalse(any(m.queue.values()))

    def test_alternate_needs_time_and_permission(self):
        for arm in ('cut','backup'):
            m = Network([Offer('urgent',p.CUT,p.CUT,B,1)],arm)
            m.enqueue(A,(0,False),p.CUT)
            m.turn(A,B,p.CUT,True,True)
            m.turn(A,D,p.CUT+25*S,True,True)
            self.assertFalse(m.arrival or m.queue[D])
            m.turn(A,D,p.CUT+30*S,True,True)
            m.turn(D,B,p.CUT+31*S,True,True)
            self.assertEqual(0 in m.arrival,arm=='backup')
            self.assertFalse(m.proof)

    def test_expiry_and_reserve(self):
        offers = [Offer(k,0,0,B,i) for k in ('resident','urgent','alert') for i in range(200)]
        m = Network(offers,'burst')
        for j,expected in enumerate((120,24,48)):
            accepted = sum(m.enqueue(A,(j*200+i,False),0) for i in range(200))
            self.assertEqual(accepted,expected)
        self.assertEqual(len(m.queue[A]),192)
        m.turn(A,B,0,True,True)
        self.assertEqual(set(m.arrival),set(range(400,404)))
        m.turn(B,A,180*S,True,True)
        self.assertFalse(m.proof)

    def test_municipal_opt_in(self):
        for policy,authorized,want in [
            (p.Municipal(),p.TURNS,False),
            (p.Municipal(True),p.TURNS,True),
            (p.Municipal(True),set(p.TURNS)-{(D,A)},False),
            (p.Municipal(True),set(p.TURNS)-{(D,B)},False)]:
            m = Network([Offer('alert',p.CUT,p.CUT,B,1)],policy=policy,cut=True,allowed=authorized)
            self.assertEqual(m.backup,want)
            m.enqueue(A,(0,False),p.CUT)
            m.turn(A,D,p.CUT+25*S,True,True)
            self.assertFalse(m.queue[D])
            m.turn(A,D,p.CUT+30*S,True,True)
            self.assertEqual(bool(m.queue[D]),want)
            self.assertEqual(bool(m.c['detour_us']),want)
        m = Network([])
        self.assertFalse(m.backup or m.cut)
        self.assertTrue(m.active_legs.isdisjoint(p.DETOUR))

    def test_priority_and_proof_both_directions(self):
        for share in (True,False):
            offers = [Offer(k,p.CUT,p.CUT,B,i) for i,k in enumerate(('alert','urgent','resident'))]
            m = Network(offers,policy=p.Municipal(True,share_spare=share),cut=True)
            for i in range(3):
                m.enqueue(A,(i,False),p.CUT)
            for t,leg in enumerate(((A,B),(A,D),(D,B),(B,D),(D,A)),31):
                m.turn(*leg,p.CUT+t*S,True,True)
            self.assertEqual(set(m.proof),{0,1,2} if share else {0,1})
            self.assertEqual(m.c['routine_detour'],4 if share else 0)
            self.assertEqual(m.c['tx_us'],m.c['detour_us'])
            self.assertEqual(m.c['lost_data'],0)
            self.assertEqual(m.c['parcels'],4)

    def test_healthy_and_restored_service(self):
        now = p.RESTORE+29*S
        m = Network([Offer('urgent',now,now,B,1)],policy=p.Municipal(True),cut=True)
        m.enqueue(A,(0,False),now)
        m.turn(A,D,now,True,True)
        m.turn(D,B,now+2*S,True,True)
        m.turn(B,A,now+3*S,True,True)
        self.assertEqual(set(m.proof),{0})
        self.assertFalse(any(m.queue.values()))
        m = Network([Offer('alert',now,now,B,1)],policy=p.Municipal(True))
        m.enqueue(A,(0,False),now)
        m.turn(A,D,now,True,True)
        m.turn(A,B,now+S,True,True)
        self.assertEqual(set(m.arrival),{0})
        self.assertEqual(m.c['detour_us'],0)

    def test_single_queue_with_bounded_reserves(self):
        import ctypes
        import loracell_r2 as r2
        self.assertEqual((len(r2.Queue().records),ctypes.sizeof(r2.Queue)),(p.QUEUE_SIZE,18456))
        for invalid in [dict(share_spare=True),dict(alert_slots=-1),dict(urgent_slots=160),
                        dict(backup='false'),dict(alert_slots=0)]:
            with self.assertRaises(ValueError):
                p.Municipal(**invalid)
        offers = [Offer(k,0,0,B,i) for k in ('resident','urgent','alert') for i in range(200)]
        for enabled in (False,True):
            m = Network(offers,policy=p.Municipal(enabled))
            for j,expected in enumerate((136,24,32)):
                accepted = sum(m.enqueue(A,(j*200+i,False),0) for i in range(200))
                self.assertEqual(accepted,expected)
            self.assertEqual(m.c['queue_peak'],p.QUEUE_SIZE)
            self.assertEqual(len(m.queue[A]),p.QUEUE_SIZE)

    def test_archived_pairing(self):
        path = Path(__file__).resolve().parents[1]/'docs/capacity/qos-peering.csv'
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
        controls = [r for r in rows if r['shed_repeats']=='0']
        default = [r for r in rows if r['shed_repeats']=='1']
        self.assertEqual(len(controls),len(p.MIX)*len(p.SEEDS)*len(p.ARMS))
        self.assertEqual(len(default),3*len(p.SEEDS))
        self.assertEqual(len(rows),len(controls)+len(default))
        for mix in p.MIX:
            for seed in p.SEEDS:
                group = [r for r in rows if r['mix']==mix and int(r['seed'])==seed]
                base = [r for r in group if r['shed_repeats']=='0']
                self.assertEqual({r['arm'] for r in base},set(p.ARMS))
                fresh = [r['arm'] for r in group if r['shed_repeats']=='1']
                self.assertEqual(fresh,[] if mix=='placed' else ['share'])
                self.assertEqual(len({(r['peer_trace'],r['trace']) for r in base}),1)
                self.assertEqual(len({r['trace'] for r in group}),1)
                for row in group:
                    n = lambda k: int(row[k])
                    self.assertEqual(n('alert_n'),2*n('native_alarm_n'))
                    self.assertLessEqual(n('alert_ready'),2*n('native_alarm180'))
                    self.assertLessEqual(n('transit_180'),n('handoff_180'))
                    self.assertEqual(n('alert_180'),n('direct_180')+n('transit_180'))
                    self.assertLessEqual(n('alert_180'),n('alert_ready')-n('alert_refused'))
                    for kind in p.REPLY:
                        self.assertLessEqual(n(kind+'_proof180'),n(kind+'_180'))
                        self.assertLessEqual(n(kind+'_proof60'),n(kind+'_proof180'))


if __name__=='__main__':
    unittest.main()
