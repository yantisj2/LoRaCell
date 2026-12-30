#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Reproduce the corridor comparisons in docs/qk-regions.md as JSON Lines."""
import argparse
import json

import qk_scale as scale


def scenarios(suite):
    # Each case has a label and the overrides for one qk_scale run.
    if suite == 'region':
        for n in (2, 3, 6, 12, 24):
            for link in ('ip', 'mixed', 'ble'):
                yield link, f'--towers {n} --backhaul {link}'
        for policy in ('fixed', 'fast', 'stable'):
            yield policy, f'--routing {policy} --fault'
        for option in ('--forward epoch', '--route spine', '--ble-outage .05',
                       '--ble-Bps 100', '--trunk-sf 9', '--neighbour .8',
                       '--ip-sites 0,2,5,7,10', '--ttl 20'):
            yield 'sensitivity', option
        return

    # Center each branch around its IP hub. Ties go to the lower index.
    def branch(k, dl, rate, ttl=20):
        return (f'--route nearest --ip-every {k} --ip-offset {(k-1)//2} '
                f'--access-dl {dl} --rates {rate} --ttl {ttl}')

    if suite == 'coverage':
        for sf,dl,rate in ((8,2,240), (9,2,240), (9,2,160), (9,2,120), (9,3,80)):
            yield 'range24', branch(4,dl,rate)+f' --cell-budget-s 1800 --reuse mapped --towers 24 --trunk-sf {sf}'
        for option in ('--ttl 10', '--receipts .1', '--receipts .1 --rates 400', '--fault'):
            yield 'mixed24', branch(4,3,240)+' --cell-budget-s 1800 --reuse mapped --towers 24 '+option
    elif suite == 'mapped':
        for k,dl,rate in ((3,4,320), (4,3,240), (4,3,320), (6,2,240)):
            for n in (12,24):
                yield 'mapped', branch(k,dl,rate)+f' --cell-budget-s 1800 --reuse mapped --towers {n}'
        for opt in ('--ttl 10', '--fault', '--trunk-sf 8', '--trunk-sf 9',
                    '--trunk-loss .15', '--ble-outage .05', '--hot .1', '--forward epoch',
                    '--rates 400 --receipts .1'):
            yield 'test', branch(4,3,240)+' --cell-budget-s 1800 --reuse mapped '+opt
    elif suite == 'reference':
        for k,dl in ((3,4), (4,5), (4,3), (4,2), (6,2)):
            for rate in (160, 240, 320):
                yield 'reference', branch(k,dl,rate)+' --cell-budget-s 1800'
        for k,dl in ((3,4), (4,3), (4,2), (6,2)):
            yield 'region24', branch(k,dl,240)+' --towers 24 --cell-budget-s 1800'
        for sf in (7, 8, 9):
            for dl in (2, 3):
                yield 'range', branch(4,dl,160)+f' --trunk-sf {sf} --cell-budget-s 1800'
        for rate in (240, 320, 400, 480):
            yield 'selective', branch(4,3,rate)+' --receipts .1 --cell-budget-s 1800'
        for policy in ('fixed', 'fast', 'stable'):
            yield policy, branch(4,2,240)+f' --routing {policy} --fault --cell-budget-s 1800'
    elif suite == 'budget':
        for k, dl, rate in ((4, 5, 160), (4, 3, 160), (4, 2, 240)):
            for limit in (36, 54, 72, 108):
                yield 'budget', branch(k, dl, rate)+f' --cell-budget-s {limit}'
    elif suite == 'split':
        for k in (3, 4, 6):
            for dl in (5, 4, 3, 2, 1):
                yield 'split', branch(k, dl, 160)
        for k, dl in ((3, 4), (4, 3), (6, 2)):
            yield 'short', branch(k, dl, 160, 10)
            yield 'selective', branch(k, dl, 240)+' --receipts .1'
            yield 'larger', branch(k, dl, 160)+' --towers 24'
    elif suite == 'stress':
        for policy in ('fixed', 'fast', 'stable'):
            yield policy, branch(4, 3, 160)+f' --routing {policy} --fault'
        for option in ('--forward epoch', '--ble-outage .05', '--ble-Bps 100',
                       '--trunk-sf 8', '--trunk-sf 9', '--neighbour .8',
                       '--trunk-loss .15', '--reserve-ms 10', '--ip-offset 0'):
            yield 'stress', branch(4, 3, 160)+' '+option
        for rate in (40, 80, 120, 200, 240):
            yield 'load', branch(4, 3, rate)
        yield 'wired', '--backhaul ip --ttl 20 --rates 160'
        yield 'radio', '--backhaul ble --ttl 20 --rates 160 --access-dl 3'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('suite', choices=['region', 'budget', 'split', 'stress', 'reference', 'mapped', 'coverage'])
    p.add_argument('--seed', type=int, default=1710)
    p.add_argument('--hours', type=int, default=24)
    p.add_argument('--trials', type=int, default=2)
    args = p.parse_args()
    base = (f'--mode dense --hours {args.hours} --trials {args.trials} --seed {args.seed} '
            '--towers 12 --backhaul mixed --rates 40 --cell-budget-s 54 --receipts 1 '
            '--pack-proofs --retry 2 --json')
    for label, changes in scenarios(args.suite):
        argv = (base+' '+changes).split()
        a = scale.arguments(argv)
        row = scale.simulate(a.mode, a.cell_budget_s[0], a.rates[0], a)
        print(json.dumps(dict(label=label, argv=argv, **row), separators=(',', ':')), flush=True)


if __name__ == '__main__':
    main()
