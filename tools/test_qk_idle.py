"""Offline receiver duty and paging regressions. MIT, Jonathan Yantis."""
from collections import Counter
import random
import unittest

import qk_idle as q


class Receiver(unittest.TestCase):
    def test_windows(self):
        rows = {(r['role'],r['mode']):r for r in q.budgets()}
        for role,n in [('SR',2120),('MR',1080),('LR',1080)]:
            self.assertEqual(rows[role,'scan']['down_per_h'],n)
            self.assertEqual(rows[role,'grants']['qk_s_h'],17.024)
            for period in q.CYCLES:
                r = rows[role,'page'+str(period*10)]
                self.assertEqual(r['tx_per_h'],0)
                self.assertEqual(r['down_per_h'],0)
                self.assertEqual(r['grants_per_h'],360//period)
                self.assertAlmostEqual(r['rx_s_h']*period,rows[role,'grants']['rx_s_h'],delta=.001)
                self.assertAlmostEqual(r['rx_search_s_h']-r['rx_s_h'],.45*r['qk_per_h'],places=4)
            self.assertEqual(rows[role,'sleep']['rx_s_h'],0)
            self.assertEqual(rows[role,'sleep']['tx_s_h'],0)

    def test_no_sensor_data_no_listens_or_sends(self):
        model = q.conv.scenario('hot','double',1710,simulation=q.Sensor)
        model.setup('focused',6).monitor()
        model.stop = model.first+1  # management beat
        c = model.run().summary().report()['all']
        self.assertEqual(c['rx_us'],0)
        self.assertEqual(c['tx_n'],0)

    def test_client_accounting(self):
        model = q.conv.scenario('dense','double',1710,simulation=q.Sensor)
        model.setup('focused',6).monitor()
        model.stop = model.first+36
        c = model.run().summary().report()
        for k in ('tx_n','tx_us','rx_us','grants_n'):
            self.assertEqual(c['all'][k],sum(c[role][k] for role in q.b.ROLES))
        self.assertGreater(c['all']['tx_n'],0)
        self.assertEqual(c['all']['tx_us'],model.stats['client_us'])
        self.assertEqual(c['all']['down_n'],0)
        self.assertGreaterEqual(c['all']['grants_n'],c['all']['tx_n'])


class Paging(unittest.TestCase):
    def test_selector(self):
        self.assertEqual([q.selection_capacity(r) for r in q.b.ROLES],[151,111,111])

    def test_spread_and_no_early_send(self):
        model = q.conv.scenario('hot','double',1710)
        for period in q.CYCLES:
            phases = q.offsets(model,period,random.Random(2),True)
            for users in model.users:
                counts = Counter(phases[u] for u in users)
                sizes = [counts[t] for t in range(period)]
                self.assertLessEqual(max(sizes)-min(sizes),1)
            for first in range(180):
                offset = phases[first]
                nxt = q.rendezvous(first,offset,period)
                self.assertEqual(nxt%period,offset)
                self.assertTrue(first<=nxt<first+period)

    def test_expired_offers_stay_in_denominator(self):
        missed = 0
        for seed in (1710,1711):
            c,v = q.cold(seed,90,6,False)
            self.assertEqual(c['all']['offers'],1728)
            self.assertEqual(c['all']['copies'],sum(c[r]['copies'] for r in q.b.ROLES))
            self.assertLessEqual(c['all']['copies'],3*1728)
            self.assertLessEqual(len(v['all']),1728-c['all']['never_sent'])
            self.assertTrue(all(0<x<360*q.b.BEAT for x in v['all']))
            missed += c['all']['never_sent']
        self.assertGreater(missed,0)


if __name__=='__main__':
    unittest.main()
