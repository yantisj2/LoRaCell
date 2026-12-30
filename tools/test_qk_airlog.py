"""Accounting regressions. MIT, Jonathan Yantis."""
import unittest

import qk_airlog as a


class LedgerTests(unittest.TestCase):
    def test_sensor_and_chat_mixed_retry_is_conserved(self):
        ledger = a.Ledger()
        p = a.b.Post(0,7,'local',{0:(3,)},23,100)
        us = a.b.q.rf(7,88)
        ledger.uplink(7,7,us,[p],[0],True)
        ledger.uplink(7,7,us,[p],[5],True)
        self.assertEqual(sum(ledger.tx.values()),2*us)
        self.assertEqual(ledger.tx['uplink','sensor','retry'],0)
        self.assertEqual(ledger.tx['uplink','private','first'],ledger.tx['uplink','private','retry'])
        self.assertGreater(ledger.tx['uplink','feedback','gap'],0)

    def test_relay_status_even_empty_and_retry_only_on_same_edge(self):
        ledger = a.Ledger()
        item = (0,1,False,0,(7,200))
        ledger.relay((1,2),9,24,[])
        for edge in [(1,2),(1,2),(2,3)]:
            ledger.relay(edge,9,48,[item])
        base = a.b.q.rf(9,24)
        self.assertEqual(ledger.tx['relay','control','status'],4*base)
        self.assertEqual(ledger.tx['relay','sensor','retry'],a.b.q.rf(9,48)-base)
        self.assertEqual(sum(ledger.tx.values()),base+3*a.b.q.rf(9,48))

    def test_packed_copies_and_reservation(self):
        ledger = a.Ledger()
        d = a.b.Delivery(a.b.Post(0,1,'regional',{},5,100),0,copies=1)
        us = a.b.q.rf(8,108)
        ledger.downlink(8,us,[(1,d),(2,d)])
        self.assertEqual(ledger.tx['downlink','group','planned'],us//2)
        self.assertEqual(ledger.tx['downlink','group','repair'],us//2)
        self.assertAlmostEqual(sum(a.reserved(a.c.CASES['double']).values()),10.,places=5)


if __name__=='__main__':
    unittest.main()
