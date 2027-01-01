#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulated data CC BY 4.0.
"""Busy regional drive with ordinary home authorization and range-aware access."""
import argparse
from collections import Counter, defaultdict
import csv
import math
from dataclasses import dataclass, replace
from multiprocessing import Pool
from pathlib import Path
from random import Random
from unittest.mock import patch

import hashlib
import loracell_roam_sf10 as sf
import loracell_windows as win
import loracell_pilot as pilot
from loracell_balanced import policy
from loracell_muni_tak import Swift
from loracell_priority import Priority
import qk_coverage as cov
import loracell_fallback as fb

rp, op, B, S = sf.rp, sf.op, sf.B, sf.S
rf, GUARD = sf.rf, sf.GUARD
START, END = op.START, op.END
# Six possible elevated sites in road order and three SR rest stops.
SITES = (8,13,10,12,9,14)
STOPS = (16,17,18)
BEACON = rf(8,24)
SEEDS = (61305,61319,81500,81501,81504,82600,82601,82602)
PLANS = {
    'two': 'L--L--', 'three': 'L-L-L-', 'four': 'LL-LL-',
    'six': 'LLLLLL', 'infill': 'LMLMLM',
}


@dataclass(frozen=True)
class Case:
    seed: int
    policy: str
    layout: str
    speed: int
    spacing: int = 6000
    turns: int = 2
    cap: int = 24
    convoy: bool = False
    penalty: int = 0

    def __post_init__(self):
        if not (self.layout in PLANS and self.policy in ('empty','cruise','hold','park','open','prefer')
                and self.turns in (1,2) and 1<=self.cap<=24 and self.spacing>=1000
                and 30<=self.speed<=150 and 0<=self.penalty<=12):
            raise ValueError(self)

    @property
    def sites(self):
        return {i:k+'R' for i,k in zip(SITES,PLANS[self.layout]) if k!='-'}


def circular(x,y,length):
    return min((x-y)%length,(y-x)%length)


def powers(role,distance):
    # Same reference levels and attenuation slopes as qk_coverage.pair.
    ratio = max(.04,distance/cov.RADIUS[role])
    return cov.q.THRESH[{'SR':5,'MR':7,'LR':9}[role]]+12-10*cov.SLOPE[role]*math.log10(ratio)


class Driver:
    """A handset sees its motion and decoded IDs, never the network's link map."""
    def __init__(self,c,rank,u):
        self.case = c
        phase = Random(c.seed*1000+(0 if c.convoy else rank))
        self.length = c.spacing*6
        self.travel = math.ceil(self.length*2*360/(1000*c.speed))
        self.stationary = rank<8 and c.policy in ('open','prefer')
        self.cycle = self.travel+(72 if c.policy in ('hold','park') else 0)
        self.start = phase.randrange(self.travel)
        self.stop = phase.randrange(3)
        self.direction = phase.choice((-1,1))
        self.rank = rank
        self.noise = Random(c.seed*100000+u)
        self.air = Random(c.seed*100000+u+67005)
        self.offset = {i:self.noise.gauss(0,4) for i in SITES+STOPS}
        self.weak = self.noise.random()<.20
        self.sites = c.sites
        self.values = {}
        self.shadow = self.air.gauss(0,4)

    def clock(self,t):
        if self.stationary:
            return self.travel+6
        return (self.start+t)%self.cycle

    def position(self,t):
        clock = self.clock(t)
        dist = min(2*self.length,clock*self.case.speed*1000/360)
        return (self.stop*self.length/3+self.direction*dist)%self.length

    def link(self,i,t):
        if i not in self.sites and i not in STOPS:
            return -200.
        k = (SITES+STOPS).index(i)
        y = (k if k<6 else 2*(k-6))*self.case.spacing
        role = self.sites.get(i,'SR')
        d = circular(self.position(t),y,self.length)
        db = powers(role,math.hypot(d,25 if role=='SR' else 350))
        return db+self.offset[i]-12*self.weak-self.case.penalty

    def scan(self,t,shadow,loss,sites):
        # Three non-overlapping time slots. One of three lanes per visit.
        # A particular ID is sampled every third beat. No parallel RX.
        heard = 0
        for slot in range(3):
            i = (SITES+STOPS)[slot*3+(t+self.rank)%3]
            noise = self.noise.gauss(0,4)
            notch = 12 if self.noise.randrange(32)==0 else 0
            lost = self.noise.random()<loss
            if i not in sites and i not in STOPS:
                continue
            level = self.link(i,t+1)+shadow+noise-notch
            if lost or level<cov.q.THRESH[8]:
                continue
            prev,val,n = self.values.get(i,(-100,0,0))
            if t-prev>6:
                val,n = level,0
            self.values[i] = (t,.5*(level+val),n+1)
            heard += 1
        return heard

    def expiry(self,i):
        return 9

    def select(self,t,current):
        parked = self.stationary or (self.case.policy=='park' and self.clock(t)>=self.travel+6)
        # Expire ID measurements, then compare margins with 4 dB hysteresis.
        valid = {i:level for i,(k,level,n) in self.values.items() if 0<t-k<=6
                 and (i not in STOPS or parked)}
        stops = {i:db for i,db in valid.items() if i in STOPS}
        if self.case.policy=='open':
            stops = {}
        best = max(stops or valid,key=valid.get,default=None)
        if best is None or best==current:
            return None
        if not stops and current in valid and valid[best]<valid[current]+4:
            return None
        if self.values[best][2]<2 and current in valid and not stops:
            return None
        return best


def appointments(role, start, busy, turns):
    """Spend only intact half-duplex gaps on a single-radio outer site."""
    access = 8 if role=='MR' else 10
    down = 9 if role=='MR' else 10
    primary = op.t.b.PRIMARY[role]
    lengths = {'map':fb.CONTROL,'rescue':fb.SLOT,'contact':724640,'up':rf(access,72)+GUARD,
               'primary':rf(access,88)+GUARD,'down':rf(down,64)+GUARD,
               'return':max(rf(down,48),rf(down-1,64))+GUARD}
    assert all(l<=400000+GUARD for k,l in lengths.items() if k!='contact')
    # Two protected passes flank the paired feeder turns. Slot numbers
    # stay chronological for the return-slot and downlink accounting.
    rows = []
    def put(at,kind,index=0,count=1):
        width = lengths[kind]
        rows.append((at,kind,index,count,width))
        return at+count*width

    for j in (0,1):
        at = put(win.ACCESS+j*STEP,'up',j,2)
        put(at,'return',j*2)
    put(win.UP+2*win.F,'return',1)
    after = put(DL,'down')
    after = put(after,'map')
    for j in range(3):
        after = put(after,'rescue',j)
    after = put(after,'contact')
    after = put(after,'primary',0,primary)
    put(after,'down',1)
    after = put(DL+STEP,'down',2)
    if turns==2:
        after = put(after,'contact',1)
    put(after,'up',2,2)
    end = start
    for a,b in sorted(list(busy)+[(a,a+n*w) for a,_,_,n,w in rows]):
        if a<end or b>9700000 or b<=a:
            raise ValueError((role,a,b,end))
        end = b
    return sorted(rows)


STEP = 5*S
DL = win.DOWN+2*win.F


def settings():
    doc = pilot.profile(pilot.DEFAULT)
    if doc != {'schema':1,'window_seconds':5,'atak':'off'} or pilot.FIXED_POLICY!='idle':
        raise ValueError('Mobile study requires municipal 5 s service, idle repair, ATAK off')
    return dict(service_s=doc['window_seconds'],control_s=B//S,repair=pilot.FIXED_POLICY,
                guard_us=GUARD,profile_sha256=hashlib.sha256(pilot.DEFAULT.read_bytes()).hexdigest())


def verify_calendar(m,events):
    """Audit the emitted events, including the replacement MR/LR sites."""
    assert B==2*STEP and GUARD==30000 and m.profile=='5'
    assert (m.test.plan,m.test.graph,m.test.load,m.test.rf)==('range4','ring','ten','poor')
    assert all(0<=a<a+n*w<=B for _,_,a,n,w in events)
    assert all(a>=9700000 for k,r,a,n,w in events if k=='R' and r[0] in ('scan','public'))
    turns = defaultdict(list)
    for k,r,a,n,w in events:
        if k in ('W','D') and r=='SR':
            turns['SR',k].append(a)
        if k!='R':
            continue
        if r[0]=='macro':
            turns[r[1],r[2]].append(a)
        elif r[0]==7:
            for edge,up,*_ in r[1]:
                site = m.router.edges[edge][0]
                if site>=8:
                    turns[site,up].append(a)
    for i in range(8,24):
        for up,offset in ((True,win.UP),(False,win.DOWN)):
            times = sorted(turns[i,up])
            assert len(times)==2 and times[1]-times[0]==STEP and times[0] in (offset,offset+win.F)
    for site in ['SR',*m.macros]:
        for kind,offset in (('up',win.ACCESS),('down',DL)):
            key = ('SR','W' if kind=='up' else 'D') if site=='SR' else (site,kind)
            assert {offset,offset+STEP}<=set(turns[key]),key


def prepare_site(m,i,role):
    # The same four assigned residents occupy real positions. Discard only
    # unregistered seats when changing a 128-position access calendar.
    cell = op.t.b.profiles.cell_shape(role,0)
    m.cells[i] = cell
    roster = m.users[i]
    used = sorted((u for u in roster if u in m.names),key=lambda u:(u not in m.residents,u))
    vacant = [u for u in roster if u not in m.names]
    seats = [None]*cell['seats']
    for index,u in enumerate(used):
        seats[index*op.t.b.PRIMARY[role]] = u
    empty = iter(vacant)
    m.users[i] = [next(empty) if u is None else u for u in seats]
    assert len(m.users[i])==cell['seats']
    for u in used:
        slot = m.users[i].index(u)
        if u in m.clients:
            m.by_role['SR'].discard(u)
            m.by_role[role].add(u)
        m.buckets[i,m.phase[u],m.bucket[u]].discard(u)
        m.bucket[u] = slot%7
        if u in m.clients:
            m.buckets[i,m.phase[u],m.bucket[u]].add(u)
    m.normal_limits[i] = m.limits[i] = 3
    m.all_sr.remove(i)
    m.normal.remove(i)


class Highway(sf.Fallback):
    profile = "5"
    config = None
    driver = Driver
    handoff_plan = replace(rp.POLICIES['rotate'],fast=False)
    roam_trial = 'ordinary-road'
    sf10_plan = sf.PLANS['fixed']
    name_sf10 = 'fixed'

    def install(self):
        super().install()
        c = self.config
        self.macros = c.sites
        self.counters_road = Counter()
        self.macro_cache = {}
        self.road_shapes = set()
        for i,role in self.macros.items():
            prepare_site(self,i,role)
        self.drivers = {u:self.driver(c,n,u) for n,u in enumerate(sorted(self.guests))}
        self.weak_visitors = {u for u,d in self.drivers.items() if d.weak}
        for u,d in self.drivers.items():
            self.radio.tier[u] = 'weak' if d.weak else 'middle'
        self.weak = [u for u in self.weak if u not in self.guests]+sorted(self.weak_visitors)
        self.offline.update(self.guests)
        self.access_rng = Random(c.seed+42342)
        self.queue_peak = self.seat_peak = 0
        self.ids = tuple(self.macros)+STOPS
        self.arrivals = {}
        self.max_wait = 0
        self.expiring = {u:{} for u in self.guests}
        self.dedup_peak = 0
        assert self.reps==3 and self.early
        assert not self.move_plan and not self.reporting

    def motion(self):
        now = self.tick*B
        t = self.tick-self.first
        c = self.counters_road

        for u,d in self.drivers.items():
            old = self.home[u]
            # Correlated fading advances on every beat, even while idle.
            decay = .65**(1/18)
            d.shadow = decay*d.shadow+d.air.gauss(0,4*math.sqrt(1-decay*decay))
            self.radio.shadow[u] = d.shadow
            self.radio.last[u] = self.tick
            self.radio.power[u] = d.link(old,t)
            if old in d.values:
                self.radio.estimate[u] = d.values[old][1]-cov.q.THRESH[7]
            if START<=now<END and d.clock(t)<d.travel:
                c['ticks'] += 1
                c['detached'] += u in self.offline
            if START<=now<END and d.stationary:
                c['ordinary_ticks'] += 1
                if u not in self.offline:
                    c['ordinary_large'] += old in self.macros
                    c['ordinary_local'] += old in STOPS
            m = self.moving.get(u)
            if m:
                # Finish in-flight exchanges unless the target has disappeared.
                if m.state=='done' or t-d.values[m.new][0]<=d.expiry(m.new):
                    continue
                self.waiting.pop(u,None)
                self.moving.pop(u)
                self.log_roam['moves'] -= 1
                self.study['departed'] += 1
                if self.directory[u]!=old:
                    self.offline.add(u)
            self.position_on_route[u] = old
            dest = d.select(t,None if u in self.offline else old)
            if dest is None:
                continue
            self.epochs[u] += 1
            self.position_on_route[u] = dest
            self.moving[u] = op.Move(u,old,dest,now,self.epochs[u])
            self.log_roam['moves'] += 1
            if START<=now<END:
                c['starts'] += 1
                self.arrivals[u,self.epochs[u]] = now

        for i in self.macros:
            occupied = sum(self.home[u]==i for u in self.guests)
            self.seat_peak = max(self.seat_peak,occupied)
            assert occupied+4<=self.cells[i]['seats']

    def last_hop(self,obj,u,site,now):
        # A long-lived attachment can see more than 64 IDs in four hours.
        # Only expired IDs are safe to reclaim. Do not hide live overflow.
        if site==self.home[u] and now<obj.expires and obj.serial not in self.at_site[u]:
            index = self.expiring[u]
            if len(index)==64:
                for serial,end in list(index.items()):
                    if end<=now:
                        del index[serial]
                        self.at_site[u].remove(serial)
            if len(index)==64:
                self.counters_road['dedup_full'] += 1
                return
            index[obj.serial] = obj.expires
            self.dedup_peak = max(self.dedup_peak,len(index))
        return super().last_hop(obj,u,site,now)

    def switch(self,m,now):
        u = m.u
        self.expiring[u].clear()
        old = self.cells[self.home[u]]['role']
        # A previous cell's bitmap cannot grant a transmission in the next.
        for batch in self.returns.values():
            if m.old in batch and batch[m.old].sender==u:
                self.unconfirmed.append(batch.pop(m.old))
        super().switch(m,now)
        role = self.cells[self.home[u]]['role']
        if u in self.clients:
            self.by_role[old].discard(u)
            self.by_role[role].add(u)
        d = self.drivers[u]
        self.radio.power[u] = d.link(m.new,self.tick-self.first)
        self.radio.estimate[u] = d.values[m.new][1]-cov.q.THRESH[7]
        if m.key in self.arrivals:
            self.counters_road['switched'] += 1
            self.counters_road['under180'] += now-self.arrivals[m.key]<=180*S
            self.counters_road['to_stop'] += m.new in STOPS
            self.max_wait = max(self.max_wait,(now-self.arrivals[m.key])//S)

    def contact_window(self,i,start,width,slots):
        """One actual timestamped cue. Clients may lose it independently."""
        assert sf.fits(width,len(slots))
        self.beacon(i)
        self.log_roam['reserved_us'] += width
        now = start+sf.CUE+GUARD
        for group in slots:
            candidates = []
            for m in group:
                u = m.u
                assert m.new==i and self.home[u]==m.old and u in self.block
                old = self.radio.power[u]
                self.radio.power[u] = self.drivers[u].link(i,self.tick-self.first)
                try:
                    if self.decode_sf10(u):
                        candidates.append(m)
                    else:
                        self.log_roam['missed'] += 1
                        if m.state in ('activate','offer'):
                            cost = rf(10,64)
                            self.tx(i,cost,'mgmt')
                            self.log_roam['access_tower_us'] += cost
                            self.log_roam['access_tx'] += 1
                finally:
                    self.radio.power[u] = old
            if len(candidates)>1:
                for m in candidates:
                    assert m.state=='request'
                    size = 46+self.address_len(m)+4*len(rp.manifest(m.u,self.local_pending[m.u],now))
                    assert size<=72
                    self.log_roam['access_client_us'] += rf(10,size)
                    self.log_roam['access_tx'] += 1
                    self.log_roam['missed'] += 1
                    self.counters_road['collided'] += 1
            elif candidates:
                m = candidates[0]
                u = m.u
                prev = m.state
                old = self.radio.power[u]
                self.radio.power[u] = self.drivers[u].link(i,self.tick-self.first)
                try:
                    super().contact_step(m,i,now,sf.MAX_FRAME+GUARD,self.address_len(m),10)
                finally:
                    self.radio.power[u] = old
                if prev=='request' and m.state=='check' and i in self.macros:
                    self.counters_road['requests_ok'] += 1
            for m in candidates:
                if m.state=='request':
                    # An unanswered request gives no hint of contender count.
                    m.failed = min(3,getattr(m,'failed',0)+1)
                    m.due = (self.tick+self.access_rng.randint(2,min(16,2<<m.failed)))*B
            now += sf.MAX_FRAME+GUARD
        assert now<=start+width

    def address_len(self,m):
        domain = op.DOMAINS[sf.a.PARENT[m.new]]
        kind,raw = op.ir.encode(self.names[m.u],domain)
        assert op.ir.decode(kind,raw,domain)==self.names[m.u]
        return len(raw)

    def issue(self,m,step,now):
        if step=='check' and m.state=='request' and m.new in self.macros:
            claimed = {u for u in self.guests if self.home[u]==m.new}
            claimed.update(u for u,v in self.moving.items() if v.new==m.new and v.state!='request')
            if len(claimed-{m.u})>=self.config.cap:
                self.counters_road['denied'] += 1
                return
        return super().issue(m,step,now)

    def wave(self,i,now,n,width,occupied):
        if i in STOPS and now%B==self.frame['sr_wave_us'][0]:
            slots = []
            if self.tick%3==0:
                slots.append(self.open_slots[i,0])
            if i in self.contact:
                slots.append([self.contact.pop(i)])
            if slots:
                return self.contact_window(i,now,width,slots)
        return super().wave(i,now,n,width,occupied)

    def prepare(self,beat):
        self.motion()
        self.open_slots = defaultdict(list)
        blocked = set()
        # Hide all pending requests from the named scheduler until decoded.
        for u,m in self.moving.items():
            if m.state!='request' or m.due>self.tick*B:
                continue
            m.due = (self.tick+1)*B
            if m.new in STOPS and self.tick%3:
                continue
            n = self.config.turns if m.new in self.macros else 1
            self.open_slots[m.new,self.access_rng.randrange(n)].append(m)
            blocked.add(u)
        super().prepare(beat)
        self.block.update(blocked)
        self.mac_contacts = {i:[] for i in self.macros}
        self.mac_returns = {}
        for i,r in self.macros.items():
            if i in self.contact:
                self.mac_contacts[i].append(self.contact.pop(i))
            if len(self.mac_contacts[i])<self.config.turns:
                for u,m in list(self.moving.items()):
                    if m.new==i and u not in self.block and m.state in ('offer','proof','activate') and m.due<=self.tick*B:
                        self.block.add(u)
                        self.mac_contacts[i].append(m)
                        self.moving[u] = self.moving.pop(u)
                        if len(self.mac_contacts[i])==self.config.turns:
                            break
            for j in range(3):
                ack = self.turns_now.get((r,j),{}).pop(i,None)
                urgent = self.vacant[r,j].pop(i,None)
                assert not (ack and urgent is not None)
                self.mac_returns[i,j] = ack,urgent
            self.queue_peak = max(self.queue_peak,len(self.dl[i])+len(self.scheduled[i])+len(self.robust_dl[i]))
        key = id(self.events)
        if key not in self.macro_cache:
            rows = list(self.events)
            for i,r in self.macros.items():
                busy = [(a,a+n*w) for k,v,a,n,w in self.events if k=='R' and v[0] in (7,9)
                        and any(i in self.router.edges[e[0]] for e in v[1])]
                for at,kind,j,n,w in appointments(r,self.frame['start_us'],busy,self.config.turns):
                    rows.append(('R',('macro',i,kind,j,n),at,1,n*w))
            assert max(a+n*w for k,v,a,n,w in rows)<=9700000, max((a+n*w,str(v)) for k,v,a,n,w in rows)
            rows.extend(self.scan_events())
            verify_calendar(self,rows)
            self.macro_cache[key] = sorted(rows,key=lambda x:x[2])
        self.events = self.macro_cache[key]
        self.road_shapes.add(self.tick%18)

    def scan_events(self):
        for j in range(3):
            yield ('R',('scan',j),9700000+j*(BEACON+GUARD),1,BEACON+GUARD)

    def trunk(self,role,start,width):
        if role[0]=='scan':
            for i in (SITES+STOPS)[3*role[1]:3*role[1]+3]:
                if i in self.ids:
                    self.tx(i,BEACON,'mgmt')
            if role[1]==2:
                for u,d in self.drivers.items():
                    self.counters_road['ids'] += d.scan(self.tick-self.first,self.radio.shadow[u],
                                                       self.a.control_loss,self.macros)
            return
        if role[0]!='macro':
            return super().trunk(role,start,width)
        _,i,kind,j,n = role
        r = self.macros[i]
        w = width//n
        c = self.counters_road
        if kind in ('map','rescue'):
            # The regular rescue loop iterates SR/MR sites. Converted sites
            # need real slots of their own or alarms leave the FIFO forever.
            original = self.sites[r]
            self.sites[r] = [i]
            try:
                fb.Rescue.trunk(self,(kind,r,j),start,w)
            finally:
                self.sites[r] = original
        elif kind=='contact':
            if j==0:
                slots = [self.open_slots[i,k] for k in range(self.config.turns)]
                if self.config.turns==1 and self.mac_contacts[i]:
                    slots.append(self.mac_contacts[i])
            else:
                slots = [[m] for m in self.mac_contacts[i]]
            c['opportunities'] += 2
            c['contacts'] += sum(bool(v) for v in slots)
            if slots:
                self.contact_window(i,start,width,slots)
        elif kind=='return':
            key = r,j
            ack,u = self.mac_returns[i,j]
            assert ack is None or self.home[ack.sender]==i
            if ack is not None or u is not None:
                previous = self.turns_now.pop(key,{})
                alerts = self.vacant[key]
                self.turns_now[key] = {i:ack} if ack is not None else {}
                self.vacant[key] = {i:u} if u is not None else {}
                try:
                    Priority.trunk(self,('return',r,j),start,w)
                finally:
                    self.turns_now[key] = previous
                    self.vacant[key] = alerts
        elif kind=='primary':
            if self.tick%18 not in op.t.b.ROWS:
                return
            for k,u in enumerate([self.zero[i],*self.primaries[i]]):
                assert k<n
                if self.records[u] or u in self.pending[i] and self.clean(u):
                    self.upload(u,start+k*w,w,primary=True,express_sf=self.frame['access_sf'][r])
        elif kind=='up':
            for k,users in self.access(i,n).items():
                assert k<n
                for u,leased in users:
                    if u not in self.sent:
                        self.upload(u,start+k*w,w,leased=leased,collision=len(users)>1,
                                    express_sf=self.frame['access_sf'][r])
        else:
            assert kind=='down'
            c['down_slots'] += 1
            if self.dl[i] or self.robust_dl[i] or self.scheduled[i]:
                before = self.air_by_board[i,0]
                # Fixed MR hubs may transmit at the same instant with a
                # different return index. Keep their cached mapping intact.
                positions = self.dl_pos
                self.dl_pos = {**positions,(r,start%B):j}
                try:
                    self.send_down(i,start,width,self.center(i,j))
                finally:
                    self.dl_pos = positions
                c['down_used'] += self.air_by_board[i,0]>before


MEASURE = op.measure
OUTPUT = ('resident_planned resident_verified resident_proof180 resident_10 guest_planned '
          'guest_verified guest_delivered guest_proof180 guest_10 alarms alarms_done '
          'listeners heard samples landed peak_us peak_queue backhaul_us tower_us '
          'access_tx access_client_us access_tower_us missed resident_trace guest_trace license').split()
ROAD = ('starts switched under180 to_stop collided denied ids down_used down_slots contacts '
        'opportunities ticks detached requests_ok ordinary_ticks ordinary_large ordinary_local').split()


def measure(m,name,seed):
    assert m.road_shapes==set(range(18))
    row = MEASURE(m,name,seed)
    c = m.config
    r = dict(**settings(),shapes=len(m.road_shapes),seed=c.seed,layout=c.layout,policy=c.policy,speed=c.speed,spacing=c.spacing,
             turns=c.turns,cap=c.cap,convoy=int(c.convoy),penalty=c.penalty,
             **{k:row[k] for k in OUTPUT},**{k:m.counters_road[k] for k in ROAD})
    assert not m.study['fast_requests'] and row['radios']==28 and len(m.residents)==352
    assert r['guest_planned']==(0 if c.policy=='empty' else 576)
    assert r['switched']<=r['starts'] and r['contacts']<=r['opportunities']
    assert r['opportunities']==2880*c.turns*len(c.sites)
    r.update(g60=m.study['g60'],dedup_full=m.counters_road['dedup_full'],dedup_peak=m.dedup_peak,
             macro_peak_us=max(m.site_peak[i] for i in m.macros),
             macro_queue=m.queue_peak,visitor_peak=m.seat_peak,wait_s=m.max_wait,
             source_overflow=m.stats['source_overflow'],macros=len(m.macros))
    alarms = [x for x in m.alarms if START<=x.born<END and m.home[x.sender] in m.macros]
    r['macro_alarms'] = len(alarms)
    r['macro_done'] = sum(m.alarm_done.get(x,x.expires)<x.expires for x in alarms)
    assert all(len(m.expiring[u])==len(m.at_site[u]) for u in m.guests)
    p = Counter()
    by_user = Counter()
    for visiting,groups in ((True,m.pairings),(False,m.groups)):
        for group in groups:
            at = group[0].born
            if not START<=at<END:
                continue
            tags = []
            deadline = at+op.H
            if visiting:
                u = op.visitor(group[0],m.guests)
                d = m.drivers[u]
                if d.stationary:
                    tags.append('ordinary')
                if d.weak:
                    tags.append('weak')
                clock = d.clock(at//B-m.first)
                if clock<d.travel:
                    tags.append('road')
                    if c.policy in ('hold','park'):
                        deadline = min(deadline,(at//B+d.travel-clock)*B)
            elif any(m.home[q.sender] in m.macros for q in group[:2]):
                tags.append('fixed')
            if not tags:
                continue
            for obj in group:
                ack = m.receipts.get(obj)
                proof = m.done.get(ack.serial,at+op.H) if ack else at+op.H
                for tag in tags:
                    p[tag] += 1
                    p[tag+'_verified'] += proof<at+op.H
                if 'road' in tags:
                    p['before_stop'] += proof<deadline
                if visiting:
                    by_user[u] += proof>=at+op.H
    for key in 'ordinary ordinary_verified road road_verified before_stop weak weak_verified fixed fixed_verified'.split():
        r[key] = p[key]
    if c.policy=='cruise':
        assert r['road_verified']==r['before_stop']==r['guest_verified']
        assert r['road']==r['guest_planned']==576
    r['max_client_misses'] = max(by_user.values(),default=0)
    return r


def run(c,simulation=Highway,score=measure):
    cfg = settings()
    def packet(q,now,cut,counts):
        # Retain the operator ledger's actual packet for receipt accounting.
        q.packet = win.next_packet(q,now,cut,counts)
        return q.packet
    a = sf.a
    # The fixed-duration overlap timer is disabled for ordinary visits.
    # Reception on the previous attachment still needs a viable RF path.
    scenario = replace(a.replay.BASE,interval=0,overlap=3600,mode='healthy',level='ten',
                       cap=0 if c.policy=='empty' else 2)
    with (patch.dict(op.CASES,{'drive':scenario}), patch.object(op,'Operator',simulation),
          patch.object(simulation,'config',c), patch.object(op,'Router',rp.Ledger),
          patch.object(a.Region,'contact_step',a.replay.CONTACT),
          patch.object(op.shared,'layout',win.calendar),patch.object(op.shared,'GroupCustody',Swift),
          policy(cfg['repair']),patch.object(op,'pack',packet),patch.object(op,'measure',score)):
        return op.simulate(('drive',c.seed))


def cases(seed):
    for layout in ('three','six','two','four','infill'):
        yield Case(seed,'empty',layout,120)
        yield Case(seed,'cruise',layout,120)
    for layout in ('three','six'):
        for speed in (100,130):
            yield Case(seed,'cruise',layout,speed)
        for policy in ('hold','park','open','prefer'):
            yield Case(seed,policy,layout,120)
        yield Case(seed,'cruise',layout,120,convoy=True)
        yield Case(seed,'cruise',layout,120,penalty=3)


def check(rows):
    seen = set()
    traces = {}
    for r in rows:
        key = tuple(r[k] for k in 'seed layout policy speed spacing turns cap convoy penalty'.split())
        assert key not in seen
        seen.add(key)
        for cohort in ('resident','guest'):
            sig = r[cohort+'_trace'],r[cohort+'_planned']
            if not int(sig[1]):
                continue
            k = r['seed'],cohort
            assert traces.setdefault(k,sig)==sig
        for a,b in (('resident_verified','resident_planned'),('guest_verified','guest_planned'),
                    ('weak_verified','weak'),('switched','starts'),('before_stop','road_verified'),
                    ('road_verified','road'),('fixed_verified','fixed'),('landed','samples'),
                    ('g60','heard'),('heard','listeners'),('alarms_done','alarms')):
            assert 0<=int(r[a])<=int(r[b])
    assert seen


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    p.add_argument('--layouts',nargs='+',choices=PLANS)
    args = p.parse_args()
    if not __debug__ or len(set(args.seeds))!=len(args.seeds):
        p.error('Use distinct seeds and enable assertions')
    jobs = [c for s in args.seeds for c in cases(s) if not args.layouts or c.layout in args.layouts]
    rows = []
    with args.out.open('x',newline='') as f, Pool(args.workers) as pool:
        for r in pool.imap(run,jobs):
            if not rows:
                output = csv.DictWriter(f,fieldnames=r,lineterminator='\n')
                output.writeheader()
            output.writerow(r)
            rows.append(r)
            f.flush()
            print(r['seed'],r['layout'],r['policy'],r['speed'],r['guest_verified'],
                  r['resident_verified'],r['switched'],r['starts'],flush=True)
    check(rows)


if __name__=='__main__':
    main()
