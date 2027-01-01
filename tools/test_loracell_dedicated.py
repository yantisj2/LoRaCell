# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Small invariants for isolated payloads, board plans and wake accounting."""
from collections import Counter, deque
from dataclasses import replace
from types import SimpleNamespace
import unittest

import loracell_dedicated as d
import loracell_site_capacity as site
from loracell_wake import budgets


class Isolated(unittest.TestCase):
    def test_equal_serial_repairs_on_busy_site(self):
        # Unordered gap requests for post 11620 changed the result by 30 receipts.
        case = site.Profile(4, 0, 2, 96, 4800, 'dm', 'site')
        result = site.trial((case, 61359))
        self.assertEqual((18996, 18994, 11640, 18989),
                         tuple(result[k] for k in ('planned', 'delivered', 'ten', 'verified')))

    def test_sensor_envelope_and_custody(self):
        q = d.w.Queue(lambda item: False)
        c = Counter()
        for k in range(9):
            q.put((0,site.tr.SENSOR,site.H,(),k),c)
        packet = d.fill(q,0,0,c)
        self.assertEqual((216,8,1),(packet.size,len(packet.items),q.n))
        self.assertIs(packet,d.fill(q,30*site.S,30*site.S,c))
        self.assertEqual((216,8,1),(packet.size,len(packet.items),q.n))
        self.assertEqual(1,c['filled'])

    def test_new_samples_keep_total_and_overwrites(self):
        now = 720*site.B
        old = [now-i*site.S for i in (540,360,180)]
        q = deque(old+[now])
        m = SimpleNamespace(batch=4, tick=720, primaries=[[]], zero=[0],
                            issued={(0,x) for x in q}, records=[q], stats=Counter(samples=4))
        d.readings(m,next(iter(d.w.t.b.ROWS)))
        self.assertEqual(list(q),[now-i*site.S for i in (135,90,45,0)])
        self.assertEqual(len(m.issued),7)
        self.assertEqual(m.stats['sensor_overwritten'],3)

    def test_count_all_planned_including_unissued_replies(self):
        class Msg:
            sender=0
            targets={1:(1,)}
            born=site.START
        m = SimpleNamespace(groups=[[Msg() for _ in range(6)]],home=[0,1],done={},
                            generated=set(), receipts={}, alarms=set(),group_offer=[],urgent_posts=[],
                            issued=set(),landed={},batch=0,stats=Counter())
        c=site.score(m,site.Profile(1,1,2,24,600,'dm','peer'),61305)
        self.assertEqual((6,6,0),(c['planned'],c['peer'],c['verified']))

    def test_ota_turns_and_board_limits(self):
        for pairs in (2,4,6):
            ts=site.opportunities(pairs)
            self.assertEqual(ts[pairs:],[t+5*site.S for t in ts[:pairs]])
            self.assertTrue(all(a+site.w.C<=b for a,b in zip(ts,ts[1:])))
        p=site.Profile(4,4,2,96,4800,'dm','peer')
        self.assertEqual(32,site.certify(p))
        for change in (dict(lanes=5),dict(lanes=0),dict(clients=516),dict(pairs=3)):
            with self.assertRaises(ValueError):
                replace(p,**change)

    def test_profiles_disjoint(self):
        cases=[p for suite in ('access','cross','meters','links','spacing','tuning','speed')
               for p in site.profiles(suite)]
        self.assertEqual(len(cases),len(set(cases)))
        self.assertEqual(set(range(1,9)),{p.cells+p.lanes for p in cases})

    def test_no_charging_uplink_as_downlink(self):
        rows=[('F','SR',0,1,2),('F','SR',2,1,3),('D','MR',5,2,4),
              ('R',('town','R',('local-d','SR',1),1),13,1,5),
              ('R',('return','MR',1),18,1,99)]
        self.assertEqual({'SR':3,'MR':8,'town':5},budgets(rows))

    def test_extra_status_plans_have_distinct_ids_and_correct_cohort(self):
        import loracell_moving as moving
        plans=moving.field.offers(8,61305)
        all_events=d.added_status(plans,5)
        ids=[e.id for e in all_events]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(3600,sum(moving.START<=e.born<moving.END for e in all_events[len(plans):]))


if __name__=='__main__':
    unittest.main()
