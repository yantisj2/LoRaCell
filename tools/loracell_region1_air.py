# Copyright (c) 2027 Jonathan Yantis. MIT. Generated tables CC BY 4.0.
"""One physical radio per tower. Calendar and end-to-end scoring for Region 1."""

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from random import Random
import loracell_r2 as r2
from loracell_private import lookup
from qk_cell import rf

GUARD = 30000
# Time in ms. Control, three client TXs, four bidirectional pairs, DL,
# then a separate request OR public visit at the tail of alternating turns.
BEAT = 5000
assert 200 + 3 * 300 + 8 * 400 + 400 + 300 == BEAT
assert rf(9, 216) + GUARD <= 400000 and rf(10, 72) + GUARD <= 300000
COST = lru_cache(None)(rf)
LOADS = {"mixed": (144, 240, 12, 12), "busy": (360, 480, 24, 24), "storm": (144, 1200, 12, 24)}
DM, PROOF, GROUP, SAMPLE, ALERT = range(5)


@dataclass(frozen=True, slots=True)
class Item:
    key: int
    kind: int
    src: int
    dst: int
    born: int
    expires: int
    scope: str
    origin: int


class Lane:
    """Compiled 192-entry R2 packer, one outstanding parcel, ACK in reverse."""

    def __init__(self, lib, c):
        self.q = r2.Link(lib, lambda x: x.kind == ALERT)
        self.c = c
        self.held = []
        self.got = False
        self.bytes = 0

    def put(self, t, m):
        self.q.put((t, min(m.kind, 3), m.expires, 0, m), self.c)
        self.c["peak"] = max(self.c["peak"], self.q.peak)

    def pick(self, t):
        q = self.q
        if self.held and all(m.expires <= t for m in self.held):
            self.got = False
            self.held = []
        if self.held:
            self.c["retransmit"] += 1
            return self.bytes
        if not q.n:
            return 0
        b = q.batch
        q.lib.lc_pack(q.pool, t, t, 0, b)
        self.held = [q.detach(i)[-1] for i in b.taken[: b.n]]
        for i in b.expired[: b.discarded]:
            q.detach(i)
        q.n -= b.n + b.discarded
        assert q.n == q.pool.used
        self.bytes = b.bytes
        return self.bytes if self.held else 0


def workload(mesh, seed, seconds):
    """Exact hourly counts per requested site. Returns share of unavailable work."""
    jobs = defaultdict(list)
    serial = 0
    rates = LOADS[mesh.case.load]
    for a, k in mesh.network.items():
        ns = mesh.nodes[k]
        adjacent = mesh.neighbors[k]

        def pick(rng, kind, ns=ns, adjacent=adjacent, a=a):
            if kind in (ALERT, SAMPLE):
                return [ns[0]]
            if kind == GROUP:
                # Up to three other cells, one subscribed listener per cell.
                others = [x for x in ns if x != a]
                return rng.sample(others, min(3, len(others))) or [a]
            p = rng.random()
            if p < 0.30:
                return [a]
            if p < 0.50 and adjacent:
                return [rng.choice(mesh.nodes[rng.choice(adjacent)])]
            return [rng.choice([x for x in ns if x != a] or ns)]

        for j, (kind, count) in enumerate(zip((DM, SAMPLE, GROUP, ALERT), rates, strict=True)):
            rng = Random(seed * 10000 + a * 10 + j)
            for _ in range(count * seconds // 3600):
                if mesh.case.load == "storm" and kind == SAMPLE and rng.random() < 0.4:
                    born = rng.randrange(1200, 1320)
                else:
                    born = rng.randrange(seconds)
                targets = pick(rng, kind)
                scope = (
                    "sample"
                    if kind == SAMPLE
                    else "alert"
                    if kind == ALERT
                    else "group"
                    if kind == GROUP
                    else "local"
                    if targets[0] == a
                    else "peer"
                    if k != mesh.network[targets[0]]
                    else "remote"
                )
                expiry = born + (60 if kind == GROUP else 180)
                serial += 1
                # A multicast source transmits once. Copies are made at branches.
                m = Item(serial, kind, a, tuple(targets), born * 1000, expiry * 1000, scope, a)
                jobs[(born + 4) // 5 * 5].append(m)
    return jobs


class Service:
    def __init__(self, mesh, lib):
        self.m, self.lib = mesh, lib
        self.c = Counter()
        self.rng = Random(mesh.seed + 17000)
        self.sites = set(mesh.live)
        self.air = Counter()
        self.uplink = defaultdict(deque)
        self.links = {}
        self.dl = {}
        self.path = {}
        self.received = set()
        self.verified = set()
        self.reported = set()
        self.retry = defaultdict(list)
        self.movers = sorted(set(mesh.candidates) & self.sites)
        self.original = {x: (mesh.links[x], mesh.seats[x]) for x in self.movers}
        self.failed = set()
        self.disabled = set()
        self.moving = {}
        self.active = set()
        self.peered = set()
        self.peer_proofs = Counter()
        self.control = Counter()
        self.switches = []
        self.changing = set()

    def refresh(self):
        self.path.clear()
        m = self.m
        self.active_graph = defaultdict(list)
        for x, (y, _slot) in list(m.links.items()) + list(m.peers.items()):
            if x not in self.active or y not in self.active:
                continue
            if m.network[x] != m.network[y] and x not in self.peered:
                continue
            self.active_graph[x].append(y)
            self.active_graph[y].append(x)
        # Compute routes only over the local network and the named direct peer.
        for start in self.active:
            seen = {start}
            queue = [(start, None)]
            for x, first in queue:
                for y in self.active_graph[x]:
                    if y in seen:
                        continue
                    if m.network[y] != m.network[x] and m.network[x] != m.network[start]:
                        continue
                    seen.add(y)
                    hop = y if first is None else first
                    self.path[start, y] = hop
                    queue.append((y, hop))
        for a, d in self.path:
            assert m.network[a] == m.network[d] or m.network[a] in m.neighbors[m.network[d]]
        self.rounds = [[] for _ in range(4)]
        busy = set()
        for x, (y, slot) in list(m.links.items()) + list(m.peers.items()):
            if x not in self.active or y not in self.active:
                continue
            r, lane_index = divmod(slot, 4)
            assert (x, r) not in busy and (y, r) not in busy
            busy.update(((x, r), (y, r)))
            self.rounds[r].append((x, y, lane_index))

    def push(self, x, t, item):
        if item.expires <= t:
            return
        local = []
        fan = defaultdict(list)
        for y in item.dst:
            if x == y:
                local.append(y)
            elif (x, y) in self.path:
                z = self.path[x, y]
                a, d = self.m.network[x], self.m.network[z]
                if a != d:
                    home = self.m.home[a]
                    target = self.m.home[self.m.network[y]]
                    permitted = lookup(
                        home,
                        target,
                        border=True,
                        networks={},
                        regions={},
                        defaults=(),
                        live={z},
                        allowed={z},
                        direct={self.m.home[d]: (z,)},
                        crossed=int(self.m.network[item.src] != a),
                        service={DM: "dm", PROOF: "receipt"}.get(item.kind, "other"),
                    )
                    if permitted != z:
                        self.c["policy_refusal"] += 1
                        continue
                fan[z].append(y)
            else:
                self.c["no_path"] += 1
        for z, targets in fan.items():
            key = x, z
            if key not in self.links:
                self.links[key] = Lane(self.lib, self.c)
            self.links[key].put(
                t,
                Item(
                    item.key,
                    item.kind,
                    item.src,
                    tuple(targets),
                    item.born,
                    item.expires,
                    item.scope,
                    item.origin,
                ),
            )
        if not local:
            return
        if item.kind in (ALERT, SAMPLE):
            key = item.key, x
            if key not in self.reported:
                self.reported.add(key)
                self.c[item.scope + "_ok"] += 1
        else:
            if x not in self.dl:
                self.dl[x] = Lane(self.lib, self.c)
            self.dl[x].put(t, item)

    def enqueue(self, x, m):
        q = self.uplink[x]
        if len(q) >= 192 or (m.kind == SAMPLE and len(q) >= 184):
            self.c["client_drop"] += 1
            return
        if m.kind in (PROOF, ALERT):
            q.appendleft(m)
        elif m.kind == SAMPLE:
            q.append(m)
        else:
            i = len(q)
            while i and q[i - 1].kind == SAMPLE:
                i -= 1
            q.insert(i, m)

    def deliver(self, x, t, m):
        if t >= m.expires:
            return
        if m.kind == PROOF:
            if m.key not in self.verified:
                assert (m.key, m.src) in self.received
                self.c[m.scope + "_ok"] += 1
                self.verified.add(m.key)
            return
        key = m.key, x
        if key not in self.received:
            self.received.add(key)
            self.c[m.scope + "_delivered"] += 1
            self.c[m.scope + "_10"] += t - m.born <= 10000
            if m.kind == GROUP:
                self.c["group_ok"] += 1
        if m.kind == DM:
            self.enqueue(x, Item(m.key, PROOF, x, (m.src,), m.born, m.expires, m.scope, m.origin))

    def channel(self, owner, pos):
        return self.m.permutations[self.m.network[owner]][(self.tick + pos) % 30]

    def transmit(self, tx, sf, width, control=False):
        """A simultaneous set of (transmitting site, receiving site, center, bytes, payload).
        All records in one physical parcel share the same outcome.
        """
        channels = defaultdict(list)
        for a, d, f, n, data in tx:
            air = COST(sf, n)
            assert air + GUARD <= width * 1000 and n <= 216
            self.air[a] += air
            if control:
                self.control[a] += air
            self.c["tx"] += 1
            channels[f].append((a, d, data))
        out = []
        for group in channels.values():
            for a, d, data in group:
                hit = (
                    any(z != a and self.m.adjacent(z, d) for z, _, _ in group) if len(group) > 1 else False
                )
                self.c["collision"] += hit
                loss = 0.10 if (a + d) % 7 == 0 else 0.04
                if not hit and self.rng.random() >= loss:
                    out.append((a, d, data))
        return out

    def move(self, s):
        """Travel to a different attachment every three minutes. The branch is
        unavailable during detection and the charged two-way resumption.
        """
        m = self.m
        changed = False
        for x in self.movers:
            if x not in self.active or m.candidates[x] not in self.active:
                continue
            phase = (s - 5 * ((x * 7 + self.m.seed) % 24)) % 360
            if s < 3600 and phase in (0, 180) and (phase == 0 or x in m.locations):
                m.relocate(x, phase == 0)
                self.moving[x] = [s, phase == 0, 0]
                self.c["moves"] += 1
                self.disabled.add(x)
            if x not in self.moving:
                continue
            start, away, steps = self.moving[x]
            delay = 15 if m.case.motion == "mobile" else 30
            # Probe expected missed exchanges only, then wait for a response.
            if s - start < delay:
                self.air[x] += COST(9, 24)
                self.control[x] += COST(9, 24)
                continue
            parent = m.candidates[x] if away else self.original[x][0][0]
            choice = m.occupied(x, parent, moving=True)
            if choice < 0 and m.case.plan in ("flex", "relay"):
                for other in sorted((m.near[x] & self.active) - m.mobile):
                    code = m.occupied(x, other, moving=True)
                    if code >= 0:
                        choice, parent = code, other
                        break
            if choice < 0:
                self.c["move_refused"] += 1
                continue
            # Two consecutive control legs per activation. Reserve the round
            # at the proposed parent even if the proof is lost.
            slot = choice >> 8
            r = slot // 4
            if (parent, r) in self.changing:
                self.c["busy_repair"] += 1
                continue
            self.changing.add((parent, r))
            is_reply = steps == (parent, slot, choice & 255)
            n = 112 if is_reply else 96
            a = parent if is_reply else x
            self.control[a] += COST(9, n)
            self.air[a] += COST(9, n)
            if self.rng.random() < 0.1:
                continue
            if not is_reply:
                self.moving[x][2] = (parent, slot, choice & 255)
                continue
            from loracell_region1 import commit

            assert commit(m.lib, x, parent, choice & 255, slot, version=self.c["moves"] + 2)
            m.links[x] = (parent, slot)
            m.seats[x] = choice & 255
            self.switches.append(s - start + 5)
            del self.moving[x]
            self.disabled.remove(x)
            self.changing.add((x, r))
            self.c["resumed"] += 1
            changed = True
        return changed

    def trunk(self, s, t, round_index, reserved):
        m = self.m
        # Each occupied pair is two 400 ms half-duplex turns. A peer
        # authenticates over four directed legs before passing traffic.
        ready = []
        for x, y, lane_index in self.rounds[round_index]:
            if (
                x in reserved
                or x in self.disabled
                or y in self.disabled
                or x in self.failed
                or y in self.failed
                or any((v, round_index) in self.changing for v in (x, y))
            ):
                continue
            if x in m.peers and x not in self.peered:
                a = x if self.peer_proofs[x] % 2 == 0 else y
                self.air[a] += COST(9, 96)
                self.control[a] += COST(9, 96)
                if self.rng.random() >= 0.10:
                    self.peer_proofs[x] += 1
                if self.peer_proofs[x] >= 4:
                    self.peered.add(x)
                    self.refresh()
                continue
            ready.append((x, y, lane_index))
        for rev in (0, 1):
            sent = []
            for x, y, lane_index in ready:
                a, d = (y, x) if rev else (x, y)
                link = self.links.get((a, d))
                other = self.links.get((d, a))
                size = link.pick(t) if link is not None else 0
                if size or (other is not None and other.got):
                    sent.append((a, d, self.channel(x, 8 + lane_index), size or 24, (link, other)))
            for _a, d, (link, other) in self.transmit(sent, 9, 400):
                if other is not None and other.got:
                    other.got = False
                    other.held = []
                if link is not None and link.held and not link.got:
                    link.got = True
                    for item in link.held:
                        self.push(d, t + 400, item)
            self.tick += 1
            t += 400

    def run(self, *, growth=False):
        m = self.m
        # Score traffic from the first live seed for the growth arm.
        # The settled arm starts after commissioning and peer acquisition.
        stop = 3600
        jobs = workload(m, m.seed, stop)
        first = 0 if growth else -60
        self.active = set() if growth else set(self.sites)
        self.refresh()
        for s in range(first, stop + 180, 5):
            self.tick = 13 * (s // 5)
            self.changing.clear()
            if growth:
                start = {x for x, at in m.live.items() if at == s}
                if start:
                    self.active.update(start)
                    self.refresh()
            if 0 <= s < stop + 180 and self.movers:
                if self.move(s):
                    self.refresh()
                    # Re-resolve stale next hops under the new generation.
                    for edge in list(self.links):
                        a, d = edge
                        if d in self.active_graph[a]:
                            continue
                        lane = self.links.pop(edge)
                        records = [v[-1] for v in lane.q.refs if v is not None]
                        if not lane.got:
                            records.extend(lane.held)
                        for item in records:
                            self.push(a, s * 1000, item)
            self.failed.clear()
            if (
                m.case.incident == "partition"
                and 1200 <= s < 2100
                or m.case.incident == "flap"
                and 1200 <= s < 2100
                and (s - 1200) % 90 < 30
            ):
                self.failed.add(m.nodes[len(m.nodes) // 2][0])
                self.c["incident_s"] += 5
            t = s * 1000
            if s >= 0:
                for item in jobs.get(s, ()):
                    a = item.src
                    self.c[item.scope + "_n"] += len(item.dst)
                    self.c[item.scope + "_ready"] += sum(
                        a in self.active and x in self.active for x in item.dst
                    )
                    if a not in self.active:
                        continue
                    self.enqueue(a, item)
                    if item.kind in (DM, ALERT):
                        for wait in (45, 110):
                            self.retry[s + wait].append(item)
                for item in self.retry.pop(s, ()):
                    if item.key in self.verified or (item.key, item.dst[0]) in self.reported:
                        continue
                    self.enqueue(item.src, item)
            # 200 ms control, one full authorization frame each 10 s.
            # The intermediate grant carries compact feedback only.
            tx = [
                (x, x, self.channel(x, m.seats[x]), 108 if s % 10 == 0 else 76, None)
                for x in self.active
                if x not in self.disabled and x not in self.failed
            ]
            sync = {x for x, _, _ in self.transmit(tx, 8, 200, True)}
            self.tick += 1
            # Half-duplex access positions, one handset per turn.
            for i, sf in enumerate((8, 9, 10)):
                tx = []
                for x in sync:
                    q = self.uplink[x]
                    while q and q[0].expires <= t + 200 + 300 * i:
                        q.popleft()
                    if q:
                        item = q.popleft()
                        tx.append(
                            (
                                x,
                                x,
                                self.channel(x, m.seats[x]),
                                48 if item.kind in (SAMPLE, ALERT) else 72,
                                item,
                            )
                        )
                successful = {x for x, _, item in self.transmit(tx, sf, 300)}
                for x, _, _, _, item in tx:
                    if x in successful:
                        self.push(x, t + 500 + i * 300, item)
                    else:
                        self.enqueue(x, item)
                self.tick += 1
            for r in range(4):
                self.trunk(s, t + 1100 + r * 800, r, m.reserved.get(s, ()) if growth else ())
            tx = []
            for x in sync:
                lane = self.dl.get(x)
                if lane is not None:
                    n = lane.pick(t + 4300)
                    if n:
                        tx.append((x, x, self.channel(x, m.seats[x]), n, lane))
            for x, _, lane in self.transmit(tx, 9, 400):
                for item in lane.held:
                    self.deliver(x, t + 4700, item)
                lane.held = []
            if 0 <= s < stop:
                self.c["unavailable_s"] += 5 * (
                    m.case.sites - len(self.active) + len(self.disabled | self.failed)
                )
        c = self.c
        for suffix in ("n", "ready", "ok", "10", "delivered"):
            c["dm_" + suffix] = sum(c[group + "_" + suffix] for group in ("local", "remote", "peer"))
        assert c["dm_ok"] <= c["dm_delivered"] <= c["dm_n"]
        assert c["peak"] <= 192 and c["group_ok"] <= c["group_n"]
        c["user_drop"] = sum(
            c[k] for k in ("client_drop", "post_drop", "sample_drop", "receipt_drop", "group_drop")
        )
        c["max_tx_ms"] = max(self.air.values(), default=0) // 1000
        c["control_ms"] = sum(self.control.values()) // 1000
        c["max_resume_s"] = max(self.switches, default=0)
        c["peer_links"] = len(self.peered)
        c["moving_sites"] = len(self.movers)
        return c
