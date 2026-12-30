# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Live C routing path, physical calendars and paired outage data checks."""
import io
import tempfile
import unittest
from unittest.mock import patch

import loracell_outage as study
import loracell_outage_report as report

r=study.r2


class OutageTests(unittest.TestCase):
    def test_original_calendar_is_preserved(self):
        original=study.op.shared.run_model
        schedule=study.schedule
        calendars=[]
        def compare(m,beat):
            before=list(m.events)
            after=schedule(m,beat)
            self.assertEqual([e for e in after if e in before],before)
            extra=[e for e in after if e not in before]
            self.assertEqual(len(extra),4-int(beat==9))
            homes=[]
            for k,(who,role,tag,sf),at,n,w in extra:
                self.assertEqual((k,tag,n),('R','retry',1))
                self.assertEqual(w,study.rf(sf,64)+30000)
                self.assertLessEqual(at+w,study.END_US)
                if isinstance(who,tuple):
                    homes.extend(who)
            self.assertEqual(sorted(homes),sorted(m.normal))
            calendars.append(beat)
            return after

        with tempfile.TemporaryDirectory() as d:
            path=r.build(d)
            with (patch.object(study.op.shared,'run_model',lambda *a:original(*a,beats=90)),
                  patch.object(study,'observe',lambda m,n,s:dict(model=m)),
                  patch.object(study,'schedule',compare)):
                m=study.run(('home4','plus',61378,'hybrid',path))['model']
            self.assertEqual(set(calendars),set(range(18)))
            self.assertTrue(m.extra['tail_attempts'])
            self.assertTrue(all(isinstance(q,r.Link) for q in m.router.routes.values()))
            self.assertTrue(m.router.lan)
            self.assertTrue(all((w.rx_limit,w.tx_limit)==(6,5) for w in m.router.lan.values()))
            self.assertEqual(m.extra['new_maps'],0)

    def test_permissions_do_not_cross_contexts(self):
        m=study.Trial.__new__(study.Trial)
        m.option=study.OPTIONS['hybrid']
        m.hears=lambda _:False
        m.normal=[8]
        m.broadcast={8}
        m.home={7:8}
        m.cached={7:9}
        m.check={7}
        m.forced=set()
        self.assertFalse(m.authorized_retry(7,8))
        m.cached[7]=8
        m.forced.add(7)
        self.assertFalse(m.authorized_retry(7,8))
        m.forced.clear()
        m.broadcast.clear()
        self.assertFalse(m.authorized_retry(7,8))
        m.option=study.OPTIONS['slot']
        m.broadcast.add(8)
        self.assertFalse(m.authorized_retry(7,8))

    def test_controller_data(self):
        data=report.validate(report.read([report.TRIALS]))
        result=io.StringIO()
        report.write(report.summarize(data),result)
        self.assertEqual(report.SUMMARY.read_bytes(),result.getvalue().encode())
        self.assertTrue(report.r2.capacity(5)['passes'])
        self.assertEqual(r.CAP,192)
        key=('plus','hybrid',61378,'home4')
        for field in ('resident_trace','cut_weak_planned','relocks','tx_peak'):
            bad=dict(data[key])
            bad[field]='unpaired' if field=='resident_trace' else 999999
            with self.assertRaises(AssertionError):
                report.validate({**data,key:bad})
        data.pop(key)
        with self.assertRaises(AssertionError):
            report.validate(data)


if __name__=='__main__':
    unittest.main()
