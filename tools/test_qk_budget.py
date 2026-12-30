"""QK cell-only airtime and intercell delivery tests. MIT, Jonathan Yantis."""
import unittest

import qk_cell as q
import qk_delivery as dl
import qk_scale as scale
import qk_scenarios as scenarios


class Window(unittest.TestCase):
    def test_window_edges(self):
        w = dl.CellWindow(100, 21, 'rolling')
        w.commit(99)
        for _ in range(20):
            self.assertEqual(w.available(), 1)
            w.commit(0)
        self.assertEqual(w.available(), 100)
        w.commit(100)
        self.assertEqual(w.peak,100)
        self.assertEqual(dl.CellWindow(100, 21, 'even').available(), 4)

    def test_carrier_independence(self):
        frame = scenarios.FRAMES['sensor']
        page = q.rf(8,122)
        low = scenarios.capacity(frame, 21*page-1, 0)
        self.assertFalse(low['fits_study'])
        exact = scenarios.capacity(frame, 21*page, 0)
        self.assertTrue(exact['fits_study'])
        self.assertEqual(exact['mandatory_us'], 2260608)
        self.assertGreater(exact['carrier_rf_us_per_hour'], exact['mandatory_us'])
        a = scenarios.arguments(['--trials','1','--hours','2'])
        r = scenarios.simulate('sensor','sensor',a,21*page/1e6)
        self.assertEqual(r['cell_peak_s'], 21*page/1e6)
        self.assertEqual(r['downstream']['spent_us'], 0)
        self.assertGreater(r['sensor_pct'], 0)
        self.assertEqual(r['msg_pct'], 0)
        self.assertEqual(r['group_pct'], 0)

    def test_reserve_and_saturation(self):
        for policy in ('rolling', 'even'):
            a = scenarios.arguments(['--trials','1','--hours','3','--allocation',policy])
            rows = [scenarios.simulate('message','message',a,b) for b in (2,3,12,36)]
            self.assertEqual(rows[0]['status'],'page_shortfall')
            for r in rows[1:]:
                self.assertLessEqual(round(r['cell_peak_s']*1e6), r['budget']['cell_us'])
            self.assertEqual(rows[2]['downstream'],rows[3]['downstream'])
            a.reserve_ms = 10
            r = scenarios.simulate('message','message',a,3)
            self.assertEqual(r['budget']['mandatory_us'], rows[1]['budget']['mandatory_us']+210000)


class LocalTowers(unittest.TestCase):
    def test_air_and_service(self):
        a = scale.arguments(['--backhaul','ip','--trials','1','--hours','3','--retry','2','--receipts','1'])
        for mode in scale.MODES:
            r = scale.simulate(mode,8,120,a)
            s = r['counts']
            self.assertLessEqual(r['peak_s'], 8)
            self.assertLessEqual(r['layout']['phase_ms']*3,7600)
            self.assertLessEqual(r['slots_pct'],100)
            self.assertLessEqual(s['proved'],s['delivered'])
            self.assertEqual(s['offered'],s['requested'])
            self.assertEqual(scale.simulate(mode,1,120,a)['status'], 'page_shortfall')
        self.assertEqual(scale.shape('dense',3,54,0)['phase_ms'],2340)
        self.assertEqual(scale.shape('dense',3,54,0)['page_bytes'],200)

    def test_no_phantom_deliveries(self):
        for failure in ('--ul-loss','--dl-loss','--page-loss'):
            a = scale.arguments(['--backhaul','ip','--hours','2','--trials','1','--receipts','1',failure,'1'])
            x = scale.simulate('dense',54,80,a)
            self.assertEqual(x['proof'],0)
            self.assertEqual(x['delivery'],0)
        a = scale.arguments(['--backhaul','ip','--hours','2','--trials','1','--receipts','0'])
        x = scale.simulate('dense',54,80,a)
        self.assertEqual(x['proved_h'],0)
        self.assertIsNone(x['proof'])

    def test_matched_demand(self):
        a = scale.arguments(['--backhaul','ip','--hours','4','--trials','1','--receipts','1','--retry','2'])
        base = scale.simulate('five',54,400,a)
        dense = scale.simulate('dense',54,400,a)
        self.assertEqual(dense['counts']['offered'],base['counts']['offered'])
        self.assertGreater(dense['proved_h'],base['proved_h'])
        self.assertGreater(dense['counts']['combined'],0)
        self.assertGreaterEqual(dense['proof_p95_min'],9)

    def test_packed_return_path(self):
        a = scale.arguments(['--backhaul','ip','--hours','4','--trials','1','--receipts','1','--retry','2',
                             '--hot','.1','--pack-proofs'])
        dense = scale.simulate('dense',54,500,a)
        a.pack_proofs = False
        control = scale.simulate('dense',54,500,a)
        self.assertEqual(dense['counts']['requested'],control['counts']['requested'])
        self.assertGreater(dense['counts']['packed_proof_tx'],0)
        self.assertGreater(dense['proof'],control['proof'])


if __name__ == '__main__':
    unittest.main()
