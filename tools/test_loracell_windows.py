# MIT
"""Small independent checks for the experimental service calendar."""
import unittest
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock
from loracell_windows_report import percentile
import loracell_windows as w
import loracell_windows_run as driver
from loracell_window_tak import fresh_time, Packet, Crews


class Profiles(unittest.TestCase):
    def test_turns_per_thirty_seconds(self):
        for mode,n in [('5',6),('10',3),('30',2),('30-single',1)]:
            slots=Counter(w.booked(mode,k,i,j) for k in range(3) for i in (0,1) for j in (0,1))
            self.assertEqual((slots[0],slots[1]),(n,n))
        self.assertEqual(w.booked('30',0,1,0),0)
        self.assertIsNone(w.booked('30',2,0,0))

    def test_reserved_path(self):
        q=w.Queue(lambda p:p=='priority')
        c=Counter()
        q.only_priority=True
        q.put((0,0,5*w.S,(0,),'normal'),c)
        self.assertIsNone(w.next_packet(q,0,0,c))
        q.put((0,0,5*w.S,(0,),'priority'),c)
        packet=w.next_packet(q,0,0,c)
        self.assertEqual([item[-1] for item in packet.items],['priority'])
        self.assertEqual(q.n,1)
        q.only_priority=False
        self.assertEqual(w.next_packet(q,1,1,c).items[0][-1],'normal')

    def test_fresh_intervals(self):
        start=w.START
        rows=[(start-1,start-2*w.S),(start+4*w.S,start+3*w.S),
              (start+6*w.S,start),(w.END-w.S,w.END-w.S)]
        self.assertEqual(fresh_time(rows,10),14*w.S)
        self.assertEqual(fresh_time([],120),0)

    def test_no_credit_for_hub_delivery_or_lost_return(self):
        m=SimpleNamespace(first=17*360,stop=21*360,a=SimpleNamespace(seed=2),
                          talkers={8:range(6),12:range(6,12)},profile='5',
                          router=Mock(),tx=Mock(),receives=Mock(return_value=False),
                          guard=30000,stats=Counter())
        crew=Crews(m,(8,12),0,0)
        p=Packet(8,0,w.START,False)
        crew.arrive(0,w.START+w.S,p)
        self.assertIn(p,crew.desk)
        self.assertFalse(crew.returned)
        crew.arrive(8,w.START+2*w.S,p)
        crew.broadcast(8,w.START+3*w.S,256864)
        self.assertFalse(crew.returned)
        m.receives=lambda u:u==0
        m.down=Mock(random=lambda:1)
        m.radio=Mock(pass_rf=lambda *args:True)
        m.a.dl_loss=.1
        crew.arrive(8,w.START+4*w.S,p)
        crew.broadcast(8,w.START+5*w.S,256864)
        self.assertEqual(crew.returned[p],w.START+5*w.S+w.t.tr.rf(8,64))

    def test_latency_counts_missing_work(self):
        self.assertIsNone(percentile({100:94},100,95))
        self.assertEqual(percentile({100:94,300:1},100,95),30.0)

    def test_reject_mismatched_offers(self):
        row=dict.fromkeys(driver.KEYS,'same')
        row.update(workload='light',graph='ring',seed=1,profile='5',counts=Counter(slots=23040))
        with self.assertRaises(AssertionError):
            driver.check([row,dict(row,samples_trace='changed')])


if __name__=='__main__':
    unittest.main()
