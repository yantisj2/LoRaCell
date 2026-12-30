"""Mixed-range traffic and multicast invariants. MIT, Jonathan Yantis."""
import unittest

import qk_bridge as qb
import qk_profiles as p


def config(options=''):
    return p.arguments(('--copies 1 --trials 1 --hours 2 --load 0 --receipts 0 '+options).split())


def run_case(options):
    return p.simulate(config(options))


class Areas(unittest.TestCase):
    def test_geometry(self):
        for frame,us in [('balanced',7307728),('sensor',7446592)]:
            info = p.design(config('--frame '+frame))
            self.assertEqual(info['row_us'],us)
            self.assertEqual(info['dwell']['max_window_us'],356608)
            self.assertEqual(info['bridge']['parents'],{2:1,3:2})
            self.assertEqual(info['bridge']['link_sf'],{2:9,3:7})
            self.assertEqual([c['seats'] for c in info['cells']],[64,64,32,128])
            self.assertTrue(all(c['page_bytes']<=255 for c in info['cells']))
            self.assertEqual(sum(c['ul'] for c in info['cells']),448)
        with self.assertRaises(ValueError):
            p.design(config('--frame sensor --pair-lanes 12'))
        with self.assertRaises(ValueError):
            run_case('--budget 1')

    def test_routing(self):
        for edge,parents in [('branch',{2:1,3:2}),('direct',{2:1,3:1}),
                             ('lr-ip',{3:2}),('sr-ip',{2:1})]:
            a = config('--edge '+edge)
            info = p.design(a)
            b = qb.Bridge(a,info,1)
            self.assertEqual(b.parent,parents)
            if edge=='branch':
                self.assertEqual(b.next[0,3],(1,2))
                self.assertEqual(b.next[3,0],(3,2))
                self.assertEqual(b.next[2,0],(2,1))
            if edge=='sr-ip':
                self.assertIsNone(b.next[3,0])

    def test_private_counters(self):
        r = run_case('--load .25 --receipts .2 --groups')
        c = r['counts']
        self.assertLessEqual(c['proved'],c['requested'])
        self.assertEqual(c['delivered'],c['local_delivered']+c['routed_delivered'])
        self.assertAlmostEqual(r['network']['delivered_h'],4*r['mean_cell']['delivered_h'],delta=.01)
        self.assertLessEqual(r['peak_s'],1800)
        self.assertGreater(c['routed_delivered'],0)

    def test_local_pair_spare_lanes(self):
        opts = '--depth 32 --pair-rate 240'
        busy = run_case(opts+' --pair-lanes 11')
        idle = run_case(opts)
        self.assertEqual(busy['counts']['offered'],idle['counts']['offered'])
        self.assertGreater(busy['pair']['delivered_h'],5*idle['pair']['delivered_h'])
        self.assertEqual(busy['routed']['delivered_h'],0)
        self.assertEqual(busy['counts'].get('bridge_hop_records',0),0)


class Sensors(unittest.TestCase):
    def test_no_endpoint_receipts_and_no_double_count(self):
        r = run_case('--sensors 1 --period 1 --history 4 --bridge-depth 256 --groups '
                     '--frame sensor --ul-loss 0 --page-loss 0 --trunk-loss 0')
        c = r['counts']
        self.assertEqual(c['samples'],288*40)
        self.assertEqual(c['requested'],0)
        self.assertEqual(c.get('proof_custody',0),0)
        self.assertLessEqual(c['collected'],c['samples'])
        self.assertGreater(r['sensors']['core_pct'],95)
        self.assertEqual(c['core'],c['sensor_arrived'])
        self.assertEqual(c['sensor_accepted'],c['collected'])

    def test_failure_boundaries(self):
        opts = '--period 2 --sensors 1 --ul-loss 0 --page-loss 0 '
        for outage in ('--ble-outage 1','--trunk-loss 1'):
            r = run_case(opts+outage)
            self.assertEqual(r['sensors']['local_pct'],100)
            self.assertEqual(r['by_role']['MR']['sensors']['core_pct'],100)
            for role in ('LR','SR'):
                self.assertEqual(r['by_role'][role]['sensors']['core_pct'],0)
        r = run_case(opts+'--edge sr-ip --ble-outage 1')
        self.assertEqual(r['by_role']['SR']['sensors']['core_pct'],100)
        r = run_case(opts+'--export 0')
        self.assertIsNone(r['sensors']['core_pct'])
        self.assertEqual(r['sensors']['core_h'],0)
        r = run_case('--period 1 --history 4 --ul-loss 1')
        self.assertEqual(r['sensors']['collected_h'],0)


class Multicast(unittest.TestCase):
    weather = ('--groups --regional 0 --event 0 --weather-every 5 --trunk-loss 0 '
               '--page-loss 0 --group-fade 0 --dl-loss 0')

    def test_one_copy_per_edge(self):
        r = run_case(self.weather)
        c = r['counts']
        self.assertEqual(c['weather_posts'],8)
        self.assertEqual(c['weather_arrived'],4*8)
        self.assertEqual(c['bridge_group_hop_records'],2*8)
        self.assertEqual(c['weather_heard'],144*8)
        self.assertEqual(c['weather_heard'],c['weather_listeners'])

    def test_repeat_changes_center_and_selector(self):
        for site,width in enumerate((2,3,4,5)):
            for t in range(20):
                first = p.group_position(site,t,width,set(),None)
                occupied = set()
                for _ in range(12):
                    other = p.group_position(site,t,width,occupied,first)
                    self.assertIsNotNone(other)
                    self.assertNotEqual(first,other)
                self.assertEqual(len(occupied),12)

    def test_duplicate_at_edge_only(self):
        one = run_case(self.weather)
        two = run_case(self.weather+' --broadcasts 2')
        edge = run_case(self.weather+' --broadcasts 2 --repeat-on SR,LR')
        for r,ratio in ((two,2),(edge,1.5)):
            c = r['counts']
            self.assertEqual(c['weather_tx'],ratio*one['counts']['weather_tx'])
            self.assertEqual(c['weather_heard'],one['counts']['weather_heard'])
            self.assertEqual(c['bridge_trunk_us'],one['counts']['bridge_trunk_us'])
            self.assertGreater(c['weather_duplicates'],0)
            self.assertEqual(c['requested'],0)

    def test_fades_and_queue_reservation(self):
        blank = run_case(self.weather+' --group-fade 1 --broadcasts 2')
        self.assertEqual(blank['groups']['weather']['audience_pct'],0)
        self.assertEqual(blank['groups']['weather']['cell_pct'],100)
        r = run_case('--groups --period 1 --bridge-depth 16 --group-reserve 8 --broadcasts 2 '
                     '--persistence 1 --weather-every 5 --regional 0 --event 0 --trunk-loss 0')
        self.assertEqual(r['counts'].get('weather_recovered',0),0)
        self.assertGreater(r['counts']['bridge_group_overflow'],0)
        self.assertEqual(r['groups']['weather']['cell_pct'],100)


class ChangingTraffic(unittest.TestCase):
    def test_repairs_remain_local(self):
        flags = ('--groups --weather-every 0 --event 0 --regional 30 --broadcasts 2 '
                 '--group-slots 12 --persistence .5 --hours 5')
        one = run_case(flags)
        two = run_case(flags+' --chat-repairs 6 --cache 128')
        self.assertGreater(two['chat']['complete_hours_pct'],one['chat']['complete_hours_pct'])
        self.assertGreater(two['chat']['repair_h'],0)
        self.assertEqual(two['counts']['bridge_trunk_us'],one['counts']['bridge_trunk_us'])
        self.assertEqual(two['counts']['proof_custody'],0)
        clean = run_case(flags+' --chat-repairs 6 --page-loss 0 --group-fade 0 --dl-loss 0')
        self.assertEqual(clean['chat']['request_h'],0)

    def test_changing_load_and_control(self):
        opts = ('--day --period 5 --sensors 1 --groups --load .25 --broadcasts 2 '
                '--hours 24 --persistence .5 --bridge-depth 256 --group-reserve 8')
        fixed = run_case(opts)
        managed = run_case(opts+' --adaptive --flex --depth 16 --cache 128 --chat-gap 2 '
                           '--chat-repairs 7 --venue-plan')
        c = managed['counts']
        for key in ('samples','offered','regional_posts','event_posts','day_overlap_venue_offered'):
            self.assertEqual(c[key],fixed['counts'][key])
        for key in ('boost_epochs','sensor_backoffs','piggybacked','repair_tx'):
            self.assertGreater(c[key],0)
        self.assertLess(c['boost_epochs'],240)
        self.assertLessEqual(managed['layout']['row_us'],7600000)
        self.assertEqual(managed['layout']['cells'][-1]['page_bytes'],248)
        self.assertEqual(managed['layout']['cells'][-1]['slots'],112)
        self.assertGreater(managed['day']['overlap']['regional'],fixed['day']['overlap']['regional'])
        self.assertGreater(managed['day']['storm']['edge_core'],fixed['day']['storm']['edge_core'])
        self.assertLessEqual(managed['day']['overlap']['venue_15m'],managed['day']['overlap']['venue'])


if __name__=='__main__':
    unittest.main()
