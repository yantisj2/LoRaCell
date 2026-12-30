# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Address boundaries, routing policy, cached handle safety and airtime cliffs."""
from unittest import TestCase

import loracell_interregion as ir


class Regions(TestCase):
    home = ir.Domain(5,34)

    def test_names_round_trip_all_domains(self):
        self.assertEqual(ir.USER_COUNT, 4_294_836_224)
        for region in range(ir.REGIONS):
            for prefix in range(ir.memory.PREFIXES):
                target = ir.Client(ir.Domain(region,prefix), 32767)
                kind, raw = ir.encode(target,self.home)
                self.assertEqual(ir.decode(kind,raw,self.home),target)
                if kind == ir.Kind.GLOBAL:
                    self.assertEqual(int.from_bytes(raw,'big'),region<<24 | prefix<<15 | 32767)

    def test_short_numbers_keep_home_meaning(self):
        for name,full,size in (('1207','5/34/1207',2),('17/1207','5/17/1207',3),
                               ('8/17/1207','8/17/1207',4),('0/0/1','0/0/1',4)):
            target = ir.dial(name,self.home)
            self.assertEqual(str(target),full)
            self.assertEqual(len(ir.encode(target,self.home)[1]),size)
        self.assertNotEqual(ir.dial('1207',self.home),ir.dial('1207',ir.Domain(8,17)))

    def test_bad_names_and_mismatched_forms(self):
        for name in ('0','32768','0/0','512/1','256/0/1','1/2/3/4','-1','/1','1//2','1x'):
            with self.assertRaises(ValueError):
                ir.dial(name,self.home)
        for kind,raw in ((ir.Kind.GLOBAL,b'\x01\x02'),(ir.Kind.LOCAL,b'\x00'*2),
                         (ir.Kind.REGIONAL,b'\x01\x02\x03\x04'),(ir.Kind.GLOBAL,b'\xff\x00\x00\x00')):
            with self.assertRaises(ValueError):
                ir.decode(kind,raw,self.home)

    def test_aggregate_routing(self):
        options = dict(defaults=('east','west'),networks={17:('near',)},regions={8:('far',)},
                       live={'near','west','far'},allowed={'near','east','west','far'})
        def resolve(region,border=False):
            return ir.lookup(self.home,ir.Domain(region,17),border=border,**options)
        self.assertEqual(resolve(5),'near')
        self.assertEqual(resolve(8),'west')
        self.assertEqual(resolve(8,True),'far')
        self.assertIsNone(resolve(7,True))
        options['allowed']={'near','east'}
        self.assertIsNone(resolve(8))
        self.assertIsNone(resolve(8,True))
        options['networks']={}
        self.assertIsNone(resolve(5))

    def test_handoff_deny_and_cache_pressure(self):
        scope = ('uplink','A',15)
        handles = ir.Handles(scope,1)
        row = ir.Context(ir.dial('8/17/1207',self.home),7,9,30)
        key = handles.install(row,0)
        self.assertEqual(key,b'\x80\x01')
        self.assertIsNone(handles.install(row,0))
        with self.assertRaises(ValueError):
            ir.decode(ir.Kind.LOCAL,key,self.home)
        checks = dict(generation=7,policy_epoch=9,authorized=True)
        self.assertEqual(handles.resolve(scope,key,29,**checks),row.target)
        for change in (dict(generation=8),dict(policy_epoch=10),dict(authorized=False)):
            self.assertIsNone(handles.resolve(scope,key,1,**(checks|change)))
        self.assertIsNone(handles.resolve(scope,key,30,**checks))
        self.assertIsNone(handles.resolve(('downlink','A',15),key,1,**checks))
        new = ir.Context(ir.dial('17/1207',self.home),7,9,40)
        self.assertNotEqual(handles.install(new,30),key)
        self.assertIsNone(handles.resolve(scope,key,30,**checks))
        handles.next_id=ir.HANDLE
        self.assertIsNone(handles.install(ir.Context(new.target,8,9,60),41))

    def test_bit_budget(self):
        self.assertEqual(ir.layout(8,9,15),(4,256,512,32767))
        self.assertEqual(ir.layout(8,9,12),(4,256,512,4095))
        self.assertEqual(ir.layout(8,9,7),(3,256,512,127))
        self.assertIsNone(ir.parcel(50,48,48,48))
        self.assertEqual(ir.parcel(50,46,48,48),ir.parcel(48,48,48,48))
        self.assertEqual(ir.parcel(47,47,47,47),(212,319744))

    def test_memory_and_packing(self):
        self.assertEqual((ir.overhead(),ir.overhead(True)),(4112,24496))
        self.assertEqual([ir.rf(8,n) for n in (48,49,50)],[52352]*3)
        self.assertEqual(ir.rf(10,50)-ir.rf(10,49),12288)
        self.assertEqual([(216-24)//n for n in (48,49,50)],[4,3,3])
