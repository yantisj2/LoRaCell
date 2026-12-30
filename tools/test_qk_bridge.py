"""Offline QK regional transport and dwell tests. MIT, Jonathan Yantis."""
import unittest

import qk_bridge as qb
import qk_cell as q
import qk_delivery as dl
import qk_dwell
import qk_scale as scale


def args(options=''):
    return scale.arguments(('--mode dense --hours 2 --trials 1 --towers 12 '
                            '--retry 2 --receipts 1 --pack-proofs '+options).split())


def fixture(options):
    a = args(options)
    info = scale.regional_layout('dense',54,a)
    ledger = [dl.CellWindow(50000000,21,'rolling') for _ in range(a.towers)]
    return qb.Bridge(a,info,123), ledger, [[] for _ in ledger]


class Regional(unittest.TestCase):
    def test_paths(self):
        b,_,_ = fixture('--route nearest --ip-offset 1 --ip-every 4')
        self.assertEqual(b.hubs,{1,5,9})
        self.assertEqual(b.next[3,4],(3,2))
        self.assertEqual(b.next[2,4],(2,1))
        self.assertEqual(b.next[1,4],(5,4))
        self.assertEqual(b.next[5,3],(1,2))
        self.assertIsNone(b.next[9,1])
        self.assertEqual(b.next[4,3],(4,5))
        self.assertEqual(b.next[2,3],(2,3))
        self.assertEqual(b.next[11,0],(11,10))
        b,_,_ = fixture('--ip-sites 0,3,4,6 --route spine')
        self.assertEqual(b.parent[8],6)
        self.assertEqual(b.parent[9],8)
        self.assertEqual(b.next[9,3],(9,8))

    def test_geometry(self):
        for route in ('near','spine','nearest'):
            for sf in (7,8,9):
                for count in range(1,6):
                    b,_,_ = fixture(f'--route {route} --towers 24 --ip-every 6 '
                                    f'--access-dl {count} --trunk-sf {sf}')
                    p = b.plan
                    self.assertLessEqual(p['pairs_per_block'],p['phases'])
                    self.assertLessEqual(2*p['pairs_per_block']*p['trunk_slot_us'],
                                         p['rows_per_pair']*p['row_slack_us'])
                    self.assertEqual(p['record_bytes'],192)
                    for group in b.by_color:
                        endpoints = set()
                        for i in group:
                            pair = (i,b.parent[i])
                            self.assertTrue(all(abs(x-y)>=3 for x in pair for y in endpoints))
                            endpoints.update(pair)
        self.assertEqual(scale.simulate('rows',54,1,args())['status'],'trunk_shortfall')

    def test_no_same_row_forwarding(self):
        b,ledger,private = fixture('--towers 4 --backhaul ble --access-dl 2 --trunk-loss 0')
        b.plan['turns'] = b.plan['pairs_per_block']
        msg = scale.Message(0,0,192,True)
        b.enqueue(msg,0,3,private,0)
        for t in range(1,4):
            cost = b.begin(t,ledger,private)
            b.advance(t,ledger,cost,private)
            self.assertEqual(b.stats['hop_records'],t)
        self.assertEqual(private[3],[msg])
        self.assertEqual(msg.due,4)
        self.assertEqual(b.finish()['open'],0)

    def test_mapped_reuse_includes_repair(self):
        for route in ('near','spine','nearest'):
            b,_,_ = fixture(f'--towers 24 --ip-every 4 --route {route} --reuse mapped')
            for group in b.by_color:
                seen = set()
                for i in group:
                    ends = {i,b.primary[i]}
                    if i == b.target and b.alternate is not None:
                        ends.add(b.alternate)
                    for x in ends:
                        self.assertTrue(all(abs(x-y)>=3 for y in seen))
                    seen.update(ends)
        b,_,_ = fixture('--towers 24 --ip-every 4 --route nearest --ip-offset 1 '
                        '--access-dl 3 --reuse mapped')
        self.assertEqual(b.plan['phases'],4)
        self.assertEqual(b.plan['turns'],48)

    def test_closed_links_and_deadline(self):
        for flags in ('--ble-outage 1','--trunk-loss 1','--ble-Bps 50'):
            r = scale.simulate('dense',54,80,args('--towers 2 --ttl 5 '+flags))
            self.assertEqual(r['delivery'],0)
            self.assertEqual(r['proof'],0)
            self.assertGreater(r['counts']['bridge_expired'],0)
        b,ledger,private = fixture('--towers 2 --fault')
        b.begin(40,ledger,private)
        self.assertIn(1,b.off)
        self.assertIsNone(b.alternate)

    def test_binding_waits_for_credit(self):
        b,ledger,private = fixture('--fault')
        node = b.target
        b.begin(160,ledger,private)
        self.assertIn(node,b.off)
        ledger[node].total = 0
        b.begin(161,ledger,private)
        self.assertEqual(b.parent,b.primary)
        self.assertGreater(b.stats['missed_control'],0)
        ledger[node].total = 50000000
        b.begin(162,ledger,private)
        self.assertEqual(b.parent[node],b.alternate)
        self.assertIn(node,b.off)

    def test_rare_routes(self):
        for policy,changes in [('fixed',0),('fast',6),('stable',2)]:
            b,ledger,private = fixture(f'--fault --routing {policy} --route nearest --ip-offset 1')
            for t in range(200):
                b.begin(t,ledger,private)
            self.assertEqual(b.stats['switches'],changes)
            self.assertEqual(b.primary,b.parent)

    def test_budget_includes_both_ends(self):
        a = args('--route nearest --ip-every 4 --ip-offset 1 --access-dl 3')
        self.assertEqual(a.cell_budget_s,[1800])
        r = scale.simulate('dense',20,160,a)
        self.assertLessEqual(r['peak_s'],20)
        self.assertGreater(r['site_s_h'],r['cell_mean_s'])
        self.assertGreater(r['bridge_s_h'],0)
        self.assertEqual(r['layout']['slots'],48)
        self.assertEqual(r['layout']['bridge']['pairs_per_block'],3)
        self.assertGreaterEqual(r['busiest_site_s_h'],r['site_s_h'])
        self.assertLessEqual(r['worst_site_proof'],r['proof'])
        self.assertLess(r['counts']['mature_requested'],r['counts']['requested'])
        a.ttl = 100
        self.assertIsNone(scale.simulate('dense',20,80,a)['mature_proof'])


class Dwell(unittest.TestCase):
    def test_dwell_includes_carrier_and_bidirectional_hops(self):
        a = args('--trunk-sf 9')
        d = scale.regional_layout('dense',1800,a)['dwell']
        self.assertEqual(d['max_rf_us']['qk'],max(q.QK))
        self.assertEqual(d['max_window_us'],325888)
        self.assertGreaterEqual(d['min_reuse_gap_us'],10000000)
        a.reserve_ms = 74.112
        self.assertTrue(scale.regional_layout('dense',1800,a)['dwell']['fits'])
        a.reserve_ms += .001
        self.assertEqual(scale.simulate('dense',1800,160,a)['status'],'dwell_exceeded')

    def test_hops(self):
        s = qk_dwell.Schedule(b'one')
        self.assertEqual(set(s.block(0)),set(qk_dwell.CENTERS))
        self.assertEqual(s.slots(512),qk_dwell.Schedule(b'one').slots(512))
        self.assertNotEqual(s.slots(512),qk_dwell.Schedule(b'two').slots(512))
        r = qk_dwell.audit(2,8)
        self.assertEqual(r['opportunities'],2880)
        self.assertEqual(r['conflicts'],0)
        self.assertEqual(r['centers_used'],32)


if __name__ == '__main__':
    unittest.main()
