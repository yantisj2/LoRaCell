#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT.
"""Share a de-identified LoRaCell twin and optional tower counters offline."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import sys

import loracell_twin as twin
from loracell_config import require

FORMAT = 'loracell.share/1'
LIMIT = 2 * 1024 * 1024
# This is deliberately narrower than the compiler. Never pass arbitrary
# labels, imported groups, key references or new commands through to a kit.
PUBLIC = re.compile(
    r'shutdown|no shutdown|mode (station|access-point)|schedule (star|line|ring)24 board [12]|'
    r'directory single|storage (sd|flash)|hotspot-limit [1-8]|dial-plan home|'
    r'enrollment (invite|closed|open)|reauth days 30|resident-limit [34]|alarm-idle 30'
)
REFERENCES = re.compile(
    r'profile site-[0-9]+|access cell [0-9]+ profile (sr|mr|lr) channel-slot [1-8]|'
    r'backhaul neighbor [0-9]+ channel-slot [1-4] pairs [1-6]|client-limit [0-9]+|'
    r'directory (standby|primary) peer [0-9]+ via (tower-wifi|backhaul)|'
    r'directory server [0-9]+ backup [0-9]+|parent [0-9]+'
)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), 'Repeated field')
    return dict(pairs)


def read(path):
    require(stat.S_ISREG(path.lstat().st_mode), 'Expected a regular file')
    with path.open('rb') as stream:
        data = stream.read(LIMIT + 1)
    require(len(data) <= LIMIT, 'Oversized file')
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def write(path, obj):
    data = (json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + '\n').encode()
    require(len(data) <= LIMIT, 'Oversized file')
    with path.open('xb') as stream:
        stream.write(data)


def sanitize(doc):
    require(1 <= len(doc['nodes']) <= 128, 'Twin size')
    _, plans = twin.compile_plan(doc)
    nodes = sorted(plans[doc['plan']], key=lambda n: n.node)
    preset = nodes[0].one('schedule')
    # Preset validation pins the entire public graph including its board names.
    ids = {n.node: n.node if preset else i for i, n in enumerate(nodes, 1)}
    names = {n.name: n.name if preset else f'board-{ids[n.node]:03d}' for n in nodes}
    sites, homes, clean = {}, {}, {}

    def command(line, site, board):
        if PUBLIC.fullmatch(line):
            return line
        require(REFERENCES.fullmatch(line), 'Unsupported command')
        words = line.split()
        key = words[0]
        if key == 'profile':
            return f'profile site-{site}'
        if key == 'access':
            words[2] = str(board)
        elif key == 'client-limit':
            words[1] = str(int(words[1]))
        else:
            positions = {'backhaul': [2], 'parent': [1], 'directory': [3]}[key]
            if words[:2] == ['directory', 'server']:
                positions = [2, 4]
            for pos in positions:
                words[pos] = str(ids[int(words[pos])])
        return ' '.join(words)

    for n in nodes:
        spec = doc['nodes'][n.name]
        require(n.features <= {'loracell', 'tower-wifi', 'directory', 'extender'}, 'Unsupported role')
        site = n.site if preset else sites.setdefault(n.site, len(sites) + 1)
        home = '5/34' if preset else homes.setdefault(n.home, f'1/{len(homes) + 1}')
        board = ids[n.node]
        interfaces = {k: [command(x, site, board) for x in lines]
                      for k, lines in spec['interfaces'].items()}
        require(interfaces.keys() <= {'lora0', 'tower-wifi', 'ethernet0', 'cellular0'}, 'Interface')
        clean[names[n.name]] = dict(node=ids[n.node], site=site, home=home,
                                    pps=spec['pps'], features=sorted(n.features),
                                    interfaces=interfaces, router=[command(x, site, board) for x in spec['router']])
    result = dict(schema=1, plan='shared', nodes=clean)
    twin.compile_plan(result)
    return result, names


def summarize(path, doc, names, tower, following=None):
    original_path = sys.path[:]
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'firmware/pair'))
        import diagnostics
    finally:
        sys.path[:] = original_path
    require(tower.name == 'tower.json', 'Expected tower.json')
    obs = read(tower)
    b = obs['binding']
    target = diagnostics.binding(path, b['hostname'], b['desired_generation'], b.get('plan_version', 1))
    require(target['desired_sha256'] == diagnostics.digest(doc), 'Changed twin')
    r = diagnostics.replay(obs, target)
    t, turns = r['tower'], r['reported_turns']
    result = dict(board=names[target['hostname']], origin=r['origin'], transport=r['transport'],
                  calendar=r.get('pattern', 'base'), record_bytes=r['record_bytes'],
                  reports_expected=r['expected'], reports_received=r['received'],
                  turns_planned=t['planned'], turns_logged=t['logged'],
                  trigger_exceptions=len(t['trigger_exceptions']),
                  covered_turns=turns['planned'], confirmed=turns['confirmed'],
                  outside_coverage=turns['outside_coverage'],
                  uplink_received=t['uplink_received'], uplink_planned=t['uplink_planned'],
                  downlink_confirmed=t['downlink_confirmed'], downlink_planned=t['downlink_planned'])
    if 'five_seconds' in r:
        result['five_seconds'] = {k: r['five_seconds'][k] for k in FIVE}
    if following is not None:
        require(following.name == 'tower.json', 'Expected following tower.json')
        next_obs = read(following)
        # Never use a private label as a public identifier. When supplied
        # locally, it must agree across both watches.
        require(obs.get('local_client', {}).get('label') == next_obs.get('local_client', {}).get('label'),
                'Different client labels')
        closure = diagnostics.closed_watch(obs, next_obs, target)
        result['closed_watch'] = {k: closure[k] for k in CLOSED}
    return result


CLOSED = {'planned', 'confirmed', 'uplink_confirmed', 'downlink_confirmed'}
FIVE = {'planned', 'snapshots', 'echo_eligible', 'downlinks_echoed', 'round_trips',
        'next_window', 'final_without_return_window'}
COUNTS = {'reports_expected', 'reports_received', 'turns_planned', 'turns_logged',
          'trigger_exceptions', 'covered_turns', 'confirmed', 'outside_coverage',
          'uplink_received', 'uplink_planned', 'downlink_confirmed', 'downlink_planned',
          'record_bytes'}


def counts(obj, keys):
    require(all(type(obj[k]) is int and obj[k] >= 0 for k in keys), 'Invalid counter')


def check_summary(d, plan):
    five = d['calendar'] in ('five', 'five3', 'sr', 'mr', 'lr')
    fields = COUNTS | {'board', 'origin', 'transport', 'calendar'}
    if five:
        fields.add('five_seconds')
        if 'closed_watch' in d:
            fields.add('closed_watch')
    require(set(d) == fields, 'Diagnostic fields')
    spec = plan['nodes'][d['board']]
    radio = spec['interfaces']['lora0']
    require(spec['pps'] and 'no shutdown' in radio and any(s.startswith('access ') for s in radio),
            'Invalid target')
    counts(d, COUNTS)
    beats = d['reports_expected'] + 1
    require(d['origin'] in ('virtual', 'bench') and 2 <= beats <= 60 and
            d['record_bytes'] in (16, 50) and
            (d['transport'] == 'QKA' and (five or d['calendar'] in ('base', 'swap', 'alternate'))
             or d['transport'] == 'QK9' and d['calendar'] == 'base' and
             d['record_bytes'] == 50 and beats in (2, 7)), 'Profile')
    require(d['reports_received'] < beats and
            d['trigger_exceptions'] <= d['turns_logged'] <= d['turns_planned'] == 29 * beats and
            d['uplink_received'] <= d['uplink_planned'] == 15 * beats and
            d['downlink_confirmed'] <= d['downlink_planned'] == 14 * beats and
            d['reports_received'] <= d['uplink_received'] and
            d['uplink_received'] + d['downlink_confirmed'] <= d['turns_logged'] and
            d['confirmed'] <= d['uplink_received'] + d['downlink_confirmed'] and
            d['confirmed'] <= d['covered_turns'] <= min(29*d['reports_received'], d['turns_logged']) and
            d['covered_turns'] % 29 == 0 and
            d['outside_coverage'] == 29 * beats - d['covered_turns'], 'Inconsistent totals')
    if five:
        f = d['five_seconds']
        require(set(f) == FIVE, 'Five-second fields')
        counts(f, FIVE)
        require(f['snapshots'] <= f['planned'] == 2 * beats and
                f['echo_eligible'] == 2 * beats - 1 and f['final_without_return_window'] == 1 and
                f['next_window'] <= f['round_trips'] <= f['downlinks_echoed'] <=
                min(f['echo_eligible'], f['snapshots']), 'Inconsistent windows')
    if 'closed_watch' in d:
        c = d['closed_watch']
        require(set(c) == CLOSED, 'Closure fields')
        counts(c, CLOSED)
        require(c['planned'] == d['turns_planned'] == d['turns_logged'] and
                c['uplink_confirmed'] <= d['uplink_received'] and
                c['downlink_confirmed'] == d['downlink_confirmed'] and
                d['confirmed'] <= c['confirmed'] <= d['confirmed'] + d['outside_coverage'] and
                c['confirmed'] == c['uplink_confirmed'] + c['downlink_confirmed'], 'Closure counts')


def seal(body):
    return dict(body, sha256=hashlib.sha256(encode(body)).hexdigest())


def verify(package):
    require(package['format'] == FORMAT and set(package) in (
        {'format', 'twin', 'sha256'}, {'format', 'twin', 'diagnostics', 'sha256'}), 'Schema')
    body = {k: v for k, v in package.items() if k != 'sha256'}
    require(package == seal(body), 'Checksum')
    clean, _ = sanitize(package['twin'])
    require(encode(clean) == encode(package['twin']), 'Private or noncanonical twin')
    if 'diagnostics' in package:
        check_summary(package['diagnostics'], clean)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='command', required=True)
    descriptions = {
        'create': 'write a new package from a twin and optional tower.json',
        'verify': 'check the digest, twin and diagnostic counts',
        'inspect': 'verify and print the entire package for review',
        'import': 'verify and write JSON files into a new directory',
    }
    for action, description in descriptions.items():
        p = commands.add_parser(action, help=description)
        p.add_argument('package', type=Path)
        if action == 'create':
            p.add_argument('--twin', required=True, type=Path)
            p.add_argument('--tower', type=Path, help='matching tower.json')
            p.add_argument('--following', type=Path, help='next tower.json for receipt reconciliation')
        if action == 'import':
            p.add_argument('directory', type=Path, help='new directory for offline review')
    args = cli.parse_args()
    if not __debug__:
        cli.error('Enable Python assertions.')
    try:
        if args.command == 'create':
            if args.following and not args.tower:
                cli.error('--following requires --tower')
            doc = read(args.twin)
            clean, names = sanitize(doc)
            body = dict(format=FORMAT, twin=clean)
            if args.tower:
                body['diagnostics'] = summarize(args.twin, doc, names, args.tower, args.following)
            package = seal(body)
        else:
            package = read(args.package)
        verify(package)
        if args.command == 'create':
            write(args.package, package)
        elif args.command == 'import':
            args.directory.mkdir(mode=0o700)
            for key in ('twin', 'diagnostics'):
                if key in package:
                    write(args.directory / (key + '.json'), package[key])
        elif args.command == 'inspect':
            print(json.dumps(package, indent=2, sort_keys=True))
            return
        print(FORMAT, package['sha256'])
    except OSError:
        cli.error('Check input files and use a fresh output path.')
    except (ValueError, TypeError, LookupError, AttributeError, ArithmeticError, RecursionError, AssertionError, struct.error):
        # Compiler exceptions can include a private hostname or a full command.
        cli.error('Invalid or unsupported input. Check schema, roles, binding, counters and digest.')


if __name__ == '__main__':
    main()
