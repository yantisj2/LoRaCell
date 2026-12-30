# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline recovery, receipt causality and backhaul checks."""
import csv
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

import loracell_recovery as r


class RecoveryTests(TestCase):
    def test_link_pack_and_retry(self):
        q=r.Queue(lambda p:False)
        c=Counter()
        self.assertIsNone(r.pack(q,0,0,c))
        for i in range(5):
            q.put((0,0,100*r.t.B,i),c)
        parcel=r.pack(q,0,0,c)
        self.assertEqual((parcel.size,len(parcel.items),q.n),(216,4,1))
        self.assertIs(r.pack(q,2*r.t.B,2*r.t.B,c),parcel)
        self.assertEqual((parcel.size,c['four_items'],c['fresh_frames']),(216,1,1))
        self.assertEqual(r.pack(q,2*r.t.B,0,c).size,72)

    def test_cached_proof_requires_arrival_and_expiry(self):
        m=object.__new__(r.Recovery)
        class Original:
            sender=0
        original=Original()
        inquiry=SimpleNamespace(sender=0,inquiry=original)
        m.home=[0]
        m.proof_cache=[OrderedDict()]
        m.opportunity=Counter()
        hits=[]
        m.enqueue_dl=lambda d,now,pri:hits.append((d.post,now,pri))
        m.route(inquiry,0,(),1)
        ack=SimpleNamespace(at_cell=10,expires=100)
        m.proof_cache[0][original]=ack
        for now in (9,10,100):
            m.route(inquiry,0,(),now)
        self.assertEqual(hits,[(ack,10,1)])
        self.assertEqual(m.opportunity['cached_receipts'],1)

    def test_replay_window_is_bounded_and_local(self):
        m=object.__new__(r.Recovery)
        m.accepted_data=defaultdict(set)
        for seq in range(1,42):
            p=SimpleNamespace(serial=seq,sender=0)
            self.assertTrue(m.first_upload(p))
            self.assertFalse(m.first_upload(p))
        self.assertFalse(m.first_upload(SimpleNamespace(serial=2,sender=0)))
        self.assertTrue(m.first_upload(SimpleNamespace(serial=2,sender=1)))
        self.assertEqual(len(m.accepted_data[0]),32)

    def test_replay_busy_run(self):
        path=Path(__file__).resolve().parents[1]/'docs/loracell-recovery-seeds.csv'
        with path.open() as f:
            sample=next(row for row in csv.DictReader(f) if
                        (row['plan'],row['graph'],row['policy'])==('range','star','mask'))
        row=r.job(('mask','range','star','plus',int(sample['seeds']),None))
        self.assertEqual(row['trace'],sample['trace'])
        for key in r.FIELDS:
            self.assertEqual(row['counts'][key],int(sample[key]),key)
        for k in ('fresh_frames','four_items','group_gaps','probes','cached_receipts','reopened'):
            self.assertGreater(row['counts'][k],0,k)
