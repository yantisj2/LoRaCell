#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline 64-client scope check with conservative slot widths. No target dependencies."""
import argparse
from collections import Counter

import numpy as np

import qk_cell as q
import qk_delivery as delivery
import qk_shared as shared

PROFILES = {
    'start': ((7, 7, 7, 8, 9), (9, 9, 9, 9, 10), (64, 64, 64, 32, 16)),
    'fast': (tuple(q.SFS), q.ALT, q.APP),
}
PRIMARY = 180
RESCUE = 260


def layout(plan):
    users, classes, orders = [], [], []
    for row in range(16):
        for i, count in enumerate((4, 2, 2)):
            for j in range(count):
                users.append(16*i+(row+3*j) % 16)
                classes.append(i)
                orders.append(j)
        users.append(48+8*(row % 2)+row//2)
        classes.append(3+row % 2)
        orders.append(0)
    return np.array(users), np.array(classes), np.array(orders), *PROFILES[plan]


def physical(plan, epoch, expanded):
    users, classes, _, sfs, alt, sizes = layout(plan)
    for row, beat in enumerate(q.BEATS):
        start = beat*10000+1200
        for lane in range(9*row, 9*row+9):
            i = classes[lane]
            yield int(users[lane]), lane, sfs[i], sizes[i]+24, start, start+PRIMARY
            start += PRIMARY
        for bank in range(1+int(expanded)):
            # Each even/odd pair has a unique group number 0..31.
            for pair in (row, row+16):
                client = 2*pair+(epoch+bank) % 2
                i = min(3, client//16) + int(client >= 56)
                yield client, None, alt[i], sizes[i]+24, start, start+RESCUE
                start += RESCUE
        assert start <= beat*10000+8800


def resources(plan):
    slots = list(physical(plan, 0, True))
    costs = Counter()
    for user, lane, sf, size, _, _ in slots:
        costs[user] += q.charge(sf, size)
    # A client can send a lane only once. Counting every opportunity overbounds.
    return dict(lanes=144, participants=64, page_bytes=114,
                primary_app_bytes=sum(n-24 for _, l, _, n, _, _ in slots if l is not None),
                primary_rf_us=sum(q.rf(sf, n) for _, l, sf, n, _, _ in slots if l is not None),
                worst_client_data_us=22*max(costs.values()),
                min_guard_us=min(1000*(b-a)-q.rf(sf, n) for _, _, sf, n, a, b in slots),
                carrier_charged_us=shared.QK_COST, cell_charged_us=21*(q.charge(8, 114)+q.EXTRA))


def service(seed, trials, rate, frac, grants, period, floor, best_effort=False):
    stats, times = Counter(), []
    peak = 0
    for k in range(trials):
        st, waits = delivery.trial(seed+k, rate, frac, grants, period, 56, True, sf_floor=floor,
                                   best_effort=best_effort)
        peak = max(peak, st.pop('peak_us'))
        stats.update(st)
        times.extend(waits)
    def pct(x, y):
        return round(100*stats[x]/stats[y], 3) if stats[y] else None
    q.emit('service', rate=rate, fraction=frac, grants=grants, period=period, floor=floor,
           best_effort=best_effort,
           counts=dict(stats), peak_us=peak, p95=q.quantile(times, .95),
           delivery=pct('delivered', 'offered'), proof=pct('proved','requested'),
           current=pct('subscriber_received','subscriber_offers'),
           recovered=pct('subscriber_total','subscriber_offers'),
           mean_ms=round(stats['spent_us']/(2*trials*delivery.EPOCHS*1000), 3))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed', type=int, default=1710)
    p.add_argument('--trials', type=int, default=24)
    a = p.parse_args()
    if a.trials < 1:
        p.error('positive trials required')
    q.emit('inputs', seed=a.seed, trials=a.trials, numpy=np.__version__)
    for plan in PROFILES:
        q.emit('capacity', plan=plan, **resources(plan))
        for scenario in ('normal', 'sensors', 'burst', 'fade', 'page_loss', 'partial'):
            for policy, threshold in [('device', 4), ('pairs', 4), ('surge', 4), ('surge', 8)]:
                q.emit('radio', **shared.run(plan, policy, int(scenario != 'normal'), scenario,
                                              a.trials, a.seed, True, threshold, layout(plan)))
    for floor in (7, 5):
        for rate, fraction in ((10, 0), (10, .1), (10, .25), (10, 1), (20, .1), (30, .25)):
            for grants in (2, 20):
                for period in (3, 6):
                    service(a.seed, a.trials, rate, fraction, grants, period, floor)
                    if floor == 7 and fraction in (0, .1):
                        service(a.seed, a.trials, rate, fraction, grants, period, floor, True)


if __name__ == '__main__':
    main()
