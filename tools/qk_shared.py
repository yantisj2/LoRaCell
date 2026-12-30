#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Full-cell shared fallback and independent-PPS routing experiments. Offline only."""
import argparse
from collections import Counter, deque
import math
import random

import numpy as np

import qk_cell as q

PEOPLE = (4, 4, 4, 2, 2)  # per row
PLANS = {'base': q.BASE, 'demand': (16, 8, 8, 2, 2), 'plus': (16, 12, 12, 2, 2),
         'wide': (16, 16, 16, 2, 2), 'limit': (16, 16, 16, 4, 4),
         'four': (16, 16, 16, 8, 8)}
POLICIES = ('private', 'device', 'pairs', 'fourway', 'split', 'random', 'surge')
QK_COST = q.rolling(q.QK, 367) + 367*10000
SHOCK = 12
RECOVER = 32
END = 48
DRAIN = 16


def population(plan):
    """Owner, PHY class, and lane order. Distribute a client's lanes over rows."""
    rows = PLANS[plan]
    owners, types, order = [], [], []
    for row in range(16):
        start = 0
        for i, n in enumerate(rows):
            people = PEOPLE[i]
            for slot in range(n):
                j, col = divmod(slot, people)
                owners.append(start+((row+3*j) % 16)*people+(col+row) % people)
                types.append(i)
                order.append(j)
            start += people*16
    return np.array(owners), np.array(types), np.array(order)


def group_size(policy, i):
    if policy == 'split':
        return 2 if i < 3 else 1
    return {'pairs': 2, 'random': 2, 'fourway': 4, 'surge': 2}.get(policy, 1)


def rescue_schedule(plan, epoch, expanded):
    """Physical paired slots. Yield bank, user, SF, start and end in epoch ms."""
    primary = budget(plan, 'pairs')['primary_ms']
    for row, beat in enumerate(q.BEATS):
        start = 10000*beat + 1200 + primary
        for bank in range(1 + int(expanded)):
            base = 0
            for i, count in enumerate(PEOPLE):
                for pair in range(count//2):
                    client = base+row*count+2*pair+((epoch+bank) % 2)
                    end = start+q.WIDTH[i][1]
                    yield bank, client, q.ALT[i], start, end
                    start = end
                base += 16*count
        if start > 10000*beat + 8800:
            raise ValueError('expanded row exceeds the available receive time')


def budget(plan, policy):
    counts = PLANS[plan]
    prim = sum(n*w[0] for n, w in zip(counts, q.WIDTH))
    banks = counts if policy == 'private' else [
        people/group_size(policy, i) for i, people in enumerate(PEOPLE)]
    # For four-way sharing the two edge half-slots use alternate rows.
    rescue = int(sum(n*w[1] for n, w in zip(banks, q.WIDTH)))
    peak = rescue + (30 if policy == 'fourway' else 0)
    if policy == 'surge':
        peak = budget(plan, 'device')['fallback_ms']
    n = sum(counts)*16
    page = q.charge(8, 96+n//8)
    return dict(lanes=n, bytes=q.payload(counts)*16, primary_ms=prim,
                fallback_slots=int(16*sum(banks)), fallback_ms=rescue,
                worst_row_ms=prim+peak, page_bytes=96+n//8, page_us=page,
                carrier_charged_us=QK_COST, cell_charged_us=21*(page+q.EXTRA))


def admission():
    for name in PLANS:
        for policy in POLICIES:
            q.emit('space', plan=name, policy=policy, **budget(name, policy))
    for sf in q.SFS:
        q.emit('encryption', sf=sf, app=16, link_us=q.rf(sf, 40),
               inner_us=q.rf(sf, 64), batched_four_us=q.rf(sf, 88))


def pooled(policy, ready, owner, phy, birth, last, t, page, surge, draw):
    """Schedule at most one alternate per owner. Return sends and collisions."""
    if policy == 'private':
        return ready, np.zeros_like(ready)
    trials = ready.shape[0]
    # Oldest pending wins. Rotate ties by lane to avoid permanent starvation.
    clients = owner[None, :] + np.arange(trials)[:, None]*256
    r, c = np.where(ready)
    who = clients[r, c]
    elected = np.zeros_like(ready)
    clash = np.zeros_like(ready)
    if not len(who):
        return elected, clash
    key = (birth[r, c]*1000 + (last[r, c]+1))*2048 + (c-t) % ready.shape[1]
    minimum = np.full(trials*256, np.iinfo(np.int64).max)
    np.minimum.at(minimum, who, key)
    first = minimum[who] == key
    r, c, who = r[first], c[first], who[first]
    if policy == 'random':
        # Independent redraw within the entire PHY bank every epoch.
        # Compare against rotation with the same number of physical slots.
        offsets = np.cumsum((0,)+PEOPLE[:-1])*8
        sizes = np.array(PEOPLE)*8
        k = r*128 + offsets[phy[c]] + (draw[r, owner[c]]*sizes[phy[c]]).astype(int)
        clash[r, c] = np.bincount(k)[k] > 1
        elected[r, c] = True
    else:
        divisor = np.array([group_size(policy, i) for i in range(5)])[phy[c]]
        ok = (who+t) % divisor == 0
        if policy == 'surge':
            ok |= surge[r] & page[r, c]
        elected[r[ok], c[ok]] = True
    return elected, clash


def summarize(vals):
    return round(100*float(np.mean(vals)), 3) if len(vals) else None


def run(plan, policy, fraction, scenario, trials, seed, ramp=False, trigger=16, layout=None):
    """Common random numbers. All loss cohorts contain whole clients, never isolated lanes."""
    if layout is None:
        owner, phy, order = population(plan)
        sfs, alt, app = q.SFS, q.ALT, q.APP
    else:
        owner, phy, order, sfs, alt, app = layout
        if policy == 'random':
            raise ValueError('random pool sizes refer to the original 256 clients')
    participants = int(max(owner))+1
    n = len(owner)
    shape = (trials, n)
    rng = np.random.default_rng(seed)
    device = (trials, participants)
    rank = rng.random(device).argsort(axis=1).argsort(axis=1)
    hit = rank[:, owner] < round(participants*fraction)
    affected = rank < round(participants*fraction)
    page_size = 96+(n+7)//8
    required = np.array([q.THRESH[i] for i in sfs])[phy]
    stronger = np.array([q.THRESH[i] for i in alt])[phy]
    levels = np.array(q.POWER)[phy]
    size = np.array(app)[phy]
    air = np.array([q.rf(sfs[i], app[i]+24) for i in range(5)])[phy]
    rescue_air = np.array([q.rf(alt[i], app[i]+24) for i in range(5)])[phy]
    phase = rng.integers(3, size=shape)
    pending = np.full(shape, -1)
    waiting = pending.copy()
    sent = pending.copy()
    last_page = np.zeros(shape, int)
    accepted = np.zeros(shape, bool)
    negative = accepted.copy()
    backup = accepted.copy()
    attempts = np.zeros(shape, int)
    streak = attempts.copy()
    margin = attempts.copy()
    slow = np.zeros(device)
    surge = np.zeros(trials, int)
    first = np.full(device, 999)
    totals = Counter()
    by_sf = np.zeros((3, 5), dtype=np.int64)
    for t in range(END+DRAIN):
        event = SHOCK <= t < RECOVER
        shock = hit & event
        slow = .65*slow + math.sqrt(1-.65**2)*rng.normal(0, 4, device)
        down = levels+slow[:, owner]-4*shock
        up = down-11*shock
        heard = (down+rng.normal(0, 4, device)[:, owner] >= q.THRESH[8])
        keep = .97*math.exp(-.055*(.1+q.rf(8, page_size)/1e6))
        page = heard & (rng.random(device)[:, owner] < keep)
        if scenario == 'page_loss' and SHOCK+1 <= t < SHOCK+6:
            page &= ~hit
        high = down+rng.normal(0, 2, device)[:, owner]-required >= 12
        fa = rng.normal(0, 4, shape)
        erasure = rng.random(shape)
        other = rng.random(shape)
        collision = rng.random(shape) < .02
        lottery = rng.random(device)
        last_page[page] = t
        ack = page & accepted
        nack = page & ~accepted & ~negative & (pending >= 0)
        streak[ack & backup] += 1
        streak[nack & backup] = 0
        negative[nack] = True
        backup[nack & (attempts >= 2)] = True
        pending[ack] = -1
        accepted[ack] = False
        margin = np.where(high, margin+1, 0)
        backup[(pending < 0) & (streak >= 2) & (margin >= 3)] = False

        # A shock cohort is offered either one report per affected device
        # (forced primary failure), or continuous arrivals across the cell.
        if scenario == 'burst':
            arrive = hit & (order == 0) & (t == SHOCK)
        else:
            arrive = ((phase == t % 3) | (scenario == 'saturated')) & (t < END)
        if scenario == 'sensors':
            arrive &= order == 0
        totals['offered'] += int(arrive.sum())
        totals['coalesced'] += int((arrive & (waiting >= 0)).sum())
        totals['shock_offered'] += int((arrive & shock).sum())
        by_sf[0] += np.bincount(phy[np.where(arrive & shock)[1]], minlength=5)
        waiting[arrive] = t
        free = (pending < 0) & (waiting >= 0)
        delay = np.where(attempts >= 4, 8, 1)
        if ramp:
            delay[attempts == 4] = 2
            delay[attempts == 5] = 4
        ready = (free | (negative & (t-sent >= delay))) & (t-last_page < 3)
        cand = ready & backup
        selected, clash = pooled(policy, cand, owner, phy,
                                  np.where(free, waiting, pending), sent, t, page, surge > 0, lottery)
        tx = (ready & ~backup) | selected
        new = tx & free
        pending[new] = waiting[new]
        waiting[new] = -1
        attempts[new] = 0
        sent[tx] = t
        negative[tx] = False
        attempts[tx] += 1
        assert not np.any(tx & accepted)
        duration = np.where(selected, rescue_air, air)
        direct = (up+fa >= np.where(selected, stronger, required)) & (
            erasure < .97*np.exp(-.055*(.1+duration/1e6)))
        if scenario == 'burst':
            direct &= selected
        direct &= ~collision
        # One additional nearby RX forwards in time on some non-common
        # failures. It cannot correct a hard collision.
        extra = {'collector': .90, 'partial': .50}.get(scenario, 0)
        remote = ~direct & ~collision & (other < extra)
        success = tx & ~clash & (direct | remote)
        accepted[success] = True
        totals['tx'] += int(tx.sum())
        totals['collisions'] += int(clash.sum())
        totals['fallback'] += int(selected.sum())
        totals['wait_lane_epochs'] += int((cand & ~selected).sum())
        totals['rx_only'] += int((success & remote).sum())
        totals['delivered'] += int(success.sum())
        totals['bytes'] += int((success*size).sum())
        totals['rf_us'] += int(duration[tx].sum())
        cohort = success & hit & (pending >= SHOCK) & (pending < RECOVER)
        totals['shock_delivered'] += int(cohort.sum())
        totals['shock_bytes'] += int((cohort*size).sum())
        totals['shock_in3'] += int((cohort & (t-pending <= 3)).sum())
        rr, cc = np.where(cohort)
        by_sf[1] += np.bincount(phy[cc], minlength=5)
        by_sf[2] += np.bincount(phy[cc[t-pending[rr, cc] <= 3]], minlength=5)
        np.minimum.at(first, (rr, owner[cc]), t-SHOCK)
        if policy == 'surge':
            totals['extra_bank_epochs'] += int((surge > 0).sum())
            totals['during_extra'] += int((surge > 0).sum())*event
            surge = np.where((success & selected).sum(axis=1) >= trigger, 3, np.maximum(0, surge-1))
    totals['open'] = int(((pending >= 0) & ~accepted).sum()+ (waiting >= 0).sum())
    assert totals['offered'] == totals['delivered']+totals['open']+totals['coalesced']
    first = first[affected]
    denom = totals['shock_offered']
    return dict(plan=plan, policy=policy, scenario=scenario, fraction=fraction, trials=trials, ramp=ramp,
                trigger=trigger if policy == 'surge' else None,
                shock_by_sf=dict(zip(('offered', 'delivered', 'in3'), by_sf.tolist())),
                totals=dict(totals), first_by3_pct=summarize(first <= 3),
                first_by6_pct=summarize(first <= 6), first_missing=int((first == 999).sum()),
                p95_first=int(np.quantile(first, .95, method='inverted_cdf')) if len(first) else None,
                shock_pct=round(100*totals['shock_delivered']/denom, 3) if denom else None,
                shock_in3_pct=round(100*totals['shock_in3']/denom, 3) if denom else None,
                delivered_pct=round(100*totals['delivered']/totals['offered'], 3))


def pools(trials, seed):
    for fraction in (.25, .5, 1):
        for policy in POLICIES:
            q.emit('pool', **run('base', policy, fraction, 'burst', trials, seed))
    for scenario in ('burst', 'sensors', 'fade', 'normal', 'partial', 'page_loss', 'saturated'):
        for policy in ('device', 'pairs', 'surge'):
            q.emit('pool', **run('wide', policy, 0 if scenario == 'normal' else 1,
                                 scenario, trials, seed, ramp=True))
    for trigger in (8, 32, 64):
        for scenario in ('normal', 'sensors', 'fade'):
            q.emit('pool', **run('wide', 'surge', 0 if scenario == 'normal' else 1,
                                 scenario, trials, seed, ramp=True, trigger=trigger))
    for plan in ('base', 'demand'):
        for scenario in ('sensors', 'fade', 'normal'):
            for policy in ('private', 'surge'):
                if budget(plan, policy)['worst_row_ms'] <= 7600:
                    q.emit('pool', **run(plan, policy, 0 if scenario == 'normal' else 1,
                                         scenario, trials, seed, ramp=True))
    for policy in ('device', 'pairs', 'surge'):
        q.emit('pool', **run('wide', policy, 1, 'burst', trials, seed))
    for plan in ('base', 'plus', 'wide', 'limit'):
        for scenario, fraction in [('normal', 0), ('fade', .5), ('fade', 1),
                                   ('sensors', 1), ('partial', 1), ('collector', 1),
                                   ('page_loss', 1), ('saturated', 1)]:
            for policy in POLICIES:
                if budget(plan, policy)['worst_row_ms'] > 7600:
                    continue
                if plan in ('plus', 'limit') and policy not in ('device', 'pairs', 'surge'):
                    continue
                if scenario not in ('fade', 'normal') and policy in ('random', 'fourway', 'split'):
                    continue
                q.emit('pool', **run(plan, policy, fraction, scenario, trials, seed))


def receiver_queue(trials, seed):
    # The head forwards original link ciphertext plus 16 B context and a
    # 16 B transport tag. Count service through the next page cutoff.
    entries = []
    plan = PLANS['wide']
    for beat in q.BEATS:
        start = beat*10+1.2
        for i, n in enumerate(plan):
            for _ in range(n):
                start += q.WIDTH[i][0]/1000
                entries.append((start, q.APP[i]+56))
    for load, small in [(1/3, True), (1/3, False), (1, False)]:
        for rate in (100, 400, 1000, 2000):
            r = random.Random(seed)
            free = 0
            stats = Counter()
            for epoch in range(trials*10):
                for start, length in entries:
                    if r.random() > load:
                        continue
                    size = 72 if small else length
                    now = start+epoch*180
                    stats['frames'] += 1
                    stats['bytes'] += size
                    free = max(free, now)+size/rate
                    stats['on_time'] += int(free <= (epoch+1)*180-.5)
            q.emit('collector', load=load, small=small, Bps=rate, epochs=trials*10,
                   counts=dict(stats), on_time_pct=round(100*stats['on_time']/stats['frames'], 3),
                   trailing_s=round(max(0, free-trials*10*180), 3))


# Directed service in each direction per 180 s epoch. Each logical record
# is 48 B. A 24 B wrapper includes sequence, cumulative reverse ACK and AEAD.
# BLE is local to each radio head except in the explicit short-link case.
LINKS = {
    'ip': (0, 10000, .999),
    'ble_short': (0, 400, .99),
    'shared7': (7, 1, .95),
    'ble_dual7': (7, 6, .95),
    'ble_dual9': (9, 2, .95),
}


def route_budget(link):
    sf, service, _ = LINKS[link]
    if not sf:
        return dict(records=service*180//72, tx_us=0, window_us=0)
    cost = service*q.charge(sf, 216)
    if link == 'shared7':
        assert cost+q.charge(8, 48)+q.charge(7, 88) <= q.EXTRA
    else:
        assert 2*service*(q.rf(sf, 216)+41000) <= 2800000
    return dict(records=service*4, tx_us=cost, window_us=cost*21)


def route_trial(link, share, fault, seed, epochs=480, compact=False):
    """Two opposing flows, one server per direction, no imported clock."""
    sf, _, keep = LINKS[link]
    cap = LINKS[link][1] if sf else route_budget(link)['records']
    sizes = (48, 48, 48, 24 if compact else 48)
    rng = random.Random(seed)
    path = random.Random(seed+7919)
    queue = [[deque() for _ in range(4)] for _ in range(2)]
    local = [[deque(), deque()] for _ in range(2)]
    stats = Counter()
    times = [[], [], []]
    # Input classes are handoff (request and return grant authorization),
    # inter-cell message, and remote sensor report. Deadlines in epochs.
    ttl = (10, 10, 10, 20)
    names = ('move', 'move', 'peer', 'sensor')
    for t in range(epochs):
        pps = (not (fault == 'pps' and 100 <= t % 240 < 105), True)
        transport = not (fault == 'outage' and 100 <= t % 240 < 110)
        for d in range(2):
            # One reserved local grant and one dedicated message slot per
            # tower. Store putative return receipts in the next uplink.
            for k in range(2):
                fifo = local[d][k]
                while fifo and t-fifo[0][0] >= 10:
                    fifo.popleft()
                    stats[names[k+1]+'_expired'] += 1
                if fifo and pps[d]:
                    born, earliest = fifo[0]
                    if earliest <= t:
                        if path.random() < .90:
                            fifo.popleft()
                            stats[names[k+1]+'_ok'] += 1
                            times[k].append(t-born)
                        else:
                            fifo[0] = (born, t+1 if k == 0 else t+3)
            # Poisson means 2 handoffs and 10 peer messages/hour/direction.
            for k, per_epoch in ((0, .1), (2, .5)):
                tick = rng.expovariate(per_epoch)
                while tick < 1:
                    if pps[d]:
                        queue[d][k].append(t)
                        stats[names[k]+'_offered'] += 1
                    else:
                        stats[names[k]+'_blocked'] += 1
                    tick += rng.expovariate(per_epoch)
            # 256 periodic nine-minute sensors. Randomly mark the fraction
            # requiring transport to another cell, independent each epoch.
            for _ in range(85 + int(t % 3 == 0)):
                if rng.random() < share:
                    if pps[d]:
                        queue[d][3].append(t)
                        stats['sensor_offered'] += 1
                    else:
                        stats['sensor_blocked'] += 1
        staged = []
        for d in range(2):
            for k, fifo in enumerate(queue[d]):
                while fifo and t-fifo[0] >= ttl[k]:
                    fifo.popleft()
                    stats[names[k]+'_expired'] += 1
            if not transport or (sf and not all(pps)):
                continue
            # One packet-wide loss for LoRa. IP and direct BLE use per-record
            # service. Failed items stay at the head until next epoch.
            sent = 0
            retry = [[] for _ in range(4)]
            while sent < cap:
                packet = []
                used = 0
                for k in (1, 0, 2, 3):
                    while used+sizes[k] <= (192 if sf else 48) and queue[d][k]:
                        packet.append((k, queue[d][k].popleft()))
                        used += sizes[k]
                if not packet:
                    break
                sent += 1
                if sf:
                    stats['rf_us'] += q.charge(sf, 24+used)
                if path.random() < keep:
                    staged.extend((k, 1-d, born) for k, born in packet)
                else:
                    for k, born in packet:
                        retry[k].append(born)
            for k, failed in enumerate(retry):
                queue[d][k].extendleft(reversed(failed))
        for k, d, born in staged:
            if k == 0:
                queue[d][1].append(born)
                if len(queue[d][1]) > 1 and born < queue[d][1][-2]:
                    queue[d][1] = deque(sorted(queue[d][1]))
            elif k < 3:
                local[d][k-1].append((born, t+1))
                if len(local[d][k-1]) > 1 and born < local[d][k-1][-2][0]:
                    local[d][k-1] = deque(sorted(local[d][k-1]))
            else:
                stats['sensor_ok'] += 1
                times[2].append(t-born)
    for d in range(2):
        for k, fifo in enumerate(queue[d]):
            stats[names[k]+'_open'] += len(fifo)
        for k, fifo in enumerate(local[d]):
            stats[names[k+1]+'_open'] += len(fifo)
    for name in set(names):
        assert stats[name+'_offered'] == sum(stats[name+'_'+s] for s in ('ok','expired','open'))
    return stats, times


def routes(trials, seed):
    for link in LINKS:
        q.emit('backhaul_budget', link=link, **route_budget(link))
        cases = [(.02, 'none', False), (.1, 'none', False), (.25, 'none', False),
                 (1, 'none', False), (.1, 'outage', False), (.1, 'pps', False)]
        if LINKS[link][0]:
            cases.extend((share, 'none', True) for share in (.1, .25, 1))
        for share, fault, compact in cases:
            samples = [[], [], []]
            total = Counter()
            for i in range(trials):
                stats, delays = route_trial(link, share, fault, seed+i, compact=compact)
                total.update(stats)
                for bucket, values in zip(samples, delays):
                    bucket.extend(values)
            q.emit('route', link=link, share=share, fault=fault, trials=trials, compact=compact,
                   counts=dict(total), p95_epochs=[q.quantile(x, .95) for x in samples],
                   success_pct=[round(100*total[k+'_ok']/total[k+'_offered'], 3)
                                for k in ('move','peer','sensor')])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed', type=int, default=1710)
    p.add_argument('--trials', type=int, default=24)
    p.add_argument('--only', choices=['capacity', 'pools', 'collector', 'routes'])
    a = p.parse_args()
    if a.trials <= 0:
        p.error('positive trial count required')
    q.emit('inputs', seed=a.seed, trials=a.trials, numpy=np.__version__)
    if a.only in (None, 'capacity'):
        admission()
    if a.only in (None, 'pools'):
        pools(a.trials, a.seed)
    if a.only in (None, 'collector'):
        receiver_queue(a.trials, a.seed)
    if a.only in (None, 'routes'):
        routes(a.trials, a.seed)


if __name__ == '__main__':
    main()
