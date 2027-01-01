#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Region 1. Independent private networks, concurrent installs and moving leaves.
Offline planning study. Authorization, clocks and installation readback are inputs.
"""

import loracell_private as private
import argparse
from collections import Counter, defaultdict
import csv
import ctypes as ct
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from random import Random
from math import dist
import tempfile

from loracell_auto import footprint, color
from loracell_field_setup import Assignment, State, STEP
from loracell_join_size import host
import loracell_interregion as ir
import loracell_site_beacons as b
import loracell_r2 as r2
from qk_cell import rf
from qk_dwell import rank

SECOND = b.SECOND
BEAT = STEP // SECOND
assert BEAT == 5 and b.BEAT == 2 * STEP
SLOTS = 4
LIMIT = 7200
LICENSE = "CC BY 4.0, Jonathan Yantis"


SHAPES = ("towns", "dense", "corridor", "ridge", "scattered", "islands", "valley")


def geometry(shape, n, seed):
    if shape in ("towns", "dense", "corridor"):
        return footprint(shape, n, seed)[:3]
    rng = Random(seed + 1709)
    near = [set() for _ in range(n)]
    if shape == "ridge":
        # The first node has line of sight to every installation, the
        # houses have short links only within their own group of three.
        edges = [(a, z) for a in range(n) for z in range(a + 1, n) if not a or (a - 1) // 3 == (z - 1) // 3]
    else:
        if shape == "scattered":
            points = [(0.0, 0.0)] + [(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(n - 1)]
            radius = 0.76
        elif shape == "valley":
            # A compact village with a single mountain pass to a long road.
            cut = max(1, n // 3)
            points = [
                (rng.random() * 0.68, rng.random() * 0.68)
                if i < cut
                else (3.0 + (i - cut) * 0.64, rng.random() * 0.2)
                for i in range(n)
            ]
            radius = 0.96
        else:
            # Buildings along two streets with zero or one usable pass.
            points = [
                (i % 2 * 3 + rng.uniform(-0.14, 0.14), i // 2 * 0.54 + rng.uniform(-0.1, 0.1))
                for i in range(n)
            ]
            radius = 0.9
        edges = [(a, z) for a in range(n) for z in range(a + 1, n) if dist(points[a], points[z]) <= radius]
        if shape == "valley" and n >= 2:
            edges.append((cut - 1, cut))
    for a, z in edges:
        near[a].add(z)
        near[z].add(a)
    # Discovery order, no renumbering of disconnected islands into range.
    depth = {0: 0}
    parents = [-1] + [None] * (n - 1)
    queue = [0]
    for a in queue:
        for z in sorted(near[a]):
            if z not in depth:
                parents[z] = a
                depth[z] = depth[a] + 1
                queue.append(z)
    for x in range(1, n):
        if parents[x] is None:
            parents[x] = x
    conflicts = [a.union(*(near[z] for z in a)) - {x} for x, a in enumerate(near)]
    return parents, near, conflicts


@dataclass(frozen=True)
class Case:
    sites: int = 8
    nets: int = 1
    mobile: int = 0
    shape: str = "towns"
    plan: str = "survey"
    load: str = "mixed"
    motion: str = "mobile"
    beacon: str = "sponsor"
    border: str = "auto"
    incident: str = "none"
    topology: str = "chain"

    def __post_init__(self):
        if not (
            1 <= self.sites <= 24
            and 1 <= self.nets <= min(16, self.sites)
            and self.mobile in (0, 10, 25, 50)
            and self.shape in SHAPES
            and self.plan in ("one-hop", "partial", "survey", "planned", "shared", "flex", "relay")
            and self.load in ("mixed", "busy", "storm")
            and self.motion in ("mobile", "fixed")
            and self.topology in ("chain", "star", "fringe")
            and self.incident in ("none", "flap", "partition")
            and self.border in ("auto", "pinned")
            and self.beacon in ("sponsor", "quiet", "all")
        ):
            raise ValueError("Unsupported Region 1 case")


def bootstrap(
    seed,
    count,
    *,
    mode="auto",
    stored=False,
    present=False,
    authorized=True,
    blocked=False,
    deaf=False,
    blocks=4,
):
    """Simultaneous uninitialized devices within one RF neighborhood.
    Resolve provisional claims before granting any service. No forced merge.
    """
    if mode not in ("auto", "extend", "peer") or count < 1:
        raise ValueError("invalid boot intent")
    if stored:
        return "recover", 0
    if mode == "extend" and not present:
        return "wait", 0
    rng = Random(seed)
    if present and mode != "peer":
        unseen = set(range(count))
        for beat in range(30):
            if beat % 4 == 0:
                visit = rng.randrange(4)
            if beat % 4 == visit and not (blocked and beat % 2 == 0) and not deaf and rng.random() >= 0.05:
                unseen = {i for i in unseen if rng.random() < 0.10}
                if not unseen:
                    return ("join" if authorized else "wait"), 0
        count = len(unseen)
        if mode == "extend":
            return "wait", 0
    # Each contender draws one 10 s opportunity in each of four 40 s blocks.
    # A lower authenticated tie-break wins. Missed contenders can persist.
    active = {i: rng.getrandbits(64) for i in range(count)}
    for _ in range(blocks):
        picks = {i: rng.randrange(4) for i in active}
        for tick in range(4):
            send = [i for i in active if picks[i] == tick]
            if len(send) != 1 or deaf or (blocked and tick % 2 == 0) or rng.random() < 0.05:
                continue
            winner = active[send[0]]
            for i in list(active):
                if active[i] > winner and rng.random() >= 0.10:
                    del active[i]
    return "peer" if mode == "peer" else "create", len(active)


def prefix(draw, observed):
    if not 0 <= draw < 512:
        raise ValueError("invalid prefix")
    return next(((draw + i) % 512 for i in range(512) if (draw + i) % 512 not in observed), None)


def commit(lib, node, parent, seat, code, version=1, *, authorized=True, readback=True):
    s = State()
    assert ct.sizeof(s) == lib.lc_join_size()
    a = Assignment(version, node + 1, parent + 1, 1, seat, code // 4, code % 4)
    return bool(
        lib.lc_claim(ct.byref(s), node + 1, 1, authorized)
        and lib.lc_stage(ct.byref(s), ct.byref(a), version - 1, 1, 1)
        and lib.lc_complete(ct.byref(s), version, 1, readback)
    )


@lru_cache(maxsize=4096)
def order(seed, net):
    # Two public centers excluded. Distinct synthetic per-network hop keys.
    return tuple(i for i in rank(str((seed, net)).encode(), b"region1", 0) if i >= 4)


class Mesh:
    def __init__(self, lib, case, seed):
        self.lib, self.case, self.seed = lib, case, seed
        self.c = Counter()
        self.network = {}
        self.nodes = []
        self.home = {}
        self.parent = {}
        self.near = {}
        self.partial = {}
        self.priority = set()
        self.conflict = {}
        self.mobile = set()
        self.seats = {}
        self.links = {}  # child -> (parent, round*4+lane)
        self.peers = {}
        self.live = {}
        self.reserved = defaultdict(dict)
        self.starts = {}
        self.install_air = Counter()
        self.rng = Random(seed + 910000)
        self.permutations = {}
        self.fixed = {}
        self.neighbors = {k: [] for k in range(case.nets)}
        for k in range(1, case.nets):
            left = k - 1 if case.topology == "chain" else 0
            self.neighbors[k].append(left)
            self.neighbors[left].append(k)
        self.candidates = {}
        self.visits = defaultdict(list)
        self.locations = {}
        self.original_near = {}
        self.borders = set()
        self._layout()

    def _layout(self):
        cfg = self.case
        first = 0
        # Founders are explicitly independent owners. Simultaneous founders
        # of the SAME intended network are exercised by bootstrap() separately.
        rng = Random(self.seed + 30000)
        for k in range(cfg.nets):
            if cfg.topology == "fringe" and cfg.nets > 1:
                hub = min(cfg.sites - cfg.nets + 1, cfg.sites // 2)
                rest = cfg.sites - hub
                n = hub if not k else rest // (cfg.nets - 1) + int(k <= rest % (cfg.nets - 1))
            else:
                n = cfg.sites // cfg.nets + int(k < cfg.sites % cfg.nets)
            nodes = list(range(first, first + n))
            self.nodes.append(nodes)
            visible = {self.home[j].network for j in self.neighbors[k] if j < k}
            draw = rng.randrange(512)
            number = prefix(draw, visible)
            self.c["reselected"] += number != draw
            self.home[k] = ir.Domain(private.PRIVATE_REGION, number)
            self.permutations[k] = order(self.seed, k)
            parents, near, real = geometry(cfg.shape, n, self.seed + 7919 * k)
            # Keep the physical root and potential second border fixed.
            leaves = [
                i for i in range(n - 1, 0, -1) if i not in parents and (cfg.nets == 1 or i != 1) and n >= 3
            ]
            wanted = ((first + n) * cfg.mobile + 50) // 100 - (first * cfg.mobile + 50) // 100
            moving = leaves[:wanted]
            self.mobile.update(first + i for i in moving)
            for j, x in enumerate(nodes):
                self.network[x] = k
                self.near[x] = {first + i for i in near[j]}
                self.conflict[x] = {first + i for i in real[j]}
                if j:
                    self.parent[x] = first + parents[j]
                    self.c["isolated"] += parents[j] == j
            # Incomplete installer survey. Withhold 10% of the indirect
            # conflicts but preserve the real graph for the receiver.
            survey = Random(self.seed + 7500 + k)
            for x in nodes:
                self.partial[x] = set(self.near[x])
            for x in nodes:
                for y in sorted(self.conflict[x] - self.near[x]):
                    if y < x and survey.random() >= 0.10:
                        self.partial[x].add(y)
                        self.partial[y].add(x)
            if cfg.plan == "relay" and cfg.shape == "valley":
                cut = max(1, n // 3)
                self.priority.update(nodes[cut - 1 : cut + 1])
            if cfg.plan == "planned":
                self.fixed.update({first + j: v for j, v in color(real).items()})
            self.seats[first] = 0
            self.live[first] = 0
            first += n
        self.roots = {a[0] for a in self.nodes}
        self.boundary = {i for a in self.nodes for i in a[:4]}
        self.original_near = {x: v.copy() for x, v in self.near.items()}
        for x in self.mobile:
            p = self.parent[x]
            ns = self.nodes[self.network[x]]
            candidates = [y for y in ns if y not in self.mobile and y != p and self.parent.get(y) != y]
            if candidates:
                self.candidates[x] = min(candidates, key=lambda y: (abs(y - p), y))

    def relocate(self, x, away):
        # Move the entire serving cell to the vicinity of a different
        # fixed parent. Recompute interference in BOTH directions.
        ns = self.nodes[self.network[x]]
        for z in ns:
            self.near[z].discard(x)
        self.near[x] = set(self.original_near[x]) if not away else {self.candidates[x]}
        if away:
            self.near[x].update(z for z in self.original_near[self.candidates[x]] if z not in self.mobile)
        else:
            self.near[x].difference_update(self.locations)
        for z in self.near[x]:
            self.near[z].add(x)
        if away:
            self.locations[x] = self.candidates[x]
        else:
            self.locations.pop(x, None)
        for z in ns:
            self.conflict[z] = self.near[z].union(*(self.near[a] for a in self.near[z])) - {z}

    def adjacent(self, x, y):
        if self.network[x] == self.network[y]:
            return x == y or y in self.conflict[x]
        return (
            x in self.boundary and y in self.boundary and self.network[x] in self.neighbors[self.network[y]]
        )

    def occupied(self, x, parent, *, moving=False, peer=False):
        """Return conflict and half-duplex masks. Never move active incumbents."""
        cfg = self.case
        k = self.network[x]
        known = self.near[x] if cfg.plan == "one-hop" else self.conflict[x]
        if cfg.plan == "partial":
            known = self.partial[x]
        if moving:
            known = self.conflict[x]
        deny = used = busy = 0
        for y, v in self.seats.items():
            if y == x or self.network[y] != k:
                continue
            used |= 1 << v
            if y in known or cfg.plan == "shared":
                deny |= 1 << v
        for a, (z, slot) in list(self.links.items()) + list(self.peers.items()):
            if moving and a == x:
                continue
            if x in (a, z) or parent in (a, z):
                busy |= 15 << (slot // 4 * 4)
            elif self.network[a] == k and (
                self.adjacent(parent, a) or self.adjacent(parent, z) or a in known or z in known
            ):
                busy |= 1 << slot
        if cfg.plan == "planned" and not moving:
            deny |= 255 ^ (1 << self.fixed[x]) if x in self.fixed else 255
        return self.lib.lc_choose(0 if peer else deny, used, busy, SLOTS, 1)

    def pairing(self):
        # One direct edge per adjacent pair. No paths through intermediate nets.
        for k in range(1, self.case.nets):
            left_net = self.neighbors[k][0]
            if any(j < k and self.home[j] == self.home[k] for j in self.neighbors[left_net]):
                self.c["ambiguous"] += 1
                continue
            right, left = self.nodes[k], self.nodes[left_net]
            pairs = [(right[0], left[min(1, len(left) - 1)])]
            if self.case.border == "auto":
                pairs.extend(product(right[:4], left[:4]))
            for a, z in pairs:
                if any(v not in self.live or v in self.mobile for v in (a, z)):
                    continue
                code = self.occupied(a, z, peer=True)
                if code < 0:
                    continue
                self.peers[a] = (z, code >> 8)
                self.starts[a] = max(self.live[a], self.live[z])
                self.c["border_changed"] += (a, z) != pairs[0]
                break

    def public(self, sponsor, flags):
        k = self.network[sponsor]
        raw = b.FRAME.pack(
            b.PRESSURE,
            1,
            self.home[k].network,
            sponsor + 1,
            sponsor + 1,
            0,
            1 << self.seats[sponsor],
            16,
            *[sponsor + 1 if i == self.seats[sponsor] else 0 for i in range(8)],
        )
        return b.infrastructure(raw, sponsor=flags, peer=self.case.nets > 1)

    def prepare(self):
        """Serialize one candidate per authority, preserving its tentative slot.
        Existing service is replayed with all occupied radio turns removed.
        """
        rng = self.rng
        waiting = {k: set(a[1:]) for k, a in enumerate(self.nodes)}
        task = {}
        seen = {}
        visits = {}
        limits = {}
        tried = defaultdict(set)
        backoff = Counter()
        for t in range(0, LIMIT, BEAT):
            if not any(waiting.values()) and not task:
                break
            eligible = {}
            for k, items in waiting.items():
                if self.case.plan in ("flex", "relay") and k not in task:
                    for x in sorted(items):
                        if self.parent[x] not in tried[x] and (
                            self.parent[x] in self.live or self.parent[x] in items
                        ):
                            continue
                        candidates = sorted((self.near[x] & self.live.keys()) - tried[x] - self.mobile)
                        if candidates:
                            self.parent[x] = candidates[0]
                            self.c["parent_changed"] += 1
                ready = sorted(
                    x
                    for x in items
                    if self.live.get(self.parent[x], LIMIT) <= t and self.parent[x] not in tried[x]
                )
                if self.priority:
                    ready = [x for x in ready if x in self.priority] or ready
                if ready and k not in task:
                    sponsor = self.parent[ready[0]]
                    eligible[k] = [x for x in ready if self.parent[x] == sponsor]
            if not eligible and not task:
                if self.case.plan not in ("flex", "relay"):
                    break
                # An unreachable parent can leave a reachable neighbor stranded.
                for k, items in waiting.items():
                    for x in sorted(items):
                        options = sorted((self.near[x] & self.live.keys()) - tried[x] - self.mobile)
                        if options:
                            self.parent[x] = options[0]
                            eligible[k] = [x]
                            break
                if not eligible:
                    break
            if t % 10 == 0:
                # Public RX during the last 100 ms visit. A claim always
                # uses a later opportunity. Each sponsor gets at most 10 min.
                tx = []
                for x, start in self.live.items():
                    if start > t:
                        continue
                    k = self.network[x]
                    opening = k in eligible and self.parent[eligible[k][0]] == x
                    if opening:
                        limits.setdefault((k, x), t + 600)
                    fast = self.case.beacon == "all" or (
                        self.case.beacon == "sponsor" and opening and t < limits[k, x]
                    )
                    block = 40 if fast else 200
                    key = x, block, t // block
                    if key not in visits:
                        visits[key] = rng.randrange(block // 10) * 10
                    if t % block == visits[key]:
                        tx.append(x)
                        self.visits[t].append(x)
                        self.install_air[x] += b.AIR
                        self.c["beacons"] += 1
                for x in tx:
                    k = self.network[x]
                    if k not in eligible or x != self.parent[eligible[k][0]]:
                        continue
                    if not b.offers(self.public(x, True))[0] or rng.random() < 0.05:
                        continue
                    for y in eligible[k]:
                        if any(z != x and self.adjacent(y, z) for z in tx):
                            continue
                        if rng.random() >= 0.10:
                            seen[y] = t + 60
                for k, items in eligible.items():
                    contenders = [x for x in items if seen.get(x, 0) > t and seen[x] < t + 60]
                    # Bounded backoff. A failed request cannot occupy every next slot.
                    contenders = [x for x in contenders if rng.random() < 1 / (1 + min(7, backoff[x]))]
                    slots = {x: rng.randrange(3) for x in contenders}
                    for x in contenders:
                        backoff[x] += 1
                        self.install_air[x] += rf(7, 48)
                        self.c["requests"] += 1
                    ok = [
                        x
                        for x in contenders
                        if list(slots.values()).count(slots[x]) == 1 and rng.random() >= 0.1
                    ]
                    if not ok:
                        continue
                    x = ok[0]
                    p = self.parent[x]
                    choice = self.occupied(x, p)
                    waiting[k].remove(x)
                    if choice == -2 and self.case.plan in ("flex", "relay"):
                        tried[x].add(p)
                        seen.pop(x, None)
                        backoff[x] = 0
                        if self.near[x] - tried[x] - self.mobile:
                            waiting[k].add(x)
                            continue
                    if choice < 0:
                        self.c["access_full" if choice == -1 else "trunk_full"] += 1
                        continue
                    seat, slot = choice & 255, choice >> 8
                    self.links[x] = (p, slot)
                    self.seats[x] = seat
                    path = []
                    v = x
                    while v not in self.roots:
                        path.append(v)
                        v = self.parent[v]
                    # Fresh proof, assignment, readiness, commit, readback.
                    steps = [(x, False, 112)]
                    for up, size in ((True, 96), (False, 192), (True, 72), (False, 112), (True, 72)):
                        steps.extend((v, up, size) for v in (path if up else reversed(path)))
                    task[k] = (x, steps, t + 5, 0)
            for k, (x, steps, due, retries) in list(task.items()):
                if due > t:
                    continue
                v, up, size = steps[0]
                z, slot = self.links[v]
                a, d = (v, z) if up else (z, v)
                self.reserved[t][v] = slot
                self.install_air[a] += rf(9, size)
                self.c["install_pairs"] += 1
                loss = 0.12 if v % 6 == 0 else 0.05
                ok = rng.random() >= loss
                if ok:
                    self.install_air[d] += rf(9, 48)
                    ok = rng.random() >= loss
                if ok:
                    steps.pop(0)
                retries = 0 if ok else retries + 1
                if retries >= 12:
                    self.c["hold"] += 1
                    del task[k]
                    waiting[k].clear()
                elif steps:
                    task[k] = (x, steps, t + 5, retries)
                else:
                    p, slot = self.links[x]
                    assert commit(self.lib, x, p, self.seats[x], slot)
                    self.live[x] = t + 5
                    del task[k]
        for x in list(self.links):
            if x not in self.live:
                self.links.pop(x)
                self.seats.pop(x)
        for x in self.live:
            if x in self.candidates and self.candidates[x] not in self.live:
                del self.candidates[x]
        self.pairing()
        self.c["unreached"] = (
            self.case.sites - len(self.live) - sum(self.c[a] for a in ("hold", "access_full", "trunk_full"))
        )
        self.c["last_join_s"] = max(self.live.values())
        self.c["installed"] = len(self.live)
        self.c["install_rf_us"] = sum(self.install_air.values())
        return self


METRICS = (
    "installed isolated unreached access_full trunk_full last_join_s hold requests beacons "
    "install_pairs install_rf_us reselected ambiguous parent_changed border_changed peer_links "
    "moving_sites moves resumed move_refused max_resume_s unavailable_s peak user_drop "
    "incident_s busy_repair "
    "tx collision retransmit max_tx_ms control_ms policy_refusal no_path"
).split()
METRICS += [
    k + "_" + v
    for k in ("dm", "local", "remote", "peer", "group", "sample", "alert")
    for v in ("n", "ready", "ok", "10", "delivered")
    if v in ("n", "ready", "ok") or k not in ("sample", "alert")
]


def profiles():
    # Independent matched controls. 'growth' starts the offered hour at seed readiness.
    for shape in SHAPES:
        for n in (2, 4, 8, 12, 16, 24):
            yield Case(n, shape=shape), "settled"
        for n in (12, 24):
            yield Case(n, shape=shape, plan="flex"), "settled"
        yield Case(24, shape=shape, plan="flex"), "growth"
    for n in (8, 12, 16, 24):
        for plan in ("one-hop", "partial", "planned", "shared"):
            yield Case(n, plan=plan), "settled"
    for k in (1, 2, 4, 8):
        yield Case(24, k, shape="valley", plan="relay"), "settled"
        yield Case(24, k, shape="corridor", plan="survey"), "settled" if k > 1 else "growth"
    for k in (2, 4, 8, 12, 16):
        for border in ("pinned", "auto"):
            yield Case(24, k, border=border), "settled"
        yield Case(24, k, plan="flex"), "growth"
    for k in (1, 4, 8):
        for load in ("busy", "storm"):
            yield Case(24, k, load=load), "settled"
        for pct in (10, 25, 50):
            for policy in ("mobile", "fixed"):
                yield Case(24, k, pct, motion=policy), "settled"
        yield Case(24, k, 25, plan="flex"), "settled"
    for shape in ("corridor", "ridge", "valley", "scattered", "dense"):
        yield Case(24, 4, 25, shape=shape, plan="flex"), "settled"
    for shape in ("towns", "corridor", "scattered", "valley"):
        for incident in ("none", "flap", "partition"):
            yield Case(24, 4, shape=shape, plan="flex", incident=incident), "settled"
    for shape in SHAPES:
        yield Case(24, 4, 25, shape=shape, plan="flex", load="busy"), "settled"
    for n in (4, 8, 12, 16):
        for pct in (0, 25):
            yield Case(n, mobile=pct, plan="flex", load="busy"), "settled"
    for shape in ("scattered", "valley", "ridge", "corridor", "dense"):
        if shape != "corridor":
            yield Case(24, 4, shape=shape, plan="survey"), "settled"
        yield Case(24, 4, shape=shape, plan="flex", topology="star"), "settled"
    for k in (4, 8, 12):
        for topology in ("star", "fringe"):
            for pct in (0, 25):
                yield Case(24, k, pct, plan="flex", topology=topology), "settled"
    for shape in SHAPES:
        yield Case(24, 4, 25, shape=shape, plan="flex"), "growth"
        yield Case(24, 4, 25, shape=shape, plan="flex", motion="fixed"), "settled"
    for name in ("sponsor", "all", "quiet"):
        yield Case(24, 4, beacon=name), "growth"


def worker_init(folder):
    global join, queues
    join = ct.CDLL(str(Path(folder) / "join.so"))
    join.lc_choose.argtypes = [ct.c_uint32] * 3 + [ct.c_uint8] * 2
    queues = r2.library(Path(folder) / "controller.so")


def trial(job):
    from loracell_region1_air import Service

    case, arm, seed = job
    m = Mesh(join, case, seed).prepare()
    c = m.c
    if arm != "placement":
        c.update(Service(m, queues).run(growth=arm == "growth"))
    return dict(
        **vars(case), arm=arm, seed=seed, step_s=BEAT, **{k: c[k] for k in METRICS}, license=LICENSE
    )


def formation(reps):
    for blocks in (4, 8):
        for n in (1, 2, 4, 8, 16):
            for mode, present, blocked in [
                ("auto", False, False),
                ("auto", True, False),
                ("auto", True, True),
                ("extend", True, True),
                ("extend", False, False),
                ("peer", True, False),
            ]:
                counts = Counter()
                for seed in range(b.SEED, b.SEED + reps):
                    state, founders = bootstrap(
                        seed, n, mode=mode, present=present, blocked=blocked, blocks=blocks
                    )
                    counts[state] += 1
                    counts["split"] += founders > 1
                yield dict(
                    nodes=n,
                    blocks=blocks,
                    mode=mode,
                    existing=int(present),
                    blocked=int(blocked),
                    runs=reps,
                    **{k: counts[k] for k in ("create", "join", "wait", "peer", "split")},
                    license=LICENSE,
                )


def save(path, rows):
    with path.open("x", newline="") as f:
        writer = None
        for row in rows:
            if not writer:
                writer = csv.DictWriter(f, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--suite", choices=["single", "field", "placement", "formation"], default="single")
    p.add_argument("--sites", type=int, default=8)
    p.add_argument("--nets", type=int, default=1)
    p.add_argument("--shape", choices=SHAPES, default="towns")
    p.add_argument("--mobile", type=int, default=0)
    p.add_argument("--load", choices=["mixed", "busy", "storm"], default="mixed")
    p.add_argument(
        "--plan",
        choices=["one-hop", "partial", "survey", "planned", "shared", "flex", "relay"],
        default="survey",
    )
    p.add_argument("--motion", choices=["fixed", "mobile"], default="mobile")
    p.add_argument("--topology", choices=["chain", "star", "fringe"], default="chain")
    p.add_argument("--incident", choices=["none", "flap", "partition"], default="none")
    p.add_argument("--border", choices=["auto", "pinned"], default="auto")
    p.add_argument("--beacon", choices=["sponsor", "all", "quiet"], default="sponsor")
    p.add_argument("--growth", action="store_true")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--workers", type=int, default=1)
    a = p.parse_args(argv)
    if not __debug__ or a.runs < 1 or a.workers < 1:
        p.error("Use assertions, positive runs and positive workers")
    if a.out.exists():
        p.error("Use a fresh output path")
    if a.suite == "formation":
        save(a.out, formation(a.runs))
        return
    if a.suite == "single":
        try:
            case = Case(
                a.sites,
                a.nets,
                a.mobile,
                a.shape,
                a.plan,
                a.load,
                a.motion,
                a.beacon,
                a.border,
                a.incident,
                a.topology,
            )
        except ValueError as e:
            p.error(str(e))
        choices = [(case, "growth" if a.growth else "settled")]
    elif a.suite == "field":
        choices = list(profiles())
    else:
        choices = [
            (Case(n, shape=shape, plan=plan), "placement")
            for n, shape, plan in product((4, 8, 12, 16, 24), SHAPES, ("survey", "flex"))
        ]
        choices.extend((Case(n, shape="valley", plan="relay"), "placement") for n in (8, 12, 16, 24))
    assert len(set(choices)) == len(choices), [x for x in choices if choices.count(x) > 1]
    jobs = [(case, arm, b.SEED + i) for case, arm in choices for i in range(a.runs)]
    with tempfile.TemporaryDirectory() as tmp:
        host(tmp)
        r2.build(tmp)
        if a.workers == 1:
            worker_init(tmp)
            save(a.out, map(trial, jobs))
        else:
            with Pool(a.workers, initializer=worker_init, initargs=(tmp,)) as pool:
                save(a.out, pool.imap(trial, jobs, chunksize=3))
    print(len(jobs), "Region 1 trials saved to", a.out)


if __name__ == "__main__":
    main()
