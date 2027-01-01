# MIT. Offline checks for complementary slots and queue isolation.
from collections import Counter
from types import SimpleNamespace
import unittest
from loracell_residual import room,Buffer,FAN,SHORT,schedule,w,S,FIX,CHAT,ACK
from loracell_muni_tak import Swift

class DefaultWindow(unittest.TestCase):
    def test_admission(self):
        from loracell_residual import admit
        self.assertEqual(admit([960,1100],[360,400]),'full')
        self.assertEqual(admit([959,1150],[600,720]),'leaders')
        self.assertEqual(admit([960,358],[700,720]),'closed')
        self.assertEqual(admit([960,1100],[359,720]),'closed')

    def test_overlay_length(self):
        for size in [0,52,72,96,120,144,168,192,216]:
            cap=room(size)
            self.assertGreaterEqual(cap,0)
            if cap:self.assertLessEqual((24 if not size else size+4)+48*cap,216)
            self.assertGreater((24 if not size else size+4)+48*(cap+1),216)
        self.assertEqual(room(216),0)
        self.assertEqual((room(0),room(52)),(4,3))
        self.assertLessEqual(2*SHORT,w.F)
        self.assertLessEqual(FAN,w.F)

    def test_conflict(self):
        m=SimpleNamespace(frame={'start_us':1500000,'sr_wave_us':[1550000,6550000,9187648]},tick=10,events=[])
        self.assertEqual(len(schedule(m,8)),8)
        m.events=[('D','SR',w.UP+w.F,1,1000)]
        with self.assertRaises(AssertionError):
            schedule(m,8)

    def test_eligibility_priority_and_echo(self):
        q=Buffer()
        def f(kind,seq):
            return SimpleNamespace(kind=kind,src=1,seq=seq,born=seq*S,expiry=seq*S+60*S)
        old,new,ack=f(FIX,1),f(FIX,2),f(ACK,3)
        q.add(old,S)
        q.add(new,2*S)
        q.add(ack,4*S)
        self.assertEqual(q.take(3*S,0),[])
        self.assertEqual(q.take(4*S-1,1),[new])
        self.assertEqual(q.take(4*S,4),[ack])
        self.assertEqual(q.take(8*S,4),[])
        self.assertEqual(q.take(9*S,4),[ack,new])
        self.assertEqual(q.take(10*S,4),[])
        for i in range(60):q.add(f(CHAT,i),100*S)
        self.assertEqual(q.drops,12)
        self.assertEqual(q.take(200*S,4),[])

    def test_early_retry(self):
        for topic,wants in [('alarm',True),('local',False)]:
            link=Swift()
            parcel=link.insert([(0,0,180*S,(0,),SimpleNamespace(topic=topic))],72,0)
            self.assertIsNone(link.due(5*S-1))
            self.assertEqual(link.due(5*S),parcel if wants else None)
            self.assertIs(link.due(20*S),parcel)
            link.hear(parcel,21*S)
            link.confirm(link.report(21*S))
            self.assertIsNone(link.due(22*S))
