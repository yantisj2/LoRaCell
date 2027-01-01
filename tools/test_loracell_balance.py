# Copyright (c) 2026 Jonathan Yantis. MIT.
from collections import Counter
import unittest

import loracell_windows as w
from loracell_balanced import balanced, policy, S, t
from loracell_muni_tak import Swift


def item(kind,body):
    return (0,kind,180*S,(0,),body)


class FiveSecondQueue(unittest.TestCase):
    def setUp(self):
        self.q = w.Queue(lambda p:p=='urgent')
        self.q.custody = Swift()
        self.c = Counter()

    def test_idle_priority_and_real_receipt(self):
        with policy('idle'):
            self.q.put(item(t.tr.DATA,'chat'),self.c)
            chat = w.next_packet(self.q,0,0,self.c)
            self.assertIsNone(w.next_packet(self.q,5*S,5*S,self.c))
            self.q.put(item(t.tr.DATA,'urgent'),self.c)
            priority = w.next_packet(self.q,10*S,10*S,self.c)
            self.assertEqual(priority.items[0][-1],'urgent')
            link = self.q.custody
            link.hear(chat,11*S)
            self.assertIs(w.next_packet(self.q,15*S,15*S,self.c),chat)
            link.confirm(link.report(16*S))
            self.assertNotIn(chat.seq,link.pending)
            self.assertIn(priority.seq,link.pending)

    def test_only_unexpired_groups_get_idle_turn(self):
        with policy('idle'):
            self.q.put(item(t.tr.GROUP,'news'),self.c)
            group = w.next_packet(self.q,0,0,self.c)
            self.assertIsNone(w.next_packet(self.q,5*S,5*S-1,self.c))
            self.assertIs(w.next_packet(self.q,5*S,5*S,self.c),group)
            self.assertEqual(group.sent,0)

    def test_one_copy_and_urgent_bypass(self):
        self.q.put(item(t.tr.GROUP,'news'),self.c)
        group = balanced(self.q,0,0,self.c)
        self.assertIs(balanced(self.q,5*S,5*S,self.c),group)
        self.assertIsNone(balanced(self.q,6*S,6*S,self.c))
        self.q.put(item(t.tr.DATA,'urgent'),self.c)
        self.assertEqual(balanced(self.q,10*S,10*S,self.c).items[0][-1],'urgent')
        self.assertEqual(self.c['urgent_bypass'],1)
        self.q.put(item(t.tr.DATA,'urgent'),self.c)
        self.assertIs(balanced(self.q,20*S,20*S,self.c),group)
        self.assertEqual(self.c['idle_echo'],1)

    def test_no_leak_between_studies(self):
        regular = w.next_packet
        with policy('idle'):
            self.assertIsNot(w.next_packet,regular)
        self.assertIs(w.next_packet,regular)
        with self.assertRaises(ValueError),policy('unknown'):
            pass
