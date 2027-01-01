# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import Counter
import contextlib
import io
import unittest
from unittest.mock import patch

import loracell_waves as w
import simulate


def sample(mode,graph):
    run=w.shared.run_model
    with patch.object(w.shared,'run_model',lambda *a:run(*a,beats=19)), \
            patch.object(w,'MEASURE',lambda m:dict(model=m,hear10=0)):
        return w.trial((mode,graph,'eighth',24,'spare',61305,'spread'))['model']


class Waves(unittest.TestCase):
    def test_full_cycle(self):
        # This calls the real compiler and endpoint validator on all frame types.
        for graph in ('line','star','ring'):
            model=sample('late',graph)
            self.assertEqual(model.test.boards,28)
            self.assertGreaterEqual(len(model.compiled),4)
            for events,pos in model.compiled.values():
                turns=[(at,r) for k,r,at,n,width in events if k=='R' and r[0] in (7,9)]
                self.assertEqual(sum(r[0]==9 for _,r in turns),18)
                final=max(at for (kind,role,at,_,_) in events if (kind,role)==('F','MR'))
                self.assertGreaterEqual(final,9420000)
                self.assertEqual(pos['MR',final],2)
                for site in range(4,24):
                    hops=[(at,up) for at,(sf,batch) in turns if sf==7
                          for edge,up,*_ in batch if model.router.edges[edge][0]==site]
                    self.assertEqual(Counter(up for at,up in hops),
                                     {True:3,False:3} if site<8 else {True:2,False:2})
                    if site>=8:
                        self.assertEqual([up for at,up in hops],[True,False]*2)
                        for a,b in (hops[:2],hops[2:]):
                            self.assertEqual(sum(a[0]<at<b[0] and sf==9
                                                 for at,(sf,_) in turns),6)

    def test_direction_control_and_parallelism(self):
        def schedule(mode):
            m=sample(mode,'ring')
            return [(at,e,lo,hi,up) for k,r,at,n,width in m.events if k=='R' and r[0]==7
                    for e,up,lo,hi,_ in r[1]]
        forward=schedule('dual')
        self.assertEqual(schedule('reverse'),[(*row,not up) for *row,up in forward])
        split=schedule('split')
        self.assertEqual(max(Counter(row[0] for row in split).values()),4)
        self.assertEqual(max(Counter(row[0] for row in forward).values()),8)
        self.assertEqual(len(split),16*2+4*6)
        self.assertEqual(len(forward),16*4+4*6)

    def test_bad_cli(self):
        for args in ('--modes dual dual','--workers 0','--members 104 --placement pairs'):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                simulate.main(['waves','unused.csv',*args.split()])


if __name__=='__main__':
    unittest.main()
