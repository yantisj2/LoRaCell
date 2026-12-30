"""Copyright (c) 2026 Jonathan Yantis. MIT. Local IP and hop plan tests."""
import unittest
from unittest.mock import patch

import loracell_site as s


class TwoVenues(unittest.TestCase):
    def test_channel_edges_and_rollover(self):
        self.assertEqual(s.certify(4,4,1),32)
        for t in range(33):
            access={s.channel(i,t) for i in range(8)}
            across={s.channel(i,t,True) for i in range(8)}
            backhaul={s.channel(i,t,trunk=True) for i in range(4)}
            next_used={s.channel(i,t+1,flag) for i in range(8) for flag in (True,False)}
            next_used.update(s.channel(i,t+1,trunk=True) for i in range(4))
            self.assertEqual(len(access|across|backhaul),20)
            self.assertFalse((across|backhaul)&next_used)
        for i in range(8):
            self.assertEqual(len({s.channel(i,j) for j in range(32)}),32)
        with self.assertRaises(AssertionError):
            s.certify(5,1,1)

    def test_separate_access_and_bridge(self):
        cfg=s.Setup(2,1)
        with s.venue(cfg):
            run=s.active.Run('busy2','event','split',cfg.graph)
            with s.t.model(run.case()),patch.object(s.lc,'timetable',lambda _,sh,k:s.calendar(cfg,run,sh,k)):
                m=s.active.build(run,1710)
                self.assertEqual([len(users) for users in m.talkers],[48]*4)
                self.assertEqual(m.router.cost,6)
                self.assertTrue(all(c['role']=='SR' for c in m.cells))
                m.stop=m.first+72
                with patch.object(s.lc.frame.packed,'grant_size',s.active.grant):
                    m.run().summary()
                s.lc.audit(m)
                self.assertTrue(m.router.c['intra_ip'])
                self.assertTrue(m.router.c['rf_tx'])
                self.assertTrue(any(m.home[p.sender]!=m.home[q.sender] and
                                    m.home[p.sender]%2==m.home[q.sender]%2 and
                                    q.heard=={p.sender} for p,q in m.receipts.items()))
        self.assertEqual(s.mesh.CLIENT,24)
        self.assertEqual(len(s.t.PARENT),24)


if __name__=='__main__':
    unittest.main()
