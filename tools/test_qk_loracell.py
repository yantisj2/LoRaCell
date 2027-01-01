"""LoRaCell 2G / QK-TDMA offline tests. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest
from unittest.mock import patch
import loracell_regional_baseline as lc


def region(case):
    return lc.conv.scenario('dense','double',1710,simulation=lc.Region).scenario(case)


def sample(case):
    m=region(case)
    m.stop=m.first+90
    grant=lc.partial(lc.grant_with_returns,extended=True)
    with patch.object(lc.frame.packed,'grant_size',grant):
        m.run().summary()
    lc.audit(m)
    return m


class Regional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=sample(lc.Case(12,'weighted',access='expanded'))

    def test_coverage_and_cost(self):
        self.assertEqual(len(lc.study()),len(set(lc.study())))
        for plan,cost in [('shared1',24),('shared2',27),('shared4',33),
                          ('weighted',36),('dual',51),('single-star',27)]:
            hubs,parent,edges,boards=lc.layout(lc.Case(plan=plan))
            self.assertEqual(boards,cost)
            self.assertEqual(len(parent),24)
            self.assertTrue(all(h%4 in (0,1) for h in hubs))
            self.assertEqual(len(edges),23 if len(hubs)==1 else 24)
        m=self.model
        self.assertEqual(len(m.enrolled),648)
        self.assertTrue(all(m.home[u]<12 for u in m.live))
        self.assertEqual(len(m.issued),648*5)

    def test_calendar_and_rotation(self):
        shapes=self.model.shapes
        for n in (8,12,16,20,24):
            for plan in lc.PLANS:
                case=lc.Case(n,plan,access='expanded')
                hubs,parent,edges,_=lc.layout(case)
                active=Counter()
                for beat in range(36):
                    events=lc.timetable(case,shapes,beat)
                    self.assertTrue(lc.check(case,events))
                    self.assertEqual(sum(1 for k,r,*_ in events if k=='R' and r[0]=='return'),22)
                    for kind,role,*_ in events:
                        if kind=='R' and role[0]!='return':
                            for edge,up,*_ in role[1]:
                                active[edge,up]+=1
                self.assertEqual(len(active),2*len(edges))
                if plan.startswith('weighted'):
                    for e,(x,y) in enumerate(edges):
                        if x%4==3:
                            self.assertEqual(active[e,True],72)
                            self.assertEqual(active[e,False],72)

    def test_receipt_is_a_real_reverse_path(self):
        m=self.model
        self.assertGreater(len(m.receipts),100)
        self.assertTrue(any(x.topic=='routed' and ack.heard for x,ack in m.receipts.items()))
        self.assertTrue(any(x.topic=='local' and ack.heard for x,ack in m.receipts.items()))
        for p,ack in m.receipts.items():
            self.assertNotIn(ack,m.receipts)
            self.assertNotIn(p.topic,lc.b.TOPICS)
            self.assertEqual(p.heard,{ack.sender})
            self.assertGreater(ack.born,m.done[p.serial])
            if ack.heard:
                self.assertEqual(ack.heard,{p.sender})
                self.assertTrue(ack.born<m.ups[ack]<=ack.at_cell<m.done[ack.serial])
                self.assertIs(m.originals[ack],p)
        self.assertEqual(len(m.receipts),len(m.originals))

    def test_loss_keeps_traffic_local(self):
        m=sample(lc.Case(12,'weighted',loss=100,access='expanded'))
        self.assertGreater(m.router.c['retry'],0)
        self.assertEqual(m.router.c['erased'],m.router.c['rf_tx'])
        self.assertTrue(any(x.topic=='routed' and x in m.ups for x in m.posts))
        self.assertFalse(any(x.topic=='routed' and x.heard for x in m.posts))
        self.assertTrue(any(ack.heard for ack in m.originals))
        self.assertTrue(all(m.home[u] in m.router.hubs for u,t in m.landed))

    def test_multicast_and_sensor_accounting(self):
        m=self.model
        self.assertTrue(m.landed.keys()<=m.issued)
        self.assertEqual(len(m.landed),m.stats['sensor_core'])
        self.assertGreater(m.router.stage['triangle'],0)
        self.assertGreater(m.router.stage['feeder'],0)
        for p in m.group_offer:
            self.assertNotIn(p,m.receipts)
            self.assertLessEqual(p.arrived,p.targets.keys())
            self.assertTrue(all(m.home[u] in p.arrived for u in p.heard))

    def test_grant_capacity(self):
        for role,n,k,cap in [('SR',16,32,152),('MR',3,3,111),('LR',3,2,111)]:
            size,depth=lc.grant_with_returns(role,[n]*4,k,True,extended=True)
            self.assertLessEqual(size,cap)
            self.assertGreaterEqual(depth,1)
        with self.assertRaises(ValueError):
            lc.grant_with_returns('SR',[16]*4,48,True,extended=True)


if __name__=='__main__':
    unittest.main()
