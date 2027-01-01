#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Run up to three QKA or QFA trials on one client. Default to virtual radios."""
import argparse
from contextlib import nullcontext
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import time

import diagnostics as diag
import field
from loracell_config import require


@dataclass(frozen=True)
class Trial:
    profile: str
    reports: int
    size: int
    dbm: int

    def __post_init__(self):
        require(self.profile in ('sr','lr','mr'), 'Choose sr, lr or mr')
        require(type(self.reports) is int and 1 <= self.reports <= 59, 'Need 1 to 59 reports')
        require(type(self.size) is int and self.size in (16,50), 'Need 16 or 50 bytes')
        field.step(self.dbm)

    @property
    def seconds(self):
        return (diag.TRAIN + self.reports + 1) * 10


def trial(text):
    parts = text.split(':')
    require(len(parts) == 4, 'Use profile:reports:bytes:client_dBm')
    return Trial(parts[0], *map(int, parts[1:]))


def preflight(args, target, remaining):
    visit = field.load_visit(args.visit, target, client_label=args.client_label)
    _, _, hard, ceiling = visit
    for t in remaining:
        field.check_drive(t.dbm,ceiling)
    lease = args.visit.with_suffix(args.visit.suffix + '.lease')
    # A previous command may just have finished. Its lease omits the duration.
    cooldown = 12 if lease.exists() else 0
    require(cooldown or len(remaining) == len(args.run), 'Missing visit progress')
    now = time.time()
    if cooldown:
        state = json.loads(lease.read_bytes())
        maximum = 8 if hard - state['issued'] == 1800 else 128
        require(type(state['runs']) is int and 0 < state['runs'] <= maximum - len(remaining),
                'Insufficient starts left')
        if not isinstance(visit,field.DurableVisit):
            require(now + cooldown + 50 < state['start'] + 1800, 'Listening window too short')
    # Allow 40 s for PPS acquisition, up to 9 s to start and the final expiry guard.
    duration = sum(t.seconds + 50 for t in remaining) + 12 * (len(remaining) - 1)
    require(now + cooldown + duration + 4 < hard, 'Recipe exceeds visit deadline')
    return visit, cooldown


def main(field_port=None, argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--twin', type=Path, required=True)
    cli.add_argument('--node', required=True)
    cli.add_argument('--generation', type=int, default=1)
    cli.add_argument('--plan-version', type=int, default=1)
    cli.add_argument('--manifest', type=Path)
    cli.add_argument('--run', type=trial, action='append', required=True,
                     metavar='PROFILE:REPORTS:BYTES:DBM', help='repeat in test order, e.g. sr:6:16:-9')
    cli.add_argument('--match-order', action='store_true', help='reuse first channel order')
    cli.add_argument('--end-visit', action='store_true', help='request shutdown after final trial')
    cli.add_argument('--live', action='store_true', help='requires an authorized tower adapter')
    cli.add_argument('--visit', type=Path)
    cli.add_argument('--client-label')
    a = cli.parse_args(argv)
    require(__debug__ and len(a.run) <= 3, 'Enable assertions and request at most three runs')
    require(not a.match_order or len(a.run) > 1, 'Matching requires multiple runs')
    if a.live:
        require(field_port and a.manifest and a.visit, 'Need owner adapter, manifest and visit')
        diag.ledger.label(a.client_label)
    else:
        require(a.visit is None and a.client_label is None, 'Virtual runs cannot use a visit or label')
    target = diag.binding(a.twin, a.node, a.generation, a.plan_version)
    diag.desired_image(a.twin, target, a.manifest, a.plan_version)
    if a.live:
        visit, _ = preflight(a, target, a.run)
    origin = 'bench' if a.live else 'virtual'
    a.folder.mkdir(mode=0o700)
    diag.write(a.folder/'recipe.json', dict(origin=origin, binding=target, match_order=a.match_order,
               end_visit=a.end_visit, runs=[asdict(t) for t in a.run]))
    order = None
    with (field_port('H') if a.live else nullcontext()) as port:
        for i, t in enumerate(a.run):
            last = a.end_visit and i == len(a.run)-1
            folder = a.folder/f'{i+1:02}-{t.profile}'
            folder.mkdir(mode=0o700)
            path = folder/('radio.jsonl' if a.live else 'witness.jsonl')
            params = (t.reports+1, t.size, t.dbm, t.profile, last)
            if a.live:
                current, cooldown = preflight(a, target, a.run[i:])
                require(current == visit, 'Visit changed')
                if cooldown:
                    time.sleep(cooldown)
                require(field.load_visit(a.visit, target, client_label=a.client_label) == visit,
                        'Visit changed during cooldown')
                field.run(port, path, visit, *params, order_ref=order)
            else:
                field.virtual(path, *params, order_ref=order, session=i+1)
            doc = diag.capture(path, target, origin)
            diag.write(folder/'tower.json', doc)
            result = diag.replay(doc, target)
            if a.live and result['received']:
                field.note_visit(a.visit, doc)
            print(f"{origin} {folder.name}  reports {result['received']}/{t.reports}  "
                  f"turns {result['reported_turns']}", flush=True)
            require(result['received'] == t.reports, 'Missing reports. Check visit before continuing')
            if a.match_order and order is None:
                order = doc['events'][0][1]['order']


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
