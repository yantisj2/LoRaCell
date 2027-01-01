# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Admin state only, for two W12 observers. Never opens ports or grants a visit.

The owner binds exchange(name, bytes) -> str to exclusive, authenticated
inventory entries and verified idle boots. It must time out, reject faults
and never log commands. Use one instance per such session.
"""
import secrets
import time

import loracell_twin as twin
from loracell_config import require


def _plan(doc):
    raw, groups = twin.compile_plan(doc)
    nodes = groups[doc['plan']]
    require(len(nodes) == 2 and len({(n.home, n.site) for n in nodes}) == 1
            and {n.one('mode') for n in nodes} == {'access-point', 'station'}
            and all('access' in n.args for n in nodes), 'Expected a two-access-radio site')
    static = {k: tuple(line for line in v.splitlines()
                       if line.strip() not in ('shutdown', 'no shutdown')) for k, v in raw.items()}
    return (doc['plan'], static), sorted(nodes, key=lambda n: n.one('mode'))


def _lora(reply, cell):
    parts = reply.split()
    require(parts[:-1] == ['W12', 'LORA', str(cell)] and parts[-1] in ('0', '1'),
            'Wrong cell or invalid LoRa report')
    return parts[-1] == '1'


def _wifi(reply):
    parts = reply.split()
    require(len(parts) == 17 and parts[:2] == ['W12', 'SITE'] and parts[2] in ('A', 'S')
            and all(p.isascii() and p.isdecimal() for p in parts[3:])
            and parts[3:5] in (['0', '0'], ['1', '0'], ['1', '1']), 'Invalid site report')
    return dict(role=parts[2], running=parts[3] == '1', associated=parts[4] == '1',
                sent=int(parts[5]), received=int(parts[6]), gaps=int(parts[7]),
                duplicates=int(parts[9]))


class W12Site:
    """Reconcile only the two administrative switches. A mismatch raises.

    Re-read after any timeout. A repeated request repairs missing state
    without restarting an interface that is already up.
    """
    def __init__(self, doc, exchange):
        self._static, nodes = _plan(doc)
        self._cells = {n.name: int(n.args['access'][1]) for n in nodes}
        self._roles = {nodes[0].name: 'A', nodes[1].name: 'S'}
        self._exchange = exchange
        self._credential = None
        self._stopping = set()

    def observe(self):
        states = {}
        for name, cell in self._cells.items():
            radio = _lora(self._exchange(name, b'WL?'), cell)
            link = _wifi(self._exchange(name, b'WS?'))
            require(not link['running'] or link['role'] == self._roles[name], 'Unexpected Wi-Fi role')
            states[name] = {'cell': cell, 'lora0': radio, 'tower-wifi': link['running'], 'link': link}
        return states

    def apply(self, doc, *, timeout=18):
        static, nodes = _plan(doc)
        require(static == self._static, 'Only administrative edits are supported')
        desired = {n.name: {k: n.interface_up(k) for k in ('lora0', 'tower-wifi')} for n in nodes}
        before = self.observe()
        stops = [k for k in desired if k in self._stopping or
                 (before[k]['tower-wifi'] and not desired[k]['tower-wifi'])]
        starts = [k for k in desired if (k in stops or not before[k]['tower-wifi']) and desired[k]['tower-wifi']]
        continuing = any(k not in stops and before[k]['tower-wifi'] for k in desired)
        require(not starts or not continuing or self._credential is not None,
                'Lost local session. Shut down both Wi-Fi interfaces before rejoining')
        for name, want in desired.items():
            enabled = want['lora0']
            if enabled != before[name]['lora0']:
                reply = self._exchange(name, b'WL1' if enabled else b'WL0')
                require(_lora(reply, self._cells[name]) == enabled, 'Radio change declined')
        for name in reversed(stops):
            # ESP-IDF can take longer than the worker's 1 s acknowledgement
            # window to retire an AP with a live station. The running bit
            # clears before teardown. Demand STOP even if WS? already says down.
            self._stopping.add(name)
            reply = self._exchange(name, b'WS0')
            if reply == 'W12 SITE ERROR' and not _wifi(self._exchange(name, b'WS?'))['running']:
                reply = self._exchange(name, b'WS0')
            require(reply == 'W12 SITE STOP', 'Site stop incomplete')
            self._stopping.remove(name)
        if not continuing:
            self._credential = secrets.token_hex(20).encode() if starts else None
        for name in starts:
            order = b'WS' + self._roles[name].encode() + b' ' + self._credential
            require(self._exchange(name, order) == 'W12 SITE START', 'Site start declined')

        # An administratively up radio can be alone. When both should
        # be up, prove fresh bidirectional traffic, even on a repeated edit.
        paired = all(w['tower-wifi'] for w in desired.values())
        limit = time.monotonic() + timeout
        while True:
            current = self.observe()
            matched = all(current[n][k] == v for n, want in desired.items() for k, v in want.items())
            live = all(s['link']['associated'] and s['link']['received'] >
                       (0 if n in starts else before[n]['link']['received']) for n, s in current.items())
            if matched and (not paired or live):
                return current
            if time.monotonic() >= limit:
                raise TimeoutError('Interface state or fresh Wi-Fi traffic unconfirmed')
            time.sleep(0.25)
