# Copyright (c) 2026 Jonathan Yantis. MIT.
import contextlib
from collections import Counter, defaultdict
import io
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import loracell_groups as study
import simulate


class Record:
    def enqueue_dl(self, job, due, priority):
        self.queue.append((job, due, priority))

    def route(self, *args):
        self.forwarded.append(args)

    def down_ready(self, job, now):
        return True


class Cell(study.Groups, Record):
    def __init__(self, mode):
        self.group_policy = mode
        self.members = 24
        self.enabled = [True]
        self.queue, self.forwarded = [], []
        self.accepted_local = set()
        self.originals, self.gc = {}, Counter()
        self.home = [0] * 4
        self.books, self.outstanding = [{}], [{}]
        self.used, self.limits = [0], [6]
        self.echo_at, self.chosen = {}, set()
        self.tick = 60
        self.costs_extra, self.expend = [[]], Counter()
        self.cells, self.frame = [{'role': 'MR'}], {'down_sf': {'MR': 9}}
        self.charge, self.air = [0], [0]


def post(users):
    return study.t.b.Post(0, 0, 'regional', {0: users}, 1, study.H)


class LocalDeliveryTests(unittest.TestCase):
    def test_real_members_and_author(self):
        for seats, placement, count in [(24,'spread',24), (25,'spread',24), (24,'pairs',12), (104,'spread',24)]:
            full = {i: tuple(range(12*i,12*i+(12 if i<4 else 6 if i<8 else 2))) for i in range(24)}
            messages = [post(()) for _ in full]
            for i,p in enumerate(messages):
                p.sender = full[i][-1]
                p.targets = dict(full)
            m = NS(net=NS(members={'regional': full}), home=[u//12 for u in range(288)], traffic={1: messages})
            study.roster(m,seats,placement)
            for p in messages:
                self.assertEqual(len(p.targets),count)
                self.assertEqual(sum(map(len,p.targets.values())),seats)
                self.assertIn(p.sender,p.targets[m.home[p.sender]])

    def test_one_ack_stays_in_cell_and_stops_only_its_own_retry(self):
        c = Cell('ack2')
        owner = post((0, 1, 2))
        c.enqueue_dl(study.t.b.Delivery(owner, 0), 10, 0)
        (a, _, _), (b, _, _) = c.queue
        self.assertTrue(c.down_ready(a,20))
        self.assertIs(a.post.group,owner)
        self.assertEqual(a.post.targets,{0: (1,)})
        ack = study.t.b.Post(20,1,'routed',{0:(0,)},3,study.H)
        c.originals[ack] = a.post
        c.books[0][a.post] = a
        # Simulated reception alone may not change the tower's retry decision.
        a.post.heard.add(1)
        self.assertTrue(c.down_ready(a,30))
        c.route(ack,0,(),40)
        self.assertFalse(c.down_ready(a,50))
        self.assertTrue(c.down_ready(b,50))
        self.assertFalse(c.forwarded)
        self.assertFalse(c.books[0])
        c.route(owner,0,(0,),50)
        self.assertEqual(len(c.forwarded),1)

    def test_busy_or_three_recipients_use_one_broadcast(self):
        for enabled, users in [(False,(1,2)), (True,(1,2,3))]:
            c = Cell('ack2')
            c.enabled[0] = enabled
            original = study.t.b.Delivery(post(users),0)
            c.enqueue_dl(original,0,0)
            self.assertEqual(c.queue,[(original,0,0)])
        c.enqueue_dl(study.t.b.Delivery(post((0,)),0),10,0)
        self.assertEqual(len(c.queue),1)

    def test_spare_requires_space_current_stage_and_budget(self):
        c = Cell('spare')
        d = study.t.b.Delivery(post((1,)),0)
        d.parent_copy, d.stage, d.end = NS(copies=1), 1, 2000
        self.assertTrue(c.down_ready(d,1000))
        self.assertFalse(c.down_ready(d,2000))
        c.chosen.add('private')
        self.assertFalse(c.down_ready(d,1000))
        c.chosen.clear()
        c.expend[0] = study.LIMIT
        self.assertFalse(c.down_ready(d,1000))
        c.expend.clear()
        d.parent_copy.copies = 2
        self.assertFalse(c.down_ready(d,1000))
        d.parent_copy.copies = 1
        c.enabled[0] = False
        self.assertFalse(c.down_ready(d,1000))

    def test_retry_waits_for_return_and_empty_queue(self):
        packet = NS(items=[(0,study.t.tr.GROUP,study.H,(),post((1,)))],sent=100,size=72)
        cell = NS(last_fast={},gc=Counter())
        q = NS(turn=(cell,(0,1),9), custody=NS(pending={0:packet}), n=0, return_turn=0)
        with patch.object(study,'pack',return_value=None):
            self.assertIsNone(study.when_idle(q,300,300,{}))
            q.return_turn, q.n = 250, 1
            self.assertIsNone(study.when_idle(q,300,300,{}))
            q.n = 0
            self.assertIs(study.when_idle(q,300,300,{}),packet)
            self.assertIsNone(study.when_idle(q,300+study.H,300+study.H,{}))

    def test_cli_legacy_modes(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            simulate.main('legacy-backhaul --protocol meshcore --sites 3 --ingress 1200'.split())
        self.assertIn('6 radios',out.getvalue())
        self.assertIn('7 radios',out.getvalue())
        self.assertIn('No handset',out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            simulate.main('legacy-backhaul --protocol meshtastic --ingress 1200 --load normal'.split())


if __name__=='__main__':
    unittest.main()
