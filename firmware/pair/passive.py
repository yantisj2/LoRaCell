# Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Public W12 receive plan and evidence. No access key, admission or TX."""
import re
from collections import Counter
from struct import pack

import carrier


def listen(plan):
    """Encode PHY only. Direction is irrelevant to a passive CRC observer."""
    pattern=plan['pattern']
    token=plan['id']
    if (not re.fullmatch('[0-9a-f]{8}',token) or not int(token,16) or
            plan['version']!=5 or not 2<=plan['beats']<=60 or
            plan['field_bytes'] not in (16,50) or pattern not in carrier.PATTERNS):
        raise ValueError('Bad field plan')
    phy='base' if pattern in ('five','five3') else pattern
    order=plan['order']
    if sorted(order)!=list(range(32)):
        raise ValueError('Bad channel order')
    # Only the public center, length, coding and SF matter. Reject a future
    # change which would break this projection even partway through a watch.
    for n in range(30*(carrier.TRAIN+plan['beats'])):
        if carrier.layout(n,order,phy)!=carrier.layout(n,order,pattern):
            raise ValueError('Observer needs a different PHY')
    args=pack('<IBB',int(token,16),plan['beats'],carrier.PATTERNS.index(phy))+bytes(order)
    return b'QW1 '+args.hex().encode()+b'\n'


def observe(plan,lines):
    """Unique clear-header hits. Missing rows and missed turns stay charged."""
    listen(plan)
    total=carrier.TRAIN+plan['beats']
    hits=set()
    seen=set()
    terminal=None
    timeouts=rejects=header_events=0
    for line in lines:
        if not terminal and re.fullmatch(r'W12 TIMEOUT \d+ \d+ [0-9a-fA-F]{8} \d+ \d+ \d+',line):
            timeouts+=1
            continue
        if not terminal and re.fullmatch(r'W12 REJECT \d+ \d+ \d+ [0-9a-fA-F]{8} \d+ \d+',line):
            rejects+=1
            continue
        if not terminal and line=='W12 HEADER EVENT':
            header_events+=1
            continue
        if terminal or not line.startswith('W12 OBS '):
            raise ValueError('Unexpected observer output')
        if line in ('W12 OBS STOP','W12 OBS END'):
            terminal=line.split()[-1]
            continue
        _,_,token,beat,mask,cumulative=line.split()
        b=int(beat)
        value=int(mask,16)
        if (token!=plan['id'] or not 0<=b<total or (seen and b<=max(seen)) or
                not 0<=value<(2 if b<carrier.TRAIN else 1<<30)):
            raise ValueError('Unrelated or invalid observation')
        seen.add(b)
        hits.update(30*b+j for j in range(30) if value & (1<<j))
        if (int(cumulative)<len(hits) or
                (len(seen)==b+1 and int(cumulative)!=len(hits))):
            raise ValueError('Observer count mismatch')
    classes=Counter('pilot' if n%30==0 else 'uplink' if carrier.uplink(n,plan['pattern'])
                    else 'downlink' for n in hits)
    return dict(timeouts=timeouts,rejects=rejects,header_events=header_events,
                status=terminal or 'missing',missing_rows=total-len(seen),
                pilot=classes['pilot'],uplink=classes['uplink'],downlink=classes['downlink'],
                hits=len(hits),planned=total+29*plan['beats'],positions=sorted(hits))
