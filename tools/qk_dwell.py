#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline dwell bound and reproducible synthetic hop fixture for regional frames."""
import argparse
from collections import Counter
from functools import lru_cache
import hashlib
import hmac
import json

import qk_cell as q

LIMIT_US = 400000
WINDOW_US = 10000000
# Every other center in the historical 64-index proposal. Logical indices only.
CENTERS = tuple(range(0, 64, 2))
DATA = 5
LINKS = 4  # one TX toward each possible peer at offsets -2,-1,+1,+2
WIDTH = DATA + LINKS


def envelope(info, sf):
    """Bound all possible transmissions, including empty grants/slots filled to max."""
    lengths = dict(qk=max(q.QK), page=q.rf(8,info['page_bytes']), grant=q.rf(8,240),
                   uplink=q.rf(7,88), downlink=q.rf(7,64), fallback=q.rf(9,88))
    if info['bridge']['links']:
        lengths.update(trunk=q.rf(sf,216), binding=q.rf(sf,48), ack=q.rf(sf,24))
    # A guard is silent. Conservatively include a positive per-TX reserve in
    # the occupancy bound, even when it is only an accounting charge.
    longest = max(lengths.values()) + info['reserve_us']
    # No repeat in adjacent beats. The earliest launch is at -200 ms and
    # the last on-air interval ends by +8.8 s (including any reserve below).
    gap = 2*WINDOW_US-200000-8800000
    return dict(limit_us=LIMIT_US, window_us=WINDOW_US, centers=len(CENTERS),
                max_rf_us=lengths, max_window_us=longest, min_reuse_gap_us=gap,
                fits=longest<=LIMIT_US and gap>=WINDOW_US)


def rank(key, label, index):
    prefix = label+index.to_bytes(8,'big',signed=True)
    return sorted(CENTERS, key=lambda c: hmac.digest(key,prefix+bytes([c]),'sha256'))


class Schedule:
    """Absolute time lookup. No use of preceding packet outcomes or neighbor keys."""
    def __init__(self, fixture_key):
        self.timing = hmac.digest(fixture_key,b'QK-fixture','sha256')
        self.plan = hmac.digest(fixture_key,b'regional-fixture','sha256')

    @lru_cache(maxsize=16)
    def block(self, i):
        seq = rank(self.timing,b'beat',i)
        if seq[0] == rank(self.timing,b'beat',i-1)[-1]:
            seq[0],seq[1] = seq[1],seq[0]
        return tuple(seq)

    def qk(self, beat):
        block, pos = divmod(beat,len(CENTERS))
        return self.block(block)[pos]

    @lru_cache(maxsize=16)
    def slots(self, beat):
        # Even beats exclude QK at b-1,b,b+1. Odd beats also exclude the
        # entire neighboring even sets. At least 32-3-2*9=11 choices remain.
        excluded = {self.qk(beat+i) for i in (-1,0,1)}
        if beat%2:
            excluded.update(self.slots(beat-1))
            excluded.update(self.slots(beat+1))
        free = (c for c in rank(self.plan,b'row',beat) if c not in excluded)
        return (self.qk(beat),)+tuple(next(free) for _ in range(WIDTH))


def audit(sites, epochs):
    """Enumerate all potential site TX positions. Client TX uses one lane per beat."""
    total, repetitions = 0, 0
    used = Counter()
    for i in range(sites):
        s = Schedule(hashlib.sha256(f'public-fixture-{i}'.encode()).digest())
        previous = set(s.slots(-1))
        for beat in range(18*epochs):
            current = s.slots(beat)
            active = set(current)
            repetitions += len(previous & active) + len(current)-len(active)
            previous = active
            used.update(current)
            total += len(current)
    if repetitions:
        raise ValueError('same or neighboring beat repeated a center')
    return dict(sites=sites,epochs=epochs,opportunities=total,conflicts=repetitions,
                centers_used=len(used),min_uses=min(used.values()),max_uses=max(used.values()))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sites',type=int,default=3)
    p.add_argument('--epochs',type=int,default=20)
    a = p.parse_args()
    if min(a.sites,a.epochs)<1:
        p.error('sites and epochs must be positive')
    print(json.dumps(audit(a.sites,a.epochs)))
