# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Validated operator profiles for offline five-second service simulations."""
import argparse
from contextlib import redirect_stdout
import sys
import json
from pathlib import Path
import subprocess
import tempfile

from loracell_config import require
from loracell_discovery import read
from loracell_field_setup import calendar, commission, sweep

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / 'configs/pilot/municipal.json'
FIXED_POLICY = 'idle'
COMMON = {'schema', 'window_seconds', 'atak'}


def profile(path):
    doc = read(path)
    require(type(doc) is dict and COMMON <= doc.keys(), 'Missing pilot profile fields')
    require(type(doc['schema']) is int and doc['schema'] == 1, 'Expected schema 1')
    require(type(doc['window_seconds']) is int and doc['window_seconds'] == 5,
            'Use the tested 5 s service window with a 10 s control frame')
    require(doc['atak'] in ('off', 'shared', 'mobile'), 'ATAK must be off, shared or mobile')
    mobile = doc['atak'] == 'mobile'
    fields = COMMON | ({'dispatch', 'radios_per_tower'} if mobile else set())
    require(set(doc) == fields, 'Unexpected or missing fields for this mode')
    if mobile:
        require(doc['dispatch'] == 'direct', '48 clients require direct gateway links to dispatch')
        calendar(doc['radios_per_tower'])
    return doc


def build(folder, variant=None):
    script = ROOT / 'tools/lc_tak/build.sh'
    subprocess.run(['sh', str(script), str(folder)] + ([variant] if variant else []), check=True)


def fixed_checks(score, shared):
    """Report the existing acceptance gates for one fixed-site pilot run."""
    checks = dict(ordinary_99_pass=bool(score['dm99_runs']))
    if shared:
        checks.update(
            measured_tests_pass=bool(score['all_runs']),
            joint_pass=bool(score['joint_runs']),
            messages_pass=bool(score['address_runs']),
            tracking_pass=bool(score['tracking_runs']),
            points_pass=bool(score['points_runs']),
            coexistence_pass=bool(score['coexist_runs']),
        )
    return checks


def service(folder, mode, load, graph, seed, *, archive_control=False, alert_hubs=()):
    from contextlib import nullcontext
    import loracell_qos as qos
    settings = qos.Policy(tuple(alert_hubs))
    import loracell_balanced as driver
    from loracell_balance_report import evaluate
    import loracell_default5_report as report
    shared = mode == 'shared'
    if shared:
        build(folder)
    jobs = [('civic', 'priority', 'five_seconds')]
    if archive_control:
        jobs.insert(0, ('control', 'stock', 'previous'))
    if shared:
        jobs.append(('auto', 'sparePlusAuto', 'shared'))
    for batch, policy, _ in jobs:
        (folder / batch).mkdir()
        queue = 'pilot' if policy == 'stock' else FIXED_POLICY
        with nullcontext() if policy == 'stock' else qos.service(settings):
            driver.simulate(folder / batch, queue, load, policy, graph, seed)
    # Reuse the study's workload hashes, exact outcome checks and planned denominators.
    rows = report.source(folder, partial=True)
    key = load, graph, seed
    reference = rows[key, 'priority']
    results = {}
    for _, policy, label in jobs:
        row = rows[key, policy]
        queue = 'pilot' if policy == 'stock' else FIXED_POLICY
        x = evaluate(queue, [(row, reference if policy in report.PILOTS else row)])
        results[label] = {k: x[k] for k in (
            'all_planned', 'proof60', 'all_verified', 'dm95_s', 'alarm180', 'alarm_n',
            'fresh', 'samples', 'regional60', 'regional_wanted', 'total_s_h',
            'outer50_s', 'proof95_s', 'regional50_s', 'regional95_s', 'alarm95_s',
            'urgent95_s', 'urgent_in_minute', 'urgent_verified', 'urgent_n')}
        results[label].update(outer_uplink_slots=row['counts']['slots'], queue=queue)
        if policy != 'stock':
            results[label].update(qos=row['qos'], regional_share=settings.share, alert_hubs=settings.hubs)
        results[label].update(fixed_checks(x, label == 'shared'))
        if label == 'shared':
            c = row['counts']
            results[label].update(receipt95_s=x['tak_ack95_s'], dispatch_tracks=(12 if c['full'] else 2) if c['active'] else 0,
                planned=c['tak_n'], receipts=c['tak_ack'], receipts_60=c['tak_60'],
                point_listeners=c['point_listeners'], point_listeners_60=c.get('point60', 0),
                unchanged=bool(x['unchanged_runs']))
    return dict(graph=graph, load=load, seed=seed, five_second_queue=FIXED_POLICY, results=results)


def mobile(folder, settings, seed, scene):
    import loracell_moving as field
    import loracell_moving_city as city
    from loracell_moving_report import pool
    radios = settings['radios_per_tower']
    install = commission(radios, seed)
    require(install['ready_for_simulation'], 'Unconfirmed installation. Reconcile before retry.')
    build(folder / 'field8', 'field8')
    for name in ('city', 'runs'):
        (folder / name).mkdir()
    with redirect_stdout(sys.stderr):
        city.execute((folder / 'city', seed))
        field.run((folder / 'runs', radios, scene, seed, 'direct', True, False))
    row = read(next((folder / 'runs').glob('*.json')))
    ordinary = read(folder / 'city' / f'city-{seed}.json')
    require(row['city_trace'] == ordinary['trace'] and
            row['city_slots'] == field.signature(ordinary['slots']), 'Mismatched city trace')
    scores = pool([row])
    return dict(seed=seed, scene=scene, installation=install, graph='ring',
                ordinary={k: ordinary['counts'][k] for k in
                          ('all_planned','all_verified','proof60','alarm_n','alarm180','samples','fresh')},
                mobile={k: scores[k] for k in ('dm_n','dm_60','dm_ack','receipt95','gateway95',
                        'packmove95','worst','peak','pass_all','budget_pass')})


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=('check', 'run', 'commission', 'study'))
    cli.add_argument('--config', type=Path)
    cli.add_argument('--alert-hubs', type=int, choices=range(4), nargs='+', default=[],
                     help='Permit alarm forwarding to these distinct native hub IDs')
    cli.add_argument('--archive-control', action='store_true',
                     help='Also run the archived 10 s service control for a fixed replay')
    cli.add_argument('--seed', type=int)
    cli.add_argument('--load', choices=('light','event','busy','sensors','municipal'))
    cli.add_argument('--graph', choices=('ring','line','star'))
    cli.add_argument('--scene', choices=('route','stress'))
    args = cli.parse_args(argv)
    if not __debug__:
        cli.error('Enable assertions')
    mobile_path = DEFAULT.with_name('mobile.json')
    try:
        require(args.action != "study" or args.config is None, "Study covers both radio layouts")
        settings = profile(args.config or (mobile_path if args.action == 'commission' else DEFAULT))
        field = settings['atak'] == 'mobile'
        seed = args.seed if args.seed is not None else 61305
        require(0 <= seed <= 2**31-1, 'Invalid seed')
        require(not args.alert_hubs or (args.action=='run' and not field and not args.archive_control
                                       and len(set(args.alert_hubs))==len(args.alert_hubs)),
                '--alert-hubs requires unique IDs on a five-second fixed pilot run')
        require(not args.archive_control or args.action=='run' and not field,
                '--archive-control requires a fixed pilot run')
        require(not args.scene or field and args.action == 'run', '--scene is for mobile runs')
        require(not (args.load or args.graph) or not field and args.action == 'run',
                'Mobile uses the changing ring workload. Use --load and --graph on municipal runs')
        require(args.seed is None or args.action in ('run','commission'), 'No seed option here')
        output = dict(offline=True, control_seconds=10, config=settings)
        if args.action == 'commission':
            require(field, 'Commissioning requires a mobile profile')
            result = commission(settings['radios_per_tower'], seed)
            print(json.dumps(dict(output, installation=result), indent=2))
            return 0 if result['ready_for_simulation'] else 1
        if args.action in ('run','study'):
            root = ROOT / 'artifacts/local'
            root.mkdir(exist_ok=True, parents=True)
            folder = Path(tempfile.mkdtemp(prefix='pilot-', dir=root))
            if args.action == 'study':
                sweep(folder / 'field.csv')
                output = dict(offline=True, study='field commissioning', trials=1024)
            elif field:
                output.update(mobile(folder, settings, seed, args.scene or 'stress'))
            else:
                output.update(service(folder, settings['atak'], args.load or 'municipal',
                                      args.graph or 'ring', seed, archive_control=args.archive_control,
                                      alert_hubs=args.alert_hubs))
            output['artifacts'] = str(folder.relative_to(ROOT))
            (folder / 'result.json').write_text(json.dumps(output, indent=2)+'\n')
        print(json.dumps(output, indent=2))
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        cli.error(str(error))
