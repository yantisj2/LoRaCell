"""LoraCell 1G spare and priority service. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest
from unittest.mock import patch

import loracell_spare as sp
import loracell_priority as pr
from loracell_spare import b, lc, B


def scenario(mode='paired',work='busy',seed=1710,loss=5):
    a=sp.Event(work,service=mode,loss=loss)
    with patch.dict(lc.RATES,sp.RATES):
        m=lc.conv.scenario('dense','double',seed,simulation=pr.Priority).scenario(a.case())
    return m.setup_spare(a).events_setup(mode,a.episodes)


def sample(loss=5,mode='paired'):
    m=scenario(mode=mode,loss=loss)
    m.stop=m.first+96
    with patch.object(lc.frame.packed,'grant_size',pr.priority_grant):
        m.run().summary()
    lc.audit(m)
    return m


class SpareTests(unittest.TestCase):
    def test_hysteresis(self):
        self.assertFalse(sp.gate([0,0],16,False,True))
        self.assertTrue(sp.gate([2,2,2,16],16,True,True))
        self.assertFalse(sp.gate([10]*12,16,True,True))
        self.assertFalse(sp.gate([8]*12,16,False,True))
        self.assertTrue(sp.gate([7]*12,16,False,True))
        self.assertTrue(sp.gate([2]*12,3,True,True))
        self.assertFalse(sp.gate([2]*12,3,False,True))
        self.assertTrue(sp.gate([1]*12,3,False,True))

    def test_panel(self):
        panel=list(sp.study())
        self.assertEqual(len(panel),len(dict(panel)))
        self.assertTrue(all(0<n<=len(lc.SEEDS) for _,n in panel))
        self.assertEqual(sp.phase(sp.START+sp.HOUR//2),'peak')
        self.assertEqual(sp.phase(sp.START+3*sp.HOUR//2),'after')

    def test_cancel_only_on_observed_receipt_and_expiry(self):
        m=scenario()
        m.tick=m.first
        t=m.tick*B
        site=0
        x,y=m.authorized[site]
        p=b.Post(t,x,'local',{site:(y,)},1,t+10*B)
        d=b.Delivery(p,site)
        m.keep(d,t+10,43,(0,3,8))
        clone=m.books[site][p]
        self.assertFalse(m.enabled[site])
        self.assertEqual((clone.channel,clone.start),(43,m.tick))
        self.assertTrue(m.valid(clone,t+B))
        p.heard.add(y)
        self.assertTrue(m.valid(clone,t+B))
        self.assertFalse(m.valid(clone,p.expires))
        receipt=b.Post(t+B,y,'local',{site:(x,)},2,p.expires)
        m.originals[receipt]=p
        m.route(receipt,site,(site,),t+2*B)
        self.assertFalse(m.valid(clone,t+2*B))
        self.assertNotIn(p,m.books[site])
        self.assertFalse(receipt.heard)

    def test_grant_bounds(self):
        for role,n,k,cap in [('SR',16,32,152),('MR',3,3,111),('LR',3,2,111)]:
            size,depth=pr.priority_grant(role,[n]*4,k,True)
            self.assertLessEqual(size,cap)
            self.assertGreaterEqual(depth,1)
        with self.assertRaises(ValueError):
            pr.priority_grant('SR',[16]*4,64,True)

    def test_priority_parcel_and_retry(self):
        c=Counter()
        q=pr.Queue(lambda p:p.startswith('!'))
        for value in ('x','y','z','!a','!b'):
            q.put((0,pr.tr.DATA,100*B,(1,),value),c)
        p=q.next_packet(B,B,c)
        self.assertEqual([a[-1] for a in p.items],['!a','x','y'])
        self.assertLessEqual(p.size,216)
        self.assertEqual(q.n,2)
        self.assertIs(q.next_packet(3*B,3*B,c),p)
        self.assertEqual(q.n,2)
        q.custody.hear(p,4*B)
        q.custody.confirm([p.seq])
        second=q.next_packet(5*B,5*B,c)
        self.assertEqual([a[-1] for a in second.items],['!b','z'])
        self.assertEqual(q.n,0)
        q.put((5*B,pr.tr.SENSOR,6*B,(1,),'!expired'),c)
        self.assertIsNone(q.next_packet(6*B,6*B,c))
        self.assertEqual(c['sample_expired'],1)

    def test_burst_same_pairs_independent_of_policy(self):
        a=scenario('fifo')
        m=scenario('paired')
        def profile(s):
            return sorted((p.born,p.sender,p.topic,tuple(p.targets.items()))
                          for p in s.alarms|s.urgent_posts)
        self.assertEqual(profile(a),profile(m))
        self.assertEqual(len(a.alarms),4*24*8)
        self.assertEqual(len(a.urgent_posts),len(a.alarms))
        self.assertEqual(len({u for pair in a.authorized.values() for u in pair}),48)
        self.assertTrue(all(u in m.always for pair in m.authorized.values() for u in pair))
        self.assertTrue(all(p.sender in m.authorized[m.home[p.sender]]
                            for p in m.alarms|m.urgent_posts))
        placed=scenario('placed')
        self.assertTrue(all(placed.radio.estimate[u]>=6 for pair in placed.authorized.values() for u in pair))
        self.assertEqual(placed.radio.power,m.radio.power)

    def test_no_stealing_silent_receipt_positions(self):
        m=scenario()
        m.heard=[False]*m.n
        m.tick=m.first
        for i,n in enumerate(m.limits):
            m.reserved[i].update(range(n))
        m.prepare(m.tick%18)
        self.assertFalse(m.vacant)
        m.tick+=1
        m.prepare(m.tick%18)
        self.assertEqual(sum(map(len,m.vacant.values())),48)
        self.assertEqual(len({u for sites in m.vacant.values() for u in sites.values()}),48)

    def test_full_envelope_and_grant_snapshot(self):
        for sf in lc.RETURN_SF.values():
            width=pr.tr.rf(sf,48)+30000
            self.assertGreater(pr.tr.rf(sf,64)+30000,width)
            self.assertLessEqual(pr.tr.rf(sf-1,64)+30000,width)
        m=sample(mode='full')
        self.assertTrue(m.strict)
        self.assertFalse(m.held_alerts)
        self.assertGreater(m.usage['priority_hits'],0)
        self.assertEqual(len(m.issued),m.stats['samples'])
        self.assertTrue(any(p in m.receipts for p in m.urgent_posts))

    def test_economy_limits_blind_receipt_repeats(self):
        m=scenario('economy')
        m.tick=m.first
        p=min(m.urgent_posts,key=lambda v:v.born)
        i=m.home[p.sender]
        ack=b.Post(p.born+B,next(iter(p.targets.values()))[0],p.topic,
                   {i:(p.sender,)},1,p.expires)
        m.originals[ack]=p
        m.keep(b.Delivery(ack,i),m.tick*B,43,(1,4,10,22,45,90,165))
        clone=m.books[i][ack]
        self.assertEqual(tuple(clone.offsets),(10,45) if m.radio.estimate[p.sender]<6 else ())
        self.assertTrue(m.full_size and m.strict)

    def test_real_air_and_bounded_repairs(self):
        m=sample()
        self.assertGreater(m.usage['priority_hits'],0)
        self.assertGreater(m.usage['priority_repeats'],0)
        self.assertLessEqual(m.usage['max_pending'],72)
        self.assertLessEqual(m.usage['priority_repeats'],len(m.cells)*(m.stop-m.first))
        self.assertTrue(m.alarm_done)
        for p,t in m.alarm_done.items():
            self.assertTrue(p.born<m.ups[p]<=t<p.expires)
            self.assertNotIn(p,m.receipts)
        self.assertTrue(any(p in m.receipts for p in m.urgent_posts))
        self.assertEqual(m.stats['samples'],len(m.issued))
        self.assertEqual(len(m.landed),m.stats['sensor_core'])
        for p,ack in m.receipts.items():
            self.assertEqual(p.heard,{ack.sender})
            self.assertNotIn(ack,m.receipts)
            if ack.heard:
                self.assertTrue(m.done[p.serial]<m.ups[ack]<=ack.at_cell<m.done[ack.serial])

    def test_all_trunk_failures_stay_failures(self):
        m=sample(100)
        self.assertGreater(m.router.c['retry'],0)
        self.assertTrue(any(p.topic=='routed' and p in m.ups for p in m.urgent_posts))
        self.assertFalse(any(p.topic=='routed' and p.heard for p in m.urgent_posts))
        self.assertTrue(all(m.home[p.sender] in m.router.hubs for p in m.alarm_done))


if __name__=='__main__':
    unittest.main()
