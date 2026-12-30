"""Mixed standby scheduler checks. MIT, Jonathan Yantis."""
from collections import Counter
import unittest

import qk_standby as q
from qk_standby import b,conv


def fixture(timer=90):
    return conv.scenario('dense','double',1710,simulation=q.Standby).start(timer,6)


class Timers(unittest.TestCase):
    def test_margin_sensitivity_uses_estimate(self):
        m = fixture(-5)
        m.tick = m.first
        u,v = sorted(m.clients)[:2]
        m.radio.estimate[u] = 9.9
        m.radio.estimate[v] = 10.
        m.activate(u,v)
        m.activate(v,u)
        self.assertEqual(m.until[u],m.tick+18)
        self.assertEqual(m.until[v],m.tick+9)

    def test_no_unsignalled_same_beat_promotion(self):
        m = fixture()
        m.tick = m.first
        m.heard = [False]*m.n
        m.prepare(0)
        u,peer = sorted(m.clients-m.check)[:2]
        t = m.tick*b.BEAT
        p = b.Post(t+1,u,'local',{m.home[peer]:(peer,)},1,t+b.EPOCH)
        m.arrive(p)
        self.assertFalse(m.hears(u))
        self.assertFalse(m.ready(u))
        self.assertEqual(m.until[u],m.tick+9)
        m.activate(u,peer,known=True)
        self.assertTrue(m.ready(u))
        m.tick += 9
        m.prepare(9)
        self.assertIn(u,m.listen)
        self.assertTrue(m.ready(u))
        m.tick += 1
        m.prepare(10)
        self.assertNotIn(u,m.listen)
        self.assertFalse(m.ready(u))
        self.assertEqual(m.a.lease,4)
        self.assertEqual(m.policy,'quiet')
        self.assertEqual(m.period,6)

    def test_extension_requires_reverse_activity_with_same_peer(self):
        m = fixture(-4)
        u,v,w = sorted(m.clients)[:3]
        m.tick = m.first
        m.activate(u,v,received=True)
        self.assertFalse(m.ready(u))
        m.tick += 2
        m.activate(u,w,known=True)
        self.assertEqual(m.confirmed[u],m.tick+9)
        m.activate(u,v,known=True)
        self.assertEqual(m.confirmed[u],m.tick+18)
        m.tick += 1
        m.activate(u,w,known=True)
        self.assertEqual(m.confirmed[u],m.tick+17)
        m.tick += 20
        m.activate(u,v,known=True)
        self.assertEqual(m.confirmed[u],m.tick+9)

    def test_pages_only_use_due_appointments(self):
        m = fixture()
        m.tick = m.first
        i = m.sites['SR'][0]
        users = [u for u in m.users[i] if u in m.clients]
        a,c = [u for u in users if m.phase[u]==0][:2]
        late = next(u for u in users if m.phase[u]==0 and m.bucket[u] not in (m.bucket[a],m.bucket[c]))
        other = next(u for u in users if m.phase[u]!=0)
        for serial,u in enumerate([a,c,late,other]):
            t = m.tick*b.BEAT
            p = b.Post(t-5,users[-1],'local',{i:(u,)},serial,t+b.EPOCH)
            m.enqueue_dl(b.Delivery(p,i),t+int(u==late),0)
        m.pages()
        self.assertTrue({a,c}<=m.paged)
        self.assertNotIn(late,m.paged)
        self.assertNotIn(other,m.paged)
        self.assertEqual(m.stats['mask_beats'],1)
        self.assertFalse(m.confirmed)
        m.mode = 'single'
        m.pages()
        self.assertEqual(len(m.paged),1)
        self.assertEqual(m.stats['unselected'],1)


class Mixed(unittest.TestCase):
    def test_both_directions_and_fixed_offer_counts(self):
        m = fixture()
        n = sum(m.venue_offer(p) for batch in m.traffic.values() for p in batch)
        q.exchanges(m,True)
        self.assertEqual(len(m.dialogue),n)
        self.assertEqual(len(m.opener),(n+5)//6)
        sources = Counter(m.home[p.sender] for p in m.dialogue)
        self.assertEqual(len(sources),2)
        self.assertLessEqual(abs(max(sources.values())-min(sources.values())),1)
        self.assertTrue(all(m.venue_offer(p) and p.sender in m.clients and
                            m.home[p.sender] not in p.targets for p in m.dialogue))

    def test_mixed_service_and_unchanged_continuous_control(self):
        def short_run(cls,timer):
            m = conv.scenario('wide','double',1710,simulation=cls)
            if timer is None:
                m.setup('focused',3)
            else:
                m.start(timer,3)
            m.first = 18*360
            m.stop = m.first+110
            return m.run().summary()
        control = short_run(q.s.Slots,None)
        awake = short_run(q.Standby,-1)
        self.assertEqual(control.lat,awake.lat)
        self.assertEqual(control.stats,awake.stats)
        mixed = short_run(q.Standby,90)
        self.assertEqual(mixed.stats['samples'],control.stats['samples'])
        self.assertEqual(mixed.stats['regional_wanted'],control.stats['regional_wanted'])
        self.assertEqual(mixed.stats['accepted'],mixed.stats['confirmed']+mixed.stats['pending_ack'])
        self.assertGreater(mixed.stats['mask_beats'],0)
        self.assertGreater(mixed.stats['audited'],0)
        self.assertEqual(mixed.waits,control.waits)
        self.assertLess(mixed.meter['rx'],awake.meter['rx'])


if __name__=='__main__':
    unittest.main()
