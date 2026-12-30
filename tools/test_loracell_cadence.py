"""Copyright (c) 2026 Jonathan Yantis. MIT. Busy SR tower tests."""
from collections import Counter
import unittest

import loracell_cadence as c


class VenueCadence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = c.site.Setup(4,3)
        cls.m = c.trial(cls.cfg, c.THREE, 1710, beats=110)

    def test_calendar_keeps_trunks_sensors_and_priority(self):
        m = self.m
        self.assertEqual(len(m.compiled),18)
        for beat, original in m.compiled.items():
            trunks = [e for e in original if e[0]=='R' and e[1][0]==9]
            self.assertEqual([e[2] for e in trunks], [510000,915000])
            self.assertTrue(all(len(e[1][1])==3 for e in trunks))
            sensors = [(k,n,w) for k,r,at,n,w in m.shapes[beat][0] if r=='SR' and k in 'SPF']
            for name, plan in c.PLANS.items():
                if not plan.rounds:
                    continue
                start = m.shapes[beat][1]['start_us']
                events = c.program(plan,original,start)
                self.assertEqual([e for e in events if e[0]=='R' and e[1][0]==9],trunks)
                local = [e for e in events if e not in trunks]
                self.assertEqual([(k,n,w) for k,r,at,n,w in local if k in 'SPF'],sensors)
                count = Counter(r[0] for k,r,at,n,w in local if k=='R')
                self.assertEqual(count['access'],plan.rounds)
                self.assertEqual(count['local-d'],9)
                self.assertEqual(count['return'],2 if plan.combined else 18)
                self.assertEqual(count['map'],1)
                self.assertEqual(count['rescue'],3)
                at = start
                for _,_,t,n,w in local:
                    self.assertGreaterEqual(t,at,name)
                    at = t+n*w
                self.assertLessEqual(at,9700000,name)
                self.assertTrue(all(c.tr.rf(sf,72)<=400000 for sf in plan.sf))

    def test_unique_owners_and_bounded_grants(self):
        for owners, clients in zip(self.m.owners,self.m.talkers):
            counts = Counter(u for j in range(9) for u in owners[j%3])
            self.assertEqual(counts,Counter({u:3 for u in clients}))
            for group in owners:
                margins = [self.m.radio.estimate[u] for u in group]
                self.assertEqual(margins,sorted(margins))
        self.assertEqual(c.THREE.grant('SR',[0]*4,0,True),(120,4))
        size,depth = c.THREE.grant('SR',[18]*4,0,True)
        self.assertLessEqual(size,152)
        self.assertEqual(depth,2)
        self.assertEqual(c.site.certify(4,3,1),30)

    def test_replays_pay_airtime_and_return_real_receipts(self):
        m = self.m
        self.assertGreater(m.costs['blind'],0)
        self.assertGreater(m.costs['repeat_us'],0)
        self.assertFalse(any(m.returns.values()))
        self.assertEqual(len(set(m.receipts.values())),len(m.receipts))
        self.assertGreater(m.stats['audited'],0)
        self.assertGreater(m.stats['challenges'],0)
        paths = set()
        for p,ack in m.receipts.items():
            self.assertIs(m.originals[ack],p)
            self.assertIn(ack.sender,p.heard)
            if not ack.heard:
                continue
            self.assertEqual(ack.heard,{p.sender})
            self.assertLess(m.done[p.serial],ack.born)
            self.assertLess(ack.born,m.ups[ack])
            self.assertLess(m.ups[ack],m.done[ack.serial])
            x,y = m.home[p.sender],m.home[ack.sender]
            paths.add('same' if x==y else 'wifi' if x%2==y%2 else 'bridge')
        self.assertEqual(paths,{'same','wifi','bridge'})
        self.assertFalse(set(m.group_offer) & m.receipts.keys())

    def test_missed_turns_count_against_quantiles(self):
        hist = Counter(area_n=10,decisec_8=5,decisec_11=4)
        self.assertEqual(c.quantile(hist,50),.8)
        self.assertEqual(c.quantile(hist,90),1.1)
        self.assertIsNone(c.quantile(hist,95))
