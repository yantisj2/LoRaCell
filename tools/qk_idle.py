#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline QK receiver-window budgets, quiet reporting and cold private paging."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import heapq
import random
import sys

import qk_slots as s
from qk_slots import b, conv

LICENSE = 'CC BY 4.0, Jonathan Yantis'
CYCLES = (1,3,6,18,90)


@lru_cache(None)
def shapes():
    return [s.build(s.PLANS['focused'],n) for n in range(18)]


def page_bytes(role):
    return {'SR':248,'MR':192,'LR':144}[role]


def windows(role,grants,timing,pages=0,down=0):
    # Budget entire bounded RX windows. The 450 ms sensitivity covers the
    # full +/-200 ms QK displacement and 50 ms launch range at every check.
    # No turnaround, radio ramp, clock uncertainty or decode energy included.
    qk = sum(b.q.QK[t%18] for t in timing)
    grant = sum(shapes()[t%18][1]['grant_budget_us'][role] for t in grants)
    page = pages*b.q.rf(b.PHY[role].control,page_bytes(role))
    sf = shapes()[0][1]['down_sf'][role]
    traffic = down*b.q.rf(sf,108 if role=='SR' else 64)
    total = qk+grant+page+traffic
    return Counter(qk_n=len(timing),grants_n=len(grants),pages_n=pages,down_n=down,
                   qk_us=qk,grant_us=grant,page_us=page,down_us=traffic,rx_us=total,
                   rx_search_us=total+450000*len(timing))


def row(role,mode,c,hours):
    out = dict(role=role,mode=mode,client_hours=hours)
    for key in ('qk','grants','pages','down','tx'):
        out[key+'_per_h'] = round(c[key+'_n']/hours,4)
    for key in ('qk','grant','page','down','rx','rx_search','tx'):
        out[key+'_s_h'] = round(c[key+'_us']/hours/b.SECOND,5)
    out['license'] = LICENSE
    return out


def budgets():
    for role in b.ROLES:
        all_beats = range(360)
        # Management displaces one SR downlink on each of beats 0 and 9.
        n = 6*360-40 if role=='SR' else 3*360
        for label,count in [('scan',n),('grants',0)]:
            yield row(role,label,windows(role,all_beats,all_beats,down=count),1)
        for interval in CYCLES:
            c = Counter()
            for phase in range(interval):
                turns = range(phase,360,interval)
                c.update(windows(role,turns,turns))
            yield row(role,'page'+str(10*interval),c,interval)
        yield row(role,'sleep',Counter(),1)


class Sensor(s.Slots):
    """All users are stationary sensor-only clients. No group or private traffic."""
    def monitor(self):
        self.traffic.clear()
        self.storm.clear()
        self.needed = defaultdict(set)
        self.sent = defaultdict(set)
        self.rf_time = Counter()
        return self

    def hears(self,u):
        # Count the necessary attempt even if the grant or QK is missed.
        # Control.prepare's all-weak link draws are latent channel samples.
        if self.records[u]:
            self.needed[u].add(self.tick)
        return super().hears(u)

    def upload(self,u,*args,**kwargs):
        before = self.stats['client_us']
        super().upload(u,*args,**kwargs)
        duration = self.stats['client_us']-before
        if duration:
            assert self.tick not in self.sent[u] and self.tick in self.needed[u]
            self.sent[u].add(self.tick)
            self.rf_time[u] += duration

    def report(self):
        assert sum(self.rf_time.values())==self.stats['client_us']
        out = defaultdict(Counter)
        for u in range(self.n):
            role = self.cells[self.home[u]]['role']
            # Three observations leading into a timed attempt, including its
            # own beat. Charge next-beat link feedback and the next epoch's
            # durable page, once per epoch with at least one transmission.
            qk = {t-back for t in self.needed[u] for back in range(3)}
            grants = self.needed[u] | {t+1 for t in self.sent[u]}
            pages = len({t//18+1 for t in self.sent[u]})
            c = windows(role,grants,qk,pages)
            c.update(hours=self.a.hours,tx_n=len(self.sent[u]),tx_us=self.rf_time[u])
            for group in (role,'weak' if self.radio.tier[u]=='weak' else 'other','all'):
                out[group].update(c)
        return out


def sensor(seed,mode,burst):
    sim = conv.scenario('dense' if mode=='dense' else 'hot','double',seed,simulation=Sensor)
    sim.setup('focused',burst).monitor()
    sim.run().summary()
    assert sim.stats['samples']==sim.n*sim.a.hours*(20 if mode=='dense' else 4)
    return sim.report()


def reports(seeds,burst):
    for mode in ('quiet','dense'):
        stats = defaultdict(Counter)
        for seed in seeds:
            for k,c in sensor(seed,mode,burst).items():
                stats[k].update(c)
        for k,c in stats.items():
            yield row(k,mode, c,c['hours'])


def write(rows):
    writer = None
    for r in rows:
        if writer is None:
            writer = csv.DictWriter(sys.stdout,fieldnames=list(r))
            writer.writeheader()
        writer.writerow(r)
        sys.stdout.flush()


def selection_capacity(role):
    # Four repeatable SR assignments, retaining one open slot in each class.
    # MR and LR have 0..3 selectors per beat, so four counts fit in one byte.
    leases = s.LAYOUT.slots-2 if role=='SR' else 1
    counts = 2 if role=='SR' else 1
    history = 4*(12 if role=='SR' else 3)
    size = 64+16+16+leases+counts+history+1
    assert b.PHY[role].seats<=128
    assert size<=s.ctl.compact_bytes(role,[history//4]*4)
    sf = shapes()[0][1]['grant_sf'][role]
    assert b.q.rf(sf,s.ctl.FULL[role]+1)==b.q.rf(sf,s.ctl.FULL[role])
    return size


def rendezvous(first,offset,interval):
    return first+(offset-first)%interval


def offsets(sim,interval,rng,balanced):
    if not balanced:
        return [rng.randrange(90)%interval for _ in sim.home]
    out = [None]*sim.n
    for users in sim.users:
        order = list(users)
        rng.shuffle(order)
        phase = rng.randrange(90)
        for j,u in enumerate(order):
            out[u] = (phase+j)%interval
    return out


def cold(seed,interval,burst,balanced=True):
    """One independent private offer per client. No competing active traffic."""
    sim = conv.scenario('hot','double',seed)
    radio = sim.radio
    rng = random.Random(seed+47201)
    # Shared offers, appointment phases and coupled innovations across cycles.
    births = [rng.randrange(3*360*b.BEAT) for _ in sim.home]
    offset = offsets(sim,interval,rng,balanced)
    noise = [random.Random(seed*10000+u+1517) for u in range(sim.n)]
    state = list(radio.shadow)
    previous = [None]*sim.n
    first_heard = {}
    jobs = []
    result = defaultdict(Counter)
    for u,born in enumerate(births):
        for g in ('all',sim.cells[sim.home[u]]['role'],radio.tier[u]):
            result[g]['offers'] += 1
        first = rendezvous((born+b.BEAT-1)//b.BEAT,offset[u],interval)
        heapq.heappush(jobs,(first,born,u,0))
    times = defaultdict(list)
    taken = set()
    while jobs:
        tick,born,u,copy = heapq.heappop(jobs)
        i = sim.home[u]
        role = sim.cells[i]['role']
        groups = ['all',role,radio.tier[u]]
        if tick*b.BEAT>=born+360*b.BEAT:
            for g in groups:
                result[g]['never_sent'] += copy==0
                result[g]['unfinished'] += 1
            continue
        if (tick,i) in taken:
            heapq.heappush(jobs,(tick+interval,born,u,copy))
            for g in groups:
                result[g]['deferrals'] += 1
            continue
        taken.add((tick,i))
        events,f = shapes()[tick%18]
        at = next(a for k,r,a,n,w in events if k=='D' and r==role)
        dl_sf = f['down_sf'][role]
        t = tick*b.BEAT+at+b.q.rf(dl_sf,64)
        # Sample the original slow-fade law directly over elapsed intervals.
        # All trials see paired per-attempt noise even if the grant is lost.
        draw = noise[u]
        if previous[u] is not None:
            decay = .65**((tick-previous[u])/18)
            state[u] = state[u]*decay+(1-decay**2)**.5*draw.gauss(0,4)
        previous[u] = tick
        def heard(sf,residual):
            gain = state[u]+draw.gauss(0,4)-(12 if draw.randrange(32)==0 else 0)
            return draw.random()>=residual and radio.power[u]+gain>=b.q.THRESH[sf]
        decoded = heard(f['grant_sf'][role],sim.a.control_loss)
        if radio.tier[u]=='weak' and tick>=90 and (tick-90)%180<burst:
            decoded = False
        payload = heard(dl_sf,sim.a.dl_loss)
        ok = decoded and payload and t<born+360*b.BEAT
        for g in groups:
            c = result[g]
            c['copies'] += 1
            c['opens'] += decoded
            c['first'] += ok and copy==0
            if ok and u not in first_heard:
                times[g].append(t-born)
        if ok:
            first_heard[u] = True
        # Send all three, independent of reception. Space the last by at
        # least 70 s from the first. Reuse the same phase, never free-run.
        if copy<2:
            minimum = 1 if copy==0 else max(1,7-interval)
            nxt = rendezvous(tick+minimum,offset[u],interval)
            heapq.heappush(jobs,(nxt,born,u,copy+1))
    assert result['all']['offers']==sim.n
    return result,times


def paging(seeds,burst,balanced=True):
    for r in b.ROLES:
        selection_capacity(r)
    for n in CYCLES:
        counts = defaultdict(Counter)
        lat = defaultdict(list)
        for seed in seeds:
            c,v = cold(seed,n,burst,balanced)
            for k,data in c.items():
                counts[k].update(data)
                lat[k].extend(v[k])
        for group,c in sorted(counts.items()):
            m = b.metric(lat[group],c['offers'])
            yield dict(interval_s=n*10,group=group,burst=burst,populations=len(seeds),
                       balanced=balanced,copies=c['copies'],opens=c['opens'],deferrals=c['deferrals'],
                       never_sent=c['never_sent'],unfinished=c['unfinished'],
                       first_pct=b.pct(c['first'],c['offers']),**m,license=LICENSE)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('study',choices=('windows','sensors','paging'))
    p.add_argument('--seeds',nargs='+',type=int,default=s.SEEDS)
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    p.add_argument('--random-phase',action='store_true',help='use random instead of balanced paging offsets')
    a = p.parse_args()
    if len(set(a.seeds))!=len(a.seeds):
        p.error('use distinct seeds')
    write(budgets() if a.study=='windows' else
          (reports(a.seeds,a.burst) if a.study=='sensors' else paging(a.seeds,a.burst,not a.random_phase)))
