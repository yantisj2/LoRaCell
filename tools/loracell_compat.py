#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Offline gateway experiment. Replay spare capacity of an actual R2 controller run."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappush, heappop
from multiprocessing import Pool
from pathlib import Path
import random
import sys
import struct
import tempfile
from unittest.mock import patch

import loracell_mesh as mesh
import loracell_outage as native
from loracell_outage import B, H, S, op, r2, rf
from loracell_routes import OUT, HEAL, START, END
from qk_star import WIFI_US, WIFI_LOSS

# The radio graph is the existing four-hub LoRa ring. The two-point demo
# runs on the 0--3 link, including its 15 minute cut. Time in microseconds.
FIRST, STOP = START-H, END+H
LINKS = ((0, 1), (1, 2), (2, 3), (3, 0))
# One protocol per run, one regionally coordinated legacy carrier.
SEGMENTS = {"sparse": (8, 0, 0, 8), "mixed": (24, 8, 8, 24), "moderate": (24, 24, 24, 24)}
MODES = ("us", "mediumfast")
PLANS = ("parallel", "groups", "idle", "status", "shared", "pair", "ring", "mirror")
GUARD = 30000
WIDTH = rf(9, 216) + GUARD
HEADER = struct.Struct("!HHBB")  # scoped label, ingress serial, hops left, raw length
LABEL = HEADER.size
TTL = 30 * S
QUEUE = 16
LICENSE = "CC BY 4.0, Jonathan Yantis"


@dataclass(frozen=True)
class Slot:
    at: int
    src: int
    dst: int
    used: int       # 0 is a silent, scheduled opportunity
    lost: bool     # actual primary loss when used
    extra: bool = False
    capacity: int = 216


def capture(seed, path, level="plus"):
    """Observe, never perturb, native turns. Skip retries and failed Wi-Fi handoffs."""
    slots = []
    original = r2.Controller.send

    def observe(self, i, radio, up, now, width, sf, ends=None):
        (a, _), (b, _) = ends
        if max(a, b) >= 4:
            return original(self, i, radio, up, now, width, sf, ends)
        c = self.c
        before = c['rf_tx'], c['retry'], c['erased'], c['bus_missed']
        original(self, i, radio, up, now, width, sf, ends)
        if self.m.scenario.broken(a, b, now) or c['retry'] != before[1] or c['bus_missed'] != before[3]:
            return
        assert sf == 9 and width == WIDTH
        fired = c['rf_tx'] > before[0]
        packet = (self.up if up else self.down)[i].packet
        used = (packet.size if packet else 24) if fired else 0
        if 216 - used >= LABEL + 8:
            slots.append(Slot(now, a, b, used, c['erased'] > before[2]))

    with patch.object(r2.Controller, "send", observe):
        row = native.run(("home4", level, seed, "hybrid", path))
    with (r2.ROOT / "docs/loracell-outage-seeds.csv").open() as f:
        prior = next((r for r in csv.DictReader(f) if r['option'] == "hybrid" and
                      r['home'] == "home4" and r['level'] == level and int(r['seed']) == seed), None)
    if prior is not None:
        assert prior["outcomes"] == row["outcomes"] and int(prior["tower_us"]) == row["tower_us"]
    assert slots and FIRST <= min(x.at for x in slots) < START < END < max(x.at for x in slots) < STOP
    return sorted(slots, key=lambda s:s.at), row


def reserved(mode, center_khz=8000, guard_khz=100):
    """Nominal mask relative to the first 500 kHz center, not RF certification."""
    from qk_dwell import CENTERS
    if mode not in MODES or guard_khz < 0:
        raise ValueError("Choose one supported legacy preset and a nonnegative guard")
    spacing = 250 + mesh.PHY[mode][1] / 2000 + guard_khz
    masked = tuple(c for c in CENTERS if abs(c*400 - center_khz) < spacing)
    if not masked or len(masked) >= len(CENTERS):
        raise ValueError("Legacy carrier must overlap part of the example band")
    return masked


@lru_cache(None)
def hop_order(seed, mask):
    # Synthetic public fixture key. Both endpoints remove the same carrier
    # before the keyed permutation. No on-air negotiation or real credentials.
    from qk_dwell import rank
    return tuple(i for i in rank(str(seed).encode(), b"compat", 0) if i not in mask)


def center(slot, order):
    # A 350 ms band exceeds maximum RF time but fits inside a full turn.
    # Eight board positions, no overlap with the previous band. Advance
    # whether or not anything is sent. Only covers the modeled core radios.
    if len(order) not in (30,31):
        raise ValueError("Example requires 30 or 31 remaining centers")
    step = 8 if len(order) == 31 else 11
    return order[((slot.at//350000)*step + slot.src + 4*slot.extra) % len(order)]


def header(src, dst, origin, targets, detour, serial, hops, size):
    # Label table fixture keyed by directed link and forwarding class.
    # Links have distinct handles. The binding selects the pre-installed tree.
    if not 0 < size <= 216-24-LABEL or not 1 <= hops <= 3:
        raise ValueError("Oversize record or exhausted hop budget")
    peer = LINKS.index((src,dst) if (src,dst) in LINKS else (dst,src))
    mask = sum(1 << x for x in targets)
    label = 0x8000 | (peer << 8) | (origin << 6) | (int(detour) << 4) | mask
    return HEADER.pack(label, serial, hops, size)


def extra_slots(pair):
    # Four exchanges per ring edge, or eight on a single reinforced link.
    # Alternate disjoint pairs so a new board never transmits while receiving.
    for beat in range(FIRST, STOP, B):
        for j in range(8):
            for a, b in (((3,0),) if pair else LINK_ROUNDS[j % 2]):
                for direction in (0, 1):
                    t = beat + 100000 + j * 1200000 + direction * 420000
                    if {a,b} == {0,3} and OUT <= t < HEAL:
                        continue
                    x,y = (a,b) if direction == 0 else (b,a)
                    yield Slot(t, x, y, 0, False, True)


LINK_ROUNDS = (LINKS[::2], LINKS[1::2])


@lru_cache(None)
def path(a, b, cut=False):
    """Installed label paths, shortest clockwise or counterclockwise, no flooding."""
    choices = []
    for direction in (1, -1):
        route = [a]
        while route[-1] != b:
            route.append((route[-1]+direction) % 4)
        if not cut or not any({x, y} == {0, 3} for x,y in zip(route, route[1:])):
            choices.append(tuple(route))
    # Reverse paths agree for equal lengths.
    return min(choices, key=lambda p:(len(p), min(p, p[::-1])))


def legs(a, targets, detour):
    # A fixed root sends one copy over the common part of a multicast tree.
    branches = defaultdict(set)
    for b in targets:
        route = path(a, b, detour)
        for x,y in zip(route, route[1:]):
            branches[x].add(y)
    return {x:tuple(sorted(n)) for x,n in branches.items()}


def bindings(gateways):
    """Preinstall directed label bindings for the authorized primary and detour trees."""
    installed = {}
    for origin in gateways:
        peers = tuple(g for g in gateways if g != origin)
        for targets in [peers] + [(g,) for g in peers]:
            for detour in (False,True):
                tree = legs(origin,targets,detour)
                for src,edges in tree.items():
                    for dst in edges:
                        tag = header(src,dst,origin,targets,detour,1,3,1)
                        label = HEADER.unpack(tag)[0]
                        installed[src,dst,label] = origin,targets,detour,tree
    return installed


def legacy_path(src, dst, ridges=True):
    """Gateway at each end plus one optional old repeater per inter-site link."""
    route = path(src, dst)
    stations = [src]
    for a,b in zip(route, route[1:]):
        if ridges:
            stations.append(4 + (a if (a+1) % 4 == b else b))
        stations.append(b)
    return tuple(stations)


def site(client):
    return (client-10)//64


def members(segment, i):
    return range(10+64*i, 10+64*i+segment[i])


@dataclass(frozen=True)
class Offer:
    key: int
    born: int
    src: int
    dst: int   # negative = subscribed post (-1) or local background (-2)
    size: int  # application text, bytes

    @property
    def scope(self):
        if self.dst < 0:
            return "group" if self.dst == -1 else "beacon"
        return "local" if site(self.src) == site(self.dst) else "remote"


def workload(seed, segment, scale=1):
    """Six DMs, one group post and three control frames per participant-hour."""
    rng = random.Random(seed + 17177)
    posts = []
    for i,n in enumerate(segment):
        if not n:
            continue
        local = members(segment,i)
        other = [u for j in range(4) if i != j for u in members(segment,j)]
        for hour in range(4):
            for kind, count in (("dm", 6*scale), ("group", scale), ("beacon", 3)):
                for _ in range(n * count):
                    # One staggered five-minute peak at 1.65 times the mean.
                    minute = (hour*5 + i*3) % 12
                    x = rng.randrange(12)
                    window = minute if rng.random() < .65/11 else x
                    born = FIRST + hour*H + window*300*S + rng.randrange(300*S)
                    u = rng.choice(local)
                    if kind == "dm":
                        v = rng.choice(other if rng.random() < .5 else [q for q in local if q != u])
                    else:
                        v = -1 if kind == "group" else -2
                    posts.append(Offer(len(posts),born,u,v,rng.choice((16,16,16,32,64))))
    return sorted(posts, key=lambda p:p.born)


def length(mode, post, ack=False, hops=0):
    if post.dst == -2:
        return 48
    if ack:
        return 8+2*hops if mode == "us" else mesh.size(mode,"ack",0)
    return mesh.size(mode, "group" if post.dst == -1 else "data", hops) + post.size - 16


class Trial:
    """One selected fixed carrier for legacy traffic, a separate scheduled core."""
    def __init__(self, mode, segment, plan, seed, attempts=1, ridges=True, desense=False):
        self.mask = reserved(mode)
        self.order = hop_order(seed,self.mask)
        self.mode, self.segment, self.plan = mode, segment, plan
        self.attempts, self.ridges, self.desense = attempts, ridges, desense
        self.tunnel = plan not in ("parallel", "groups")
        self.gateways = tuple(i for i,n in enumerate(segment) if n)
        self.table = bindings(self.gateways)
        self.old = defaultdict(set)
        # Legacy ridge radios stay for native DMs during the group-only stage.
        for a,b in LINKS:
            if a in self.gateways and b in self.gateways and not self.tunnel:
                steps = legacy_path(a,b,ridges)
                for x,y in zip(steps,steps[1:]):
                    self.old[x].add(y)
                    self.old[y].add(x)
        self.near = defaultdict(set)
        for g in self.gateways:
            area = {g, *members(segment,g)}
            for x in area:
                self.near[x].update(area)
        for x,others in self.old.items():
            self.near[x].update({x,*others})
        self.rf = random.Random(seed + 993)
        self.core = random.Random(seed + 517)
        self.wifi = random.Random(seed + 235)
        self.c = Counter()
        self.heard, self.delivered, self.confirmed = {}, {}, {}
        self.seen = set()  # idealized legacy flood history, separate from tunnel suppression
        self.events = []
        self.seq = 0
        self.now = FIRST
        self.busy = Counter()
        self.receiving = {}
        self.air = Counter()
        self.tx_by = Counter()
        self.hot = Counter()
        self.sent_once = set()
        self.added_window = defaultdict(deque)
        self.rolling = Counter()
        self.radio_blocked = Counter()
        self.queued = defaultdict(deque)
        self.ingress = {}
        self.in_use = Counter()
        self.serials = Counter()
        self.queue_peak = 0
        self.longest = 0

    def at(self, when, fn, *args):
        assert when >= self.now
        self.seq += 1
        heappush(self.events, (when, self.seq, fn, args))

    def run(self, posts, slots):
        for p in posts:
            self.at(p.born, self.originate, p, 1)
        if self.plan != "parallel":
            for s in slots:
                self.at(s.at, self.turn, s)
            if self.plan in ("pair", "ring"):
                for s in extra_slots(self.plan == "pair"):
                    self.at(s.at, self.turn, s)
        while self.events:
            self.now,_,fn,args = heappop(self.events)
            if self.now >= STOP:
                break
            fn(*args)
        return self.score(posts)

    def originate(self, p, attempt):
        if p.key in self.confirmed:
            return
        if p.dst < 0:
            self.broadcast(p, p.src, 0)
            return
        if attempt > 1:
            self.c["client_repeats"] += 1
        self.unicast(p, False)
        if attempt < self.attempts:
            # Optional unmodified client pressure only. Never a tunnel retry.
            self.at(self.now+5*S, self.originate, p, attempt+1)

    def air_send(self, src, targets, n, handler, args, limit, ready=None):
        """CAD at source, half duplex, and hidden collisions at every receiver."""
        if ready is None:
            ready = self.now
            self.at(ready + self.rf.randrange(10000,110000), self.air_send,
                    src, targets, n, handler, args, limit, ready)
            return
        if self.now >= limit:
            self.c["edge_expired"] += 1
            return
        if self.busy[src] > self.now:
            self.c["cad_wait"] += 1
            self.at(self.busy[src] + self.rf.randrange(20000,160000), self.air_send,
                    src, targets, n, handler, args, limit, ready)
            return
        cost = mesh.air(self.mode, n)
        assert cost <= 400000
        end = self.now + cost
        lost = set()
        for dst in self.near[src]:
            if self.busy[dst] > self.now:
                lost.add(dst)
                self.receiving[dst].add(dst)
            if self.busy[dst] <= end:
                self.busy[dst] = end
                self.receiving[dst] = lost
        self.c["legacy_us"] += cost
        self.c["legacy_frames"] += 1
        self.tx_by[src] += cost
        self.c["edge_us" if src in self.gateways else "old_relay_us" if src < 10 else "client_us"] += cost
        self.at(end, self.decode, src, targets, lost, handler, args, self.now)

    def decode(self, src, targets, lost, handler, args, ready):
        for dst in targets:
            assert dst in self.near[src]
            if dst in lost:
                self.c["collisions"] += 1
                continue
            if self.desense and dst in self.gateways and self.radio_blocked[dst] > ready:
                self.c["blocked_rx"] += 1
                continue
            # Same assignment for every plan. 1 in 6 clients has the weaker link.
            user = max(src,dst)
            loss = .03 if user < 10 else .12 if user % 6 == 0 else .04
            if self.rf.random() >= loss:
                handler(dst, *args)

    def unicast(self, p, ack):
        u,v = (p.dst,p.src) if ack else (p.src,p.dst)
        a,b = site(u),site(v)
        if a == b:
            route = (u,v)
        elif self.tunnel:
            route = (u,a,b,v)
        else:
            route = (u,*legacy_path(a,b,self.ridges),v)
        self.hop(u, p, ack, route)

    def hop(self, x, p, ack, route):
        if len(route) == 1:
            if ack:
                self.confirmed.setdefault(p.key,self.now)
            else:
                self.delivered.setdefault(p.key,self.now)
                self.at(self.now + (200000 if self.mode == "us" else 30000), self.unicast, p, True)
            return
        if x < 4 and route[1] < 4 and self.tunnel:
            self.export(x, (route[1],), p, ack)
            return
        n = length(self.mode,p,ack,len(route)-2)
        self.air_send(x, (route[1],), n, self.hop, (p,ack,route[1:]), self.now+5*S)

    def broadcast(self, p, x, depth):
        # Broadcast only inside the agreed domain. No subscriber sends a receipt.
        local = x if x < 4 else site(x) if x >= 10 else None
        targets = set()
        if x >= 10:
            targets.add(local)
        elif not self.tunnel and (self.plan == "parallel" or p.dst == -2):
            targets.update(self.old[x])
        if p.dst == -1 and local is not None:
            targets.update(members(self.segment,local)[::4])
            targets.discard(p.src)
        self.air_send(x, tuple(sorted(targets)), length(self.mode,p,hops=depth),
                      self.broadcast_rx, (p,depth), self.now+5*S)

    def broadcast_rx(self, dst, p, depth):
        if dst >= 10:
            self.heard.setdefault((p.key,dst), self.now)
            return
        if (p.key,dst) in self.seen:
            self.c["dupes"] += 1
            return
        self.seen.add((p.key,dst))
        if depth >= 5:
            return
        if depth == 0 and self.plan != "parallel" and (p.dst == -1 or self.plan == "mirror"):
            self.export(dst, tuple(g for g in self.gateways if g != dst), p, False)
        self.broadcast(p,dst,depth+1)

    def export(self, x, targets, p, ack):
        # One export per authorized (source, legacy identity, direction) per TTL.
        # A repeated client attempt does not force a second label transmission.
        while self.ingress and next(iter(self.ingress.values())) + 2*TTL < self.now:
            del self.ingress[next(iter(self.ingress))]
        if (p.key,ack) in self.ingress:
            self.c["filtered"] += 1
            return
        if len(self.ingress) >= 256:
            self.c["cache_full"] += 1
            return
        self.ingress[p.key,ack] = self.now
        self.c["dedup_peak"] = max(self.c["dedup_peak"],len(self.ingress))
        detour = OUT+6*B <= self.now < HEAL+12*B
        tree = legs(x, targets, detour)
        self.c["exports"] += 1
        self.serials[x] += 1
        assert self.serials[x] <= 65535  # fresh session before reuse
        self.stage(x, p, ack, tree, targets, self.now+TTL, 0, (x,detour,self.serials[x]))

    def stage(self, x, p, ack, tree, targets, expiry, hops, context):
        if self.now >= expiry:
            self.c["expired"] += 1
            return
        if hops and x in targets:
            arrival = self.handoff(x,True, length(self.mode,p,ack,1)+LABEL)
            if arrival is not None:
                self.at(arrival,self.exit,x,p,ack)
        for y in tree.get(x, ()):
            arrival = self.handoff(x,False, length(self.mode,p,ack,1)+LABEL)
            if arrival is None:
                continue
            assert hops < 3
            q = self.queued[x,y]
            while q and q[0][1] <= self.now:
                q.popleft()
                self.c["expired"] += 1
            if len(q) >= QUEUE:
                self.c["overflow"] += 1
                continue
            raw = length(self.mode,p,ack,1)
            if raw + LABEL > 192:
                self.c["oversize"] += 1
                continue
            origin,detour,serial = context
            tag = header(x,y,origin,targets,detour,serial,3-hops,raw)
            q.append((arrival,expiry,raw,p,ack,tag))
            self.queue_peak = max(self.queue_peak,len(q))

    def handoff(self, site, to_edge=False, size=0):
        return None if self.wifi_drop() else self.now+WIFI_US

    def wifi_drop(self):
        self.c["wifi_frames"] += 1
        if self.wifi.random() < WIFI_LOSS:
            self.c["wifi_loss"] += 1
            return True
        return False

    def exit(self, x, p, ack):
        self.c["exits"] += 1
        if p.dst < 0:
            # Split horizon. Suppress any later copy before local emission.
            if (p.key,x) not in self.seen:
                self.seen.add((p.key,x))
                self.broadcast(p,x,2)
        else:
            self.hop(x,p,ack,(x,p.src if ack else p.dst))

    def turn(self, s):
        if (self.plan == "idle" and s.used) or (self.plan == "status" and s.used > 24):
            return
        if not s.extra:
            self.c["available"] += 1
        if self.desense and s.used:
            self.radio_blocked[s.src] = max(self.radio_blocked[s.src], self.now + rf(9,s.used))
        q = self.queued.get((s.src,s.dst))
        if not q:
            return
        width = WIDTH if s.capacity==216 else rf(9,s.capacity)+GUARD
        assert 24 <= s.capacity <= 216 and s.used <= s.capacity
        size = max(24,s.used)
        batch = []
        while q:
            ready,expiry,raw,p,ack,tag = q[0]
            if expiry < self.now+width:
                q.popleft()
                self.c["expired"] += 1
                continue
            if ready > self.now-40000 or size+raw+LABEL > s.capacity:
                break
            q.popleft()
            key = p.key,ack,s.src,s.dst
            assert key not in self.sent_once  # instrumentation only
            self.sent_once.add(key)
            batch.append((p,ack,expiry,tag))
            size += raw+len(tag)
            self.c["wire_bytes"] += raw
            self.c["label_bytes"] += LABEL
            self.c["control_hops"] += p.dst == -2
        if not batch:
            return
        air = rf(9,size)
        assert air + GUARD <= width and air <= 400000
        self.longest = max(self.longest,air)
        channel = center(s,self.order)
        assert channel not in self.mask and self.in_use[channel] <= self.now
        self.in_use[channel] = self.now + air
        cost = air - (rf(9,s.used) if s.used else 0)
        board = s.src,s.extra
        self.hot[board] += cost
        window = self.added_window[board]
        while window and window[0][0] <= self.now-H:
            self.rolling[board] -= window.popleft()[1]
        window.append((self.now,cost))
        self.rolling[board] += cost
        self.c["rolling_us"] = max(self.c["rolling_us"],self.rolling[board])
        self.c["hop_copies"] += len(batch)
        self.c["tunnel_us"] += cost
        self.c["tunnel_frames"] += 1
        self.c["piggyback"] += bool(s.used)
        self.c["extra_us"] += cost if s.extra else 0
        self.c["headers"] += 0 if s.used else 24
        if self.desense:
            self.radio_blocked[s.src] = max(self.radio_blocked[s.src], self.now + air)
        # One erasure loses the entire batch. Do not create custody or repair.
        erased = self.erased(s, cost)
        if erased:
            self.c["link_lost"] += len(batch)
            return
        for args in batch:
            self.at(self.now+width-GUARD,self.receive,s.src,s.dst,*args)

    def erased(self, s, cost):
        return s.lost if s.used else self.core.random() < .03

    def receive(self, src, dst, p, ack, expiry, tag):
        # p and ack are opaque simulator references. The incoming binding,
        # not a lookup of a legacy address in the core, selects the branches.
        label,serial,left,size = HEADER.unpack(tag)
        entry = self.table.get((src,dst,label))
        if not entry or not 1 <= left <= 3 or not 0 < size <= 192-LABEL:
            self.c["unbound"] += 1
            return
        origin,targets,detour,tree = entry
        if left == 1 and tree.get(dst):
            self.c["unbound"] += 1
            return
        self.stage(dst,p,ack,tree,targets,expiry,4-left,(origin,detour,serial))

    def score(self, posts):
        c = self.c
        for p in posts:
            if not START <= p.born < END:
                continue
            kind = p.scope
            c[kind] += 1
            if kind == "group":
                for g in self.gateways:
                    if g == site(p.src):
                        continue
                    for v in members(self.segment,g)[::4]:
                        c["listeners"] += 1
                        delay = self.heard.get((p.key,v),STOP) - p.born
                        c["heard"] += delay <= 60*S
                        c["heard10"] += delay <= 10*S
            elif p.dst >= 0:
                got = self.delivered.get(p.key,STOP)-p.born
                ack = self.confirmed.get(p.key,STOP)-p.born
                assert got <= ack
                c[kind+"_got"] += got <= 60*S
                c[kind+"_verified"] += ack <= 60*S
                if kind == "remote":
                    c["ten"] += got <= 10*S
                    if self.mode == "us":
                        relays = 2 if self.tunnel else len(legacy_path(site(p.src),site(p.dst),self.ridges))
                        millis = mesh.air(self.mode,length(self.mode,p,hops=relays))//1000
                        timeout = (500 + (6*millis+250)*(relays+1))*1000
                        c["before_timer"] += ack <= timeout
                    for seconds in (5,10,30):
                        c["proof"+str(seconds)] += ack <= seconds*S
                    if OUT <= p.born < HEAL:
                        c["during"] += 1
                        c["during_ok"] += ack <= 60*S
        assert len(self.sent_once) == c["hop_copies"] and not c["unbound"]
        assert c["remote_verified"] <= c["remote_got"] <= c["remote"]
        assert c["heard"] <= c["listeners"] and self.queue_peak <= QUEUE
        assert c["legacy_us"] == sum(self.tx_by.values())
        assert c["label_bytes"] == LABEL*c["hop_copies"]
        assert c["legacy_us"] == c["edge_us"]+c["client_us"]+c["old_relay_us"]
        assert c["proof5"] <= c["proof10"] <= c["proof30"] <= c["remote_verified"]
        assert c["legacy_us"] >= 0 and self.longest <= 400000
        c["peak_legacy_us"] = max(self.tx_by[i] for i in self.gateways)
        c["peak_added_us"] = max(self.hot.values(),default=0)
        c["queue_peak"] = self.queue_peak
        c["max_burst_us"] = self.longest
        return c


FIELDS = """local local_got local_verified remote remote_got remote_verified ten proof5 proof10
proof30 before_timer during during_ok group listeners heard10 heard beacon exports exits filtered client_repeats
wifi_frames wifi_loss edge_expired collisions dupes blocked_rx available tunnel_frames piggyback
hop_copies control_hops link_lost expired overflow oversize unbound cache_full wire_bytes label_bytes headers
legacy_frames legacy_us old_relay_us edge_us client_us tunnel_us extra_us peak_legacy_us peak_added_us
rolling_us queue_peak dedup_peak max_burst_us""".split()
PEAKS = {"queue_peak","dedup_peak","max_burst_us","rolling_us"}
CASES = ("normal","short","repeat","blocking","surge")


def sweep(seed, slots, native_row, modes, segments, plans, cases):
    rows = []
    for name in segments:
        segment = SEGMENTS[name]
        for case in cases:
            if case != "normal" and name != "mixed":
                continue
            posts = workload(seed,segment,4 if case == "surge" else 1)
            reference = None
            for mode in modes:
                for plan in plans:
                    if case != "normal" and plan not in ("parallel","shared","ring"):
                        continue
                    trial = Trial(mode,segment,plan,seed,3 if case == "repeat" else 1,
                                  case != "short",case == "blocking")
                    c = trial.run(posts,slots)
                    signature = tuple(c[k] for k in ("local","remote","listeners","group","beacon"))
                    reference = reference or signature
                    assert reference == signature
                    assert c["remote"]+c["local"] == sum(segment)*(48 if case=="surge" else 12)
                    assert c["rolling_us"] + native_row["site_peak_us"] <= H//2
                    rows.append(dict(segment=name,case=case,mode=mode,plan=plan,seed=seed,
                                     clients=sum(segment),gateways=len(trial.gateways),
                                     old_ridges=len([x for x in trial.old if x >= 4 and trial.old[x]]),
                                     added_radios={"pair":2,"ring":4}.get(plan,0),
                                     masked=len(trial.mask),native_outcomes=native_row["outcomes"],
                                     native_dms=native_row["resident_planned"],
                                     native_receipts=native_row["resident_verified"],
                                     native_backhaul_us=native_row["backhaul_us"],
                                     native_peak_us=native_row["site_peak_us"],
                                     **{key:c[key] for key in FIELDS},license=LICENSE))
    return rows


def trial_job(args):
    seed, path, modes, segments, plans, cases = args
    return sweep(seed,*capture(seed,path),modes,segments,plans,cases)


def summary(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in ("segment","case","mode","plan"))].append(r)
    for group in groups.values():
        first = group[0]
        info = {k:first[k] for k in ("segment","case","mode","plan","clients","gateways",
                                      "old_ridges","added_radios","masked")}
        n = len(group)
        assert len(set(r["seed"] for r in group)) == n
        total = Counter({k:sum(r[k] for r in group) for k in FIELDS})
        def pct(k,d):
            return round(100*total[k]/total[d],3) if total[d] else None
        def air(k):
            return round(total[k]/(4*n*S),3)
        yield dict(**info, runs=n, scored_hours=2*n, air_hours=4*n,
                   dms_h=(total["remote"]+total["local"])/(2*n),
                   inter_h=total["remote"]/(2*n), inter_receipts_h=total["remote_verified"]/(2*n),
                   **{k+"_pct":pct(k,"remote") for k in ("ten","remote_got","proof5","proof10",
                                                         "proof30","remote_verified")},
                   timer_pct=pct("before_timer","remote") if first["mode"] == "us" else None,
                   local_pct=pct("local_verified","local"), outage_pct=pct("during_ok","during"),
                   group10_pct=pct("heard10","listeners"),group60_pct=pct("heard","listeners"),
                   **{k[:-3]+"_s_h":air(k) for k in ("legacy_us","edge_us","old_relay_us","client_us",
                                                   "tunnel_us","extra_us","peak_legacy_us","peak_added_us")},
                   total_s_h=round(air("legacy_us")+air("tunnel_us"),3),
                   backhaul_pct=round(100*total["tunnel_us"]/sum(r["native_backhaul_us"] for r in group),3),
                   piggyback_pct=pct("piggyback","tunnel_frames"), link_loss_pct=pct("link_lost","hop_copies"),
                   low_pct=round(min(100*r["remote_verified"]/r["remote"] for r in group),3),
                   high_pct=round(max(100*r["remote_verified"]/r["remote"] for r in group),3),
                   **{k:(max(r[k] for r in group) if k in PEAKS else total[k]) for k in FIELDS},
                   license=LICENSE)


def write(stream,rows):
    rows = list(rows)
    writer = csv.DictWriter(stream,list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers",type=int,default=1)
    cli.add_argument("--cc",default="cc")
    cli.add_argument("--seeds",type=int,nargs="+",default=r2.SEEDS[:8])
    cli.add_argument("--modes",choices=MODES,nargs="+",default=MODES)
    cli.add_argument("--segments",choices=tuple(SEGMENTS),nargs="+",default=list(SEGMENTS))
    cli.add_argument("--plans",choices=PLANS,nargs="+",default=PLANS)
    cli.add_argument("--cases",choices=CASES,nargs="+",default=CASES,
                     help="Sensitivity tests use mixed segments and parallel/shared/ring only.")
    cli.add_argument("--per-seed",type=Path)
    args = cli.parse_args()
    if not __debug__ or args.workers < 1 or len(set(args.seeds)) != len(args.seeds):
        cli.error("Use distinct seeds and positive workers with assertions enabled")
    with tempfile.TemporaryDirectory() as directory:
        path = r2.build(directory,args.cc)
        jobs = [(s,path,args.modes,args.segments,args.plans,args.cases) for s in args.seeds]
        with Pool(args.workers) as pool:
            rows = [row for batch in pool.imap(trial_job,jobs) for row in batch]
    if not rows:
        cli.error("No scenarios matched. Use normal or include mixed with parallel, shared or ring.")
    if args.per_seed:
        with args.per_seed.open("w",newline="") as f:
            write(f,rows)
    write(sys.stdout,summary(rows))


if __name__ == "__main__":
    main()
