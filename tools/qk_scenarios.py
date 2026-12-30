#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Quick comparison of experimental QK frames. Offline, no radio or device input."""
import argparse
from bisect import bisect_left
from collections import Counter, deque
from dataclasses import asdict, dataclass, replace
import json
import random

import qk_cell as q
import qk_delivery as dl

# Per sixteen clients of each class, with the final class split into SF8 and SF9.
@dataclass(frozen=True)
class Frame:
    lanes: tuple
    polls: int
    policy: str
    down_ms: int
    group_period: int


FRAMES = {
    'sensor': Frame((4, 2, 2, 1), 8, 'rotate', 240, 3),
    'balanced': Frame((2, 1, 1, 1), 16, 'rotate', 260, 6),
    'message': Frame((1, 1, 1, 1), 32, 'rotate', 300, 0),
}


@dataclass(frozen=True)
class Load:
    sensors: float
    messages: float
    quiet: int
    quiet_share: float
    burst: int = 0
    periodic: bool = False


# Rates per tower per hour. Observed packet counts are only offered-load proxies.
LOADS = {
    'sensor': Load(320, 5, 16, .04),
    'balanced': Load(160, 15, 32, .15),
    'message': Load(40, 40, 48, .40),
    'wake': Load(0, 0, 64, 1, 64),
    'ripe-day': Load(147, 0, 64, 1),
    'ripe-night': Load(118, 0, 64, 1),
    'ripe-light': Load(197/(115+22/60), 0, 64, 1),
    'rural': Load(0, 0, 0, 0, periodic=True),
    'aspen-low': Load(360, 360, 0, 0),
    'aspen-moderate': Load(1800, 1080, 0, 0),
}
QUIET_MS = 220


def capacity(frame, cell_us=None, reserve_us=10000):
    lanes = sum(frame.lanes)*16
    page = 96+(lanes+64+7)//8
    # Debit the actual cost of the optional commitment against the DL envelope.
    commitment = q.charge(8, page+32)-q.charge(8, page)
    # A 3600 s window can touch parts of 21 control groups spaced 180 s apart.
    page_us = q.rf(8, page)+reserve_us
    mandatory = 21*page_us
    row = sum(frame.lanes)*180 + 4*260 + ((frame.polls+15)//16)*QUIET_MS
    return dict(lanes=lanes, page=page, commitment=commitment,
                row_peak_ms=row, fits_study=(row <= 7600 and
                (cell_us is None or mandatory <= cell_us)), reserve_us=reserve_us,
                page_us=page_us, mandatory_us=mandatory, cell_us=cell_us,
                window_s=3600, groups=21, carrier_rf_us_per_hour=20*sum(q.QK))


def exposure(name, neighbours, shift_ms, occupancy, seed, epochs=120):
    """Potential airtime overlap. Probe all primary and parked positions, with guard gaps."""
    frame = FRAMES[name]
    n = sum(frame.lanes)
    assert capacity(frame)['row_peak_ms']+shift_ms <= 7600
    slots = []
    for i, beat in enumerate(q.BEATS):
        row = beat*10000000 + 1200000
        for j in range(n):
            sf = 7 if j < n-1 else 8+i%2
            slots.append((row+j*180000, q.rf(sf, 40)))
        for k in range(i, frame.polls, 16):
            slots.append((row+n*180000+1040000+(k//16)*QUIET_MS*1000, q.rf(9, 64)))
    # Channel centers are independent uniform surrogates for separate keyed schedules.
    starts = [t+shift_ms*1000 for t, _ in slots]
    longest = max(x for _, x in slots)
    overlap = []
    for t, duration in slots:
        overlap.append([j for j in range(bisect_left(starts,t-longest),bisect_left(starts,t+duration))
                        if min(t+duration,starts[j]+slots[j][1])-max(t,starts[j]) >= duration/10])
    rng = random.Random(seed)
    co, adjacent = 0, 0
    for _ in range(epochs):
        other = [[rng.randrange(64) if rng.random() < occupancy else -100
                  for _ in slots] for _ in range(neighbours)]
        for candidates in overlap:
            center = rng.randrange(64)
            gap = min((abs(row[j]-center) for row in other for j in candidates), default=100)
            co += gap == 0
            adjacent += gap == 1
    return dict(plan=name, neighbours=neighbours, shift_ms=shift_ms, occupancy=occupancy,
                seed=seed, probes=len(slots)*epochs, co=co, adjacent_only=adjacent,
                exposed_pct=round(100*(co+adjacent)/(len(slots)*epochs),3))


def source(load, epochs, seed, fraction):
    """Presample traffic so every frame sees identical clients, times and IDs."""
    rng = random.Random(seed)
    # Interleave classes. The stable rank and the eight-bit lease ID are distinct.
    users = [16*k+i for i in range(16) for k in range(4)]
    idle = set(users[:load.quiet])
    buckets = [users[load.quiet:], users[:load.quiet]]
    traffic = [[] for _ in range(epochs)]
    for t, events in enumerate(traffic):
        if load.periodic:
            # Three nominal 60-second samples per 180-second epoch, one source.
            events.extend((0, False, False) for _ in range(3))
        if t == epochs//2:
            events.extend((u, False, False) for u in users[:load.burst])
        for msg, rate in enumerate((load.sensors, load.messages)):
            for _ in range(dl.arrivals(rate, rng)):
                index = int(rng.random() < load.quiet_share)
                # For unfragmented peer data, choose clients with SF7 capability.
                pool = buckets[index] or buckets[1-index]
                if msg:
                    pool = [u for u in pool if u < 48] or list(range(48))
                events.append((rng.choice(pool), bool(msg), bool(msg and rng.random() < fraction)))
    return idle, traffic


def access(frame, load, params, seed):
    """Compare parked access against active lanes, with one persistent bit per sender/lane."""
    epochs = params.hours*20
    idle, traffic = source(load, epochs, seed, params.receipts)
    counts, delays = Counter(), []
    # Stable seats within the chosen plan generation. Test with holes via --park-cap.
    seats = {u: i for i, u in enumerate(sorted(idle, key=lambda u: (u % 16, u//16)))}
    park_cap = params.park_cap or next(k for k in (16, 32, 64) if len(idle) <= k)
    if park_cap < len(idle):
        raise ValueError('park capacity below quiet population')
    path = random.Random(seed+900000)
    choice = random.Random(seed+1800000)
    turns = 0 if frame.policy == 'random' else frame.polls//(2 if frame.policy == 'hybrid' else 1)
    lottery = frame.polls-turns
    fifo = [deque() for _ in range(64)]
    slots = [(u, i) for u in range(64) for i in range(1 if u in idle else frame.lanes[u//16])]
    freed = sum(frame.lanes[u//16] for u in idle)
    counts['released_primary'] = freed*epochs
    counts['retained_primary'] = (sum(frame.lanes)*16-freed)*epochs
    waiting = {}
    last = [0]*64
    inbound = [[] for _ in range(epochs)]
    for t, arrivals in enumerate(traffic):
        for u, msg, proof in arrivals:
            counts['offered'] += 1
            counts['message_offered' if msg else 'sensor_offered'] += 1
            counts['proof_offered'] += proof
            counts['quiet_offered'] += u in idle
            if len(fifo[u]) >= params.depth:
                counts['overflow'] += 1
            else:
                fifo[u].append((t, msg, proof))
        heard = [path.random() >= params.page_loss for _ in range(64)]
        for u, h in enumerate(heard):
            if h:
                last[u] = t
            while fifo[u] and t-fifo[u][0][0] >= dl.LIFE:
                fifo[u].popleft()
                counts['expired'] += 1
        attempts, contention = [], Counter()
        for slot in slots:
            u, _ = slot
            if slot in waiting:
                event, accepted, tries, due = waiting[slot]
                if not heard[u]:
                    continue
                if accepted:
                    del waiting[slot]
                elif t-event[0] >= dl.LIFE:
                    del waiting[slot]
                    counts['expired'] += 1
            if slot not in waiting:
                if not fifo[u] or t-last[u] >= 3:
                    continue
                waiting[slot] = (fifo[u].popleft(), False, 0, t)
            event, _, tries, due = waiting[slot]
            if t < due or t-last[u] >= 3:
                continue
            draw = None
            if u in idle and not (turns and seats[u]//turns == t % max(1, park_cap//turns)):
                if not lottery or (turns and tries):
                    continue
                draw = choice.randrange(lottery)
                contention[draw] += 1
            attempts.append((slot, event, tries, draw))
        for slot, event, tries, draw in attempts:
            u, _ = slot
            born, msg, proof = event
            clash = draw is not None and contention[draw] > 1
            counts['colliding_tx'] += clash
            counts['attempts'] += 1
            counts['quiet_tx'] += u in idle
            sf = 9 if u in idle else (7 if u < 48 else (8 if u < 56 else 9))
            counts['rf_us'] += q.rf(sf, 64 if msg else 40)
            ok = path.random() >= params.loss and not clash
            tries += 1
            backoff = 1
            if not ok and u in idle and not turns:
                backoff = choice.randint(1, 2**min(3, tries))
            waiting[slot] = (event, ok, tries, t+backoff)
            if ok:
                delays.append(t-born)
                counts['custody'] += 1
                counts['quiet_ok'] += u in idle
                counts['by3'] += t-born <= 3
                if msg:
                    inbound[t].append((born, proof))
                else:
                    counts['sensor_ok'] += 1
    counts['open'] = sum(map(len, fifo)) + sum(not v[1] for v in waiting.values())
    assert counts['offered'] == sum(counts[k] for k in ('custody','expired','overflow','open'))
    return counts, delays, inbound


def simulate(name, workload, params, cell_s=None, cache=None):
    frame, load = FRAMES[name], LOADS[workload]
    frame = replace(frame, **{k: getattr(params, k) for k in asdict(frame)
                              if getattr(params, k, None) is not None})
    load = replace(load, **{k: getattr(params, k) for k in asdict(load)
                            if getattr(params, k, None) is not None})
    reserve = params.reserve_ms if params.reserve_ms is not None else (10 if cell_s is None else 0)
    cell_us = round(cell_s*1e6) if cell_s is not None else None
    cap = capacity(frame, cell_us, round(reserve*1000))
    config = dict(workload=workload, plan=name, frame=asdict(frame), traffic=asdict(load),
                  inputs=vars(params), budget=cap)
    if not cap['fits_study']:
        return dict(**config, status='page_shortfall' if cap['row_peak_ms'] <= 7600 else 'row_overflow')
    window = None
    limit_us = frame.down_ms*1000
    if cell_us is not None:
        window = dict(optional_us=cell_us-cap['mandatory_us'], groups=cap['groups'],
                      allocation=params.allocation)
        if params.down_ms is None:
            limit_us = window['optional_us']
    cap['optional_epoch_ceiling_us'] = limit_us
    # Trial assumes independent local sources and an available IP route between two cells.
    totals, links, waits, receipts = Counter(), Counter(), [], []
    peak = 0
    for i in range(params.trials):
        inbound = []
        for d in range(2):
            seed = params.seed+2*i+d
            if cache is not None and seed in cache:
                st, lag, events = cache[seed]
            else:
                st, lag, events = access(frame, load, params, seed)
                if cache is not None:
                    cache[seed] = st, lag, events
            totals.update(st)
            waits.extend(lag)
            inbound.append(events)
        st, lag = dl.trial(params.seed+i, 0, 0, params.grants, frame.group_period, 56, True,
                           epochs=params.hours*20, sf_floor=7, best_effort=params.best_effort,
                           inbound=inbound, budget_us=limit_us, window=window,
                           reserve_us=cap['reserve_us'], commitment=cap['commitment'])
        st.pop('peak_us')
        peak = max(peak, st.pop('window_peak_us', 0))
        links.update(st)
        receipts.extend(lag)
    n = 2*params.hours*params.trials*20
    assert links['offered'] + totals['sensor_ok'] == totals['custody']
    assert links['proved'] <= links['requested'] <= totals['proof_offered']
    def pct(x, y):
        return round(100*x/y, 3) if y else None
    return dict(**config, status='ok', access=dict(totals), downstream=dict(links),
                cell_peak_s=(peak+cap['mandatory_us'])/1e6 if window else None,
                cell_mean_s_h=round((cap['page_us']+links['spent_us']/n)*20/1e6, 5),
                delivered_h=round(links['delivered']*20/n, 3),
                proved_h=round(links['proved']*20/n, 3),
                group_now_pct=pct(links['subscriber_received'],links['subscriber_offers']),
                sensor_pct=pct(totals['sensor_ok'], totals['sensor_offered']),
                quiet_pct=pct(totals['quiet_ok'], totals['quiet_offered']),
                by9min_pct=pct(totals['by3'], totals['offered']),
                access_p95_min=3*q.quantile(waits,.95) if waits else None,
                msg_pct=pct(links['delivered'],totals['message_offered']),
                proof_pct=pct(links['proved'],totals['proof_offered']),
                proof_p95_min=3*q.quantile(receipts,.95) if receipts else None,
                group_pct=pct(links['subscriber_total'],links['subscriber_offers']),
                down_ms=round(links['spent_us']/n/1000, 3),
                up_rf_ms=round(totals['rf_us']/n/1000, 3),
                released_ms=round(180*totals['released_primary']/n-QUIET_MS*frame.polls, 3))


def budgets(raw):
    try:
        values = [float(v) for v in raw.split(',')]
    except ValueError as exc:
        raise argparse.ArgumentTypeError('expected comma-separated seconds') from exc
    if any(not 0 <= v <= 3600 for v in values):
        raise argparse.ArgumentTypeError('cell budget must be 0..3600 seconds')
    return values


def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--benchmark', action='store_true', default=argparse.SUPPRESS,
                   help='fixed 58-case JSON Lines study, uses only --seed')
    p.add_argument('--region', action='store_true', default=argparse.SUPPRESS,
                   help='fixed data-window overlap study in JSON Lines, uses only --seed')
    p.add_argument('--plan', choices=['all', *FRAMES], default='all')
    p.add_argument('--workload', choices=['all', 'core', *LOADS], default='core')
    p.add_argument('--hours', type=int, default=12)
    p.add_argument('--trials', type=int, default=4)
    p.add_argument('--seed', type=int, default=1710)
    p.add_argument('--quiet', type=int, help='number of parked clients of 64')
    p.add_argument('--quiet-share', type=float, help='fraction of traffic offered by parked clients')
    p.add_argument('--burst', type=int, help='one simultaneous sensor report each at midpoint')
    for key in ('messages', 'sensors'):
        p.add_argument('--'+key, type=float, help='Poisson offers/hour per tower')
    p.add_argument('--receipts', type=float, default=.1, help='fraction of messages requiring proof')
    p.add_argument('--best-effort', action='store_true', help='one DL copy for unconfirmed messages')
    p.add_argument('--grants', type=float, default=2, help='grant records/hour per tower')
    p.add_argument('--depth', type=int, default=4, help='waiting packets per client')
    p.add_argument('--polls', type=int, choices=[4,8,16,32,64])
    p.add_argument('--park-cap', type=int, choices=[16,32,64], help='fixed rotation size, default smallest fit')
    p.add_argument('--policy', choices=['rotate','random','hybrid'])
    p.add_argument('--group-period', type=int, choices=[0,3,6,12], help='epochs per group, 0 disables')
    p.add_argument('--down-ms', type=int, help='optional tower TX per epoch, including page growth')
    p.add_argument('--cell-budget-s', '--budget-s', type=budgets, help='tower cell TX per rolling hour, excluding QK. Comma-separated for a sweep. Replaces preset down-ms.')
    p.add_argument('--reserve-ms', type=float, help='per cell packet, default 0 for sweeps, 10 for legacy presets')
    p.add_argument('--allocation', choices=['rolling','even'], default='rolling',
                   help='use available budget or divide evenly among 21 possible control groups')
    p.add_argument('--loss', type=float, default=.1, help='independent uplink loss')
    p.add_argument('--page-loss', type=float, default=.05, help='loss of uplink receipt feedback')
    p.add_argument('--json', action='store_true', help='JSON Lines, including raw denominators')
    a = p.parse_args(argv)
    if a.reserve_ms is not None and not 0 <= a.reserve_ms <= 1000:
        p.error('packet reserve must be 0..1000 ms')
    if a.cell_budget_s is not None and (getattr(a,'benchmark',False) or getattr(a,'region',False)):
        p.error('select --workload for a budget sweep instead of the fixed studies')
    if any(v is not None and not 0 <= v <= 1 for v in (a.loss,a.receipts,a.page_loss,a.quiet_share)):
        p.error('fractions must be in [0,1]')
    if any(v is not None and not 0 <= v <= 64 for v in (a.quiet,a.burst)):
        p.error('client count outside 0..64')
    if min(a.hours,a.trials,a.depth) < 1 or (a.down_ms is not None and a.down_ms < 0):
        p.error('positive hours, depth and trials and nonnegative downlink budget required')
    if any(v is not None and not 0 <= v <= 100000 for v in (a.grants,a.sensors,a.messages)):
        p.error('rate must be in [0,100000] per hour')
    return a


def benchmark(seed):
    """Recreate the 58 published scenarios for a given seed."""
    def cases(workloads, plans, *args):
        for w in workloads:
            for p in plans:
                opts = arguments(['--trials','12','--hours','24','--seed',str(seed),
                                  '--workload',w,'--plan',p,*args])
                yield simulate(p, w, opts)
    yield from cases(LOADS, FRAMES)
    yield from cases(['sensor'], ['sensor'], '--park-cap', '64')
    for policy in ('rotate', 'hybrid', 'random'):
        for n in (8, 16, 32):
            yield from cases(['wake','ripe-day'], ['sensor'], '--polls',str(n),'--policy',policy)
    for name in FRAMES:
        yield from cases([name], [name], '--loss','.3','--page-loss','.15')
        yield from cases([name], [name], '--receipts','1')
        yield from cases([name], [name], '--best-effort')


def main():
    a = arguments()
    if getattr(a, 'region', False):
        for name in FRAMES:
            for neighbours in (1,4):
                for occupancy in (1/3, 1):
                    for shift in (0, 90, 3200):
                        print(json.dumps(exposure(name, neighbours, shift, occupancy, a.seed)))
        return
    if getattr(a, 'benchmark', False):
        for result in benchmark(a.seed):
            print(json.dumps(result, separators=(',', ':')))
        return
    loads = list(LOADS) if a.workload == 'all' else (
        list(LOADS)[:3] if a.workload == 'core' else [a.workload])
    if not a.json:
        print('Workload        Frame      Budget_s Sens% Park% ULp95m Msg% Proof% ACKp95m Feed% DLms Free_ms Msg/h Cell_s/h')
    for load in loads:
        for name in (FRAMES if a.plan == 'all' else [a.plan]):
            cache = {}
            for cell_s in a.cell_budget_s or [None]:
                try:
                    r = simulate(name, load, a, cell_s, cache)
                except ValueError as e:
                    raise SystemExit(f'{name}: {e}')
                prefix = f'{load:15} {name:11} {str(cell_s) if cell_s is not None else "preset":>7}'
                if a.json:
                    print(json.dumps(r, separators=(',', ':')))
                elif r['status'] != 'ok':
                    print(prefix, r['status'])
                else:
                    def f(k):
                        return '  -  ' if r[k] is None else f'{r[k]:5.1f}'
                    print(prefix, *(f(k) for k in (
                        'sensor_pct','quiet_pct','access_p95_min','msg_pct','proof_pct',
                        'proof_p95_min','group_pct','down_ms','released_ms','delivered_h','cell_mean_s_h')))


if __name__ == '__main__':
    main()
