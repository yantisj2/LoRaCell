# Copyright (c) 2026 Jonathan Yantis. MIT. Generated tables CC BY 4.0.
"""Offline field commissioning. No radios, production credentials or live commands."""
from copy import deepcopy
import ctypes as ct
from pathlib import Path
from tempfile import TemporaryDirectory

import loracell_discovery as discovery
import loracell_site_beacons as sites
from loracell_config import require
from loracell_join_size import host
from loracell_pack48 import Schedule, STEP
from loracell_windows import B, waves

CASES = ('normal', 'fade', 'one-way', 'no-report')
TOWERS = ('north', 'south', 'west')


class Assignment(ct.Structure):
    _fields_ = [('generation', ct.c_uint32), ('node', ct.c_uint16), ('parent', ct.c_uint16),
                ('mode', ct.c_uint8), ('access', ct.c_uint8), ('round', ct.c_uint8), ('lane', ct.c_uint8)]


class State(ct.Structure):
    _fields_ = [('active', Assignment), ('candidate', Assignment), ('state', ct.c_uint8)]


def calendar(radios):
    require(type(radios) is int and radios in (2, 3), 'Expected two or three radios per tower')
    schedule = Schedule(radios - 1, 8)
    require(B == 2 * STEP == sites.BEAT == discovery.BEAT * sites.SECOND, 'Incompatible timing')
    require(max(waves.END_US, STEP + schedule.stop) <= sites.OPEN, 'Service overlaps discovery')
    require(sites.LAUNCH + sites.ERROR + sites.AIR + sites.SWITCH <= sites.CLOSE, 'Beacon spill')
    return schedule


def starter():
    base = discovery.read(discovery.ROOT / 'ridge.json')
    # Native-only authority and its standby. Do not inherit the sample legacy bridge.
    del base['nodes']['ridge-mc']
    return base


def inventory(net, radios):
    """Review-only expansion of three confirmed sites into separate physical boards."""
    require(set(net.parent) == set(TOWERS), 'Incomplete commissioning')
    result = deepcopy(net.desired)
    for index, name in enumerate(TOWERS):
        trunk = result['nodes'][name]
        site = trunk['site']
        trunk['features'].append('tower-wifi')
        interfaces = trunk['interfaces']
        interfaces['tower-wifi'] = ['mode access-point', f'profile site-{site}', 'no shutdown']
        interfaces['lora0'] = [x for x in interfaces['lora0'] if not x.startswith('access ')]
        for lane in range(radios - 1):
            cell = 2 + index + lane * 3
            result['nodes'][f'{name}-access-{lane+1}'] = dict(
                node=trunk['node'] + lane + 1, site=site, home=trunk['home'],
                features=['loracell', 'tower-wifi'], pps=True, router=[],
                interfaces={'tower-wifi': ['mode station', f'profile site-{site}', 'no shutdown'],
                            'lora0': [f'access cell {cell} profile mr channel-slot {cell}', 'no shutdown']})
    return result


def exercise_join(lib, node, parent, generation, position, slot):
    """Host C state machine. Verified context and durable storage are fixture inputs."""
    require(lib.lc_join_size() == ct.sizeof(State), 'Wrong host join ABI')
    state = State()
    ptr = ct.byref(state)
    assignment = Assignment(generation, node, parent, 2, position - 1, 0, slot - 1)
    require(lib.lc_claim(ptr, node, 2, 1), 'Claim refused')
    require(lib.lc_stage(ptr, ct.byref(assignment), generation - 1, 1, 1), 'Assignment rejected')
    require(lib.lc_complete(ptr, generation, 1, 1) and state.active.node == node, 'Readback failed')


def check_inventory(lib, trial, radios, sign):
    net = trial.net
    raw, plans = discovery.twin.compile_plan(inventory(net, radios))
    boards = plans[net.desired['plan']]
    generation = net.epoch + 1
    payloads = [discovery.binary.unsigned(b.name, raw[b.name], generation, discovery.PLAN) for b in boards]
    if sign:
        # The development signer verifies its ephemeral signature and negative cases.
        _, signatures = discovery.binary.exercise(payloads)
        require(len(signatures) == len(boards), 'Missing development signatures')
    for b, payload in zip(boards, payloads):
        text = discovery.binary.candidate(payload, (b.home, b.node, b.site), net.epoch,
                                          discovery.PLAN, verified=True)
        require(text == raw[b.name], 'Image changed on decode')
    # Replay each original logical assignment in the host controller. Radio
    # expansion above is a later candidate, never an observed installation.
    for event in trial.events:
        if event['event'] != 'confirmed':
            continue
        child = event['child']
        spec = net.desired['nodes'][child]
        cmds = spec['interfaces']['lora0']
        exercise_join(lib, spec['node'], net.desired['nodes'][event['parent']]['node'],
                      event['epoch'], int(cmds[0].split()[-1]), int(cmds[1].split()[4]))
    for site in {b.site for b in boards}:
        group = [b for b in boards if b.site == site]
        policy = sites.Admission('invite')
        wire = sites.beacon(group, 64, policy=policy)
        key, _, _, cells, _, _ = sites.decode(wire)
        require(len(cells) == (1 if site == 1 else radios-1), 'Wrong beacon inventory')
        for pos, cell in cells.items():
            page = sites.JoinWindow(key, pos, cell, 64, policy, True, True)
            require(sites.request(wire, 'invite', page, 64, 0) == 48, 'No authorized request')
            require(not sites.request(wire, 'invite', None, 64, 0), 'Beacon authorized a join')
    return max(map(len, payloads)) + discovery.binary.SIGNATURE


def campaign(lib, radios, seed, case='normal', *, sign=False):
    require(case in CASES, 'Unknown field scenario')
    calendar(radios)
    base = starter()
    claims = {name: dict(id=201 + i*100, role='tower') for i, name in enumerate(TOWERS)}
    paths = {name: {'ridge-local': [5+2*i, 9+i]} for i, name in enumerate(TOWERS)}
    if case == 'one-way':
        paths['west']['ridge-local'][1] = 100
    trial = discovery.Trial(base, claims, paths, seed, extra=20 if case == 'fade' else 0,
                            lose_report='west' if case == 'no-report' else None)
    report = trial.window(TOWERS)
    complete = report['reason'] == 'complete' and not trial.hold
    largest = check_inventory(lib, trial, radios, sign) if complete else 0
    return dict(seed=seed, case=case, radios=radios, logical_confirmed=report['confirmed'],
                elapsed_s=report['elapsed_s'], reason=report['reason'], hold=bool(trial.hold),
                review_radios=radios * len(TOWERS) if complete else 0,
                largest_candidate_bytes=largest, ready_for_simulation=complete)


def commission(radios, seed):
    with TemporaryDirectory() as folder:
        return campaign(host(folder), radios, seed, sign=True)


def sweep(path, count=128):
    with TemporaryDirectory() as folder:
        lib = host(folder)
        rows = [campaign(lib, r, s, case) for r in (2, 3) for case in CASES
                for s in range(61305, 61305 + count)]
    discovery.save(Path(path), rows)
