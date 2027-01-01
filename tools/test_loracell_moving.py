# MIT. Schedule, queue and changing-capacity regressions for mobile service.
from collections import Counter
from types import SimpleNamespace
import unittest
from loracell_moving import Travel,field,Residual,cadence,S,START,END,STEP,FIX,HELP

class Transfers(unittest.TestCase):
    def test_crossings(self):
        for r in [1,2]:
            trip=Travel(61305,'stress',field.Schedule(r,8))
            self.assertEqual(sum(START<=b<END for b in trip.crossings),18)
            self.assertEqual(sum(START<=b<END for b in trip.exchanges),12)
            for b,changed in trip.exchanges.items():
                self.assertEqual(sorted(trip.seats[b]),list(range(6)))
                for i in changed:
                    self.assertNotEqual(trip.location(8*i+1,b),trip.location(8*i+1,b-STEP))

    def test_attachment_changes(self):
        self.assertEqual([cadence(25,n) for n in (1,2,3)],[10,15,30])
        self.assertEqual(cadence(24,2),15)
        self.assertEqual(cadence(23.9,2),30)

    def test_leader_and_message(self):
        q=Residual('adaptive',Counter())
        def make(u,kind):
            return SimpleNamespace(kind=kind,born=START,src=u,expiry=START+120*S,seq=u)
        member,lead,msg=make(3,FIX),make(9,FIX),make(17,HELP)
        for f in [member,lead,msg]:q.add(f,START)
        self.assertEqual(q.take(START,0,15),[])
        self.assertEqual(q.take(START,2,15),[msg,lead])
        self.assertEqual(q.take(START+S,3,15),[member])
        self.assertEqual(q.take(START+5*S,3,15),[msg])
        self.assertEqual(q.take(START+10*S,3,15),[])

    def test_protect_messages_and_shed_only_desk_fixes(self):
        q=Residual('guarded',Counter())
        for i in range(64):
            q.add(SimpleNamespace(src=2,kind=FIX if not i else 2,born=START,seq=i,expiry=END),START)
        self.assertEqual(len(q.q),64)
        msg=SimpleNamespace(src=17,kind=HELP,born=START,seq=65,expiry=END)
        q.add(msg,START)
        self.assertEqual(q.c['evictions'],1)
        self.assertEqual(q.take(START,1,10,True),[msg])
        q=Residual('guarded',Counter())
        member=SimpleNamespace(src=3,kind=FIX,born=START,seq=0,expiry=END)
        q.add(member,START)
        self.assertEqual(q.take(START,1,10,True),[])
        q.add(member,START)
        self.assertEqual(q.take(START,1,10,False),[member])
