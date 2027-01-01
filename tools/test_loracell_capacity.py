# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Capacity denominators and per-direction slot limits for the five-second pilot."""
from collections import Counter
from types import SimpleNamespace
import unittest

from loracell_capacity import observe, w


class Post:
    def __init__(self, sender, born):
        self.sender = sender
        self.born = born
        self.expires = born + 180*w.S


class Capacity(unittest.TestCase):
    def test_origin_and_deadlines(self):
        first = Post(0, w.START)
        first.serial = 0
        blocked = Post(1, w.START)
        late = Post(1, w.START)
        alarm = Post(0, w.START)
        first_ack = SimpleNamespace(serial=1, heard={0})
        late_ack = SimpleNamespace(serial=2, heard={1})
        model = SimpleNamespace(
            groups=[[first, blocked, late], [Post(0, w.END)]], home=[0,1],
            users=[[0],[1]], cells=[dict(role='SR'),dict(role='MR')], enrolled={0,1},
            receipts={first:first_ack, late:late_ack},
            done={0:w.START+1, 1:w.START+60*w.S, 2:w.START+w.H},
            issued={(u, w.START+j*w.S) for j in range(40) for u in (0,1)},
            landed={(0,w.START):w.START+180*w.S, (1,w.START):w.START+1},
            alarms={alarm}, alarm_done={alarm:alarm.expires})
        totals = dict(all_planned=3, all_verified=1, proof60=1, samples=80,
                      landed=2, fresh=1, alarm_n=1, alarm180=1)
        a,b = list(observe(model, totals))
        self.assertEqual((a['proof60'], b['all_planned'], b['all_verified']), (1,2,0))
        self.assertEqual((a['fresh'], b['fresh'], a['alarm180']), (0,1,1))
        with self.assertRaises(AssertionError):
            list(observe(model, dict(totals, all_verified=2)))

    def test_record_limits(self):
        for kind, expected in enumerate(((4,216),(4,216),(4,216),(7,192))):
            queue, stats = w.Queue(lambda body: False), Counter()
            for _ in range(12):
                queue.put((0,kind,60*w.S,{},object()),stats)
            p = w.next_packet(queue,0,0,stats)
            self.assertEqual((len(p.items), p.size), expected)

    def test_hub_directions(self):
        for graph, expected in [('line',[3,6,6]), ('ring',[4,4,5,5]), ('star',[3,3,3])]:
            schedule = w.waves.order(graph)*2 + w.waves.order(graph,1)
            self.assertEqual(len(schedule),18)
            for up in (True, False):
                links = Counter((a,b) for row in schedule for a,b,d in row if d == up)
                self.assertEqual(sorted(links.values()),expected)
