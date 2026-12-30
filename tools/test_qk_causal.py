"""Offline QK experiments. MIT, Jonathan Yantis."""
from collections import Counter
import random
from types import SimpleNamespace
import unittest

import qk_causal as q
import qk_chat_channel as channel


class CausalTests(unittest.TestCase):
    def test_message_only(self):
        for work in q.CHAT:
            m = q.conv.scenario('dense','double',1710,simulation=q.Causal)
            m.setup_dialogues(work,'tilt',6,900)
            self.assertEqual(len(m.clients),1296)
            self.assertEqual(len(m.always),1296 if work=='awake' else 0)
            initial = {p for batch in m.traffic.values() for p in batch}
            self.assertEqual(initial,{g[0] for g in m.groups})
            self.assertTrue(all(p.topic=='local' for p in initial))
            m.stop = m.first+30
            m.run().summary()
            self.assertEqual(m.stats['samples'],0)
            self.assertEqual(m.stats['regional_wanted'],0)
            self.assertGreater(m.stats['local_posts'],0)
            activated = [(p,r,gap) for p,(r,gap) in m.replies.items() if r in m.generated]
            self.assertTrue(activated)
            for p,r,gap in activated:
                self.assertEqual(r.born,m.done[p.serial]+gap)
                self.assertEqual(r.expires,r.born+q.HOUR)
            self.assertEqual(len(m.generated),len(m.posts))
            q.audit(m)

    def test_stalled_replies_count_against_six(self):
        group = [q.b.Post(q.START+i*6*q.b.SECOND,i%2,'local',{0:(1-i%2,)},i+1,q.START+q.HOUR)
                 for i in range(6)]
        m = SimpleNamespace(groups=[group],home=[0,0],cells=[{'role':'SR'}],
                            generated=set(group[:2]),done={1:q.START+q.b.SECOND},
                            replies={group[0]:(group[1],5*q.b.SECOND)})
        c = q.score(m)['SR local']
        self.assertEqual((c['planned'],c['sent'],c['in10'],c['all60'],c['complete']),(6,2,1,0,0))

    def test_windows_respect_age_and_link_class(self):
        m = object.__new__(q.Causal)
        m.home,m.hist,m.depth = [0],[[4,4,4,4]],[4]
        m.tick = 10
        m.frame = dict(sr_wave_us=[1500000,5000000,8700000])
        m.source = [[SimpleNamespace(born=93*q.b.SECOND)]]
        m.rnd = random.Random(1)
        self.assertEqual({m.pick(0,0,'tilt') for _ in range(30)},{0})
        m.source[0][0].born = 100*q.b.SECOND
        self.assertEqual({m.pick(0,1,'tilt') for _ in range(30)},{1,2})
        m.hist = [[5,5,0,0]]
        m.depth = [2]
        m.policy_name,m.fail,m.contend = 'tilt',[0],random.Random(3)
        m.radio = SimpleNamespace(estimate=[2])
        m.defer,m.window_tx = {},Counter()
        plan = SimpleNamespace(edge=3)
        choose = lambda: m.open_position(plan,0,{},0,list(range(6)))
        self.assertTrue(all(choose()<3 for _ in range(100)))
        m.radio.estimate = [10]
        self.assertTrue(.65<sum(choose()>=3 for _ in range(1000))/1000<.75)
        m.fail = [2]
        self.assertTrue(all(choose()<3 for _ in range(100)))


class ChannelTests(unittest.TestCase):
    def test_airtime(self):
        for size,ms in ((38,53.376),(6,30.336),(22,40.576)):
            self.assertAlmostEqual(1000*channel.airtime(250,size),ms)
            self.assertEqual(channel.airtime(62.5,size),4*channel.airtime(250,size))

    def test_no_overlap_clear_channel(self):
        for legs in (1,2):
            r = channel.summary(900,[1710],'62.5/38',legs,1.,1.,3)
            self.assertEqual(r['collision_pct'],0)
            self.assertEqual(r['acked'],r['planned'])
            self.assertEqual(r['complete_pct'],100)
            self.assertEqual(r['relay_tx_s_h']>0,legs==2)

    def test_retries_and_collisions(self):
        base = channel.summary(900,[1710],'62.5/38',2,0.,.98,3)
        self.assertGreater(base['collision_pct'],0)
        self.assertLess(base['acked'],base['delivered'])
        self.assertLess(base['complete_pct'],base['in60_pct'])
        self.assertEqual(base,channel.summary(900,[1710],'62.5/38',2,0.,.98,3))


if __name__=='__main__':
    unittest.main()
