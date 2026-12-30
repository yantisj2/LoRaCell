"""QK mobility model checks. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest
from unittest.mock import patch

import qk_mobility as q


def build(case='crowd',mode='resume',path='hybrid',cap=112):
    m=q.conv.scenario('dense','double',1710,simulation=q.Mobile)
    return m.experiment(case,mode,path,'resident',90,cap)


def short_run(m,length):
    m.stop=m.first+length
    with patch.object(q.frame.packed,'grant_size',q.frame.grant):
        m.run().summary()
    q.audit(m)


class Mobility(unittest.TestCase):
    def test_offer_and_sample_clocks(self):
        a=build(mode='stay')
        b=build(mode='spread')
        def signature(m):
            return [(g[0].born,g[0].sender,q.target(g[0])) for g in m.groups]
        self.assertEqual(signature(a),signature(b))
        self.assertEqual(len(a.visitor_posts),90*6*4)
        self.assertEqual(a.sampling,b.sampling)
        self.assertEqual(sum(map(len,a.sampling.values())),6*36)
        self.assertEqual(len(a.bridge.hubs),15)
        self.assertEqual(len(a.bridge.parent),9)
        self.assertEqual(len(list(q.panel())),len(set(tuple(row) for row in q.panel())))

    def test_pending_and_stale_admission(self):
        m=build(cap=97)
        m.tick=m.first
        sr,(_,group)=next(iter(m.areas.items()))
        x,y=group[:2]
        m.reserve_move(x,sr)
        tr=x.request
        m.advance(tr,'intent')
        self.assertTrue(m.full(sr))
        m.reserve_move(y,sr)
        m.advance(y.request,'intent')
        self.assertIsNone(y.request)
        m.abort(tr)
        self.assertFalse(m.full(sr))
        m.advance(tr,'return')
        self.assertIsNone(x.request)
        self.assertEqual(m.c['offer'],0)
        self.assertEqual(m.home[x.user],x.origin)

    def test_crowded_transition(self):
        m=build('crossing','resume')
        short_run(m,216)
        self.assertGreater(m.c['entries'],0)
        self.assertLessEqual(m.c['max_seats'],112)
        self.assertTrue(any(p.trigger.switched for p in m.probes))
        self.assertGreater(m.c['forwarded'],0)
        self.assertEqual(m.stats['samples'],12*len(m.enrolled))
        self.assertEqual(len(m.done),len(m.lat['local'])+len(m.lat['routed']))
        self.assertEqual(len(m.done),sum(bool(p.heard) for p in m.posts if p.topic in q.PRIVATE))
        for u,x in m.mobiles.items():
            self.assertEqual(m.users[m.home[u]][m.positions[u]],u)
            self.assertEqual(len(x.changes),x.generation)
            self.assertEqual(m.home[u],x.sr if x.generation%2 else x.origin)

    def test_bitmap_and_replay_window(self):
        m=build()
        x=next(iter(m.mobiles.values()))
        m.tick=m.first+20
        m.feedback=[{} for _ in m.cells]
        tr=q.Transfer(x.user,x.origin,x.sr,m.tick-2)
        def sent(age):
            p=q.b.Post((m.tick-age)*q.BEAT,0,'routed',{x.origin:(x.user,)},1,m.stop*q.BEAT)
            d=q.b.Delivery(p,x.origin)
            d.copies=1
            d.first_seen=p.born
            x.recent.append(d)
            return p
        acknowledged=sent(3)
        acknowledged.heard.add(x.user)
        uncertain=sent(6)
        sent(7)
        tr.confirmed.add(acknowledged)
        with patch.object(m,'redirect') as redirect:
            m.rebind(x,tr)
            redirect.assert_called_once_with(uncertain,x.origin,x.sr,m.tick*q.BEAT)
        self.assertEqual(m.c['bitmap_hit'],1)
        self.assertEqual(m.c['abandoned'],1)

    def test_totals_and_empty_denominators(self):
        rows=[dict(case='crowd',mode='stay',path='radio',load='resident',extra=0,seed=i,cap=112,pace=3,
                   counts=Counter(mobile_clients=216,overall_planned=n,overall_complete=1,peak_us=3),
                   roles={r:Counter(ul_us=q.b.SECOND,home_us=q.b.SECOND) for r in ('MR','LR','SR')})
              for i,n in enumerate((6,18))]
        r=q.aggregate(rows)
        self.assertEqual(r['overall_complete_pct'],50)
        self.assertIsNone(r['probe_done_pct'])
        self.assertIsNone(r['wait_s'])
        self.assertEqual(r['network_s_h'],1.5)
