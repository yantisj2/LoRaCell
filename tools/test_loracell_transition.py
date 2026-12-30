# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Invariants for conversation migration and gateway accounting."""
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import loracell_transition as study
import loracell_transition_report as report

DOCS=Path(__file__).resolve().parents[1]/'docs'


class Cutover(unittest.TestCase):
    def test_order_is_nested_and_spreads_migration(self):
        cells=[]
        n=0
        for size in [48]*4+[24]*4+[4]*16:
            cells.append(list(range(n,n+size)))
            n+=size
        first=set()
        for pct in (0,10,25,50,75,90,100):
            order=study.rank_users(cells,61305)
            chosen=set(order[:round(pct*n/100)])
            self.assertEqual(len(chosen),round(pct*352/100))
            self.assertTrue(first<=chosen)
            if pct==50:
                for users in cells:
                    self.assertEqual(len(chosen.intersection(users)),len(users)//2)
            first=chosen

    def test_routes_never_depend_on_the_message_direction_for_native_chat(self):
        anchors=[0,0,3]
        for a,b in ((0,1),(0,2)):
            self.assertEqual(study.classify(a,b,{a,b},anchors),study.NATIVE)
            self.assertEqual(study.classify(b,a,{a},anchors),study.IN)
            self.assertEqual(study.classify(a,b,{a},anchors),study.OUT)
            expected=study.LOCAL if b==1 else study.PAIR
            self.assertEqual(study.classify(a,b,set(),anchors),expected)

    def test_phased_cutover_keeps_both_directions_on_one_service(self):
        for i in range(90):
            accepted=[study.enrolled(i,i+1,61305,x) for x in range(101)]
            self.assertEqual(accepted,sorted(accepted))
            self.assertFalse(accepted[0])
            self.assertTrue(accepted[-1])
            self.assertEqual(accepted,[study.enrolled(i+1,i,61305,x) for x in range(101)])

    def test_a_gateway_ack_never_releases_a_reply(self):
        p=object()
        m=SimpleNamespace(bridge_count=Mock(),kind={p:study.IN},reports={})
        edge=SimpleNamespace(acked=set(),m=m,now=study.START)
        study.Air.hear_ack(edge,11,p)
        study.Air.hear_ack(edge,11,p)
        self.assertFalse(m.reports)
        m.bridge_count.assert_called_once_with(p,'gateway_ack')

    def test_cross_traffic_has_to_pass_the_controller(self):
        p=study.t.b.Post(study.START,3,'routed',{4:(12,)},0,study.END)
        m=SimpleNamespace(generated=set(),posts=[],ups={},originals={},router=Mock(),bridge_count=Mock())
        ready=study.START+study.WIFI_US
        study.Region.inject(m,0,ready,p)
        m.router.forward.assert_called_once_with(0,ready,study.t.tr.DATA,study.END,(4,),p)
        self.assertEqual(m.ups[p],ready)
        self.assertEqual(len(m.generated),1)
        with self.assertRaises(AssertionError):
            study.Region.inject(m,0,ready,p)

    def test_no_extra_gateway_opportunity_on_local_transfer_failure(self):
        p=object()
        m=SimpleNamespace(router=Mock(),bridge_count=Mock(),legacy=[Mock()])
        m.router.gateway_transfer.return_value=0
        study.Region.bus(m,0,study.START,p,Mock())
        m.legacy[0].at.assert_not_called()
        m.bridge_count.assert_called_with(p,'bus_failed')

    def test_additional_traffic_patterns(self):
        check=list(report.read([DOCS/'loracell-transition-check-seeds.csv']))
        self.assertEqual({(r['seed'],r['level'],r['share'],r['plan']) for r in check},
                         {(seed,level,50,plan) for seed in study.r2.SEEDS[8:16]
                          for level in ('event','ten','plus') for plan in ('control','shared')})
        out=io.StringIO()
        report.write(out,report.summary(check))
        self.assertEqual(out.getvalue(),(DOCS/'loracell-transition-check.csv').read_text())
        combined=report.midpoints(check+list(report.read([DOCS/'loracell-transition-seeds.csv'])))
        summaries=list(report.summary(combined))
        out=io.StringIO()
        report.write(out,summaries)
        self.assertEqual(out.getvalue(),(DOCS/'loracell-transition-midpoints.csv').read_text())
        for r in summaries:
            self.assertEqual(r['runs'],16 if r['level'] in ('event','ten','plus') else 8)
            self.assertEqual(r['plan'],'shared')
            self.assertEqual(r['share'],50)

    def test_saved_sweep(self):
        rows=list(report.read([DOCS/'loracell-transition-seeds.csv']))
        self.assertEqual({(r['seed'],r['level'],r['share'],r['plan']) for r in rows},set(study.study_matrix()))
        summaries=list(report.summary(rows))
        out=io.StringIO()
        report.write(out,summaries)
        self.assertEqual(out.getvalue(),(DOCS/'loracell-transition.csv').read_text())
        self.assertEqual(report.adoption_chart(summaries),(DOCS/'loracell-transition.svg').read_text())
        for r in summaries:
            self.assertEqual(r['runs'],8)
            self.assertLessEqual(r['all_checks_runs'],r['pass_runs'])
            if r['share']==0:
                self.assertEqual(r['native_pct'],'')
                self.assertEqual(r['mixed_h'],0)
            if r['share']==100:
                self.assertEqual(r['gateway_delivered_h'],0)
                self.assertEqual(r['total_h'],r['native_h'])
            if r['gate']=='pass':
                self.assertGreater(r['native_pct'],99)
                self.assertEqual(r['limited'],0)
        for k in ('event','ten','plus'):
            for r in summaries:
                if r['level']!=k or r['plan']!='phased':
                    continue
                orig=next(o for o in summaries if o['level']==k and o['plan']=='shared'
                          and o['share']==r['share'])
                for field in ('native_h','legacy_only_h','mixed_h','legacy_local_h'):
                    self.assertEqual(orig[field],r[field])
                self.assertAlmostEqual(orig['gateway_planned_h'],
                                       r['incumbent_h']+r['gateway_planned_h'],delta=.002)
        pair=[r for r in rows if r['level']=='plus' and r['share']==50 and r['seed']==61305
              and r['plan'] in ('control','shared')]
        self.assertEqual(len(pair),2)
        self.assertGreater(next(r['gw_frames'] for r in pair if r['plan']=='shared'),0)
        with self.assertRaises(AssertionError):
            report.audit([pair[0],dict(pair[1],full_trace='mismatch')])
        with self.assertRaises(AssertionError):
            report.audit([pair[0],pair[0]])


if __name__=='__main__':
    unittest.main()
