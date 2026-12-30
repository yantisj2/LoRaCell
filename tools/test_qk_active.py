"""Offline QK-TDMA layout tests. Copyright (c) 2026 Jonathan Yantis. MIT."""
from collections import Counter
import unittest
from unittest.mock import patch

import loracell_active as a
import loracell_management as management
from loracell_active import b, fb, lc, pipe, t


def pressure(c,fast=True,medium=True):
    for _ in range(20):
        c.observe(medium,fast)
    for tick in range(30):
        if tick%2==0:
            c.window(tick,1,int(tick%6==0))


class Adaptation(unittest.TestCase):
    def test_quiet_clean_and_burst_do_not_drain(self):
        for mode in a.ADAPTIVE:
            c=a.Controller(mode)
            for i in range(6):
                for _ in range(20):
                    c.observe(True,True)
                if i%3==1:
                    c.window(0,10,0)
                    c.window(15,10,0)
                if i%3==2:
                    c.window(20,16,12)
                self.assertFalse(c.update(30*i))
                self.assertIsNone(c.pending)
            pressure(c,fast=False,medium=False)
            c.update(180)
            self.assertIsNone(c.pending)

    def test_hourly_limit_includes_reversals_and_quiet_hold(self):
        for mode,layout in zip(a.ADAPTIVE,['mixed','short']):
            c=a.Controller(mode)
            pressure(c)
            self.assertFalse(c.update(30))
            self.assertEqual((c.layout,c.pending),('range',layout))
            for _ in range(3):
                c.observe(True,True)
            self.assertTrue(c.update(36))
            for tick in range(42,390,6):
                if tick%30==0:
                    pressure(c,False,False)
                self.assertFalse(c.update(tick))
                self.assertIsNone(c.pending)
            pressure(c,False,False)
            c.update(390)
            self.assertEqual(c.pending,'range')
            for _ in range(3):
                c.observe(False,False)
            self.assertTrue(c.update(396))
            self.assertEqual(c.layout,'range')
            c.layout=layout
            for tick in range(402,1200,6):
                self.assertFalse(c.update(tick))
                self.assertIsNone(c.pending)
                self.assertEqual(c.layout,layout)

    def test_aborted_drain_also_charges_cooldown(self):
        c=a.Controller('busy3')
        pressure(c)
        c.update(30)
        self.assertEqual(c.pending,'short')
        self.assertFalse(c.update(36))
        self.assertEqual(c.layout,'range')
        pressure(c)
        c.update(60)
        self.assertIsNone(c.pending)


class Active(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run=a.Run('busy3','swing-LR')
        with t.model(run.case()),patch.object(lc,'timetable',lambda _,shapes,tick:pipe.schedule(run.sync(),shapes,tick)), \
             patch.object(lc.frame.packed,'grant_size',a.grant):
            m=a.build(run,1710)
            m.stop=m.first+108
            m.run().summary()
            lc.audit(m)
        cls.m=m

    def test_protected_calendar(self):
        for plan in ('town','split','one','reserved'):
            run=a.Run('busy2','swing-LR',plan)
            widths=Counter()
            for tick in range(90):
                base=pipe.schedule(run.sync(),self.m.shapes,tick)
                for r in b.ROLES:
                    extra=fb.overlay(base,r,fb.TRAIN[r],True,True)
                    base+=extra+t.nr.stagger(base+extra,r,fb.TRAIN[r])
                start=self.m.shapes[tick%18][1]['start_us']
                events,added=a.additions(run,sorted(base,key=lambda x:x[2]),start)
                self.assertEqual(Counter(events)-Counter(added),Counter(base))
                returns=Counter()
                down=Counter()
                for _,(kind,r,j),at,n,w in added:
                    self.assertLessEqual(at+n*w,9700000)
                    if kind=='return':
                        returns[r]+=1
                        self.assertEqual(w,a.tr.rf(lc.RETURN_SF[r],48)+a.GUARD)
                    if kind=='local-d':
                        down[r]+=2 if r=='SR' else 1
                    if kind!='local-u':
                        continue
                    widths[r,w]+=1
                    sizes=[]
                    for layout in a.LAYOUTS:
                        sf,slot,count,margin=a.subdivision(r,layout,w)
                        self.assertEqual(slot,a.tr.rf(sf,64)+30000)
                        self.assertLess(slot-30000,400000)
                        self.assertLessEqual(count*slot,w)
                        sizes.append(count)
                    self.assertEqual(sizes,[1,1,2] if w==a.WIDE else [1,2,3])
                self.assertEqual(returns,down)
                self.assertEqual(down,a.EXTRA)
            self.assertEqual(widths['SR',140000],155)
            self.assertEqual(widths['SR',a.WIDE],15)
            self.assertEqual(widths['MR',2*a.WIDE],180)
            self.assertEqual(widths['LR',300000],180)

    def test_tower_receipts_and_sampling(self):
        m=self.m
        self.assertEqual(len(m.issued),6*len(m.enrolled))
        self.assertEqual(len(m.receipts),len(m.originals))
        self.assertTrue(m.air_extra['new_ul_hit'])
        self.assertTrue(m.air_extra['new_ul_collision'])
        self.assertTrue(m.air_extra['new_dl'])
        self.assertFalse(set(m.receipts)&m.alarms)
        self.assertEqual([c['role'] for c in m.cells[4:8]],['LR']*4)
        local=0
        for p,q in m.receipts.items():
            self.assertIs(m.originals[q],p)
            if p.topic=='local' and q.heard:
                self.assertEqual(q.heard,{p.sender})
                self.assertTrue(p.born<m.ups[p]<=p.at_cell<m.done[p.serial]<m.done[q.serial])
                local+=1
        self.assertGreater(local,0)

    def test_schedule_budget(self):
        for r in b.ROLES:
            for winners in range(9):
                size,depth=a.grant(r,[3,3,3,3],winners,True)
                self.assertLessEqual(size,152 if r=='SR' else 111)
                self.assertTrue(0<=depth<=4)


class Management(unittest.TestCase):
    def test_passive_accounting(self):
        build=a.build
        def short(run,seed):
            m=build(run,seed)
            m.stop=m.first+108
            return m
        with patch.object(a,'build',short):
            rows=management.measure((a.Run('busy2'),1710,None))
        c=sum(rows,Counter())
        self.assertEqual(c['eligible'],20*90)
        self.assertLessEqual(c['dense_trim0'],c['dense_trim2'])
        self.assertLessEqual(c['dense_trim2'],c['original_trim'])
        self.assertGreater(c['original_trim'],0)
        self.assertGreater(c['turns'],c['used'])
        self.assertGreater(c['return_used'],c['return_rf'])
        for name in ('status','payload'):
            self.assertTrue(0<c[name+'_minus8']<c[name+'_minus20']<c[name+'_minus28'])


if __name__=='__main__':
    unittest.main()
