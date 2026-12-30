# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest
from admission import adjust, Scheduler, renewal, DAY, WIDTH
from random import Random

class Channel:
    safe=False
    def __init__(self):
        self.rx=True
        self.billed=0
        self.permit=True
        self.done=[]
        self.responses=[]
    def up(self,i):return self.permit
    def burst(self,i):return False
    def partition(self,i,tick):return False
    def allowed(self,*args):return True
    def page(self,x):return self.permit
    def decode(self,x,sf,up):return up or self.rx
    def charge(self,i,cost):self.billed+=cost
    def finish(self,x):self.done.append(x.seq)
    def exchange(self,x,when,back):self.responses.append((x.seq,when,back))

class TestJoin(unittest.TestCase):
    def setUp(self):
        self.radio=Channel()
        self.s=Scheduler(self.radio,'roster',5,lambda sf,n:1000*n+41000)
    def test_window_budget(self):
        for j in range(60):self.s.add(0,j,'new',10)
        for tick in range(10,400):
            before=self.s.count['window_us']
            self.s.begin(tick)
            self.assertLessEqual(self.s.count['window_us']-before,WIDTH)
            self.assertLessEqual(self.s.count['table_peak'],8)
        self.assertGreater(self.s.count['colliders'],0)
        self.assertGreater(len(self.radio.done),0)
        self.assertEqual(len(set(self.radio.done)),len(self.radio.done))
    def test_lost_final_grant(self):
        x=self.s.add(0,0,'renew',0)
        self.radio.rx=False
        self.s.begin(0)
        self.s.begin(1)
        self.assertEqual(self.s.committed,{0})
        self.assertEqual(x.done,-1)
        self.radio.rx=True
        for tick in range(2,17):self.s.begin(tick)
        self.assertEqual(self.s.count['reissued'],1)
        self.assertEqual(self.radio.done,[0])
        self.assertEqual(self.s.committed,{0})
    def test_closed(self):
        x=self.s.add(0,0,'new',0)
        self.radio.permit=False
        for tick in range(20):self.s.begin(tick)
        self.assertEqual((x.attempts,x.done,self.radio.billed),(0,-1,0))
        self.assertFalse(self.s.committed)
    def test_fragment_age_duplicates_and_return(self):
        x=self.s.add(4,0,'new',0)
        self.s.begin(0)
        self.s.delivered((0,1,0,0),10)
        self.assertEqual(len(self.radio.responses),2)
        for part in (1,0,0):
            self.s.delivered((0,1,1,part),20)
        self.assertFalse(self.s.queue[4])
        self.s.delivered((0,2,1,2),20)   # different attempt
        self.assertFalse(self.s.queue[4])
        for _ in range(2):self.s.delivered((0,1,1,2),20)
        self.assertEqual(len(self.s.queue[4]),1)
        self.s.begin(1)
        self.assertEqual(x.step,2)
        self.assertFalse(self.s.committed)
    def test_gate_and_calendar(self):
        self.assertEqual((adjust(4,True,True),adjust(4,True,False),adjust(4,False,False)),(4,8,2))
        self.assertEqual(adjust(1024,True,False),1024)
        self.assertEqual(adjust(1,False,False),1)
        r=Random(42)
        self.assertTrue(all(24*DAY<=renewal(r)<27*DAY for _ in range(4096)))

if __name__=='__main__':unittest.main()
