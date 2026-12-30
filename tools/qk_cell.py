#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline QK cell trade study. No radio, clock, enrollment or private data."""
import argparse
from collections import Counter, deque
from hashlib import sha256
import hmac
import itertools
import json
import math
import random

# Microseconds. Explicit header, CRC, preamble 12, BW500, LDRO off.
def rf(sf, size, cr=6):
    if not (5 <= sf <= 12 and 1 <= size <= 255 and 5 <= cr <= 8):
        raise ValueError((sf, size, cr))
    bits = 8 * size + 36 - 4 * sf + (8 if sf >= 7 else 0)
    groups = (bits + 4 * sf - 1) // (4 * sf)
    quarter_symbols = (105 if sf < 7 else 97) + 4 * cr * groups
    return quarter_symbols * (1 << (sf - 1))


def charge(sf, size):
    return rf(sf, size) + 10000


def quantile(xs, f):
    return sorted(xs)[math.ceil(f * len(xs)) - 1] if xs else None


def emit(kind, **fields):
    print(json.dumps(dict(study=kind, **fields), separators=(',', ':')))


# Each entry has a primary and an exclusive alternate. Widths include RF.
SFS = range(5, 10)
APP = (128, 96, 64, 32, 16)
ALT = (7, 8, 9, 9, 10)
WIDTH = ((70, 120), (80, 150), (90, 190), (100, 150), (130, 210))
BEATS = tuple(i for i in range(18) if i % 9)
BASE = (14, 7, 7, 2, 2)
# One row's clients and their per-client requested number of independent lanes.
MIXES = {'near': (5, 4, 3, 2, 2), 'balanced': (4, 4, 4, 2, 2),
         'middle': (2, 3, 6, 3, 2), 'edge': (1, 2, 4, 4, 5)}
WANT = (4, 2, 2, 1, 1)
EXTRA = 240000
PAGE = charge(8, 160)
QK = [rf(8, 108, 7)] + [rf(7, 76)] * 8 + [rf(8, 76)] + [rf(7, 76)] * 8


def rolling(costs, n):
    return max(sum(costs[(i+j) % len(costs)] for j in range(n))
               for i in range(len(costs)))


def slots(counts):
    """Return every data opportunity as (lane, alternate, sf, start_us, end_us)."""
    if len(counts) != 5 or min(counts) < 0 or sum(counts) > 32:
        raise ValueError('bitmap overflow')
    for row, beat in enumerate(BEATS):
        start = beat * 10000000 + 1200000
        lane = row * 32
        for i, count in enumerate(counts):
            for _ in range(count):
                for leg, sf in enumerate((i+5, ALT[i])):
                    end = start + WIDTH[i][leg]*1000
                    if end-start < rf(sf, APP[i]+24)+41000:
                        raise ValueError('insufficient guard')
                    yield lane, leg, sf, start, end
                    start = end
                lane += 1
        if start > beat*10000000 + 8800000:
            raise ValueError('row overflow')


def row_ms(c):
    return sum(n*sum(w) for n, w in zip(c, WIDTH))


def service(c, population):
    return tuple(min(n, people*demand) for n, people, demand in zip(c, population, WANT))


def payload(c):
    return sum(x*y for x, y in zip(c, APP))


def optimize(population):
    """Proportional service first, then useful bytes. Protect one lane per client."""
    demand = [n*w for n, w in zip(population, WANT)]
    def score(c):
        return (min(x/y for x, y in zip(c, demand)), payload(c), -row_ms(c))
    space = itertools.product(*(range(n, d+1) for n, d in zip(population, demand)))
    return max((c for c in space if sum(c) <= 32 and row_ms(c) <= 7600), key=score)


def layout():
    q = rolling(QK, 367)
    for i, sf in enumerate(SFS):
        size = APP[i]+24
        air = rf(sf, size)
        emit('lane', sf=sf, alternate=ALT[i], app=APP[i], size=size,
             primary_us=air, alternate_us=rf(ALT[i], size), width_ms=WIDTH[i],
             app_kbps=round(8000*APP[i]/air, 3),
             small_us=rf(sf, 40), small_cr5_us=rf(sf, 40, 5))
    for p in ('near', 'balanced', 'middle', 'edge'):
        pop = MIXES[p]
        for mode, c in [('fixed', BASE), ('volume', (16, 8, 4, 2, 2)),
                        ('retuned', optimize(pop))]:
            list(slots(c))
            served = service(c, pop)
            emit('layout', population=p, plan=mode, counts=c, row_ms=row_ms(c),
                 requested=16*sum(x*y for x, y in zip(pop, WANT)),
                 blocked_clients=16*sum(max(0, x-y) for x, y in zip(pop, c)),
                 granted=16*sum(served), bytes_cycle=16*payload(served))
    base = q + 367*10000
    for period, n in [(360, 11), (180, 21), (90, 41), ('two per epoch', 42)]:
        mandatory = n*PAGE
        emit('budget', page_period=period, qk_us=q, qk_charged=base, page_us=PAGE,
             cell_page_total_us=mandatory, cell_with_240ms_us=mandatory+21*EXTRA)
    for sf in (5, 7, 8, 9):
        emit('control', sf=sf, join48=charge(sf, 48), grant_batches=[
            charge(sf, 48*i) for i in range(1, 6)], tiny40=charge(sf, 40))
    emit('comparison', ack_one_per_lane_us=512*charge(8, 24),
         ack_one_per_client_us=256*charge(8, 24), page_us=PAGE,
         piggyback_charged_us=rolling([rf(8, 252, 7)]+QK[1:], 367)+3670000,
         reserved_ms=[16*sum(n*w[k] for n, w in zip(BASE, WIDTH)) for k in (0, 1)],
         primary_sum_us=sum(n*rf(sf, size+24)*16 for n, sf, size in zip(BASE, SFS, APP)),
         primary_small_sum_us=sum(n*rf(sf, 40)*16 for n, sf in zip(BASE, SFS)),
         sf9_small_sum_us=512*rf(9, 40), sf7_small_sum_us=512*rf(7, 40))


# Public fixture only. Rank independent HMAC outputs to get a permutation.
# A 32-place shift pairs primary with alternate. Fix only indices 0..2,32..34
# at a block boundary. This permits random access without historical state.
def hops(key, stream, block):
    def raw(b):
        prefix = stream.to_bytes(4, 'big') + b.to_bytes(8, 'big')
        return sorted(range(64), key=lambda j: hmac.digest(key, prefix+bytes([j]), 'sha256'))
    p = raw(block)
    if block:
        prev = raw(block-1)
        if {prev[63], prev[31]}.intersection({p[0], p[32]}):
            # At most two conflicting pairs, so one of the next two will work.
            j = next(k for k in (1, 2) if not {prev[63], prev[31]}.intersection({p[k], p[32+k]}))
            for i in (0, 32):
                p[i], p[i+j] = p[i+j], p[i]
    return p


def channel_test():
    key = sha256(b'public model fixture').digest()
    for lane in range(32):
        last = set()
        for b in range(16):
            p = hops(key, lane, b)
            assert sorted(p) == list(range(64))
            for k in range(64):
                pair = {p[k], p[(k+32) % 64]}
                assert len(pair) == 2 and pair.isdisjoint(last)
                last = pair
    emit('hop', pairs=32*16*64, cross_boundary_repeats=0,
         first_eight=hops(key, 0, 0)[:8])


# Synthetic link margins in dB, relative to each profile threshold. Each
# packet gets a 4 dB fast fade, the channel block and a common slow fade.
THRESH = {sf: -110-3*(sf-5) for sf in range(5, 11)}
POWER = (-96, -100, -103, -106, -109)


def rx(r, dbm, sf, size, busy):
    # All overlapping modeled bursts are fatal. Poisson vulnerable interval
    # includes 100 ms of interferer airtime and the whole victim packet.
    margin = dbm+r.gauss(0, 4)-THRESH[sf]
    interference = (0.20 if busy else 0.055) * (0.100+rf(sf, size)/1e6)
    keep = (0.93 if busy else 0.97)*math.exp(-interference)
    return r.random() < keep and margin >= 0


def select_sf(estimate, guard):
    return next((sf for sf in SFS if estimate-THRESH[sf] >= guard), None)


def margin_sweep(trials, seed):
    """Common 16 B reports. Separate access denial from on-air loss."""
    for bias in (0, 6):
        for guard in ('SF7', 'SF9', 6, 9, 12, 15):
            r = random.Random(seed)
            s = Counter()
            modes = Counter()
            for _ in range(trials*1000):
                mean = r.choice(POWER)
                estimate = mean + bias + r.gauss(0, 2)
                power = mean + r.gauss(0, 4)
                sf = int(guard[-1]) if isinstance(guard, str) else select_sf(estimate, guard)
                # Draw even when admission would fail, to keep the fixtures paired.
                success = rx(r, power, sf or 9, 40, False)
                if sf is None:
                    s['deferred'] += 1
                    continue
                modes[sf] += 1
                s['attempts'] += 1
                s['ok'] += int(success)
                s['rf_us'] += rf(sf, 40)
            emit('selection', bias=bias, guard=guard, counts=dict(s), modes=dict(modes),
                 success_pct=round(100*s['ok']/s['attempts'], 2),
                 ms_per_success=round(s['rf_us']/s['ok']/1000, 3))


def fixture(seed, i, epochs, scene, gap):
    """Same exogenous loss draws for every policy. One stream per lane."""
    r = random.Random(seed)
    slow = 0
    packets = []
    phase = r.randrange(gap)
    # Synthetic keyed-hop equivalent for Monte Carlo. Four bad channel
    # centers in busy traffic, one otherwise. Test actual permutations separately.
    busy = scene == 'busy'
    order = list(range(64))
    for t in range(epochs):
        if t % 64 == 0:
            r.shuffle(order)
        slow = .65*slow + math.sqrt(1-.65**2)*r.gauss(0, 4)
        mobile = scene == 'fade' and 18 <= t % 80 < 38
        # The uplink may be much weaker than the timing downlink.
        up = POWER[i]+slow-(15 if mobile else 0)
        down = POWER[i]+slow-(4 if mobile else 0)
        def notch(k):
            return 12 if order[(t+k) % 64] < (4 if busy else 1) else 0
        normal = rx(r, up-notch(0), i+5, APP[i]+24, busy)
        backup = rx(r, up-notch(32), ALT[i], APP[i]+24, busy)
        page = rx(r, down, 8, 160, busy)
        copy = rx(r, down, 8, 160, busy)
        if scene == 'blackout':
            page = page and t % 80 not in range(18, 23)
            copy = copy and t % 80 not in range(18, 23)
        # Proxy for a filtered downlink margin using recent timing frames.
        headroom = down+r.gauss(0, 2)-THRESH[i+5] >= 12
        packets.append(((t-phase) % gap == 0, normal, backup, page, copy, headroom))
    return packets


POLICIES = ('balanced', 'stay8', 'wait2', 'wait3', 'early', 'late', 'fixed',
            'blind', 'copy', 'sparse', 'half', 'quarter')


def current_page(epoch, last_page):
    return last_page is not None and 0 <= epoch-last_page < 3


def eligible(epoch, last_page, meta_age, anchor_age, bound_us, context, lease):
    """Illustrative fail-closed gate evaluated through packet end.

    Traffic trials condition on all inputs except page freshness.
    """
    return (context and lease and current_page(epoch, last_page)
            and 0 <= meta_age < 780 and 0 <= anchor_age < 62
            and bound_us is not None and 0 <= bound_us <= 5)


def simulate(packets, i, policy, epochs, totals, latency, feedback):
    period = 2 if policy == 'sparse' else 1
    repeat = policy == 'copy'
    blind = policy == 'blind'
    wait = {'wait2': 2, 'wait3': 3}.get(policy, 1)
    misses = {'early': 1, 'late': 3, 'fixed': math.inf}.get(policy, 2)
    rescue_period = {'half': 2, 'quarter': 4}.get(policy, 1)
    pending = queued = None
    accepted = alternate = False
    committed = acknowledged = 0
    sent = -1
    attempts = negatives = streak = good = 0
    dwell = 8 if policy == 'stay8' else 2
    last_page = 0
    negative = False
    for t, (arrive, main, alt, page, copy, high) in enumerate(packets):
        # Optional copy on another channel, still in beat 0 before data.
        got = t % period == 0 and (page or (repeat and copy))
        if got:
            last_page = t
            if pending is not None:
                # Only the low bit of the durable tower counter is sent.
                # A single in-flight ID makes it unambiguous within a lease.
                if (committed ^ acknowledged) & 1:
                    acknowledged += 1
                    assert acknowledged == committed and accepted
                    totals['acked'] += 1
                    feedback.append(t-pending)
                    if alternate:
                        streak += 1
                    pending = None
                    negatives = 0
                elif not negative:
                    negatives += 1
                    negative = True
                    if alternate:
                        streak = 0
                    if not alternate and negatives >= misses:
                        alternate = True
                        totals['fallback'] += 1
                        streak = 0
        good = good+1 if high else 0
        if alternate and pending is None and streak >= dwell and good >= 3:
            alternate = False
            totals['probe'] += 1
        if arrive and t < epochs:
            totals['offered'] += 1
            if queued is not None:
                totals['coalesced'] += 1
            queued = t
        if not current_page(t, last_page):
            totals['gated'] += 1
            continue
        if alternate and t % rescue_period:
            continue
        if pending is None:
            if queued is None:
                continue
            pending, queued = queued, None
            attempts, accepted = 0, False
        elif t-sent < (wait if attempts < 4 else 8) or not (negative or blind):
            continue
        sent, negative = t, False
        attempts += 1
        totals['tx'] += 1
        totals['retry'] += int(attempts > 1)
        totals['duplicate_tx'] += int(accepted)
        totals['alt_tx'] += int(alternate)
        sf = ALT[i] if alternate else i+5
        totals['rf_us'] += rf(sf, APP[i]+24)
        received = alt if alternate else main
        if received:
            if not accepted:
                assert committed == acknowledged
                committed += 1
                latency.append(t-pending)
                totals['delivered'] += 1
                totals['in_3'] += int(t-pending <= 3)
                totals['bytes'] += APP[i]
                accepted = True
    totals['open'] += int(pending is not None)+int(queued is not None)


def traffic(trials, epochs, seed):
    for scenario, gap in [('mixed', 3), ('busy', 3), ('fade', 3), ('blackout', 3), ('mixed', 1)]:
        policies = list(POLICIES)
        stats = {p: (Counter(), [], []) for p in policies}
        per_sf = [(Counter(), [], []) for _ in SFS]
        spread = {p: [] for p in policies}
        for trial in range(trials):
            before = {p: s[0]['in_3'] for p, s in stats.items()}
            offered = stats['balanced'][0]['offered']
            for i, count in enumerate(BASE):
                for k in range(count):
                    fixtures = fixture(seed+trial*1000+i*100+k, i, epochs+16, scenario, gap)
                    for p in policies:
                        simulate(fixtures, i, p, epochs, *stats[p])
                    simulate(fixtures, i, 'balanced', epochs, *per_sf[i])
            total = stats['balanced'][0]['offered']-offered
            for p in policies:
                spread[p].append((stats[p][0]['in_3']-before[p])/total)
        for p, (s, delay, ack_delay) in list(stats.items())+list(zip(SFS, per_sf)):
            assert s['offered'] == s['coalesced']+s['acked']+s['open']
            assert s['acked'] <= s['delivered'] <= s['offered']
            emit('traffic', scene=scenario, gap=gap, policy=p, counts=dict(s),
                 within3_pct=round(100*s['in_3']/s['offered'], 3),
                 delivered_pct=round(100*s['delivered']/s['offered'], 3),
                 tx_per_unique=round(s['tx']/s['delivered'], 4),
                 airtime_per_unique_ms=round(s['rf_us']/s['delivered']/1000, 3),
                 trial_range_pct=[round(f(spread[p])*100, 2) for f in (min, max)] if p in spread else None,
                 p95_delay=quantile(delay, .95), p99_delay=quantile(delay, .99),
                 p95_ack=quantile(ack_delay, .95))


def joins(n, batch, mode, seed, horizon=120):
    """Slotted access, FIFO grants. Time zero is the initial request window."""
    rng = random.Random(seed)
    # Planned commissioning can spread first requests over a known
    # window. Other profiles start in a single contention window.
    spread = max(1, math.ceil(n/4))
    next_try = [rng.randrange(spread) if mode == 'spread' else 0 for _ in range(n)]
    attempts = [0]*n
    # Same 75:25 link class mix in every burst (one remote for n=1).
    pool = [0 if k % 4 else 1 for k in range(n)]
    pending = deque()
    outstanding = set()
    active = set()
    delay = []
    counts = Counter()
    for t in range(horizon):
        if len(active) == n:
            break
        cells = [[] for _ in range(32)]
        for k in range(n):
            if k in active or t < next_try[k]:
                continue
            cells[16*pool[k]+rng.randrange(16)].append(k)
            attempts[k] += 1
            # A singleton can be awaiting a response in the FIFO. Repeats
            # never allocate another lane. Backoff includes one page wait.
            span = min(32, 2**min(5, attempts[k]))
            if mode == 'eager':
                span = 1
            elif mode in ('spread', 'bounded'):
                span = min(span, 8)
                if len(pending) >= 2*batch:
                    span = 8
            next_try[k] = t+1+rng.randrange(span)
            counts['requests'] += 1
            counts['request_us'] += charge(9 if pool[k] else 7, 48)
        won = []
        for users in cells:
            if len(users) > 1:
                counts['collided'] += len(users)
            elif users:
                if rng.random() < .1:
                    counts['erased'] += 1
                elif users[0] not in outstanding:
                    won.append(users[0])
        rng.shuffle(won)
        pending.extend(won)
        outstanding.update(won)
        # Next epoch's grant train has a single packet of up to five
        # individually authenticated grants. 5% packet-wide + 5% local loss.
        k = min(batch, len(pending))
        if k:
            counts['batches'] += 1
            counts['grants'] += k
            counts['grant_us'] += charge(8, k*48)
            lost = rng.random() < .05
            for _ in range(k):
                client = pending.popleft()
                outstanding.remove(client)
                if not lost and rng.random() >= .05:
                    active.add(client)
                    delay.append(t*180+90)
    assert len(active) == len(delay) and len(active) <= n
    counts['unfinished'] = n-len(active)
    return counts, delay


def management(trials, seed):
    for n in (1, 16, 64, 256):
        for mode, batch in [('eager', 5), ('backoff', 1), ('backoff', 3),
                            ('backoff', 5), ('bounded', 5), ('spread', 5)]:
            all_delays, totals, last = [], Counter(), []
            for j in range(trials):
                s, d = joins(n, batch, mode, seed+j)
                totals.update(s)
                all_delays.extend(d)
                if len(d) == n:
                    last.append(max(d))
            emit('access', clients=n, mode=mode, batch=batch, totals=dict(totals),
                 complete_bursts=len(last), trials=trials,
                 requests_per_client=round(totals['requests']/(n*trials), 3),
                 p50_s=quantile(all_delays, .5), p95_s=quantile(all_delays, .95),
                 p95_last_s=quantile(last, .95),
                 ms_per_grant=round(totals['grant_us']/max(1, len(all_delays))/1000, 3))
    for days in (1, 7, 30):
        emit('renewal', days=days, clients=256, renewals_per_day=256/days,
             standalone_s_per_day=round(256*charge(8, 48)/days/1e6, 4))


# Optional downstream queue. Reserve service for ordinary management first.
# Each data packet carries one whole routed message. A missed page also
# loses its page-directed downlink. This is a separate full epoch simulation.
def downstream(trials, epochs, seed):
    for per_hour, grants_per_hour, flexible in itertools.product(
            (10, 30, 50, 80), (1, 20), (False, True)):
        count = Counter()
        delays = []
        for trial in range(trials):
            rng = random.Random(seed+trial)
            path = random.Random(seed+100000+trial)
            queue = deque()
            grants = 0
            for t in range(epochs):
                # Independent Poisson arrivals via exponential interarrival.
                for kind, rate in [('data', per_hour), ('grant', grants_per_hour)]:
                    a = rng.expovariate(rate/20)
                    while a < 1:
                        count[kind] += 1
                        if kind == 'data':
                            # 50% near, 35% medium, 15% edge.
                            x = rng.random()
                            queue.append((t, 0 if x < .5 else 1 if x < .85 else 2, 0, t))
                        else:
                            grants += 1
                        a += rng.expovariate(rate/20)
                k = min(grants, 5)
                budget = EXTRA - (charge(8, k*48) if k else 0)
                grants -= k
                used = []
                for _ in range(len(queue)):
                    born, i, attempt, eligible = queue.popleft()
                    if t-born >= 10:
                        count['expired'] += 1
                        continue
                    cost = charge((5, 7, 9)[i], (152, 88, 88)[i])
                    full = len(used) >= 5 if flexible else i in used
                    if full or budget < cost or t < eligible:
                        queue.append((born, i, attempt, eligible))
                        continue
                    used.append(i)
                    budget -= cost
                    count['tx'] += 1
                    # Composite probability of confirmed transfer. Allow
                    # three epochs for a piggyback receipt before retry.
                    if path.random() < .9:
                        count['delivered'] += 1
                        delays.append(t-born)
                    elif attempt < 2:
                        queue.append((born, i, attempt+1, t+3))
                    else:
                        count['lost'] += 1
                count['optional_us'] += EXTRA-budget
            count['pending'] += len(queue)
            count['unserved_grants'] += grants
        assert count['data'] == sum(count[k] for k in ('delivered','lost','expired','pending'))
        emit('down', flexible=flexible, offered_h=per_hour, grants_h=grants_per_hour, counts=dict(count),
             delivered_pct=round(100*count['delivered']/count['data'], 2),
             p95_epochs=quantile(delays, .95))


def roam(trials, seed):
    # Two overlap crossings per 120 cycles, 15 equal-mean cycles per crossing.
    for hysteresis, required in ((0, 1), (3, 2), (4, 2), (6, 2), (6, 3), (9, 4)):
        totals = Counter()
        for j in range(trials):
            rng = random.Random(seed+j)
            tower, lead, quiet = 0, 0, 0
            for t in range(120):
                u = min(t, 120-t)
                diff = max(-16, min(16, 2*(u-30)))
                if 23 <= u <= 37:
                    diff = 0
                # Noise on independently measured, filtered page quality.
                observed = diff+rng.gauss(0, 4)
                advantage = (1-2*tower)*observed
                lead = lead+1 if advantage > hysteresis else 0
                if quiet:
                    quiet -= 1
                    totals['joining'] += 1
                elif lead >= required:
                    tower = 1-tower
                    lead = 0
                    totals['moves'] += 1
                    totals['joining'] += 1
                    quiet = 1
                elif (1-2*tower)*diff > 10:
                    totals['weak'] += 1
        emit('roam', lead_db=hysteresis, pages=required, totals=dict(totals),
             crossings=2*trials, cycles=120*trials)


def exposure(epochs, seed):
    """Conditional spectral exposure, not packet loss or a coverage model."""
    def pairs(plan):
        events = list(slots(plan))
        sizes = [n+24 for n, count in zip(APP, plan) for _ in range(count)]
        return [tuple((start, rf(sf, sizes[lane % 32])) for lane, _, sf, start, _ in events[i:i+2])
                for i in range(0, len(events), 2)]

    def sent(r, schedule, offset, load):
        for pair in schedule:
            active, leg, ch = r.random() < load, int(r.random() < .10), r.randrange(64)
            if active:
                start, length = pair[leg]
                yield start+offset, start+offset+length, ch

    victims = pairs(BASE)
    for name, load, offset in itertools.product(('balanced', 'edge'), (1/3, 1), (0, 120000)):
        other = pairs(optimize(MIXES[name]))
        r = random.Random(seed)
        totals = Counter()
        for _ in range(epochs):
            neighbors = list(sent(r, other, offset, load))
            j = 0
            for start, end, channel in sent(r, victims, 0, 1):
                totals['probes'] += 1
                while j < len(neighbors) and neighbors[j][1] <= start:
                    j += 1
                k, separation = j, 64
                while k < len(neighbors) and neighbors[k][0] < end:
                    a, b, ch = neighbors[k]
                    if 10*(min(end, b)-max(start, a)) >= end-start:
                        separation = min(separation, abs(ch-channel))
                    k += 1
                totals['cochannel'] += int(separation == 0)
                totals['adjacent_only'] += int(separation == 1)
        emit('exposure', neighbor=name, load=load, shift_us=offset, counts=dict(totals),
             exposed_pct=round(100*(totals['cochannel']+totals['adjacent_only'])/totals['probes'], 3))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--trials', type=int, default=12)
    p.add_argument('--epochs', type=int, default=480)
    p.add_argument('--seed', type=int, default=1710)
    p.add_argument('--only', choices=['layout', 'traffic', 'management', 'down', 'roam', 'exposure'])
    a = p.parse_args()
    if a.trials < 1 or a.epochs < 80:
        p.error('use at least one trial and 80 epochs')
    emit('inputs', trials=a.trials, epochs=a.epochs, seed=a.seed)
    if a.only in (None, 'layout'):
        layout()
        channel_test()
        margin_sweep(a.trials, a.seed)
    if a.only in (None, 'traffic'):
        traffic(a.trials, a.epochs, a.seed)
    if a.only in (None, 'management'):
        management(10*a.trials, a.seed)
    if a.only in (None, 'down'):
        downstream(a.trials, a.epochs, a.seed)
    if a.only in (None, 'roam'):
        roam(10*a.trials, a.seed)
    if a.only in (None, 'exposure'):
        exposure(a.epochs, a.seed)


if __name__ == '__main__':
    main()
