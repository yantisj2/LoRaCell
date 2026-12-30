#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Compare phased cutovers on paired traces and optionally couple the R2 controller live."""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import replace
from heapq import heappop
from multiprocessing import Pool
import random
import sys
import tempfile
from unittest.mock import patch

import loracell_compat as base
from loracell_compat import (B, H, S, FIRST, START, END, STOP, OUT, HEAL,
                             WIDTH, Slot, r2, native, rf, mesh, site, legacy_path)

# Existing gateway radio positions, then optional dedicated backhaul boards.
PLANS = ("parallel", "groups", "shortcut", "shortcut2", "corridor", "corridor2", "shared", "pair", "ring", "dedicated")
EXTRA = {"shortcut2": 2, "corridor2": 2, "pair": 2, "ring": 4, "dedicated": 4}
SCALE = {"normal":1, "double":2, "surge":4, "packed":8}
FAST = ("quickpair","quickring","isolated")
EXTRA.update(quickpair=2,quickring=4,isolated=4)
CASES = (*SCALE, "chat", "overlap", "single", "strict", "short", "hidden", "patient", "blocked")
SENSITIVITY = ("parallel", "groups", "shared", "ring")
LIVE = ("parallel", "groups", "shared", "ring", "dedicated")
PACED = ("shortcut-paced","shortcut2-paced","corridor2-paced","pair-paced","groups-paced", "shared-paced", "ring-paced", "dedicated-paced")
LIVE_SEEDS = r2.SEEDS[:4]
JOINT = {
    "normal": ("parallel", "groups-paced", "shared-paced", "ring-paced"),
    "surge": LIVE + PACED,
    "packed": ("parallel", "shared-paced", "ring-paced", "dedicated-paced"),
}


# The standard local transfer and the deliberately retained-buffer stress
# case share the exact same compiled calendar and native controller.
LAN = {"normal": ("parallel", "groups", "shared", "ring"),
       "surge": ("parallel", "groups", "shortcut", "shortcut2", "corridor2",
                 "shared", "pair", "ring", "dedicated"),
       "packed": ("parallel", "shared", "ring")}


# Separate 128-byte experiment. Only the extra radios change turn size.
BUNDLE = ("quickring-bundled","isolated-bundled")
LAN["normal"] += ("isolated",)
LAN["surge"] += FAST
LAN["packed"] += ("quickring","isolated")
JOINT["surge"] += ("isolated-paced",) + BUNDLE
JOINT["packed"] += ("isolated-paced",) + BUNDLE
ALONE = ("parallel","dedicated","isolated")


def express(pair,compact=False):
    """Twelve full or twenty compact two-way exchanges, shared for a ring."""
    for beat in range(FIRST, STOP, B):
        for j in range(40 if compact else 24):
            at = beat + (j*250000 if compact else 50000+j*410000)
            for a,b in (((3,0),) if pair else base.LINK_ROUNDS[j//2 % 2]):
                if {a,b} == {0,3} and OUT <= at < HEAL:
                    continue
                x,y = (b,a) if j % 2 else (a,b)
                size = 128 if compact else 216
                assert at + rf(9,size)+base.GUARD <= beat+B
                yield Slot(at,x,y,0,False,True,size)


def timeout(mode, p, relays):
    if mode == "us":
        # Companion estimates airtime before sendDirect attaches the path.
        ms = mesh.air(mode,base.length(mode,p)) // 1000
        return (500 + (6*ms+250)*(relays+1))*1000
    # MediumFast, CW 3,2 CAD symbols, 16-byte header already in length().
    ms = mesh.air(mode,base.length(mode,p)) // 1000
    slot = int(7.6 + 2.5 * (2**9 / 250))
    return (4500 + 2*ms + (8+16+32)*slot)*1000


def crossing(p):
    return p.dst >= 0 and {site(p.src),site(p.dst)} == {0,3}


class Migration(base.Trial):
    def __init__(self, seed, mode, segment, plan, case):
        self.variant = plan
        self.bundled = plan.endswith("-bundled")
        self.paced = plan.endswith("-paced") or self.bundled
        self.batches = {}
        self.next_bus = Counter()
        plan = plan.removesuffix("-paced").removesuffix("-bundled")
        self.scheme, self.case = plan, case
        # The staged plans retain legacy links. Their selected group already
        # uses the overlay exclusively. The corridor also moves selected DMs.
        super().__init__(mode,base.SEGMENTS[segment],
                         "groups" if plan.startswith("corridor") else
                         "parallel" if plan.startswith("shortcut") else plan,seed,
                         1 if case=="single" else (3 if mode=="us" else 5),
                         case!="short",case=="blocked")
        self.controller = None
        self.access = (() if plan=="parallel" else
                       (0,3) if plan.startswith("shortcut") else self.gateways)
        self.table = base.bindings(self.access)
        self.penalty = random.Random(seed+31287)
        self.new_loss = False
        self.births = {}
        self.on_time = set()
        self.first = set()
        self.tried = Counter()
        self.implicit = set()
        self.last_tx, self.last_gateway = Counter(), Counter()
        self.receipt_ids = set()
        self.had_rx = set()
        self.sent_hops = set()
        self.limits = {}
        self.entries = {g:{} for g in self.gateways}
        self.offers = base.workload(seed, self.segment, SCALE.get(case,1))
        if case in ("chat","overlap"):
            # Keep the original DM schedule, add a subscribed chat burst.
            extra = base.workload(seed+9081, self.segment, 7)
            first = len(self.offers)
            self.offers.extend(replace(p,key=first+p.key) for p in extra if p.dst==-1)
            self.offers.sort(key=lambda p:p.born)
        # Every source attempt gets an internal identity. A repeated
        # Meshtastic packet still has its original network ID (p.key//8).
        self.offers = [replace(p,key=p.key*8) for p in self.offers]
        self.start()

    def broadcast(self,p,x,depth):
        # Both paths can hear a group when the old ridge is still repeating.
        # The inherited local seen-set suppresses another emission on arrival.
        if self.case=="overlap" and self.plan=="groups" and p.dst==-1:
            self.plan="parallel"
            try:
                return super().broadcast(p,x,depth)
            finally:
                self.plan="groups"
        return super().broadcast(p,x,depth)

    def migrated(self, p):
        return self.tunnel or (self.scheme.startswith(("corridor","shortcut")) and crossing(p))

    def start(self):
        for p in self.offers:
            if p.dst >= 0:
                a,b = site(p.src),site(p.dst)
                relays = 0 if a==b else 2 if self.migrated(p) else len(legacy_path(a,b,self.ridges))
                self.limits[p.key] = timeout(self.mode,p,relays)
            self.at(p.born,self.originate,p,1)
        if self.scheme in EXTRA:
            for slot in express(EXTRA[self.scheme]==2,self.scheme in FAST):
                self.at(slot.at,self.turn,slot)

    def advance(self, until):
        assert until >= self.now
        while self.events and self.events[0][0] <= until:
            self.now,_,fn,args = heappop(self.events)
            fn(*args)
        self.now = until

    def originate(self, p, attempt):
        if p.dst < 0:
            self.broadcast(p,p.src,0)
            return
        if p.key in self.confirmed or p.key in self.implicit:
            return
        self.tried[p.key] += 1
        if attempt > 1:
            self.c["client_repeats"] += 1
        wire = replace(p,key=p.key+attempt-1)
        self.births[wire.key] = self.now
        self.unicast(wire,False)
        if attempt < self.attempts:
            wait = self.limits[p.key] * (2 if self.case=="patient" else 1)
            self.at(self.now+wait,self.originate,p,attempt+1)

    def unicast(self, p, ack):
        u,v = (p.dst,p.src) if ack else (p.src,p.dst)
        a,b = site(u),site(v)
        route = ((u,v) if a==b else (u,a,b,v) if self.migrated(p)
                 else (u,*legacy_path(a,b,self.ridges),v))
        self.hop(u,p,ack,route)

    def hop(self, x, p, ack, route):
        root = p.key - p.key%8
        if len(route)==1:
            if ack:
                assert p.key in self.receipt_ids
                self.confirmed.setdefault(root,self.now)
                if self.now-self.births[p.key] <= self.limits[root]:
                    self.on_time.add(root)
                    if root==p.key:
                        self.first.add(root)
            else:
                if root in self.delivered:
                    self.c["duplicate_delivery"] += 1
                self.delivered.setdefault(root,self.now)
                # Re-ACK on a new MeshCore attempt. Meshtastic duplicates
                # reaching the far end through relays may be suppressed.
                if self.mode=="mediumfast" and root in self.had_rx and p.scope=="remote":
                    self.c["suppressed_ack"] += 1
                    return
                self.had_rx.add(root)
                self.receipt_ids.add(p.key)
                self.at(self.now+(200000 if self.mode=="us" else 30000),self.unicast,p,True)
            return
        y = route[1]
        if x<4 and y<4 and self.migrated(p):
            self.export(x,(y,),p,ack)
            return
        # Overhearing the first relay can stop a Meshtastic source timer.
        # A gateway that forwards over Wi-Fi creates no audible echo.
        echo = (self.mode=="mediumfast" and not ack and x==site(p.src)
                and not self.migrated(p) and p.scope=="remote")
        self.transmit(p,ack,route,echo,1)

    def transmit(self,p,ack,route,echo,attempt):
        x,y = route[:2]
        root = p.key-p.key%8
        if attempt>1 and root in self.confirmed:
            return
        if attempt>1:
            self.c["relay_repeats"] += 1
        packet = (p.key,ack,x,attempt)
        targets = (y,p.src) if echo else (y,)
        n = base.length(self.mode,p,ack,len(route)-2)
        self.air_send(x,targets,n,self.decoded,(p,ack,route,echo,attempt),self.now+5*S)
        if (self.mode=="mediumfast" and 0<=x<10 and y<10 and attempt<3):
            self.sent_hops.add(packet)
            self.at(self.now+timeout(self.mode,p,0),self.check_hop,packet,p,ack,route,echo,attempt)

    def check_hop(self,packet,p,ack,route,echo,attempt):
        # Learned intermediate hop only. Successful next relay reception
        # approximates overhearing it forward. A tunnel never runs this timer.
        if packet in self.sent_hops:
            self.sent_hops.discard(packet)
            self.transmit(p,ack,route,echo,attempt+1)

    def decoded(self,y,p,ack,route,echo,attempt):
        if echo and y==p.src:
            self.implicit.add(p.key-p.key%8)
            return
        assert y==route[1]
        self.sent_hops.discard((p.key,ack,route[0],attempt))
        self.hop(y,p,ack,route[1:])

    def export(self,x,targets,p,ack):
        # Local caches. Only a fresh origin frame on the local access
        # interface may enter. Tunnel egress never calls export.
        assert x in self.access and all(g in self.access for g in targets)
        self.ingress = cache = self.entries[x]
        root = p.key-p.key%8
        assert site(p.dst if ack else p.src)==x
        # Dedicated compact links have no larger turn to drain an oversize
        # record. Reject before it can block smaller frames in this FIFO.
        # Mixed schedules can still carry these records in 216-byte turns.
        ceiling = 128 if self.scheme == "isolated" else 216
        if base.length(self.mode,p,ack,1)+base.LABEL+24 > ceiling:
            self.c["oversize"] += 1
            return
        if self.case=="strict" and p.dst>=0:
            for k in range(root,p.key):
                if self.now-cache.get((k,ack),-2*base.TTL) <= 2*base.TTL:
                    self.c["filtered"] += 1
                    return
        super().export(x,targets,p,ack)

    def handoff(self,x,to_edge=False,size=0):
        if self.controller is None:
            return super().handoff(x)
        # Share actual R2 Wi-Fi booking calendars, including retained TX
        # buffers. One try, no tunnel repair if a 40 ms deadline is missed.
        r = self.controller
        if x not in r.lan:
            r.lan[x] = r2.Wifi()
            assert self.lib.lc_wifi_init(r.lan[x],base.WIFI_US,r2.PROFILES[native.PROFILE],5,6)
        # At most one outstanding overlay transfer per site in the paced
        # variant. Reserve its time now, retaining space for four native TX.
        # Only a still-open local frame can accept another record. One
        # Wi-Fi loss erases the whole bundle. Keep directions separate.
        key = x,to_edge
        if self.bundled and key in self.batches:
            b = self.batches[key]
            if self.now < b[0]-base.WIFI_US and b[1]<4 and b[2]+size<=512:
                b[1] += 1
                b[2] += size
                self.c["bundled"] += 1
                return b[3]
        earliest = max(self.now,self.next_bus[x]) if self.paced else self.now
        if earliest-self.now > 4*S:
            self.c["pacing_drop"] += 1
            return None
        ready = self.lib.lc_reserve(r.lan[x],self.now,earliest,earliest+40000)
        if not ready:
            self.c["lan_miss"] += 1
            return None
        if self.paced:
            self.next_bus[x] = ready+r2.PROFILES[native.PROFILE]
            self.c["pace_us"] += earliest-self.now
        self.c["lan_wait"] += ready>earliest+base.WIFI_US
        arrived = None if self.wifi_drop() else ready
        if self.bundled:
            self.batches[key] = [ready,1,size,arrived]
        return arrived

    def erased(self,s,cost):
        lost = super().erased(s,cost)
        if s.used and not lost and self.controller is not None:
            # Stress hypothesis: independent extra hazard of 3% per
            # 128-byte equivalent of *incremental* airtime. Entire parcel lost.
            if self.penalty.random() < 1-.97**(cost/rf(9,128)):
                self.new_loss = True
                self.c["added_erasure"] += 1
                return True
        return lost

    def air_send(self,src,targets,n,handler,args,limit,ready=None):
        # Hidden-terminal sensitivity: a quarter of clients cannot hear
        # adjacent clients doing CAD but their transmissions still overlap.
        if (self.case=="hidden" and ready is not None and src>=10 and src%4==0
                and self.busy[src]>self.now and self.now<limit and
                self.last_tx[src]<=self.now and self.last_gateway[site(src)]<=self.now):
            self.c["hidden_tx"] += 1
            self.receiving[src].add(src)
            previous = self.busy[src],self.receiving[src]
            self.busy[src] = 0
            super().air_send(src,targets,n,handler,args,limit,ready)
            if self.busy[src]<previous[0]:
                self.busy[src],self.receiving[src] = previous
            self.last_tx[src] = self.now+mesh.air(self.mode,n)
            return
        if ready is not None and self.now<limit and self.busy[src]<=self.now:
            self.last_tx[src] = self.now+mesh.air(self.mode,n)
            if src<4:
                self.last_gateway[src] = self.last_tx[src]
        super().air_send(src,targets,n,handler,args,limit,ready)

    def finish(self):
        self.advance(STOP-1)
        c = self.score(self.offers)
        c["before_timer"] = len([p for p in self.offers if START<=p.born<END
                                  and p.scope=="remote" and p.key in self.first])
        for p in self.offers:
            if not START<=p.born<END or p.scope!="remote":
                continue
            ok = self.confirmed.get(p.key,STOP)-p.born<=60*S
            c["timely"] += p.key in self.on_time
            c["attempts"] += self.tried[p.key]
            c["implicit_only"] += p.key in self.implicit and not ok
            c["hot"] += crossing(p)
            c["hot_ok"] += crossing(p) and ok
            c["hot_first"] += crossing(p) and p.key in self.first
            if crossing(p) and OUT<=p.born<HEAL:
                c["cut_hot"] += 1
                c["cut_hot_ok"] += ok
            if self.delivered.get(p.key,STOP)-p.born<=60*S and not ok:
                c["missing_proof"] += 1
        assert c["before_timer"]<=c["timely"]<=c["remote_verified"]
        assert c["remote_got"]-c["remote_verified"]==c["missing_proof"]
        return c


def coupled(t,seed,lib):
    """Run the overlay on the same clock and LAN as the compiled controller.

    Intercept the existing star's RF draw after its actual packet selection
    and Wi-Fi transfer. A length-induced erasure must reach the native custody
    code before delivery, and a retry must never carry the old overlay.
    """
    send = r2.Controller.send
    t.lib = r2.library(lib)

    def transmit(router,i,radio,up,now,width,sf,ends=None):
        t.controller = router
        t.advance(now-40000)
        (a,_),(b,_) = ends
        if max(a,b)>=4 or t.scheme in ALONE or router.m.scenario.broken(a,b,now):
            return send(router,i,radio,up,now,width,sf,ends)
        assert sf==9 and width==WIDTH
        before = router.c["retry"],router.c["bus_missed"]
        queue = (router.up if up else router.down)[i]
        noise = router.noise
        emitted = False

        def dispatch(size,lost):
            # The payload closes 40 ms before TX. Future overlay events
            # (including arrivals on another radio) cannot enter this frame.
            t.new_loss = False
            cutoff = t.now
            t.now = now
            t.turn(Slot(now,a,b,size,lost))
            t.now = cutoff

        class Observe:
            @staticmethod
            def randrange(n):
                nonlocal emitted
                assert not emitted and n==100 and 0<router.a.loss<100
                emitted = True
                value = noise.randrange(n)
                if router.c["retry"]==before[0]:
                    size = queue.packet.size if queue.packet is not None else 24
                    if size+base.LABEL+8 <= 216:
                        dispatch(size,value<router.a.loss)
                        if t.new_loss:
                            return 0
                return value
        router.noise = Observe
        try:
            send(router,i,radio,up,now,width,sf,ends)
        finally:
            router.noise = noise
        if not emitted and router.c["bus_missed"]==before[1]:
            dispatch(0,False)

    with patch.object(r2.Controller,"send",transmit):
        native_row = native.run(("home4","plus",seed,"hybrid",lib))
    c = t.finish()
    assert all(not w.overflow and w.tx_peak<=5 and w.rx_peak<=6 for w in t.controller.lan.values())
    return c,native_row


EXTRA_FIELDS = ("attempts timely implicit_only hot hot_ok hot_first cut_hot cut_hot_ok missing_proof "
                "relay_repeats suppressed_ack duplicate_delivery lan_miss lan_wait added_erasure hidden_tx pace_us pacing_drop bundled").split()
NATIVE = ("resident_planned resident_verified resident_10 resident_60 samples landed listeners heard "
          "alarms alarms_done cut_weak_planned cut_weak_verified bus_missed tx_peak rx_peak retry "
          "peak_queue site_peak_us backhaul_us tower_us").split()
MAXIMA = base.PEAKS | {"native_peak_queue","native_tx_peak","native_rx_peak","native_site_peak_us"}
COUNTS = base.FIELDS + EXTRA_FIELDS + ["native_"+x for x in NATIVE]
KEY = "engine segment case mode plan".split()
INFO = "clients gateways ridges added_boards radios".split()


def result(engine,segment,seed,t,c,row):
    extra = EXTRA.get(t.scheme,0)
    ridges = sum(x>=4 and bool(y) for x,y in t.old.items())
    # Count the old edge board once, whether or not it is now a gateway.
    radios = 28+len(t.gateways)+ridges+extra
    assert c["rolling_us"] + row["site_peak_us"] <= H//2
    return dict(engine=engine,segment=segment,case=t.case,mode=t.mode,plan=t.variant,
                seed=seed,clients=sum(t.segment),gateways=len(t.access),ridges=ridges,
                added_boards=extra,radios=radios,trace=row["resident_trace"],
                outcome=row["outcomes"],**{k:c[k] for k in base.FIELDS+EXTRA_FIELDS},
                **{"native_"+k:row[k] for k in NATIVE},license=base.LICENSE)


def run_joint(job):
    path,seed,mode,plan,case,engine = job
    t = Migration(seed,mode,"mixed",plan,case)
    tail = 0 if engine=="lan" else r2.PROFILES[native.PROFILE]
    with patch.dict(r2.PROFILES,{native.PROFILE:tail}):
        c,row = coupled(t,seed,path)
    return result(engine,"mixed",seed,t,c,row)


def replay(seed,slots,row,modes,segments,plans,cases):
    for seg in segments:
        for case in cases:
            if case!="normal" and seg!="mixed":
                continue
            for mode in modes:
                for plan in plans:
                    if seg=="sparse" and plan.startswith(("corridor","shortcut")):
                        continue
                    if case in ("double","packed") and plan not in (*SENSITIVITY,"corridor2","pair"):
                        continue
                    if case not in SCALE and plan not in SENSITIVITY:
                        continue
                    t = Migration(seed,mode,seg,plan,case)
                    if case=="blocked" or plan not in ALONE:
                        for slot in slots:
                            t.advance(slot.at)
                            t.turn(slot)
                    yield result("replay",seg,seed,t,t.finish(),row)


def run_replay(job):
    seed,path,*options = job
    return list(replay(seed,*base.capture(seed,path),*options))


def organized(rows):
    return sorted(rows,key=lambda r:(r["engine"], r["segment"], r["case"], r["mode"],
                                    r["plan"],r["seed"]))


def summarize(rows):
    groups = defaultdict(list)
    paired = {}
    for r in organized(rows):
        key = tuple(r[k] for k in KEY)
        groups[key].append(r)
        control = key[:-2]+(r["seed"],)
        signature = tuple(r[k] for k in ("remote","local","hot","group","listeners","trace",
                                        "native_resident_planned","native_samples","native_alarms"))
        assert paired.setdefault(control,signature)==signature
        assert 0 <= r["before_timer"] <= r["timely"] <= r["remote_verified"] <= r["remote_got"] <= r["remote"]
        assert 0 <= r["proof5"] <= r["proof10"] <= r["proof30"] <= r["remote_verified"]
        assert r["remote_got"]-r["remote_verified"]==r["missing_proof"]
        assert r["max_burst_us"]<=400000 and r["label_bytes"]==6*r["hop_copies"]
        assert r["queue_peak"]<=base.QUEUE and r["dedup_peak"]<=256
        assert r["native_tx_peak"]<=5 and r["native_rx_peak"]<=6
        assert not r["unbound"] and not r["control_hops"]
        assert r["native_site_peak_us"]+r["rolling_us"] <= H//2
        if r["plan"]=="parallel":
            assert not r["tunnel_us"] and not r["exports"]
        if r["plan"].startswith(("dedicated","isolated")):
            assert r["tunnel_us"]==r["extra_us"] and not r["added_erasure"]
    for group in groups.values():
        first = group[0]
        n = len(group)
        assert len(set(r["seed"] for r in group))==n
        assert len({tuple(r[k] for k in INFO) for r in group})==1
        t = {k:(max if k in MAXIMA else sum)(r[k] for r in group) for k in COUNTS}
        def pct(k,d="remote"):
            return round(100*t[k]/t[d],3) if t[d] else None
        verify = [100*r["remote_verified"]/r["remote"] for r in group if r["remote"]]
        yield dict(**{k:first[k] for k in KEY+INFO},runs=n,scored_hours=n*2,air_hours=n*4,
                   dms_h=(t["remote"]+t["local"])/(2*n),groups_h=t["group"]/(2*n),
                   remote_h=t["remote"]/(2*n),confirmed_h=t["remote_verified"]/(2*n),
                   first_pct=pct("before_timer"),timely_pct=pct("timely"),
                   access_pct=pct("local_verified","local"),arrived_pct=pct("remote_got"),
                   arrived10_pct=pct("ten"),proof10_pct=pct("proof10"),proof60_pct=pct("remote_verified"),
                   low_pct=round(min(verify),3),high_pct=round(max(verify),3),
                   implicit_only_pct=pct("implicit_only"),group10_pct=pct("heard10","listeners"),
                   group60_pct=pct("heard","listeners"),hot_first_pct=pct("hot_first","hot"),
                   hot_pct=pct("hot_ok","hot"),cut_pct=pct("cut_hot_ok","cut_hot"),
                   attempts_per_dm=round(t["attempts"]/t["remote"],3),
                   legacy_s_h=round(t["legacy_us"]/(4*n*S),3),
                   tunnel_s_h=round(t["tunnel_us"]/(4*n*S),3),
                   total_s_h=round((t["legacy_us"]+t["tunnel_us"])/(4*n*S),3),
                   backhaul_pct=pct("tunnel_us","native_backhaul_us"),
                   native_pct=pct("native_resident_verified","native_resident_planned"),
                   native10_pct=pct("native_resident_10","native_resident_planned"),
                   native_sensor_pct=pct("native_landed","native_samples"),
                   native_group_pct=pct("native_heard","native_listeners"),
                   native_alarm_pct=pct("native_alarms_done","native_alarms"),
                   native_cut_pct=pct("native_cut_weak_verified","native_cut_weak_planned"),
                   **t,license=base.LICENSE)


def read_rows(path):
    strings = set(KEY+["trace","outcome","license"])
    with open(path,newline="") as f:
        return [{k:v if k in strings else int(v) for k,v in line.items()} for line in csv.DictReader(f)]


def operator_table(stream, summary):
    """Human-scale comparison from the exact same counts as the CSV."""
    sections = defaultdict(list)
    for row in summary:
        sections[tuple(row[k] for k in KEY[:-1])].append(row)
    for (engine,segment,case,mode),rows in sections.items():
        by_plan = {r["plan"]:r for r in rows}
        order = [p + suffix for p in PLANS+FAST for suffix in ("","-paced","-bundled")]
        r = rows[0]
        name = "MeshCore US" if mode=="us" else "Meshtastic MediumFast"
        print(f"\n### {name} · {engine} · {segment} · {case}\n",file=stream)
        print(f'{r["clients"]} users · {r["dms_h"]:,.0f} DMs/h · '
              f'{r["remote_h"]:,.1f} between areas · {r["groups_h"]:,.0f} group posts/h · '
              f'{r["runs"]} runs\n',file=stream)
        print("| Plan | Gateways | Extra backhaul radios | Confirmed/h | First timer | Receipt 10 s | Receipt 60 s | Group 60 s | Extra TX s/h |",file=stream)
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|",file=stream)
        for plan in order:
            if plan not in by_plan:
                continue
            r=by_plan[plan]
            print(f'| {plan} | {r["gateways"]} | {r["added_boards"]} | {r["confirmed_h"]:,.1f} | '
                  f'{r["first_pct"]:.1f}% | {r["proof10_pct"]:.1f}% | {r["proof60_pct"]:.1f}% | '
                  f'{r["group60_pct"]:.1f}% | {r["tunnel_s_h"]:,.1f} |',file=stream)
        print("\nInter-area DMs only. Groups count remote listeners. Extra TX sums added LoRa backhaul radio time.",file=stream)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers",type=int,default=1)
    cli.add_argument("--cc",default="cc")
    cli.add_argument("--engine",choices=("replay","lan","joint","all"),default="replay")
    cli.add_argument("--modes",choices=base.MODES,nargs="+",default=base.MODES)
    cli.add_argument("--plans",nargs="+",choices=PLANS+PACED+FAST+BUNDLE+("isolated-paced",),default=PLANS+PACED+FAST+BUNDLE+("isolated-paced",))
    cli.add_argument("--cases",nargs="+",choices=CASES,default=CASES)
    cli.add_argument("--segments",nargs="+",choices=tuple(base.SEGMENTS),default=tuple(base.SEGMENTS))
    cli.add_argument("--seeds",type=int,nargs="+")
    cli.add_argument("--per-seed")
    cli.add_argument("--table",action="store_true",help="Print an operator comparison as Markdown")
    cli.add_argument("--summarize",help="Recalculate summary from a saved per-seed table")
    a=cli.parse_args()
    if not __debug__ or a.workers<1:
        cli.error("Enable assertions and use at least one worker")
    for values in (a.plans,a.modes,a.cases,a.segments,a.seeds or ()):
        if len(set(values))!=len(values):
            cli.error("Use unique selections")
    if a.summarize:
        rows=[r for r in read_rows(a.summarize)
              if (a.engine=="all" or r["engine"]==a.engine)
              and r["mode"] in a.modes and r["plan"] in a.plans
              and r["case"] in a.cases and r["segment"] in a.segments
              and (not a.seeds or r["seed"] in a.seeds)]
    else:
        rows=[]
        with tempfile.TemporaryDirectory() as d, Pool(a.workers) as pool:
            lib=r2.build(d,a.cc)
            regular=[p for p in a.plans if p in PLANS]
            if a.engine in ("replay","all") and regular:
                jobs=[(s,lib,a.modes,a.segments,regular,a.cases) for s in (a.seeds or r2.SEEDS[:8])]
                for batch in pool.imap_unordered(run_replay,jobs):
                    rows.extend(batch)
            if a.engine!="replay" and "mixed" in a.segments:
                jobs=[(lib,s,m,p,case,engine) for engine,configs in (("lan",LAN),("joint",JOINT))
                      if a.engine in ("all",engine) for s in (a.seeds or LIVE_SEEDS)
                      for m in a.modes for case in a.cases for p in a.plans if p in configs.get(case,())]
                rows.extend(pool.imap_unordered(run_joint,jobs))
    if not rows:
        cli.error("No matches. Joint trials use mixed with normal, surge or packed. Sensitivities use selected plans.")
    summary=list(summarize(rows))
    if a.per_seed:
        with open(a.per_seed,"w",newline="") as f:
            base.write(f,organized(rows))
    (operator_table if a.table else base.write)(sys.stdout,summary)


if __name__=="__main__":
    main()
