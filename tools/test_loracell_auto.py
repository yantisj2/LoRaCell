# Copyright (c) 2026 Jonathan Yantis. MIT.
import ctypes as ct
from tempfile import TemporaryDirectory
import unittest

from loracell_auto import footprint, plan, mask_check, timings, host, MODES, SHAPES


class Assignment(ct.Structure):
    _fields_=[('generation',ct.c_uint32),('node',ct.c_uint16),('parent',ct.c_uint16),
              ('mode',ct.c_uint8),('access',ct.c_uint8),('round',ct.c_uint8),('lane',ct.c_uint8)]


class State(ct.Structure):
    _fields_=[('active',Assignment),('candidate',Assignment),('state',ct.c_uint8)]


class Auto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder=TemporaryDirectory()
        cls.lib=host(cls.folder.name)
        cls.addClassCleanup(cls.folder.cleanup)

    def test_stage(self):
        lib=self.lib
        self.assertEqual(lib.lc_join_size(),ct.sizeof(State))
        state=State()
        ptr=ct.byref(state)
        good=Assignment(2,101,201,1,1,2,0)
        self.assertFalse(lib.lc_claim(ptr,101,1,0))
        self.assertFalse(lib.lc_claim(ptr,101,3,1))
        self.assertTrue(lib.lc_claim(ptr,101,1,1))
        for f,v in [('node',100),('parent',101),('mode',2),('access',24),('round',6),('lane',4)]:
            bad=Assignment.from_buffer_copy(good)
            setattr(bad,f,v)
            self.assertFalse(lib.lc_stage(ptr,ct.byref(bad),1,1,1))
        self.assertFalse(lib.lc_stage(ptr,ct.byref(good),2,1,1))
        self.assertFalse(lib.lc_stage(ptr,ct.byref(good),1,0,1))
        self.assertFalse(lib.lc_stage(ptr,ct.byref(good),1,1,0))
        self.assertTrue(lib.lc_stage(ptr,ct.byref(good),1,1,1))
        self.assertFalse(lib.lc_complete(ptr,1,1,1))
        self.assertFalse(lib.lc_complete(ptr,2,0,1))
        copy=State.from_buffer_copy(state)
        self.assertFalse(lib.lc_complete(ct.byref(copy),2,1,0))
        self.assertEqual((copy.active.node,copy.state),(0,4))
        self.assertTrue(lib.lc_complete(ptr,2,1,1))
        self.assertEqual((state.active.node,state.state),(101,3))

    def test_capacity(self):
        self.assertEqual(mask_check('us'),31)
        self.assertEqual(mask_check('mediumfast',8400),30)
        for mode,want in [('four',5),('timed',8),('slow2',16),('slow3',24)]:
            row,_=plan(self.lib,footprint('dense',24,61305),mode)
            self.assertEqual(row['admitted'],want)
        self.assertEqual(self.lib.lc_choose(255,0,0,6,1),-1)
        self.assertEqual(self.lib.lc_choose(0,0,0xffffff,6,1),-2)

    def test_links(self):
        for shape in SHAPES:
            for mode in MODES:
                row,edges=plan(self.lib,footprint(shape,32,61305),mode)
                self.assertLessEqual(row['admitted'],25)
                self.assertEqual(len({s for _,s in edges.values()}),len(edges))
                visits=set()
                for child,(parent,slot) in edges.items():
                    for node in (parent,child):
                        self.assertNotIn((node,slot//4),visits)
                        visits.add((node,slot//4))

    def test_planning(self):
        geo=footprint('towns',24,61305)
        local,_=plan(self.lib,geo,'one-hop')
        clean,edges=plan(self.lib,geo,'planned')
        self.assertGreater(local['conflicts'],0)
        self.assertEqual(clean['conflicts'],0)
        self.assertLess(timings(edges,61305,'prepared',0)['air_s'],
                        timings(edges,61305,'field',0)['air_s'])
        rows=[plan(self.lib,footprint('towns',24,i),'split')[0] for i in range(61305,61561)]
        self.assertTrue(all(r['admitted']==24 and not r['conflicts'] for r in rows))
        self.assertEqual(sum(r['slow'] for r in rows),10)


if __name__=='__main__':
    unittest.main()
