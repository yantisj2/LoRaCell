# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline tests for the W12 two-board admin adapter."""
from copy import deepcopy
import unittest

import loracell_twin as twin
from loracell_w12 import W12Site


class W12Interfaces(unittest.TestCase):
    def setUp(self):
        self.doc = dict(schema=1, plan='pair', nodes={})
        self.radios = {}
        self.wifi = {}
        self.writes = []
        self.frozen = False
        self.rx = 0
        self.cells = {'east': 17, 'west': 21}
        for i, name in enumerate(self.cells):
            role = ('access-point', 'station')[i]
            directory = ('primary', 'standby')[i]
            self.radios[name] = True
            self.doc['nodes'][name] = dict(
                node=i+1, site=1, home='1/1', features=['loracell', 'tower-wifi', 'directory'],
                pps=True, interfaces={
                    'tower-wifi': ['mode ' + role, 'profile site-1', 'shutdown'],
                    'lora0': [f'access cell {self.cells[name]} profile sr channel-slot {i+1}', 'no shutdown']},
                router=[f'directory {directory} peer {2-i} via tower-wifi',
                        'client-limit 1024', 'storage flash'])
        self.session = W12Site(self.doc, self.exchange)

    def exchange(self, name, raw):
        if raw not in (b'WL?', b'WS?'):
            self.writes.append((name, raw[:3]))
        if raw.startswith(b'WL'):
            if raw != b'WL?':
                self.radios[name] = raw == b'WL1'
            return f'W12 LORA {self.cells[name]} {int(self.radios[name])}'
        if raw == b'WS0':
            self.wifi.pop(name)
            return 'W12 SITE STOP'
        if raw == b'WS?':
            live = len(self.wifi) == 2 and len(set(self.wifi.values())) == 1
            self.rx += int(live and not self.frozen)
            role = 'A' if name == 'east' else 'S'
            return (f'W12 SITE {role} {int(name in self.wifi)} {int(live)} {self.rx} {self.rx}'
                    ' 0 0 0 0 0 0 0 0 120000 110000')
        self.assertEqual(raw[:4], b'WSA ' if name == 'east' else b'WSS ')
        self.assertRegex(raw[4:], b'^[0-9a-f]{40}$')
        self.wifi[name] = raw[4:]
        return 'W12 SITE START'

    def change(self, name, iface, up):
        self.doc = twin.interface_command(self.doc, name, iface, 'no shutdown' if up else 'shutdown')
        return self.session.apply(self.doc, timeout=0)

    def pair(self):
        self.change('east', 'tower-wifi', True)
        self.change('west', 'tower-wifi', True)

    def test_one_at_a_time_and_repeat(self):
        self.pair()
        for name, peer in [('east','west'), ('west','east')]:
            for iface in ('tower-wifi', 'lora0'):
                for up in (False, True):
                    self.writes.clear()
                    self.change(name, iface, up)
                    result = self.change(name, iface, up)
                    self.assertEqual(result[name][iface], up)
                    self.assertTrue(result[peer][iface])
                    self.assertEqual([n for n, _ in self.writes], [name])
                    self.assertEqual(result[name]['link']['associated'], up or iface == 'lora0')
        self.radios['east'] = False
        self.assertTrue(self.session.apply(self.doc, timeout=0)['east']['lora0'])

    def test_timeout_does_not_report_sync_or_bounce_peer(self):
        self.pair()
        self.frozen = True
        self.writes.clear()
        with self.assertRaises(TimeoutError):
            self.session.apply(self.doc, timeout=0)
        self.assertFalse(self.writes)
        self.frozen = False
        self.session.apply(self.doc, timeout=0)

    def test_slow_ap_stop_needs_explicit_ack(self):
        self.pair()
        replies = []
        def exchange(name, order):
            if order != b'WS0':
                return self.exchange(name, order)
            self.wifi.pop(name, None)
            return replies.pop(0)
        self.session._exchange = exchange
        replies.extend(['W12 SITE ERROR', 'W12 SITE STOP'])
        self.assertFalse(self.change('east','tower-wifi',False)['east']['tower-wifi'])
        self.assertFalse(replies)
        replies.extend(['W12 SITE ERROR', 'W12 SITE ERROR'])
        with self.assertRaisesRegex(ValueError, 'stop incomplete'):
            self.change('west','tower-wifi',False)
        self.assertFalse(replies)
        replies.append('W12 SITE STOP')
        self.session.apply(self.doc, timeout=0)
        self.assertFalse(replies)

    def test_wrong_cell_or_config_refused_before_commands(self):
        other = deepcopy(self.doc)
        other['nodes']['east']['interfaces']['lora0'][0] = 'access cell 19 profile sr channel-slot 1'
        with self.assertRaises(ValueError):
            self.session.apply(other)
        self.cells['west'] += 1
        with self.assertRaises(ValueError):
            self.change('east','lora0',False)
        self.assertFalse(self.writes)

    def test_lost_credential_requires_explicit_repair(self):
        self.pair()
        previous = self.wifi['east']
        self.change('west', 'tower-wifi', False)
        self.session = W12Site(self.doc, self.exchange)
        with self.assertRaises(ValueError):
            self.change('west', 'tower-wifi', True)
        self.assertEqual(list(self.wifi), ['east'])
        self.change('west', 'tower-wifi', False)
        self.change('east', 'tower-wifi', False)
        self.pair()
        self.assertNotEqual(previous, self.wifi['west'])
