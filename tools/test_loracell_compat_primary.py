# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import defaultdict
import csv
from pathlib import Path
import unittest

import loracell_compat_primary as cp


DATA=Path(__file__).resolve().parents[1]/'docs/capacity'


def rows(name):
    with (DATA/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


class Compatibility(unittest.TestCase):
    def test_radio_calendar(self):
        for n in (2,4):
            for radios in (2,3,4):
                busy=defaultdict(int)
                edges=defaultdict(int)
                for s in cp.backbone(n,radios,0,cp.B):
                    self.assertIn(s.src,range(n))
                    self.assertIn(s.dst,range(n))
                    for site in (s.src,s.dst):
                        k=site,s.extra
                        self.assertLessEqual(busy[k],s.at)
                        busy[k]=s.at+410000
                        if radios==2:
                            self.assertGreaterEqual(s.at%cp.SERVICE,833333)
                    edges[s.src,s.dst]+=1
                self.assertEqual(len(edges),2 if n==2 else 8)
                self.assertEqual(len(set(edges.values())),1)
                self.assertEqual(sum(edges.values()),{2:20,3:24,4:48}[radios]*n//2)

    def test_primary_jobs(self):
        paths=rows('compat-handsets')
        control=rows('compat-before')
        self.assertEqual((len(paths),len(control)),(192,64))
        def key(r):
            return tuple(r[k] for k in ('sites','protocol','load','seed'))
        peers={key(r):r for r in control}
        self.assertEqual(len(peers),64)
        for r in paths:
            before=peers[key(r)]
            for k in ('trace','remote','legacy_n','listeners','local'):
                self.assertEqual(r[k],before[k])
            self.assertTrue(int(r['proof10'])<=int(r['proof'])<=int(r['delivered'])<=int(r['far'])<=int(r['remote']))
        ingress=rows('compat-ingress')
        self.assertEqual(len(ingress),240)
        for r in paths+ingress:
            offered=sum(int(r[k+'_n']) for k in ('dm','sample','alert'))
            self.assertLessEqual(abs(19*offered-int(r['legacy_n'])),9)
            self.assertLessEqual(int(r['peak_tx']),1800*cp.S)
            for k in ('dm','alert'):
                self.assertTrue(int(r[k+'_proof'])<=int(r[k+'_got'])<=int(r[k+'_n']))
        self.assertTrue(all(not r['proof'] and not r['delivered'] for r in ingress))

    def test_live_ingress(self):
        r=cp.trial((2,'meshcore',2,1200,61305))
        self.assertEqual(r['remote'],300)
        self.assertGreater(r['far'],0)
        self.assertGreater(r['alert_proof'],0)
        self.assertEqual(r['proof'],'')
