# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Audit completed two-board traces against the modeled RF and turnaround budget."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

from score import score, layout, distribution, rf


def audit(paths):
    if not __debug__:
        raise RuntimeError("Assertions required")
    totals=Counter()
    events=[]
    guard=[]
    airtime=Counter()
    launches=defaultdict(list)
    runs=set()
    by_sf=defaultdict(Counter)
    residuals=defaultdict(list)
    observed_start=None
    observed_end=None
    for path in paths:
        report=score(path)
        rows=[json.loads(s)[1:] for s in path.read_text().splitlines()]
        plan,=[m for r,m in rows if r=='plan']
        assert plan['id'] not in runs and report['ended'], 'Duplicate or incomplete schedule'
        assert report['board_reports']==2*plan['count'], 'Incomplete evidence'
        runs.add(plan['id'])
        at=plan['start']*1000000
        if observed_start is None:
            observed_start=at
        assert observed_end is None or observed_end<=at, 'Check trace order'
        observed_end=at+plan['count']*500000
        first='H' if plan['direction']=='D' else 'T'
        for sf,item in report['by_sf'].items():
            by_sf[sf].update(item)
            totals.update(item)
        events.extend(report['cs_5us_exceptions'])
        guard.append(report['guard_us']['min'])
        for role,line in rows:
            if role=='plan' or not line.startswith('E '):
                continue
            row=list(map(int,line.split()[2:]))
            n=row[0]
            sf,air,delay=layout(plan,n)
            reply=int(role!=first)
            off=7+4*reply
            if not row[5+reply] or row[off]!=1:
                continue
            if reply:
                air=rf(sf,16)
            target=at+n*500000+80000+reply*delay
            ch=row[3+reply]
            launches[role,ch].append(target)
            airtime[role]+=air
            # Completion includes ramp, command and local polling delays.
            residuals[role].append(row[off+3]-air)
    assert sum(map(len,residuals.values()))==totals['data_tx']+totals['ack_tx']
    separation=min((b-a for ts in launches.values() for a,b in zip(ts,ts[1:])),default=None)
    if separation is not None:
        assert separation>=10200000, 'Short center revisit'
    return dict(counts=dict(totals),by_sf=dict(by_sf),transmissions=sum(map(len,residuals.values())),
                ambiguous=sum(not x['outside'] for x in events),outside=sum(x['outside'] for x in events),
                worst_cs_us=max((x['after_us'] for x in events),default=None),
                min_gap_us=min(guard),min_center_revisit_us=separation,role_centers=len(launches),
                active_s=totals['planned']/2,span_s=(observed_end-observed_start)/1e6,
                model_airtime_s={k:v/1e6 for k,v in airtime.items()},
                completion_minus_model_us={r:distribution(v) for r,v in residuals.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',type=Path,nargs='+')
    print(json.dumps(audit(p.parse_args().paths),indent=2))
