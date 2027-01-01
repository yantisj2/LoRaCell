# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Compare five-second municipal service with host-compiled HTV4 queues and Wi-Fi."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

import loracell_balanced as driver
import loracell_r2 as r2
import loracell_pilot as pilot
import loracell_qos as qos
import loracell_windows as windows
from loracell_dormant.native import Regional as RegionalLink
from loracell_pools import board
from loracell_windows_run import check

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('all_planned', 'submitted', 'all_delivered', 'all_verified', 'proof60', 'dm10',
          'samples', 'fresh', 'alarm_n', 'alarm180', 'regional_wanted', 'regional60',
          'slots', 'q_peak')


class Link(RegionalLink):
    """Accept the 80-byte neighboring alarm report alongside regular records."""

    def next_packet(self, now, cut, counts):
        # Retain the pilot's idle retry rule around the C packer.
        return windows.next_packet(self, now, cut, counts)


def audit_turns(turns):
    """Require both directions at all 16 outer sites in every scored frame."""
    frame = windows.B
    assert frame == 10 * windows.S
    expected, remainder = divmod(windows.END - windows.START, frame)
    assert expected and not remainder
    assert set(turns) == {(site, up) for site in range(8, 24) for up in (False, True)}
    for times in turns.values():
        assert len(times) == expected * 2
        assert windows.START <= times[0] < windows.START + frame // 2
        assert all(b - a == frame // 2 for a, b in zip(times, times[1:]))
    return sum(map(len, turns.values()))


class Regional(windows.Ledger):
    local = r2.Controller.local
    tail = r2.PROFILES['r2']

    def __init__(self, m):
        super().__init__(m)
        self.lan = {}
        self.turns = defaultdict(list)
        m.study_name = 'r2'
        for i, (x, y) in enumerate(self.edges):
            for links, edge in ((self.up, (x, y)), (self.down, (y, x))):
                assert links[i] is self.routes[edge] and not links[i].n
                link = Link(self.lib, m.urgent)
                link.custody = links[i].custody
                links[i] = self.routes[edge] = link

    def send(self, i, radio, up, now, width, sf, ends=None):
        site = self.edges[i][0]
        if site >= 8 and windows.START <= now < windows.END:
            self.turns[site, up].append(now)
        return super().send(i, radio, up, now, width, sf, ends)


def replay(folder, lib, load, graph, seed):
    profile = pilot.profile(pilot.DEFAULT)
    if profile['atak']!='off' or pilot.FIXED_POLICY!='idle':
        raise ValueError('Replay requires the municipal profile with idle repair and ATAK off')
    args = (pilot.FIXED_POLICY, load, 'priority', graph, seed)
    evidence = {}
    measure = windows.metrics

    def metrics(m):
        router = m.router
        assert isinstance(router, Regional)
        assert router.c['bus_requests'] and router.c['fresh_frames']
        assert router.lan and all(w.tx_peak <= w.tx_limit and w.rx_peak <= w.rx_limit
                                  and not w.overflow for w in router.lan.values())
        assert all(q.n == q.pool.used and q.peak <= r2.CAP for q in router.routes.values())
        evidence.update(scored_outer_turns=audit_turns(router.turns),
                        full_run={k: router.c[k] for k in (
                            'fresh_frames', 'bus_requests', 'bus_missed', 'bus_deadline',
                            'post_drop', 'receipt_drop', 'group_drop', 'sample_drop', 'copy_drop')})
        return measure(m)

    for mode in ('regional', 'python'):
        (folder / mode).mkdir()
    # The municipal pilot uses full 216-byte parcels on every link. Use the
    # controller's unrestricted packer with the regional insertion rules.
    with (patch.object(windows, 'Ledger', Regional),
          patch.object(Regional, 'lib', lib, create=True),
          patch.object(windows, 'pack', r2.Link.next_packet),
          patch.object(windows, 'metrics', metrics)):
        native = driver.simulate(folder / 'regional', *args)
    reference = driver.simulate(folder / 'python', *args)
    check([reference, native])
    assert evidence and native['profile'] == reference['profile'] == '5'
    for key in ('graph', 'seed', 'workload', 'hours', 'boards'):
        assert reference[key] == native[key]
    for key in ('all_planned', 'samples', 'alarm_n', 'regional_wanted'):
        assert reference['counts'][key] == native['counts'][key]
    return dict(config=profile, control_seconds=windows.B//windows.S, repair=pilot.FIXED_POLICY,
                profile_sha256=hashlib.sha256(pilot.DEFAULT.read_bytes()).hexdigest(),
                graph=graph, load=load, seed=seed, clients=native['clients'],
                boards=native['boards'], scored_hours=native['hours'], **evidence,
                regional={k: native['counts'][k] for k in FIELDS},
                python={k: reference['counts'][k] for k in FIELDS},
                qos=native['qos'], matching_qos=native['qos']==reference['qos'],
                matching_counts=native['counts'] == reference['counts'],
                matching_histograms=native['hist'] == reference['hist'])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seed', type=int, default=61305)
    cli.add_argument('--graph', choices=driver.GRAPHS, default='ring')
    cli.add_argument('--load', choices=driver.LOADS, default='municipal')
    args = cli.parse_args()
    if not __debug__ or not 0 <= args.seed < 2**31:
        cli.error('Enable assertions and use a nonnegative 31-bit seed')
    base = ROOT / 'artifacts/local'
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=base, prefix='firmware-replay-'))
    sources = ('regional.c', 'regional.h', 'controller.h', 'dormant.c', 'dormant.h', 'pools.c', 'pools.h')
    digests = {name: hashlib.sha256((r2.SRC / name).read_bytes()).hexdigest() for name in sources}
    with tempfile.TemporaryDirectory() as build, qos.service():
        result = replay(folder, board.library(board.build(build)), **vars(args))
    result.update(folder=str(folder.relative_to(ROOT)), native_sha256=digests,
                  license='CC BY 4.0, Jonathan Yantis')
    report = json.dumps(result, indent=2)
    (folder / 'summary.json').write_text(report + '\n')
    print(report)
    if not result['matching_qos'] or not result['matching_counts'] or not result['matching_histograms']:
        raise SystemExit('Controller and Python differ. See the retained replay summary.')


if __name__ == '__main__':
    main()
