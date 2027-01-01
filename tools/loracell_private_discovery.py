#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Optional receive-only ATAK acquisition model. No packet codec or radio I/O."""
import argparse
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
import hmac
import json
from random import Random
from struct import pack

import loracell_site_beacons as public
from qk_cell import QK
from qk_dwell import CENTERS, LIMIT_US, Schedule, WINDOW_US

MAX_SITES = 8
EARLY, LATE = -200_000, 250_000
BEAT = WINDOW_US
assert BEAT == public.BEAT and max(QK) <= LIMIT_US


@dataclass(frozen=True)
class Site:
    region: int
    network: int
    site: int
    generation: int
    key: bytes = field(repr=False)

    def __post_init__(self):
        for value, low, high in ((self.region, 0, 255), (self.network, 0, 511),
                                 (self.site, 1, 255), (self.generation, 1, 2**32-1)):
            if type(value) is not int or not low <= value <= high:
                raise ValueError('invalid trusted site context')
        if type(self.key) is not bytes or len(self.key) != 32:
            raise ValueError('expected 32 bytes of discovery material')

    @property
    def identity(self):
        return self.region, self.network, self.site

    def derive(self, purpose):
        # Discovery only. No enrollment, session or device admission secret here.
        context = pack('!BHBI', *self.identity, self.generation)
        return hmac.digest(self.key, b'LoRaCell/private-rx/v1/' + purpose + context, 'sha256')


@dataclass(frozen=True)
class Network:
    """Trusted discovery profile. No site identities or coordinates."""
    region: int
    network: int
    generation: int
    key: bytes = field(repr=False)
    lanes: int = 4

    def __post_init__(self):
        self.source(1)  # validate the shared provisioning fields
        if type(self.lanes) is not int or self.lanes not in (1, 2, 4, 8):
            raise ValueError('expected one, two, four or eight timing lanes')

    def source(self, number):
        return Site(self.region, self.network, number, self.generation, self.key)

    def lane(self, number):
        return (number - 1) % self.lanes

    def timing(self):
        context = pack('!BHIB', self.region, self.network, self.generation, self.lanes)
        return hmac.digest(self.key, b'LoRaCell/private-rx/v1/network-timing' + context, 'sha256')


class NetworkSchedule(Schedule):
    """Each lane applies a distinct permutation to the same keyed hopping sequence."""
    def __init__(self, profile, lane, site=None):
        super().__init__(profile.timing())
        self.offset = lane * (len(CENTERS) // profile.lanes)
        if site is not None:
            # Only QK timing is shared. Data lanes retain site-specific material.
            self.plan = Schedule(site.derive(b'control-hop')).plan
        else:
            self.plan = None

    @lru_cache(maxsize=16)
    def block(self, i):
        return tuple(CENTERS[(CENTERS.index(c) + self.offset) % len(CENTERS)]
                     for c in super().block(i))


@dataclass(frozen=True)
class Fix:
    """Seconds and PPS checked by the local GNSS adapter at the instant of use."""
    utc_us: int
    age_us: int
    bound_us: int
    pps_valid: bool

    def fresh(self):
        return (self.pps_valid is True and type(self.utc_us) is int and self.utc_us >= 0
                and type(self.age_us) is int and 0 <= self.age_us < public.SECOND
                and type(self.bound_us) is int and 0 <= self.bound_us <= public.ERROR)


@dataclass(frozen=True)
class Listen:
    site: Site | None
    beat: int
    center: int

    @property
    def open_us(self):
        return self.beat * BEAT + EARLY - public.SWITCH - public.ERROR

    @property
    def close_us(self):
        return self.beat * BEAT + LATE + QK[self.beat % len(QK)] + public.ERROR


@dataclass(frozen=True)
class Carrier:
    """Synthetic verifier evidence, never serialized into extra RF bytes."""
    boot: int
    previous: bytes
    tag: bytes
    source: int


class Tower:
    def __init__(self, site, profile=None):
        self.site = site
        if profile is None:
            self.schedule = Schedule(site.derive(b'control-hop'))
            self.verifier = site.derive(b'carrier-fixture')
        else:
            if profile.source(site.site) != site:
                raise ValueError('site not in the discovery network')
            self.schedule = NetworkSchedule(profile, profile.lane(site.site), site)
            self.verifier = site.derive(b'network-fixture' + bytes([profile.lanes]))

    def listen(self, beat):
        return Listen(self.site, beat, self.schedule.qk(beat))

    def tag(self, beat, boot, previous):
        slot = self.listen(beat)
        event = pack('!QQBI', beat, boot, slot.center, QK[beat % len(QK)])
        return hmac.digest(self.verifier, event + previous, 'sha256')

    def emit(self, beat, boot, previous=b''):
        """Fixture reports the exact preceding event tag, or none after restart."""
        return Carrier(boot, previous, self.tag(beat, boot, previous), self.site.site)

    def verified(self, beat, carrier):
        return (isinstance(carrier, Carrier) and type(carrier.boot) is int
                and type(carrier.source) is int and carrier.source == self.site.site
                and 0 < carrier.boot < 2**64 and type(carrier.previous) is bytes
                and len(carrier.previous) in (0, 32) and type(carrier.tag) is bytes
                and hmac.compare_digest(carrier.tag, self.tag(beat, carrier.boot, carrier.previous)))


class Search:
    """One pending appointment, one local capture, no transmit authority."""
    def __init__(self, sites):
        self.network = sites if isinstance(sites, Network) else None
        if self.network:
            self.lanes = [NetworkSchedule(sites, i) for i in range(sites.lanes)]
            self.count = sites.lanes
        else:
            self.towers = self.known_sites(sites)
            self.count = len(self.towers)
        self.cursor = 0
        self.last = -1
        self.clear()

    @staticmethod
    def known_sites(sites):
        if not 1 <= len(sites) <= MAX_SITES or len({s.identity for s in sites}) != len(sites):
            raise ValueError('expected one to eight distinct approved sites')
        ranked = sorted(sites, key=lambda s: (s.derive(b'scan-order'), s.identity))
        return [Tower(s) for s in ranked]

    def clear(self):
        self.pending = self.capture = self.confirmed = None

    def plan(self, fix):
        """Schedule the next complete envelope, skipping late appointments."""
        if not fix or not fix.fresh():
            self.clear()
            return None
        beat = (fix.utc_us - EARLY + public.SWITCH + public.ERROR + BEAT - 1) // BEAT
        if beat <= self.last:
            self.clear()
            return None
        if beat != self.last + 1 or self.pending:
            self.clear()
        if self.last < 0:
            self.cursor = beat % self.count
        self.last = beat
        self.confirmed = None
        if self.network:
            self.pending = Listen(None, beat, self.lanes[self.cursor].qk(beat))
        else:
            self.pending = self.towers[self.cursor].listen(beat)
        return self.pending

    def observe(self, fix, center, carrier, launch_us=None):
        """Call once at scheduled close, including on erasure. Return candidate only."""
        slot = self.pending
        self.pending = None
        if not self.network:
            tower = self.towers[self.cursor]
        elif (isinstance(carrier, Carrier) and type(carrier.source) is int
              and 1 <= carrier.source <= 255 and self.network.lane(carrier.source) == self.cursor):
            # Untrusted source hint selects exactly one verifier, never a tower list.
            tower = Tower(self.network.source(carrier.source), self.network)
        else:
            tower = None
        self.confirmed = None
        if (not slot or not tower or not fix or not fix.fresh() or fix.utc_us != slot.close_us
                or type(launch_us) is not int
                or not EARLY <= launch_us - slot.beat * BEAT <= LATE
                or type(center) is not int or center != slot.center
                or not tower.verified(slot.beat, carrier)):
            self.clear()
            if slot:
                self.cursor = (self.cursor + 1) % self.count
            return None
        slot = tower.listen(slot.beat)
        if (self.capture and carrier.source == self.capture.source
                and carrier.boot == self.capture.boot
                and hmac.compare_digest(carrier.previous, self.capture.tag)):
            self.confirmed = slot
        self.capture = carrier
        return slot.site.identity

    def admission_candidate(self, fix, window, *, boot, generation, error_us):
        """Pass only a current candidate to the independent admission controller."""
        slot = self.confirmed
        if (not slot or not fix or not fix.fresh()
                or not slot.close_us <= fix.utc_us < (slot.beat + 1) * BEAT
                or type(boot) is not int or boot != self.capture.boot
                or type(generation) is not int or generation != slot.site.generation):
            self.clear()
            return None
        if (type(error_us) is int and 0 <= error_us <= 5
                and isinstance(window, public.JoinWindow) and window.verified is True
                and window.clock_valid is True and window.beat == slot.beat
                and window.site == slot.site.identity and window.policy.offers('invite')):
            return slot.site.identity
        return None


def fixture(i):
    return Site(5, 34, i, 1, sha256(b'public ATAK study only').digest())


def check_neighborhood(boards, lanes=4):
    """One mutually audible group. No key needed to check static timing overlap."""
    if type(lanes) is not int or lanes not in (1, 2, 4, 8):
        raise ValueError('invalid timing lane count')
    occupied = {}
    for b in boards:
        if 'schedule' in b.args:
            raise ValueError('expand preset before planning discovery')
        if 'access' not in b.args or not b.interface_up('lora0'):
            continue
        slot = (b.home.region, b.home.network, (b.site - 1) % lanes)
        if occupied.setdefault(slot, b.site) != b.site:
            raise ValueError('two audible sites share a timing lane')
    return occupied


def trial(seed, rx, towers, outsiders=()):
    """Single receiver, no site list. Equal launch times and no capture effect."""
    start = Random(seed).randrange(3600 * public.SECOND)
    noise = Random(seed + 2_000_000)
    first = confirmed = None
    radio_us = 0
    slot = rx.plan(Fix(start, 0, 0, True))
    previous = {t: b'' for t in towers}
    for beat in range(start // BEAT, start // BEAT + public.LIMIT // BEAT + 1):
        common, _, client = noise.random(), noise.random(), noise.random()
        if beat != slot.beat:
            continue
        if slot.close_us > start + public.LIMIT:
            break
        radio_us += slot.close_us - slot.open_us
        # Each transmitter evolves independently of what the receiver hears.
        sent = {t: t.emit(beat, 1, previous[t]) for t in towers}
        previous = {t: packet.tag for t, packet in sent.items()}
        signals = [t for t in towers if t.schedule.qk(beat) == slot.center]
        blocked = any(t.schedule.qk(beat) == slot.center for t in outsiders)
        packet = launch = None
        if len(signals) == 1 and not blocked and common >= .05 and client >= .10:
            packet = sent[signals[0]]
            launch = beat * BEAT + 80_000
        fix = Fix(slot.close_us, 0, 0, True)
        if rx.observe(fix, slot.center, packet, launch):
            first = first or slot.close_us - start
        if rx.confirmed:
            confirmed = slot.close_us - start
            break
        slot = rx.plan(fix)
    return first, confirmed, radio_us


def simulate(profile, ids, outsiders=(), runs=1024):
    towers = [Tower(profile.source(i), profile) for i in ids]
    hits, pairs, costs = zip(*(trial(s, Search(profile), towers, outsiders)
                              for s in range(public.SEED, public.SEED + runs)))
    return dict(mode='network', lanes=profile.lanes, sites=list(ids), first=public.score(hits),
                confirmed=public.score(pairs), mean_radio_s=round(sum(costs)/runs/1e6, 3))


def network_study(runs=1024):
    outsiders = [Tower(Site(8, 123, i, 1, sha256(b'outside study').digest()))
                 for i in range(1, 4)]
    for lanes, ids in ((1, [77]), (2, [77]), (4, [77]), (8, [77]),
                       (2, [77, 146]), (4, [77, 146]), (4, [77, 146, 11, 32]), (4, [77, 81])):
        profile = Network(5, 34, 1, fixture(1).key, lanes)
        yield simulate(profile, ids, outsiders[:4-len(ids)], runs)


def private_twin(boards, lanes=None, runs=1024):
    """Explicit offline override for one mutually audible neighborhood."""
    settings = {tuple(b.args.get('discovery', ())) for b in boards}
    if len(settings) != 1:
        raise ValueError('inconsistent discovery settings')
    mode = settings.pop()
    if mode:
        if lanes is not None and lanes != int(mode[-1]):
            raise ValueError('override conflicts with private profile')
        lanes = int(mode[-1])
        for site in {b.site for b in boards}:
            if public.beacon([b for b in boards if b.site == site], 0) is not None:
                raise ValueError('private profile produced a public announcement')
    elif lanes is None:
        raise ValueError('public twin needs an explicit private experiment')
    occupied = check_neighborhood(boards, lanes)
    homes = {(region, network) for region, network, lane in occupied}
    if len(homes) != 1:
        raise ValueError('expected active access sites on one network')
    region, network = homes.pop()
    profile = Network(region, network, 1, fixture(1).key, lanes)
    return dict(profile='configured' if mode else 'offline override',
                public_announcements=0, extra_discovery_tx_us=0,
                search=simulate(profile, sorted(occupied.values()), runs=runs))


def study(runs=1024):
    seeds = range(public.SEED, public.SEED + runs)
    hints = [public.trial(s, 4, 4, stride=10)[1] for s in seeds]
    yield dict(mode='public target hint', **public.score(hints),
               mean_radio_s=round(sum(t or public.LIMIT for t in hints)/runs/1e6, 3))
    towers = [Tower(fixture(i)) for i in range(1, 5)]
    for count in (1, 4, 8):
        # The other candidates are provisioned but out of range.
        sites = [fixture(i) for i in range(4, 4 + count)]
        results = [trial(s, Search(sites), towers[-1:], towers[:-1]) for s in seeds]
        hits, pairs, costs = zip(*results)
        yield dict(mode='private', candidates=count, first=public.score(hits),
                   confirmed=public.score(pairs), mean_radio_s=round(sum(costs)/runs/1e6, 3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--twin', help='simulate private GNSS search on one local neighborhood')
    parser.add_argument('--lanes', type=int, choices=(1, 2, 4, 8))
    args = parser.parse_args()
    if args.twin:
        import loracell_twin
        try:
            _, plans = loracell_twin.read(args.twin)
            result = private_twin(next(iter(plans.values())), args.lanes)
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            parser.error('Check active access sites and lane conflicts. Public twins need explicit --lanes.')
    else:
        if args.lanes:
            parser.error('--lanes requires --twin')
        result = [*study(), *network_study()]
    print(json.dumps(result, indent=2))
