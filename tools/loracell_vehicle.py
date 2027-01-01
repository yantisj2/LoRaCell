#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Bounded vehicle service on the 24-site five-second ring. No hardware access."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import product
from math import ceil
from multiprocessing import Pool
from pathlib import Path
from random import Random
from unittest.mock import patch

import loracell_roaming_capacity as old
from loracell_dedicated import w, policy, Swift
from loracell_peering import SITES
from loracell_site_beacons import AIR, SWITCH, OPEN, CLOSE, LAUNCH
from qk_coverage import q

S, B = w.S, w.B
GUARD = 30000
HOME = 3
FIX = 30*S
rf = w.t.tr.rf
ID = rf(8, 24)
CAP = 6
SEEDS = old.SEEDS


@dataclass(frozen=True)
class Plan:
    # Sites that are not corridor members always keep their normal schedule.
    slots: int = 6
    extra_id: bool = True
    local: bool = True
    nearby: bool = False
    copies: int = 2
    sf: int = 8
    every: int = 5
    quota: int = CAP
    predict: int = 0
    push: bool = False
    uplink_only: bool = False


PLANS = {
    'resident': Plan(0, False),
    'home10': Plan(extra_id=False, local=False),
    'home5': Plan(local=False),
    'homepush': Plan(local=False,push=True),
    'hubpush': Plan(local=False,nearby=True,push=True),
    'hub5': Plan(local=False, nearby=True),
    'local10': Plan(extra_id=False),
    'local5': Plan(),
    'single': Plan(copies=1),
    'triple': Plan(copies=3),
    'compact': Plan(2),
    'limited': Plan(2,quota=2),
    'prepared': Plan(extra_id=False,predict=90),
    'prepared2': Plan(2,False,quota=2,predict=90),
    'edge2': Plan(2,False,quota=2,predict=90,sf=9),
    'edge3x': Plan(2,False,quota=2,predict=90,sf=9,copies=3),
    'prepared3x': Plan(extra_id=False,predict=90,copies=3),
    'prepared50': Plan(extra_id=False,predict=50),
    'forward': Plan(extra_id=False,predict=90,uplink_only=True),
    'forward2': Plan(2,False,quota=2,predict=90,uplink_only=True),
    'forward9': Plan(2,False,quota=2,predict=90,sf=9,copies=3,uplink_only=True),
    'robust': Plan(3, sf=9),
    'sparse': Plan(6, False, every=10),
}


def permitted(entitled, allowed, slot, count, context, until, now):
    # Outcomes of policy and authentication checks, never a self-asserted priority.
    return (entitled and allowed and 0 <= slot < count and context and now < until)


@dataclass
class Permit:
    """Simulation of verified inputs. No wire encoding, secrets or cryptography."""
    site: int
    slot: int
    user: int
    until: int
    last: int = -1
    revoked: bool = False

    def accept(self, site, slot, user, opportunity, now, verified):
        # The opportunity is unique in a station's current schedule epoch.
        # Never reset the replay floor merely because a refresh arrives.
        if (not verified or self.revoked or (site,slot,user)!=(self.site,self.slot,self.user)
                or not self.last < opportunity <= now < self.until):
            return False
        self.last = opportunity
        return True


def visits(phase, speed, duration, spacing):
    """Exact movement clock in microseconds, including the final partial visit."""
    if not speed:
        return ()
    return tuple(t for j in range(ceil(duration * speed / (3.6 * spacing * S)) + 1)
                 if (t := ceil((phase + j * spacing) * 3600000 / speed)) < duration)


def sector(origin, epoch):
    return (origin // 4) * 4 + (origin % 4 + epoch) % 3


def assigned(step, slots, quota=CAP):
    assert slots and quota % slots == 0
    return tuple((step * slots + j) % quota for j in range(slots))


@lru_cache(maxsize=16)
def population(seed, seats):
    # Recreate the operator fixture up to admission, before service and motion.
    class Ready(Exception):
        pass

    def roster(m):
        nonlocal result
        result = []
        for u, rank in m.guests.items():
            rng = Random(seed*100000+u)
            result.append((u, m.home[u], rank, rng.randrange(1000), rng.randrange(3),
                           m.radio.tier[u], m.radio.power[u], m.radio.shadow[u]))
        raise Ready

    result = None
    with patch.object(old.Isolated, 'run', roster):
        try:
            old.run(old.Case(seats, 60, 1000, 100), seed)
        except Ready:
            pass
    assert len(result) == 12 * seats
    return tuple(sorted(result))


@dataclass(frozen=True)
class Record:
    kind: str
    user: int
    site: int
    epoch: int
    born: int


class RoadLedger(w.Ledger):
    def forward(self, site, now, kind, expiry, targets, body):
        if isinstance(body, Record) and site in targets:
            assert len(targets) == 1
            if now < min(expiry, self.end):
                self.m.fleet.receive(body, site, now)
            return
        return super().forward(site, now, kind, expiry, targets, body)


class Car:
    def __init__(self, spec, seed, speed, spacing, duration):
        u, origin, rank, phase, sample, tier, power, shadow = spec
        self.u, self.origin = u, origin
        self.slot = 3*rank + origin % 4
        self.weak = tier == 'weak'
        self.times = visits(phase*spacing//1000, speed, duration, spacing)
        self.first_fix = sample * B
        self.power = power
        self.shadows = []
        rng = Random((seed+702)*10000+u)
        decay = .65**(1/18)
        for _ in range(duration//B):
            self.shadows.append(shadow)
            shadow = shadow*decay+rng.gauss(0, 4*(1-decay**2)**.5)
        self.base = (seed*10000+u)*10000000
        self.permit = {origin: (0, 0)}
        self.active = {0: 0}
        self.asked = {}
        self.buffer = {}
        self.attempts = Counter()
        self.last_tx = -1
        self.seen = set()

    def link(self, t, sf, lane, loss, up=False):
        # Policy-independent fading by user, appointment, direction and purpose.
        rng = Random(self.base + (t//(5*S))*10 + lane)
        margin = self.power+self.shadows[t//B]+rng.gauss(0,4)
        margin -= 12*(rng.randrange(32)==0)+3*up
        return margin >= q.THRESH[sf] and rng.random() >= loss

    def synchronized(self, t):
        # Use the same three-observation QK link gate as qk_coverage.
        frame = t//B
        if frame >= 90 and (frame-90) % 180 < 6 and self.weak:
            return False
        return any(self.link(max(0, (frame-j)*B), 8 if (frame-j)%9==0 else 7,
                             1, 0) for j in range(3))


class Fleet:
    def __init__(self, m, plan, speed, spacing, overlap, seats, allowed):
        self.m, self.plan = m, plan
        self.zero, self.length = m.first*B, (m.stop-m.first)*B
        self.lo, self.hi = (0, self.length) if m.isolated else (w.START-self.zero, w.END-self.zero)
        self.overlap = int(3.6*S*overlap/speed) if speed else 0
        self.stats = Counter()
        self.cars = {}
        self.offers = []
        self.landed = {}
        self.sent = set()
        self.fence = Counter()
        self.outstanding = {}
        self.leases = {}
        self.pool = {}
        self.traces = []
        if not plan.slots:
            return
        # Each client has one exclusive position across its three authorized
        # neighbors. Excess requests get no premium authority or RF work.
        for spec in population(m.a.seed, seats):
            v = Car(spec, m.a.seed, speed, spacing, self.length)
            self.traces.append((v.u,v.times,v.first_fix))
            self.offers.append(v)
            if not permitted(True, True, v.slot, min(allowed, plan.quota), True, self.length, 0):
                continue
            self.cars[v.u] = v
            for d in range(3):
                site = sector(v.origin,d)
                assert (site, v.slot) not in self.pool
                self.pool[site,v.slot] = v
                # Already admitted at start. Charge refreshes through real
                # queues, one per target every 900 s with 120 s overlap.
                until = (900 + (v.u % 12)*10)*S if plan.local else self.length
                self.leases[v.u,site] = Permit(site,v.slot,v.u,until)
        assert len(self.pool) == 3*len(self.cars)

    def count(self, key, t, n=1):
        if self.lo <= t < self.hi:
            self.stats[key] += n

    def route(self, source, target, at, rec):
        # Scoped corridor and slot index select a preconfigured collector FEC.
        tag = w.t.tr.SENSOR if rec.kind == 'fix' else w.t.tr.DATA
        assert w.t.tr.COST[tag] == (24 if rec.kind=='fix' else 48)
        self.count(rec.kind+'_records',at)
        t = at+self.zero
        self.m.router.forward(source,t,tag,t+60*S,(target,),rec)

    def refresh(self, t):
        if not self.plan.local:
            return
        for v in self.cars.values():
            if t%(900*S) == (780+(v.u%12)*10)*S:
                for k in range(3):
                    i = sector(v.origin,k)
                    self.route(HOME,i,t,Record('lease',v.u,i,0,t))

    def receive(self, rec, dest, now):
        at = now-self.zero
        v = self.cars[rec.user]
        site = rec.site
        assert (site,v.slot) in self.pool and at >= rec.born
        if rec.kind=='lease':
            assert dest == site
            grant = self.leases[v.u,site]
            grant.until = max(grant.until,rec.born+1020*S)
        elif rec.kind=='check':
            assert dest == (self.m.router.parent[site] if self.plan.nearby else HOME)
            if rec.epoch >= self.fence[v.u]:
                self.fence[v.u] = rec.epoch
                self.route(dest,site,at,replace(rec,kind='ready'))
        elif rec.kind=='ready':
            assert dest == site
            if rec.epoch >= v.permit.get(site,(-1,0))[0]:
                v.permit[site] = rec.epoch,at
                if self.plan.push:
                    self.outstanding[site,v.u] = rec.epoch,at
                buffered = v.buffer.pop(site,None)
                if buffered and buffered.epoch == rec.epoch and buffered.born+60*S > at:
                    self.forward_fix(buffered,at)
                elif buffered and buffered.epoch > rec.epoch:
                    v.buffer[site] = buffered
        else:
            assert rec.kind=='fix' and dest == self.m.router.parent[site]
            key = v.u,rec.born
            self.landed[key] = min(at,self.landed.get(key,at))

    def forward_fix(self, rec, at):
        key = rec.site,rec.user,rec.born
        if key not in self.sent:
            self.sent.add(key)
            self.route(rec.site,self.m.router.parent[rec.site],at,rec)

    def send(self, site, t, cost, kind):
        self.count(kind+'_us',t,cost)
        self.m.tx(site,cost,'mgmt')

    def turn(self, site, now, n, width, occupied):
        m, p = self.m, self.plan
        start = now-self.zero
        offset = start % B
        if not self.cars or site not in SITES or offset not in (w.ACCESS,w.ACCESS+5*S):
            return False
        extra = offset != w.ACCESS
        if extra and p.every == 10:
            return False
        assert n==1 and m.guard==GUARD
        step = start//(p.every*S)
        # A compact plan removes two SF8 and two SF7 positions, retaining
        # the surrounding normal contention window and its complete ACK.
        reserved = width
        if p.slots==2:
            reserved = 2*(rf(8,72)+GUARD)+2*(rf(7,72)+GUARD)
        self.count('reserved_us',start,reserved)
        start += width-reserved
        gate = (start//B)*B
        if extra and p.extra_id:
            gate = start
            self.send(site,start,ID,'id')
        # Keep fixed offsets even when the extra hint is disabled.
        cursor = start+ID+GUARD
        cost = rf(p.sf,40)
        response_sf = 8
        if p.sf==9 and p.slots==2:
            # The retained resident ACK turn ends with >=30 ms of guard.
            # No leading hint. Use that space for SF9 in both directions.
            assert not p.extra_id and reserved < width
            cursor, response_sf = start,9
        response = rf(response_sf,24)
        ack = cursor + p.slots*(cost+GUARD)
        assert max(cost,response) <= 400000 and ack+response+GUARD <= start+reserved
        reply = set()
        for j,slot in enumerate(assigned(step,p.slots,p.quota)):
            v = self.pool.get((site,slot))
            if v is None:
                continue
            # Give remote approval its best chance. The first bitmap after
            # the round trip can be sent even if the next proof is lost.
            if p.push and (site,v.u) in self.outstanding:
                pending_epoch,issued = self.outstanding[site,v.u]
                if issued<=start:
                    reply.add((v,pending_epoch))
                    del self.outstanding[site,v.u]
            t = cursor + j*(cost+GUARD)
            epoch = bisect_right(v.times,t)
            if sector(v.origin,epoch)!=site:
                continue
            previous = bisect_right(v.times,gate)
            if previous!=epoch:
                # The last serving grant can book one target-specific proof
                # in this same frame. A wrong prediction gives no shortcut.
                # In forwarding mode the collector is still the authority
                # and its current signed schedule covers all three receivers.
                if (not p.predict or previous+1!=epoch
                        or (not p.uplink_only and v.active.get(previous,t)>gate)
                        or Random(v.base+epoch+3900000).randrange(100)>=p.predict):
                    continue
            if not v.synchronized(gate):
                continue
            if not v.link(gate, 8 if gate==start else 9, 2, m.a.control_loss):
                continue
            grant = self.leases[v.u,site]
            if not permitted(True, not grant.revoked, slot, p.quota, self.pool[site,slot] is v,
                             grant.until,t):
                self.count('expired',t)
                continue
            v.seen.add(epoch)
            born = (t-v.first_fix)//FIX*FIX+v.first_fix
            # A scoped ingress can verify a single reading without changing
            # the downstream binding. It never issues a switch confirmation.
            pending = not p.uplink_only and epoch not in v.active
            if not pending and (born<v.first_fix or v.attempts[born]>=p.copies):
                continue
            assert v.last_tx < t
            v.last_tx = t
            carries = born>=v.first_fix and v.attempts[born]<p.copies
            before = m.stats['client_us']
            m.stats['client_us'] += cost
            self.count('ul_us',t,cost)
            m.decoded = v.link(t,p.sf,3,m.a.access_loss,True)
            m.stats['uplink_loss'] += int(not m.decoded)
            # Access audit needs only the role of the SR site. Vehicles have
            # their own identity space and never enter the resident rosters.
            m.record(m.users[site][0],'scheduled',before,False)
            if carries:
                v.attempts[born] += 1
            if not m.decoded or bisect_right(v.times,t+cost)!=epoch:
                continue
            at = t+cost
            if not grant.accept(site,slot,v.u,t,at,verified=True):
                self.count('rejected',at)
                continue
            valid, ready = v.permit.get(site,(-1,0))
            if valid!=epoch or ready>at:
                if p.local:
                    v.permit[site] = epoch,at
                else:
                    if at-v.asked.get(epoch,-60*S)>=20*S:
                        v.asked[epoch] = at
                        server = m.router.parent[site] if p.nearby else HOME
                        self.route(site,server,at,Record('check',v.u,site,epoch,at))
                    # One quarantined sample per slot. Release only on approval.
                    if carries:
                        v.buffer[site] = Record('fix',v.u,site,epoch,born)
                    continue
            if pending:
                reply.add((v,epoch))
            if carries:
                self.forward_fix(Record('fix',v.u,site,epoch,born),at)
        if reply:
            self.send(site,ack,response,'activation')
            for v,epoch in reply:
                if (bisect_right(v.times,ack+response)==epoch and (not p.push or v.synchronized(gate)) and
                        v.link(ack,response_sf,4,m.a.dl_loss)):
                    v.active[epoch] = ack+response
        return reserved


@dataclass(frozen=True)
class Case:
    plan: str
    speed: int
    seed: int
    load: str = 'drive'
    seats: int = 2
    limit: int = CAP
    spacing: int = 1000
    overlap: int = 100

    def __post_init__(self):
        if not (0 <= self.limit <= CAP and 1 <= self.seats <= 16 and
                self.speed >= 0 and 0 <= self.overlap < self.spacing):
            raise ValueError(self)


class Road(w.Service):
    config = None

    def install(self):
        super().install()
        c = self.config
        self.isolated = c.load=='drive'
        if self.isolated:
            self.traffic.clear()
            self.enrolled.clear()
            self.groups.clear()
            self.replies.clear()
            self.group_offer.clear()
            self.alarms.clear()
            self.urgent_posts.clear()
            self.stop = self.first + old.DRIVE*S//B
            self.router.end = self.stop*B
        self.fleet = Fleet(self,PLANS[c.plan],c.speed,c.spacing,c.overlap,c.seats,c.limit)

    def prepare(self, beat):
        super().prepare(beat)
        self.fleet.refresh(self.tick*B-self.fleet.zero)
        # Leased index and RF center must be consistent across all three
        # windows. With different layouts, every wave uses open contention.
        if self.fleet.plan.slots==2 and self.fleet.cars:
            for site in SITES:
                self.allocated[site] = {}

    def wave(self, i, now, n, width, occupied):
        part = self.fleet.turn(i,now,n,width,occupied)
        if not part:
            return super().wave(i,now,n,width,occupied)
        if part==width:
            return
        saved = self.frame
        j = saved['sr_wave_us'].index(now%B)
        windows = list(saved['reply_windows'])
        win = windows[j]
        assert win.fast>=3 and win.edge>=3
        windows[j] = replace(win,fast=win.fast-2,edge=win.edge-2)
        assert not self.allocated[i]
        self.frame = dict(saved,reply_windows=windows)
        try:
            super().wave(i,now,n,width-part,occupied)
        finally:
            self.frame = saved


CONTROL = 'id_us activation_us ul_us reserved_us fix_records lease_records check_records ready_records expired'.split()
RESIDENT = ('all_planned all_delivered all_verified dm10 proof60 samples landed fresh '
            'alarm180 alarm_n urgent_n urgent_verified regional_heard regional_wanted regional60').split()


def score(m, result, cohort):
    fleet, c = m.fleet, m.config
    lo, hi = fleet.lo, fleet.hi
    offers = [v for v in fleet.offers if cohort=='all' or v.weak]
    cars = [v for v in offers if v.u in fleet.cars]
    out = dict(vars(c), cohort=cohort,seconds=(hi-lo)//S,requested=len(offers),
               admitted=len(cars),denied=len(offers)-len(cars))
    gaps, delays = [], []
    moves = seen = switches = within = fixes = fresh = silent = fast = 0
    for v in cars:
        for epoch,t in enumerate(v.times,1):
            if lo<=t<hi:
                moves += 1
                seen += epoch in v.seen
                done = v.active.get(epoch, fleet.length)
                if done < fleet.length:
                    assert t<=done and bisect_right(v.times,done)==epoch
                    delays.append(done-t)
                    switches += 1
                    within += done-t<=fleet.overlap
        received = []
        for born in range(v.first_fix,fleet.length,FIX):
            if not lo<=born<hi:
                continue
            fixes += 1
            at = fleet.landed.get((v.u,born))
            if at is None:
                continue
            assert at>=born
            fast += at-born<=10*S
            fresh += at-born<=60*S
            if at<hi:
                received.append((at,born))
        silent += not received
        gaps.append(old.longest_pause(lo,hi,received))
    assert within<=switches<=seen<=moves and fast<=fresh<=fixes
    assert not fleet.stats['rejected']
    out.update(moves=moves,seen=seen,switches=switches,overlap_ok=within,
               switch5=sum(x<=5*S for x in delays),switch10=sum(x<=10*S for x in delays),
               switch95_us=old.p95(delays),fixes=fixes,fix10=fast,fix60=fresh,silent=silent,
               gap95_us=old.p95(gaps),gap_max_us=max(gaps,default=0))
    if cohort=='all':
        out.update({k:fleet.stats[k] for k in CONTROL})
        out.update(peak_us=m.peak,link_us=m.router.c['up_us']+m.router.c['hub_us'])
        out.update({k:result.get('counts',{}).get(k,0) for k in RESIDENT})
        out.update({k:result.get(k,'') for k in ('trace','groups_trace','samples_trace','priority_trace')})
        out['fleet_trace'] = w.signature(fleet.traces)
    return out


def run(c):
    measure = w.metrics
    level = 'half' if c.load=='drive' else c.load
    if PLANS[c.plan].slots:
        population(c.seed,c.seats)

    def metrics(m):
        result = {} if m.isolated else measure(m)
        assert m.peak<=1800*S
        return dict(rows=[score(m,result,g) for g in ('all','weak')])

    with (patch.object(w,'Service',Road), patch.object(Road,'config',c),
          patch.object(w,'metrics',metrics), patch.object(w,'Ledger',RoadLedger),
          patch.dict(w.LOAD,{level:level}), patch.object(w.shared,'GroupCustody',Swift),
          policy('idle')):
        row = w.trial((level,'5','ring',c.seed))
    assert row['boards']==28
    return row['rows']



def public_trial(speed, seed, period, spacing=1000, overlap=100):
    """Cold scan only. A received site ID never grants access or timing."""
    assert speed>0 and period in (200,40,10,5)
    length = old.DRIVE*S
    blocks = (length+period*S-1)//(period*S)
    schedules = defaultdict(list)
    for base in range(8,24,4):
        draw = Random(seed+base*100000)
        noise = Random(seed+base*300000)
        for frame in range(blocks):
            # Existing one random transmission per ten public opportunities
            # or an ideal interference-free target with an exclusive phase.
            picks = [draw.randrange(10) for _ in range(4)] if period==200 else [0]*4
            for i,pos in enumerate(picks):
                common = noise.random()
                if common<.05 or (period==200 and picks.count(pos)!=1):
                    continue
                at = (frame*period+pos*20)*S + LAUNCH%(period*S)
                if at+AIR<=length:
                    schedules[base+i].append(at)
    counts = Counter()
    for u,origin,rank,phase,*_ in population(seed,2):
        times = visits(phase*spacing//1000,speed,length,spacing)
        for epoch,begin in enumerate(times,1):
            counts['moves'] += 1
            end = times[epoch] if epoch<len(times) else length
            events = schedules[sector(origin,epoch)]
            first = bisect_right(events,begin+SWITCH-1)
            for j in range(first,len(events)):
                done = events[j]+AIR
                if done>=end:
                    break
                if Random(seed*1000000000+u*100000+events[j]//S).random()>=.10:
                    counts['heard'] += 1
                    counts['within10'] += done-begin<=10*S
                    counts['in_overlap'] += (done-begin)*speed<=overlap*3600000
                    break
    return dict(seed=seed,speed=speed,period=period,spacing=spacing,overlap=overlap,
                rf_us_h=AIR*3600//period,held_us_h=(CLOSE-OPEN)*3600//period*(2 if period==200 else 1),
                **{k:counts[k] for k in ('moves','heard','within10','in_overlap')})


def write_csv(path,rows):
    with path.open('x',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)



def study_cases():
    mixed = ('resident','prepared2','edge3x','prepared')
    for seed in SEEDS:
        for level in ('quarter','half','ten'):
            for plan in mixed+(('local5',) if level=='half' else ()):
                yield Case(plan,130,seed,level)
        for speed in (60,130):
            for plan in PLANS:
                if plan!='resident' and not PLANS[plan].uplink_only:
                    yield Case(plan,speed,seed)
            for plan in ('prepared','prepared2','edge3x','local5'):
                for distance in (300,500):
                    yield Case(plan,speed,seed,overlap=distance)
                yield Case(plan,speed,seed+1100)
        for plan in ('prepared','prepared2','edge3x'):
            yield Case(plan,130,seed,seats=4)


def check_pairs(rows, cases):
    """Verify every denominator and input signature before writing the study."""
    resident, vehicle = {}, {}
    assert len(rows)==2*len(cases)
    for case,r,weak in zip(cases,rows[::2],rows[1::2],strict=True):
        for row,cohort in ((r,'all'),(weak,'weak')):
            assert all(str(row[k])==str(n) for k,n in vars(case).items())
            assert row['cohort']==cohort
            assert int(row['admitted'])+int(row['denied'])==int(row['requested'])
            assert int(row['fixes'])==int(row['admitted'])*int(row['seconds'])//30
            for keys in ('switch5 switch10 switches seen moves','overlap_ok switches',
                         'fix10 fix60 fixes','silent admitted'):
                seq = [int(row[k]) for k in keys.split()]
                assert sorted(seq)==seq and 0<=seq[0]
                assert all(int(weak[k])<=int(r[k]) for k in keys.split())
        key = case.load,case.seed
        fields = ('trace groups_trace samples_trace priority_trace all_planned samples '
                  'alarm_n regional_wanted urgent_n').split()
        state = tuple(r[k] for k in fields)
        assert resident.setdefault(key,state)==state
        assert int(r['all_verified'])<=int(r['all_delivered'])<=int(r['all_planned'])
        assert int(r['peak_us'])<=1800*S
        if case.plan!='resident':
            key += case.speed,case.seats,case.spacing
            assert vehicle.setdefault(key,r['fleet_trace'])==r['fleet_trace']
            limit = min(case.limit, PLANS[case.plan].quota, case.seats*3)
            assert int(r['admitted'])==4*limit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plans', nargs='+', choices=PLANS, default=['home5','hub5','local10','local5'])
    parser.add_argument('--speeds', nargs='+', type=int, default=[60,130])
    parser.add_argument('--seeds', nargs='+', type=int, default=SEEDS)
    parser.add_argument('--seats',type=int,default=2)
    parser.add_argument('--limit',type=int,default=CAP)
    parser.add_argument('--spacing',type=int,default=1000)
    parser.add_argument('--overlap',type=int,default=100)
    parser.add_argument('--load',choices=('drive','quarter','half','ten'),default='drive')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--out',type=Path,required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--study',action='store_true',help='Fixed report matrix, overrides sweep parameters')
    mode.add_argument('--public',action='store_true',help='Separate cold scan, two vehicles per site')
    args = parser.parse_args()
    if args.public:
        if args.seats!=2 or 0 in args.speeds or args.load!='drive':
            parser.error('Public scan requires moving pairs and no mixed traffic')
        return write_csv(args.out,[public_trial(v,s,p,args.spacing,args.overlap)
                                   for s,v,p in product(args.seeds,args.speeds,(200,40,10,5))])
    cases = list(study_cases()) if args.study else [Case(plan,speed,seed,args.load,args.seats,args.limit,args.spacing,args.overlap)
             for seed,speed,plan in product(args.seeds,args.speeds,args.plans)
             if plan!='resident' or speed==args.speeds[0]]
    rows = []
    with Pool(args.workers) as pool:
        for case,pair in zip(cases,pool.imap(run,cases),strict=True):
            r = pair[0]
            rows.extend(pair)
            print(case, r['fix60'], r['switches'], r['all_verified'], flush=True)
    check_pairs(rows,cases)
    write_csv(args.out,rows)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    main()
