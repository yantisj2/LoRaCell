#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Replay an ordered series of QKA watches, including power changes, offline."""
import argparse
import json
from pathlib import Path

import diagnostics as d
from link_losses import analyze
from loracell_config import require


def series(docs,target):
    """Keep each exposure separate. A plan identifies a tower, not a client."""
    out=[]
    seen=set()
    origin=None
    for doc in docs:
        study=analyze([doc],target)
        p,h,reports=d.events(doc,target)
        w,=study['watches']
        origin=origin or study['origin']
        # Virtual commands deliberately reuse a deterministic fixture token.
        # Physical captures must have different session IDs.
        identity=doc['sha256'] if origin=='virtual' else p['id']
        require(study['origin']==origin and identity not in seen,
                'Need distinct sessions of the same origin')
        seen.add(identity)
        maps={}
        # Report b is carried by b+1. Do not count the last tower-only
        # beat as another base exposure in an even-length crossover.
        for b in range(d.TRAIN,d.TRAIN+w['expected']):
            key=w['pattern'] if w['pattern'] in d.carrier.FIVE else 'swap' if d.carrier.swapped(b,w['pattern']) else 'base'
            m=maps.setdefault(key,dict(expected=0,observed=0,ul=0,dl=0,
                ul_returns=0,dl_returns=0,missed={str(j):0 for j in (7,9,17)}))
            m['expected']+=1
            if b not in reports:
                continue
            m['observed']+=1
            m['ul']+=sum(h['L',30*b+j][4] for j in range(1,30) if d.carrier.uplink(j,w['pattern']))
            m['dl']+=reports[b]['downlink']['valid']
            m['ul_returns']+=reports[b]['uplink']['receipts']
            m['dl_returns']+=sum(h['L',30*b+j][5] for j in range(1,30) if not d.carrier.uplink(j,w['pattern']))
            for j in (7,9,17):
                m['missed'][str(j)]+=1-h['L',30*b+j][4]
        for m in maps.values():
            m['confirmed']=m['ul_returns']+m['dl_returns']
            m['planned']=29*m['observed']
        require(sum(m['confirmed'] for m in maps.values())==w['confirmed']['confirmed']
                and sum(m['planned'] for m in maps.values())==w['confirmed']['planned'],
                'Inconsistent crossover evidence')
        data=study['data']
        out.append(dict(**w,origin=origin,client_dbm=study['client_dbm'],maps=maps,
                        tower_ul=dict(received=data['received'],planned=data['total'],
                                      outcomes=data['outcomes'],signal=data['successful_signal'])))
    require(out,'No captures')
    return out


def render(rows):
    print('Origin',rows[0]['origin'])
    print('Run       Drive  Reports  Tower UL    RSSI   Calendar   UL       Confirm   Miss 7/9/17  Outside')
    for r in rows:
        t=r['tower_ul']
        level=t['signal']['median_dbm']
        rx='--' if level is None else f'{level:.1f}'
        for key,m in r['maps'].items():
            n=m['observed']
            missed='/'.join(str(v) for v in m['missed'].values()) if n else '--'
            print(f"{r['session']}  {r['client_dbm']:>4}   {r['received']:>2}/{r['expected']:<2}    "
                  f"{t['received']:>3}/{t['planned']:<3}  {rx:>6}   {key:<6}   "
                  f"{m['ul']:>3}/{15*n:<3}  {m['confirmed']:>3}/{m['planned']:<3}   "
                  f"{missed:<11}  {r['confirmed']['outside_coverage']}")
    print('Reports, tower UL, median decoded UL RSSI (dBm) and outside turns repeat per run.')
    print('Calendar counts use reported beats only. Misses at 7/9/17 each have one trial per such beat.')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('runs',nargs='+',type=Path)
    cli.add_argument('--twin',required=True,type=Path)
    cli.add_argument('--node',required=True)
    cli.add_argument('--manifest',type=Path)
    cli.add_argument('--generation',type=int,default=1)
    cli.add_argument('--plan-version',type=int,default=1)
    cli.add_argument('--json',action='store_true')
    a=cli.parse_args()
    target=d.binding(a.twin,a.node,a.generation,a.plan_version)
    d.desired_image(a.twin,target,a.manifest,a.plan_version)
    result=series((json.loads((p/'tower.json').read_bytes()) for p in a.runs),target)
    if a.json:
        print(json.dumps(result,indent=2))
    else:
        render(result)
