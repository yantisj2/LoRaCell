"""Offline scheduling and mobility regression checks. MIT, Jonathan Yantis."""
import unittest
from unittest.mock import patch
import qk_reply as q
import qk_roam_policy as roam


class Frame(unittest.TestCase):
    def test_all_phases(self):
        for name,plan in q.PLANS.items():
            if not plan.borrow:
                continue
            for phase,old in enumerate(q.packed.shapes()):
                for sensor in (True,False):
                    events,f=q.shape(phase,q.replace(plan,borrow=False) if sensor else plan,old)
                    self.assertLessEqual(f['close_us'],old[1]['close_us'])
                    self.assertEqual(len(f['parcel_bytes']),8)
                    self.assertEqual(list(f['parcel_bytes'].values()),list(old[1]['parcel_bytes'].values()))
                    self.assertEqual(len(f['sr_wave_us']),3)
                    self.assertEqual(bool(f['credit']),not sensor and phase in q.b.ROWS)
                    self.assertEqual(sum(n for k,r,_,n,_ in events if r=='SR' and k in ('S','P')),
                                     0 if f['credit'] else 8)
                    for w in f['reply_windows']:
                        self.assertTrue(all(z>30000 for z in w.lengths))
                        if not w.pipeline:
                            self.assertTrue(w.short)

    def test_grant_and_ack(self):
        for n in range(33):
            size,kept=q.grant('SR',[12]*4,n,True)
            self.assertLessEqual(size,152)
            self.assertGreaterEqual(kept,1)
        self.assertEqual(q.ACK_TURN,q.b.q.rf(7,100)+90000)
        self.assertEqual(q.grant('MR',[3]*4,2,True),q.qk_policy.grant_size('MR',[3]*4,2,True))

    def test_mixed_and_private(self):
        for w,tag in [('busy','short'),('awake','protect')]:
            m=q.conv.scenario('dense','double',1710,simulation=q.Reply).setup_case(w,tag,1800,6)
            m.stop=m.first+42
            with patch.object(q.packed,'grant_size',q.grant):
                m.run().summary()
            q.base.audit(m)
            self.assertEqual(m.stats['samples']>0,w=='busy')
            self.assertGreater(m.log['credit_us'],0)
            self.assertEqual(m.log['maps']>0,w=='awake')
            self.assertEqual(m.log['retry_tx']>0,w=='awake')
            self.assertEqual(len(m.done),len(m.lat['local'])+len(m.lat['routed']))


class Roam(unittest.TestCase):
    def test_preference_and_hysteresis(self):
        self.assertTrue(roam.desire('ticket',False,12,10))
        self.assertFalse(roam.desire('ticket',False,8,7))
        self.assertFalse(roam.desire('ticket',True,12,7))
        self.assertTrue(roam.desire('ticket',True,12,4))

    def test_full_and_held(self):
        c,waits=roam.branch('crowd','ticket',1710,1,cap=96)
        self.assertEqual(c['entries'],0)
        self.assertFalse(waits)
        self.assertGreater(c['waits'],0)
        for case in ('hot','outage'):
            c,waits=roam.branch(case,'ticket',1710,0)
            self.assertEqual(c['by120'],0)
            self.assertEqual(len(waits),c['entries'])
            self.assertLessEqual(c['peak'],112)

    def test_path_and_churn(self):
        for mode in ('ip','ble'):
            c,waits=roam.branch('staggered','ticket',1710,0,mode)
            self.assertEqual(c['trunk_us']>0,mode=='ble')
            self.assertTrue(waits)
            self.assertEqual(c['moves'],c['cutover_beats'])
            self.assertLessEqual(c['offload'],c['opportunity'])
            self.assertEqual(c['offload'],c['MR_offload']+c['LR_offload'])
        self.assertEqual(roam.branch('crowd','queue',1710,3)[0]['collisions'],0)


if __name__=='__main__':
    unittest.main()
