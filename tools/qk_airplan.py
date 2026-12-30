# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Serialized alternative schedules for the zero-margin QK comparison."""
from dataclasses import dataclass
from collections import Counter
from math import ceil

import qk_cell as q
from qk_profiles import PROFILES


@dataclass(frozen=True)
class Plan:
    sr_open_and_leased: int
    access: tuple
    grants: tuple
    guard_ms: int = 90
    pack: bool = True
    sr_protected: int = 0
    protect_weak: bool = False
    trim_trunk: bool = False

    def parcel(self,upstream,index):
        if not self.trim_trunk:
            return 216
        if not upstream:
            return 120
        return 216 if index==0 else 144

    @property
    def extended_us(self):
        return q.rf(8,152) if self.protect_weak else q.rf(7,112)

    def fallback(self,role):
        return 8 if role=='SR' and self.protect_weak else PROFILES[role].fallback


NORMAL = (5,7,9)
CONTROL = (7,8,9)
STRONG = (9,9,10)
PLANS = {
    'trim':Plan(9,(7,8,9),STRONG,trim_trunk=True),
    'trimShield':Plan(9,(6,7,9),STRONG,sr_protected=3,protect_weak=True,trim_trunk=True),
    'shield':Plan(8,NORMAL,STRONG,sr_protected=3,protect_weak=True),
    'shield60':Plan(12,(7,8,10),STRONG,60,sr_protected=4,protect_weak=True),
    'pack':Plan(7,NORMAL,CONTROL),
    'crowd':Plan(14,NORMAL,CONTROL),
    'control':Plan(7,NORMAL,STRONG),
    'mix':Plan(10,NORMAL,STRONG,sr_protected=3),
    'medium':Plan(10,(6,7,9),STRONG),
    'reach':Plan(7,(7,8,9),STRONG),
    'short60':Plan(14,(7,9,10),STRONG,60),
    'short45':Plan(16,(7,9,10),STRONG,45),
}


def frame(plan,row,ble_bps):
    """Size a full branch for its longest legal packets, not average traffic."""
    roles = ('SR','MR','LR')
    data = dict(zip(roles,plan.access))
    grant = dict(zip(roles,plan.grants))
    guard = plan.guard_ms*1000
    # Extra selector history and bitmap space for the double SR downlink.
    grant_us = {r:q.rf(grant[r],160 if r=='SR' else 128) for r in roles}
    start = max(1200000,460000+sum(grant_us.values())+3*90000)
    t = start
    events = []
    tx = Counter()
    bursts = [*grant_us.values(),q.rf(9,240),q.rf(7,248),max(q.QK)]
    def width(sf,size):
        bursts.append(q.rf(sf,size))
        return bursts[-1]+guard

    # F2 replaces one D in each cell. The original frame skipped the final
    # D at runtime but still advanced time through the empty position.
    seen = Counter()
    relay = Counter()
    capacity = {}
    for kind,role,n in row:
        if kind=='R':
            size = plan.parcel(role.endswith('>'),relay[role])
            capacity[t] = size
            relay[role] += 1
            w = width(7 if 'SR' in role else 9,size)
            tx[{'SR>':'SR','LR>':'LR','<LR':'MR','<SR':'LR'}[role]] += 1
        else:
            p = PROFILES[role]
            sr = role=='SR'
            dl_bytes = 108 if sr and plan.pack else 64
            if kind=='U':
                n = plan.sr_open_and_leased if sr else n
                w = width(data[role],112 if sr else 72)
            elif kind=='D':
                if n>1 and (role!='SR' or n==4):
                    n -= 1
                tx[role] += n
                w = width(data[role],dl_bytes)
            elif kind=='P':
                # Loaned SR positions must accommodate a full two-post UL.
                # Management beats use these windows instead of primaries.
                mgmt = q.rf(p.control,248 if sr else 240)+90000
                w = max(width(p.sf,112 if sr else 88),ceil(mgmt/n))
            elif kind=='F':
                for _ in range(n):
                    seen[role] += 1
                    second = seen[role]==2
                    w = width(plan.fallback(role),dl_bytes if second else 88)
                    events.append((kind,role,t,1,w))
                    t += w
                    tx[role] += second
                continue
            else:
                raise ValueError(kind)
        events.append((kind,role,t,n,w))
        t += n*w
        if kind=='U' and role=='SR' and plan.sr_protected:
            bursts.append(plan.extended_us)
            t += plan.sr_protected*(plan.extended_us+guard-w)
    if t>9700000 or max(bursts)>400000:
        raise ValueError(f'overfull frame, ends at {t} us, largest burst {max(bursts)} us')
    assert tx=={'SR':8,'MR':4,'LR':6} and max(tx.values())+1<=9
    assert all(seen[r]==2 for r in roles)
    for role in ('SR','LR'):
        _,(d,w),(u,_) = [(at,w) for k,r,at,n,w in events if k=='R' and r.strip('<>')==role]
        if 2*ceil(224000000/ble_bps)>u-d-w:
            raise ValueError('BLE staging windows overlap')
    return events,dict(grant_us=grant_us,grant_sf=grant,access_sf=data,guard_us=guard,
                       parcel_bytes=capacity,
                       close_us=t,start_us=start,tx_slots=dict(tx),max_burst_us=max(bursts),
                       min_channel_gap_us=19800000-t)
