#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""One public hint per site. Offline contention study, no admission or RF."""
import argparse
import csv
from dataclasses import dataclass
from math import ceil
from random import Random
from struct import Struct
import sys

from qk_cell import rf

# Revision, region, network, site, announcer, beat mod 256, access and
# trunk masks, then the eight cell IDs in access-position order.
FRAME = Struct("!BBHBHBBB8B")
LEGACY = 0xB1
REVISION = 0xB2
PRESSURE = 0xB3
INFRA = 0xB4
MODES = ('closed', 'invite', 'open')


@dataclass(frozen=True)
class Admission:
    enrollment: str = 'invite'
    temporary: bool = False
    paused: bool = False

    def bits(self):
        if self.enrollment not in MODES or not all(type(x) is bool for x in (self.temporary,self.paused)):
            raise ValueError('Invalid policy')
        if self.temporary and self.enrollment == 'closed':
            raise ValueError('Closed network cannot offer temporary access')
        return MODES.index(self.enrollment)<<4 | self.temporary<<6 | self.paused<<7

    def offers(self, kind):
        if self.paused or self.enrollment not in ('open','invite'):
            return False
        return (kind == 'invite' or (kind == 'claim' and self.enrollment == 'open')
                or (kind == 'temporary' and self.temporary))


@dataclass(frozen=True)
class JoinWindow:
    """Model input supplied by the signed control verifier, never the public packet."""
    site: tuple
    position: int
    cell: int
    beat: int
    policy: Admission
    verified: bool
    clock_valid: bool
    divisor: int = 1


def request(packet, kind, window, now, draw):
    """Return first request size for one signed contention opportunity, or zero.

    draw is a fresh local uniform sample in [0,1). The calling simulation
    supplies one current page and a selected, unexpired candidate.
    """
    if packet is None:  # private discovery has no public request path
        return 0
    site, _, _, cells, _, policy = decode(packet)
    if (not window or not window.verified or not window.clock_valid
            or window.beat != now or now < 0 or window.site != site
            or window.position not in cells or cells[window.position] != window.cell
            or not window.policy.offers(kind) or not 1 <= window.divisor <= 1024
            or not 0 <= draw < 1 / window.divisor):
        return 0
    # Unknown legacy policy requires the same current signed window.
    if policy is not None and not policy.offers(kind):
        return 0
    return 48

SECOND = 1_000_000
BEAT = 10 * SECOND
OPEN, CLOSE = 9_700_000, 9_800_000
SWITCH, RESERVE, ERROR = 30_000, 10_000, 500
LAUNCH = OPEN + SWITCH + RESERVE + ERROR
AIR = rf(8, FRAME.size)
assert LAUNCH + ERROR + AIR + SWITCH <= CLOSE
LIMIT = 1800 * SECOND
SEED = 61305


def beacon(boards, beat, *, policy=None, pressure=None):
    """Public snapshot or None for private GNSS. No gateway channels or secrets."""
    if len({(b.home, b.site) for b in boards}) != 1 or beat < 0:
        raise ValueError("Expected one site and a current beat")
    # Suppress before building *any* public inventory, including pressure.
    # Mixed snapshots fail closed even before validation of a full twin.
    if any('discovery' in b.args for b in boards):
        if len({tuple(b.args.get('discovery', ())) for b in boards}) != 1:
            raise ValueError('Conflicting discovery settings')
        return None
    access = trunk = 0
    cells = [0] * 8
    eligible = []
    for board in boards:
        a = board.args
        if 'schedule' in a:
            raise ValueError("Expand a preset into explicit positions first")
        if not ('access' in a or board.links or 'peering' in a):
            continue
        eligible.append(board.node)
        if 'access' in a:
            i = int(a['access'][-1]) - 1
            if access & (1 << i):
                raise ValueError("Repeated position")
            access |= 1 << i
            cells[i] = int(a['access'][1])
        for _, slot, _ in board.links:
            trunk |= 1 << (slot - 1)
        if 'peering' in a:
            trunk |= 1 << (int(a['peering'][1]) - 1)
    if not eligible:
        raise ValueError("No native radio")
    domain = boards[0].home
    # A remote access radio needs the current home directory policy.
    # An absent writer snapshot must never imply public service.
    modes = {b.one('enrollment','invite') for b in boards
             if b.one('directory') in ('primary','single')}
    if len(modes)>1 or policy is not None and modes and policy.enrollment not in modes:
        raise ValueError("Conflicting home policy")
    if not access:
        policy = Admission('closed')
    elif policy is None:
        policy = Admission(next(iter(modes),'closed'))
    trunk |= policy.bits()
    raw = FRAME.pack(REVISION, domain.region, domain.network, boards[0].site,
                     min(eligible), beat % 256, access, trunk, *cells)
    return raw if pressure is None else advertise(raw, pressure)


def advertise(packet, level):
    """B3 preserves the 9-bit network and all policy flags. No added bytes."""
    decode(packet)
    if packet[0] != REVISION or type(level) is not int or level not in range(4):
        raise ValueError("Expected a B2 snapshot and a two-bit pressure level")
    fields = list(FRAME.unpack(packet))
    if not fields[6]:
        raise ValueError("No client access")
    fields[0] = PRESSURE
    fields[2] |= level << 9
    return FRAME.pack(*fields)


def infrastructure(packet, *, sponsor, peer):
    """B4 has two advisory flags and no authority to join or peer."""
    decode(packet)
    if packet[0]!=PRESSURE or type(sponsor)!=bool or type(peer)!=bool:
        raise ValueError('B4 requires a capacity snapshot and two flags')
    fields=list(FRAME.unpack(packet))
    fields[0]=INFRA
    fields[2]|=int(sponsor)<<11 | int(peer)<<12
    return FRAME.pack(*fields)


def offers(packet):
    decode(packet)
    flags=FRAME.unpack(packet)[2] if packet[0]==INFRA else 0
    return bool(flags & 2048),bool(flags & 4096)


def pressure(packet):
    """Unknown means no load information. Never infer permission from this field."""
    decode(packet)
    return (FRAME.unpack(packet)[2] >> 9) & 3 if packet[0] in (PRESSURE, INFRA) else None


def decode(packet):
    """Structural checks only. The result is never a credential or time source."""
    if len(packet) != FRAME.size:
        raise ValueError("Wrong length")
    rev, region, net, site, node, phase, access, trunk, *cells = FRAME.unpack(packet)
    flags, trunk = trunk & 0xf0, trunk & 15
    if rev in (PRESSURE, INFRA):
        if not access or net >> (13 if rev == INFRA else 11):
            raise ValueError("Invalid capacity hint")
        net &= 511
        rev = REVISION
    if rev == LEGACY and not flags:
        policy = None
    elif rev == REVISION and flags & 0x30 != 0x30 and (access or not flags):
        policy = Admission(MODES[(flags >> 4) & 3], bool(flags & 64), bool(flags & 128))
        policy.bits()
    else:
        raise ValueError("Invalid version or policy")
    active = {i + 1: x for i, x in enumerate(cells) if access & (1 << i)}
    if (net >= 512 or not site or not node
            or not (access or trunk) or len(set(active.values())) != len(active)
            or any(x and i + 1 not in active for i, x in enumerate(cells))):
        raise ValueError("Malformed site hint")
    return (region, net, site), node, phase, active, trunk, policy


def hint(packet):
    """Keep the inventory-only interface for existing observers."""
    return decode(packet)[:5]


def tuned(elapsed, alternating, ppm):
    """A cold client dwells for 60 local seconds, starting on center A."""
    if elapsed < 0:
        return None
    local = elapsed * (SECOND + ppm) // SECOND
    dwell, offset = divmod(local, 60 * SECOND) if alternating else (0, local)
    if offset < SWITCH or (alternating and offset + AIR * (1 + ppm / SECOND) > 60 * SECOND):
        return None
    return dwell % 2


def trial(seed, sites, period, alternating=False, blocked=False, *, stride=1):
    """Site 0 observes the other sites. A cold client can hear all of them."""
    # Draw the start independently of the calendar and sample partial blocks.
    # Common draws per beat keep channel outages and receiver losses paired.
    clock = Random(seed)
    start = clock.randrange(3600 * SECOND)
    ppm = clock.uniform(-20, 20)
    schedule = Random(seed + 1_000_000)
    noise = Random(seed + 2_000_000)
    first_beat = start // BEAT
    first_window = (first_beat + stride - 1) // stride
    client = target = None
    neighbors = {}
    for beat in range(first_beat, first_beat + LIMIT // BEAT + 1):
        common, tower_rx, client_rx = noise.random(), noise.random(), noise.random()
        window, offset = divmod(beat, stride)
        if offset:
            continue
        if window == first_window or window % period == 0:
            slots = [schedule.randrange(period) for _ in range(sites)]
        elapsed = beat * BEAT + LAUNCH - start
        end = elapsed + AIR
        channel = window % 2 if alternating else 0
        slot = window % period
        if (elapsed < 0 or end > LIMIT or common < .05 or (blocked and channel == 0)
                or slots.count(slot) != 1):
            continue
        src = slots.index(slot)
        # No capture. A singleton other than site 0 implies site 0 was in RX.
        if src and tower_rx >= .10:
            neighbors.setdefault(src, end)
        if client_rx >= .10 and tuned(elapsed, alternating, ppm) == channel:
            client = client or end
            if src == sites - 1:
                target = target or end
    return client, target, [neighbors.get(i) for i in range(1, sites)]


def score(samples):
    """Quantiles over attempts. Missing observations rank after the deadline."""
    times = sorted(t for t in samples if t is not None)
    n = len(samples)
    def percentile(f):
        rank = ceil(n * f)
        return round(times[rank-1] / SECOND, 2) if rank <= len(times) else '>1800'
    return dict(n=n, by60=sum(t <= 60 * SECOND for t in times),
                by300=sum(t <= 300 * SECOND for t in times), by1800=len(times),
                median_s=percentile(.5), p95_s=percentile(.95))


def cases(sparse):
    if sparse:
        for sites in (4, 8, 16):
            for stride in (1, 4, 6, 10):
                yield sites, sites, False, False, stride
    else:
        for sites in (1, 2, 4, 8, 16, 32):
            for period in (4, 8, 16, 32):
                for blocked in (False, True):
                    for alternating in (False, True):
                        yield sites, period, alternating, blocked, 1


def rows(runs, sparse=False):
    for sites, period, alternating, blocked, stride in cases(sparse):
        samples = dict(any_client=[], target_client=[], neighbor=[], all_neighbors=[])
        for seed in range(SEED, SEED + runs):
            first, target, peers = trial(seed, sites, period, alternating, blocked, stride=stride)
            samples['any_client'].append(first)
            samples['target_client'].append(target)
            if peers:
                samples['neighbor'].extend(peers)
                samples['all_neighbors'].append(max(peers) if None not in peers else None)
        for metric, values in samples.items():
            if values:
                summary = dict(sites=sites, period=period, centers=1 + alternating,
                               blocked_A=int(blocked), metric=metric, first_seed=SEED,
                               runs=runs, reserved_s_h=360 * (CLOSE - OPEN) / SECOND / stride,
                               tx_s_h=360 * AIR / (SECOND * period * stride), **score(values))
                if sparse:
                    summary.update(stride_beats=stride,
                                   by900=sum(v is not None and v <= 900 * SECOND for v in values))
                yield summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=1024)
    parser.add_argument('--sparse', action='store_true',
                        help='Compare a shared fixed-center window every 1, 4, 6 or 10 beats')
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('Expected positive run count')
    results = rows(args.runs, args.sparse)
    row = next(results)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(row))
    writer.writeheader()
    writer.writerow(row)
    writer.writerows(results)
