# Copyright (c) 2026 Jonathan Yantis. MIT.
import unittest
from collections import Counter
from loracell_pure import PLANS, layout, job, rollup, B, S, base


class GatewayBackbone(unittest.TestCase):
    def test_half_duplex(self):
        for n in (2,3,4):
            for plan in PLANS:
                boards,slots=layout(n,plan)
                end,air=Counter(),Counter()
                directions=Counter()
                for at,x,y,extra,size in slots:
                    directions[x,y]+=1
                    for k in (x,y):
                        key=k,extra
                        self.assertGreaterEqual(at,end[key])
                        end[key]=at+base.rf(9,size)+base.GUARD
                        self.assertLessEqual(end[key],B)
                    air[x,extra]+=base.rf(9,size)
                self.assertEqual(len(end),boards)
                self.assertTrue(all(v==directions[y,x] for (x,y),v in directions.items()))
                self.assertTrue(all(v*360<=1800*S for v in air.values()))

    def test_hub_expansion(self):
        for plan,boards,pairs in [('wide',3,6),('splitwide',4,12),('compact',3,10),('split',4,20)]:
            n,slots=layout(3,plan)
            self.assertEqual(n,boards)
            self.assertEqual(sum(x==1 and y==2 for _,x,y,_,_ in slots),pairs)

    def test_ingress(self):
        rows=[job(('ingress',3,'us',p,2400,61305)) for p in PLANS]
        for r in rollup(rows):
            self.assertEqual(r['offered'],600)
            self.assertTrue(0<r['delivered']<=r['offered'])
            self.assertNotIn('receipts',r)
        self.assertTrue(all(r['hops']>=r['delivered'] for r in rows))

    def test_endpoints(self):
        rows=[job(('edges',2,'mediumfast',p,'normal',61305)) for p in ('parallel','splitwide')]
        for r in rollup(rows):
            self.assertTrue(0<r['confirmed']<=r['delivered']<=r['offered'])
            self.assertTrue(0<=r['ten_pct']<=r['confirmed_pct'])
        self.assertEqual(rows[0]['rf_us'],0)
        self.assertGreater(rows[-1]['rf_us'],0)


if __name__=='__main__':
    unittest.main()
