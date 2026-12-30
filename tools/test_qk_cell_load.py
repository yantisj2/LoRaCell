"""Role load and delivery accounting. MIT, Jonathan Yantis."""
import argparse
from collections import Counter
import unittest

import qk_cell_load as q


class LoadTests(unittest.TestCase):
    def test_adopted_timer_and_rates(self):
        self.assertEqual(q.sb.ADAPTIVE[q.sb.SELECTED_TIMER],(9,18))
        self.assertEqual(q.vector('1500,100,40'),dict(SR=1500,MR=100,LR=40))
        for value in ('12,9','-5,0,0','1,1,5001'):
            with self.assertRaises(argparse.ArgumentTypeError):
                q.vector(value)

    def test_routes_and_fixed_offers(self):
        m = q.conv.scenario('dense','double',1710,simulation=q.Load)
        def groups():
            return Counter((p.topic,p.born,p.sender) for batch in m.traffic.values()
                           for p in batch if p.topic not in q.sb.PRIVATE)
        orig = groups()
        for pattern in ('mixed','local','scatter'):
            rates = q.vector('90,60,30')
            q.demand(m,rates,pattern)
            self.assertEqual(groups(),orig)
            src,dst,local = Counter(),Counter(),Counter()
            for tick,batch in m.traffic.items():
                for p in batch:
                    if p.topic not in q.sb.PRIVATE:
                        continue
                    self.assertEqual(tick,p.born//q.b.BEAT)
                    self.assertEqual(p.expires,p.born+q.HOUR)
                    i,j = m.home[p.sender],next(iter(p.targets))
                    self.assertNotEqual(p.sender,p.targets[j][0])
                    self.assertEqual(m.home[p.targets[j][0]],j)
                    self.assertEqual(i==j,p.topic=='local')
                    src[i] += 1
                    dst[j] += 1
                    local[i] += i==j
            self.assertEqual(src,dst)
            for i,cell in enumerate(m.cells):
                r = cell['role']
                self.assertEqual(src[i],4*rates[r])
                self.assertEqual(local[i]/src[i],1 if pattern=='local' else q.LOCAL[r])

    def test_busy_hour_and_actual_grant_accounting(self):
        m = q.conv.scenario('dense','double',1710,simulation=q.Load)
        m.load(q.vector('300,100,60'),'mixed',6)
        m.first = 18*360
        m.stop = m.first+110
        m.run().summary()
        stats = m.result()
        self.assertEqual(sum(row['air_us'] for row in m.census),
                         sum(m.stats[k+'_us'] for k in ('grant','relay','page','mgmt','down')))
        self.assertEqual(m.result(),stats)
        for key in ('served','received'):
            self.assertEqual(sum(row['counts'].get(key,0) for row in stats.values()),len(m.done))
        self.assertEqual(stats['SR']['counts'].get('transit',0),0)
        self.assertGreater(stats['LR']['counts']['transit'],0)
        self.assertEqual(m.stats['accepted'],m.stats['confirmed']+m.stats['pending_ack'])
        for role in q.ROLES:
            c = Counter(stats[role]['counts'])
            self.assertEqual(c['offers'],sum(p.topic in q.sb.PRIVATE and
                m.cells[m.home[p.sender]]['role']==role for p in m.posts))
            self.assertLessEqual(c['by10'],c['by60'])
            self.assertLessEqual(c['by60'],c['delivered'])
            self.assertLessEqual(c['delivered'],c['offers'])


if __name__=='__main__':
    unittest.main()
