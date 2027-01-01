# MIT. Small offline regression checks for the mobile pack study.
import subprocess
import tempfile
import unittest
from collections import Counter,defaultdict
from pathlib import Path
from loracell_packs import (ALL,DESK,PROFILES,Calendar,Mobility,S,START,END,CUT,BACK,
                           coverage,provision,lead,site,team,plans,client,passes,Pipe)
from lc_tak.client import FIX,POINT,CHAT

class Timing(unittest.TestCase):
    def test_calendar(self):
        for n in range(1,4):
            for k in range(1,9):
                c=Calendar(PROFILES['pulse15'],n,k)
                self.assertGreaterEqual(c.slack,259160)
                self.assertEqual(c.paths,n)
                self.assertEqual(sum(len(range(j,k,c.steps)) for j in range(c.steps)),k)
        self.assertLess(Calendar(PROFILES['serial10'],3,8).slack,0)
        self.assertGreater(Calendar(PROFILES['serial10'],2,8).slack,0)
        with self.assertRaises(AssertionError):
            Calendar(PROFILES['pulse15'],3,9)

    def test_48_pairing_and_resources(self):
        import loracell_pack48 as big
        left,right=(big.offers(width,61305) for width in (8,16))
        self.assertEqual([e._replace(dst=0) for e in left],[e._replace(dst=0) for e in right])
        self.assertEqual([e for e in left if e.kind!=POINT],[e for e in right if e.kind!=POINT])
        for width,events in [(8,left),(16,right)]:
            self.assertEqual(sum(START<=e.born<END and e.kind!=POINT for e in events),816)
            self.assertEqual(sum(START<=e.born<END and e.kind==POINT for e in events),36)
            self.assertTrue(all(e.dst==50+(e.user-1)//width for e in events if e.kind==POINT))
            c,d=(big.Schedule(n,width) for n in (1,2))
            self.assertEqual((c.paths,d.paths),(4,7))
            self.assertEqual([e for e in c.events if e[1] in ('send','recv')],
                             [e for e in d.events if e[1] in ('send','recv')])
            for cal in (c,d):
                counts=Counter(e[1] for e in cal.events)
                self.assertEqual(counts,Counter(ul=36,send=12,recv=12,grant=3*cal.lanes,dl=30*cal.lanes))
                self.assertGreater(cal.slack,0)
                self.assertEqual(cal.trunk(2*cal.per_tower,3,False)+cal.tr,cal.stop)
        self.assertEqual([big.physical(u) for u in (1,8,9,16,17,32,33,48)],[0,0,0,0,1,1,2,2])

    def test_leader_turns(self):
        from loracell_pack48 import assignment
        for sec in range(6):
            for boost in [False,True]:
                count=Counter(assignment(sec,step,j,boost) for step in range(3) for j in (3,4,5))
                self.assertEqual([count[u] for u in range(8)],[1+boost]+[1]*7)
        for step in range(3):
            self.assertEqual(sum(assignment(sec,step,3,True)==0 for sec in range(6)),4)

    def test_movement(self):
        m=Mobility(61305,'route')
        for i in range(3):
            self.assertEqual(sum(m.broken(i,t) for t in range(START,END,10*S)),6)
        self.assertNotEqual(m.coords(24,START),m.coords(24,START+100*S))
        m=Mobility(61305,'cut')
        self.assertTrue(all(m.broken(0,t) for t in range(CUT,BACK,5*S)))
        self.assertFalse(all(m.broken(1,t) for t in range(CUT,BACK,5*S)))

    def test_turns_and_time(self):
        items=plans(3,8,61305)
        self.assertEqual(sum(START<=x.born<END and x.kind!=POINT for x in items),408)
        self.assertEqual(sum(START<=x.born<END and x.after!=0 for x in items),30)
        self.assertEqual(coverage([],60),0)
        self.assertEqual(coverage([(START,START-2*S),(START+4*S,START+S)],60),61*S)
        c=Counter(dm_n=100,dm_60=95,dm_ack=99,all_time=100,all_live=99,
                  point_n=100,point60=95,points=10,point180=9)
        self.assertEqual(passes(c),(True,True,True))
        c['all_miss']=1
        c['dm_ack']-=1
        self.assertEqual(passes(c),(False,False,True))

class Native(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory()
        subprocess.run(['sh','tools/lc_tak/build.sh',cls.build.name,'packs'],check=True)
        cls.lib=client.library(Path(cls.build.name)/'companion.so')
    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        keys=provision(tuple(range(1,25)),True)
        self.devices={u:client.Client(self.lib,u,Path(self.temp.name)/str(u),keys[u],defaultdict(list))
                      for u in range(1,26)}

    def tearDown(self):
        for d in self.devices.values(): d.close()
        self.temp.cleanup()

    def test_three_groups(self):
        for u in (1,9,17,8,16,24):
            dst=ALL if u==lead(site(u)) else team(site(u))
            f=self.devices[u].submit(FIX,dst,42,START)
            for v in self.devices:
                if u==v: continue
                valid=dst==ALL or v==DESK or site(v)==site(u)
                code,xml,_=self.devices[v].accept(f,START+S)
                self.assertEqual(code,1 if valid else -1)
                if valid:client.verify(f,xml,'')

    def test_desk_return_and_bounded_points(self):
        d=self.devices[24]
        f=d.submit(CHAT,DESK,100,START,'Checking in')
        q=Pipe(Counter())
        q.add(f,START)
        packet,retry=q.pack(START,PROFILES['pulse15'])
        self.assertFalse(retry)
        self.assertEqual(packet.size,72)
        self.assertFalse(q.pack(START+S,PROFILES['pulse15'])[0])
        self.assertTrue(q.pack(START+5*S,PROFILES['pulse15'])[1])
        self.assertEqual(q.link.report(START+6*S),[])
        q.link.hear(packet,START+6*S)
        q.link.confirm(q.link.report(START+6*S))
        self.assertEqual(d.poll(START+7*S),f)
        _,_,ack=self.devices[DESK].accept(f,START+8*S)
        self.assertEqual(self.devices[23].accept(ack,START+9*S)[0],-1)
        self.assertEqual(d.accept(ack,START+9*S)[0],3)
        self.assertEqual(self.lib.lc_points(d.ptr,4),1)
        p=d.submit(POINT,28,101,START+10*S)
        for k in range(1,5):
            self.assertEqual(d.poll(START+10*k*S),p)
        self.assertIsNone(d.poll(START+50*S))

if __name__=='__main__':
    unittest.main()
