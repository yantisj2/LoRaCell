#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Compare 30 ms QK data layouts, with physically staged dual-radio extensions."""
import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, replace
import json
from math import ceil
from pathlib import Path
import random
import sys

import qk_airplan as ap
import qk_beats as b
import qk_spend as sweep

FAST_BPS = 8000  # effective application bytes per second, 28 ms per 224 B handoff


@dataclass(frozen=True)
class Layout:
    waves: int
    fast: int
    edge: int
    edge_sf: int = 8
    down_sf: int = 8
    watch: float = 0.
    copies: bool = False
    adaptive: bool = False
    pipeline: bool = False
    replay: bool = False
    spaced: bool = False
    quick: bool = False
    listen_grant: bool = False
    catchup: tuple = ()
    compact: bool = False
    early_relay: bool = False
    double: bool = False

    @property
    def slots(self):
        return self.fast+self.edge

    @property
    def lengths(self):
        return ((b.q.rf(self.edge_sf,152 if self.edge_sf==8 and not self.compact else 112)+30000,)*self.edge+
                (b.q.rf(7,112)+30000,)*self.fast)


THREE = Layout(3,4,3)
LONG = Layout(3,3,2,9,9)
ACTIVE = replace(THREE,adaptive=True,pipeline=True,copies=True,replay=True)
RESCUE = replace(ACTIVE,spaced=True,quick=True)
GRANT = replace(RESCUE,listen_grant=True)
CATCH = replace(GRANT,fast=3,catchup=b.ROLES,compact=True)
CASES = {
    'reference':None,
    'one':Layout(1,12,9),
    'two':Layout(2,7,4),
    'three':THREE,
    'long':LONG,
    'listen':replace(THREE,watch=.75),
    'repeat':replace(THREE,copies=True),
    'combined':replace(THREE,watch=.75,copies=True),
    'long-combined':replace(LONG,watch=.75,copies=True),
    'open':replace(THREE,adaptive=True),
    'fresh':replace(ACTIVE,replay=False),
    'active':ACTIVE,
    'watch':replace(ACTIVE,watch=.75),
    'pair':replace(ACTIVE,waves=2,fast=7,edge=4,watch=.75),
    'spaced':replace(ACTIVE,spaced=True),
    'quick':replace(ACTIVE,quick=True),
    'rescue':RESCUE,
    'rescue-watch':replace(RESCUE,watch=.75),
    'grant':GRANT,
    'grant-fast':replace(GRANT,spaced=False),
    'catch':CATCH,
    'outer':replace(GRANT,edge=2,catchup=('MR','LR')),
    'catch-strict':replace(CATCH,listen_grant=False),
    'forward':replace(GRANT,early_relay=True),
    'forward-catch':replace(CATCH,early_relay=True),
    'double':replace(GRANT,early_relay=True,fast=3,compact=True,double=True),
}
REFERENCE = replace(ap.PLANS['shield60'],guard_ms=30,sr_open_and_leased=24,sr_protected=8)


def timeline(layout,rate=FAST_BPS):
    if not layout:
        return ap.frame(REFERENCE,b.ROW,rate)
    # Extract packet widths from the reference, then validate BLE staging
    # at the requested goodput on the actual rearranged event times below.
    events,frame = ap.frame(REFERENCE,b.ROW,400)
    # Preserve the exact legacy grant, sensor, management and relay sizes.
    # Replace the SR access and all six SR DLs. Align MR DL to its SF9 fallback.
    t = frame['start_us']
    out = []
    parcels = {}
    down = dict(SR=layout.down_sf,MR=9,LR=10)
    fallbacks = Counter()
    upstream = 0
    def add(kind,role,n,width):
        nonlocal t
        if kind=='W':
            assert width==sum(layout.lengths) and n==1
        elif not 30000<width<=430000:
            raise ValueError('invalid slot width')
        out.append((kind,role,t,n,width))
        t += width*n
    def wave():
        add('W','SR',1,sum(layout.lengths))
        add('D','SR',6//layout.waves,b.q.rf(layout.down_sf,108)+30000)
    wave()
    for kind,role,at,n,width in events:
        if kind=='F':
            fallbacks[role] += 1
        if role=='SR' and (kind in ('U','D') or kind=='F' and fallbacks[role]==2):
            continue
        if kind=='D':
            width = b.q.rf(down[role],64)+30000
        if kind=='R':
            if role=='<LR' and layout.waves==3:
                wave()
                for r in layout.catchup:
                    add('S',r,1,b.q.rf(b.PHY[r].fallback,88)+30000)
            if role=='<SR' and layout.waves==2:
                wave()
            if role=='SR>':
                upstream += 1
                if upstream==2 and layout.waves==3:
                    wave()
            parcels[t] = frame['parcel_bytes'][at]
        add(kind,role,n,width)
        if layout.double and upstream==1:
            # A second downstream pair trades three fast positions and
            # third-post packing for a second delivery path each beat.
            if kind=='D' and role=='LR' and fallbacks['LR']==0:
                parcels[t] = 216
                add('R','<LR',1,b.q.rf(9,216)+30000)
            if kind=='P' and role=='SR':
                parcels[t] = 216
                add('R','<SR',1,b.q.rf(7,216)+30000)
    if t>9700000 or max(layout.lengths)>430000:
        raise ValueError(f'frame ends at {t} us or packet exceeds dwell')
    if layout.early_relay:
        # Move the second pair of upstream turns ahead of the downstream
        # trunk. The SR fallback provides time to stage at LR, the second
        # MR downlink leaves time for IP between cores. Preserve all widths.
        def position(k,r,last=False):
            indices = [i for i,e in enumerate(out) if e[:2]==(k,r)]
            return indices[-1 if last else 0]
        move = [position('R','SR>',True),position('F','SR'),
                position('R','LR>',True),position('D','MR',True)]
        order = []
        for i in range(len(out)):
            if i==position('R','<LR',True):
                order.extend(move)
            if i not in move:
                order.append(i)
        assert sorted(order)==list(range(len(out)))
        old = out
        out = []
        t = frame['start_us']
        original_parcels,parcels = parcels,{}
        for j in order:
            k,r,at,n,w = old[j]
            if k=='R':
                parcels[t] = original_parcels[at]
            add(k,r,n,w)
    assert sum(n for k,r,_,n,_ in out if k=='D' and r=='SR')==6
    assert sum(n for k,_,_,n,_ in out if k=='W')==layout.waves
    stage = ceil(224*b.SECOND/rate)
    slack = {}
    for role in ('SR','LR'):
        # On each extension reserve BLE staging next to the associated LoRa
        # slot. Count the entire combined interval, including across wrap.
        turns = [(at-stage,at+w) if r.endswith('>') else (at,at+w+stage)
                 for k,r,at,n,w in out if k=='R' and r.strip('<>')==role]
        assert len(turns)==3+int(layout.double)
        turns.append((turns[0][0]+b.BEAT,turns[0][1]+b.BEAT))
        slack[role] = min(y[0]-x[1] for x,y in zip(turns,turns[1:]))
        if slack[role]<0 or turns[0][0]<0:
            raise ValueError('overlapping BLE staging')
    if layout.double:
        frame['tx_slots'] = {'SR':8,'MR':5,'LR':7}
    frame.update(down_sf=down,close_us=t,min_channel_gap_us=19800000-t,
                 ble_slack_us=slack,parcel_bytes=parcels,
                 sr_wave_us=[p for k,r,p,n,w in out if k=='W'])
    return out,frame


def ceiling_us(layout,role):
    if layout is None:
        return sweep.ceiling_us('shield60',role)
    # A rolling hour may touch 361 beats, 21 pages and 21 admissions.
    # Charge the two radios together. Ignore displaced DLs for a loose bound.
    i = b.ROLES.index(role)
    grant = b.q.rf(REFERENCE.grants[i],160 if role=='SR' else 128)
    down = b.q.rf((layout.down_sf,9,10)[i],108 if role=='SR' else 64)
    relay = (2*b.q.rf(7,216),b.q.rf(9,216),2*b.q.rf(9,216)+b.q.rf(7,216))[i]
    if layout.double:
        relay += (0,b.q.rf(9,216),b.q.rf(7,216))[i]
    control = b.PHY[role].control
    extras = b.q.rf(control,(248,192,144)[i])+b.q.rf(control,240)
    return 361*(grant+down*(6 if role=='SR' else 3)+relay)+21*extras


def uplink_center(site,tick,window,position):
    # A lease keeps its position. Rotate its index between serialized windows.
    # The existing nine non-QK centers all exclude the two adjacent beats.
    return b.profiles.fixture_schedule(site).slots(tick)[1+(window+position)%9]


class Conversation(b.Simulation):
    def data_frame(self):
        return timeline(self.layout,self.a.ble_Bps)

    def __init__(self,a,layout):
        self.layout = layout
        super().__init__(a)
        self.listen_rng = random.Random(a.seed+60701)
        self.monitored = {}
        self.venue_local = []
        self.held = defaultdict(list)
        self.replays = {}

    def prepare(self,beat):
        # Resolve all outstanding leased slots together at the next beat.
        # A later window may send a new batch without knowing the earlier outcome.
        for u,batches in self.held.items():
            missed = [p for posts,ok in batches if not ok for p in posts]
            if missed:
                self.source[u].extendleft(reversed(missed))
                self.pending[self.home[u]].add(u)
                self.fail[u] = min(3,self.fail[u]+1)
                self.retry[u] = self.tick+self.contend.randrange(2**self.fail[u])
            else:
                self.fail[u] = 0
        self.held.clear()
        self.replays.clear()
        super().prepare(beat)
        self.monitored.clear()
        self.tried = set()
        self.used_centers = defaultdict(set)
        self.allocated = {}
        self.defer = {}
        if self.layout:
            for i in self.sites['SR']:
                # Last fallback DL now appears in the explicit six D positions.
                self.site_q[i] += 1
                # Only earlier decoded demand can reserve a position. Repeat
                # the same short lease map in each window, no mid-beat grants.
                active = [u for u,end in self.talk[i].items() if end>=self.tick]
                active.sort(key=lambda u:(-self.last[u],u))
                plan = self.layout
                # A large recent set of distinct successful senders indicates
                # a crowd. Make every position open for the next beat.
                if plan.adaptive and sum(self.tick-self.last[u]<=4 for u in self.users[i])>6:
                    self.stats['open_beats'] += 1
                    self.allocated[i] = {}
                    continue
                edge = list(range(plan.edge-1))
                fast = list(range(plan.edge,plan.slots-1))
                assigned = {}
                for u in active:
                    if len(assigned)==6:
                        break
                    pool = edge if self.radio.estimate[u]<6 else fast
                    if pool:
                        assigned[u] = pool.pop(0)
                if plan.adaptive:
                    for u in active:
                        if u not in assigned and edge and len(assigned)<6:
                            assigned[u] = edge.pop(0)
                self.allocated[i] = assigned

    def leased_batch(self,u,now,length,sf):
        # No oracle. Send fresh sealed posts first. An otherwise empty leased
        # position can repeat the prior batch once even if it already arrived.
        fifo = self.source[u]
        if fifo and fifo[0].born<=now:
            posts = []
            cap = 3 if sf==8 and not self.layout.compact else 2
            while fifo and fifo[0].born<=now and len(posts)<cap:
                posts.append(fifo.popleft())
            batch = [posts,False]
            self.held[u].append(batch)
            if self.layout.replay:
                self.replays[u] = batch
        else:
            batch = self.replays.pop(u)
            self.stats['blind_uplink'] += 1
        posts,accepted = batch
        us = b.q.rf(sf,24+40*len(posts))
        assert us+self.guard<=length
        self.stats['client_us'] += us
        if self.airlog:
            self.airlog.uplink(u,sf,us,posts,[],False,duplicate=u not in self.replays and self.layout.replay)
        self.stats['express'] += 1
        if not self.ul_ok(u,sf):
            self.stats['uplink_loss'] += 1
        elif not accepted:
            batch[1] = True
            self.accept_posts(u,posts,True,now,length)

    def gaps(self):
        super().gaps()
        self.second = {}
        row = b.ROWS.get((self.tick-9)%18)
        if not self.layout or not self.layout.catchup or row is None:
            return
        # The least-margin seat of the row nine beats ago has the only
        # claim. A client with chat or feedback always uses normal service.
        for role in self.layout.catchup:
            for i in self.sites[role]:
                u = self.users[i][row*b.PRIMARY[role]]
                if self.tick>=self.first+9 and self.records[u] and u not in self.pending[i]:
                    assert u not in self.primary and u not in self.fallback
                    self.second[i] = u

    def catchup(self,i,now,width):
        if i in self.second:
            u = self.second[i]
            assert not self.source[u] and u not in self.tried
            if self.hears(u):
                self.stats['catchup_tx'] += 1
                before = len(self.records[u])
                self.upload(u,now,width,primary=True,express_sf=b.PHY[self.cells[i]['role']].fallback)
                self.stats['catchup_collected'] += before-len(self.records[u])

    def open_position(self,plan,u,assigned,index,open_slots):
        if plan.adaptive and not assigned and not index:
            self.defer[u] = self.contend.randrange(plan.waves)
        if index<self.defer.get(u,0):
            return None
        weak = self.radio.estimate[u]<6 or self.fail[u]>=2
        return self.contend.choice([j for j in open_slots if (j<plan.edge)==weak])

    def wave_blocked(self,u):
        return u in self.primary or u in self.fallback

    def wave(self,i,now,n,width,occupied):
        plan = self.layout
        assigned = self.allocated[i]
        open_slots = [j for j in range(plan.slots) if j not in assigned.values()]
        claims = defaultdict(list)
        index = self.frame['sr_wave_us'].index(now%b.BEAT)
        for u in sorted(self.pending[i].union(assigned) if plan.pipeline else self.pending[i]):
            if u in self.tried or self.wave_blocked(u):
                continue
            if not self.clean(u) and u not in self.replays:
                continue
            # A client can only use local data already ready at window start.
            if not (u in self.replays or (self.source[u] and self.source[u][0].born<=now) or
                    any(d.post.topic not in b.TOPICS for d in self.request[i].get(u,()))):
                continue
            if not self.hears(u):
                continue
            if u in assigned:
                slot = assigned[u]
            elif self.retry[u]<=self.tick:
                slot = self.open_position(plan,u,assigned,index,open_slots)
                if slot is None:
                    continue
            else:
                continue
            if not (plan.pipeline and u in assigned and (u in self.replays or
                    self.source[u] and self.source[u][0].born<=now)):
                self.tried.add(u)
            claims[slot].append(u)
        for j,length in enumerate(plan.lengths):
            users = claims[j]
            if users and j in open_slots:
                occupied[i] += 1
            for u in users:
                center = uplink_center(i,self.tick,index,j)
                assert center not in self.used_centers[u]
                self.used_centers[u].add(center)
                self.stats['wave_attempts'] += 1
                sf = plan.edge_sf if j<plan.edge else 7
                if u not in self.tried:
                    assert len(users)==1 and u in assigned
                    self.leased_batch(u,now,length,sf)
                else:
                    self.upload(u,now,length,leased=u in assigned,collision=len(users)>1,express_sf=sf)
            now += length

    def receive_down(self,d,pri,t,center,sf,bad,outcomes):
        p = d.post
        first = p.topic=='local' and not p.heard
        super().receive_down(d,pri,t,center,sf,bad,outcomes)
        if first and p.heard and self.venue_offer(p):
            self.venue_local.append(t-p.born)

    def receives(self,u):
        if self.hears(u):
            return True
        # Receive only, with an unchanged authenticated cell and plan. Never
        # grant TX, create a NACK or refresh a lease on a passive observation.
        if not self.layout:
            return False
        if self.layout.listen_grant:
            if self.radio.no_timing[u]!=self.tick:
                return False  # This client already attempted the current grant.
            if u not in self.monitored:
                role = self.cells[self.home[u]]['role']
                sf = self.frame['grant_sf'][role]
                self.stats['passive_grant_trials'] += 1
                self.monitored[u] = (self.radio.pass_rf(u,sf,False) and
                                     self.listen_rng.random()>=self.a.control_loss)
                self.stats['passive_grant_ok'] += self.monitored[u]
            return self.monitored[u]
        if not self.layout.watch:
            return False
        if u not in self.monitored:
            self.monitored[u] = self.listen_rng.random()<self.layout.watch
        return self.monitored[u]

    def extra_copy(self,d):
        if not self.layout or not self.layout.copies:
            return False
        p = d.post
        sr = self.cells[d.site]['role']=='SR'
        if p.topic=='regional' and self.layout.spaced and not sr and d.copies==2:
            self.enqueue_dl(d,(self.tick+12)*b.BEAT,1)
            self.stats['spaced_regional'] += 1
            return True
        if p.topic not in ('local','routed'):
            return False
        marginal = self.radio.estimate[p.targets[d.site][0]]<6
        if d.copies==1 and self.layout.quick and sr and self.allocated[d.site]:
            due = d.last+1
        elif d.copies==1 and marginal:
            due = (self.tick+1)*b.BEAT
        elif d.copies==2 and self.layout.spaced and not sr and marginal:
            due = (self.tick+12)*b.BEAT
        else:
            return False
        # No feedback oracle. Even a successful first delivery gets the copy.
        self.enqueue_dl(d,due,1)
        self.stats['blind_private'] += 1
        return True


def scenario(workload,label,seed,storm=0.,rate=FAST_BPS,*,simulation=Conversation):
    cfg = sweep.settings('wide' if workload=='wide' else 'hot','shield60',seed)
    cfg.guard_case = [30,24,8]
    cfg.storm_db = storm
    cfg.ble_Bps = rate
    if workload=='dense':
        cfg.sensors = 'full'
    layout = CASES[label]
    if layout:
        # No use of loaned SR primaries in the windowed layouts.
        cfg.borrow = False
        cfg.elastic = 'off'
    cfg.conversation = label
    sim = simulation(cfg,layout)
    if workload=='cross':
        # Same private posting times and four originating seats, all addressed
        # to four admitted listeners in a distant SR cell across the IP core.
        dest = sim.sites['SR'][-1]
        remote = random.Random(seed+40580).sample(sim.users[dest],4)
        mapping = dict(zip(sim.net.seats[sim.net.tracker.venue][:4],remote))
        for batch in sim.traffic.values():
            for post in batch:
                if sim.venue_offer(post):
                    assert sim.home[post.sender]!=dest
                    original = next(iter(post.targets.values()))[0]
                    post.targets = {dest:(mapping[original],)}
                    post.topic = 'routed'
    return sim


def measure(sim):
    sim.run().summary()
    r = b.result([sim])
    info = r['counts']
    for role,peak in r['role_peak_s'].items():
        assert peak*b.SECOND<=ceiling_us(sim.layout,role)+1<=1800*b.SECOND
    stats = Counter()
    for p in sim.posts:
        if sim.venue_offer(p) and p.topic=='local':
            stats['local_offers'] += 1
        if p.topic not in ('regional','routed','local'):
            continue
        for site,members in p.targets.items():
            for u in members:
                if u==p.sender or sim.radio.tier[u]!='weak':
                    continue
                key = 'group' if p.topic=='regional' else 'private'
                stats[key+'_wanted'] += 1
                if u not in p.heard:
                    stats[key+('_listener' if site in p.arrived else '_before_cell')] += 1
    for key,item in [('group',r['coverage']['tiers']['weak']['regional']),
                     ('private',r['metrics']['weak_private'])]:
        assert stats[key+'_wanted']==item['wanted']
        assert stats[key+'_before_cell']+stats[key+'_listener']==item['wanted']-item['delivered']
    r['venue_us'] = sim.lat['venue_pair']
    r['local_us'] = sim.venue_local
    r['misses'] = dict(stats)
    assert r['metrics']['venue_pair']['wanted']==info['venue_pair_wanted']
    r['license'] = 'CC BY 4.0, Jonathan Yantis'
    return r


def combine(workload,label,results):
    cfg = [r['settings'][0] for r in results]
    def total(k,section='counts'):
        return sum(r[section].get(k,0) for r in results)
    f = results[0]['frame']
    table = dict(workload=workload,layout=label,seeds=' '.join(str(a['seed']) for a in cfg),
                 hours=sum(a['hours'] for a in cfg),storm_db=cfg[0]['storm_db'],ble_Bps=cfg[0]['ble_Bps'],
                 close_us=f['close_us'],peak_site_s=max(r['peak_s'] for r in results),
                 peak_venue_s=max(r['venue_peak_s'] for r in results))
    venue = total('venue_pair_wanted')
    local = total('local_offers','misses')
    for k,wanted in [('venue',venue),('local',local),('intercell',venue-local)]:
        if k=='intercell':
            v = [dt for r in results for dt in (Counter(r['venue_us'])-Counter(r['local_us'])).elements()]
        else:
            v = [dt for r in results for dt in r[k+'_us']]
        assert len(v)<=wanted
        table.update({k+'_'+field:value for field,value in b.metric(v,wanted).items()
                      if field in ('p50','p95','pct','delivered','wanted','within_10','within_20','within_60')})
        table[k+'_in10'] = sum(x<=b.BEAT for x in v)
    for k in ('group','private'):
        w = total(k+'_wanted','misses')
        before = total(k+'_before_cell','misses')
        after = total(k+'_listener','misses')
        table['weak_'+k+'_pct'] = b.pct(w-before-after,w)
        table['weak_'+k+'_wanted'] = w
        table['weak_'+k+'_before_cell'] = before
        table['weak_'+k+'_listener'] = after
    for key in ('regional','routed','sensor','local','event','weather'):
        values = [r['metrics'][key] for r in results]
        w = sum(v['wanted'] for v in values)
        got = sum(v['delivered'] for v in values)
        name = 'network_local' if key=='local' else key
        table[name+'_pct'] = b.pct(got,w)
        table[name+'_wanted'] = w
        table[name+'_delivered'] = got
        table[name+'_per_hour'] = round(got/table['hours'],3)
        if key in b.TOPICS:
            table[name+'_posts_h'] = round(total(key+'_posts')/table['hours'],3)
    table['weak_sensor_pct'] = b.pct(total('weak_core','coverage'),total('weak_samples','coverage'))
    table['weak_sensor_wanted'] = total('weak_samples','coverage')
    table['weak_sensor_delivered'] = total('weak_core','coverage')
    table['sensor_fresh_pct'] = b.pct(total('on_time'),total('samples'))
    table['complete_hour_pct'] = b.pct(total('complete_hours'),total('listener_hours'))
    for key in ('collision_attempts','blind_private','blind_uplink','catchup_tx','catchup_collected',
                'passive_grant_trials','passive_grant_ok','source_overflow','sensor_overwritten','relay_reading_drop'):
        table[key] = total(key)
    table['license'] = 'CC BY 4.0, Jonathan Yantis'
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('workload',choices=['hot','wide','dense','cross'])
    p.add_argument('--cases',nargs='+',choices=tuple(CASES),
                   default=['reference','forward','forward-catch','double'])
    p.add_argument('--seeds',nargs='+',type=int,default=sweep.SEEDS)
    p.add_argument('--storm-db',type=float,default=0.)
    p.add_argument('--ble-Bps',type=int,default=FAST_BPS,
                   help='nearby BLE application goodput, default 8000 B/s')
    files = p.add_mutually_exclusive_group()
    files.add_argument('--save',type=Path)
    files.add_argument('--read',type=Path,help='recompute summaries from saved runs')
    p.add_argument('--individual',action='store_true')
    a = p.parse_args()
    if not 0<=a.storm_db<=40 or a.ble_Bps<100:
        p.error('invalid storm or BLE rate')
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    writer = None
    for label in a.cases:
        rows = []
        for seed in a.seeds:
            name = f'{a.workload}-{label}-{seed}-{a.storm_db:g}-{a.ble_Bps}.json'
            if a.read:
                r = json.loads((a.read/name).read_text())
                saved = r['settings'][0]
                if (saved['seed'],saved['conversation'],saved['storm_db'],saved['ble_Bps'])!=(
                        seed,label,a.storm_db,a.ble_Bps):
                    p.error('inconsistent run '+name)
                rows.append(r)
                continue
            try:
                sim = scenario(a.workload,label,seed,a.storm_db,a.ble_Bps)
            except ValueError as exc:
                p.error(str(exc))
            r = measure(sim)
            if a.save:
                with (a.save/name).open('x') as stream:
                    json.dump(r,stream)
            rows.append(r)
        for batch in ([[r] for r in rows] if a.individual else [rows]):
            row = combine(a.workload,label,batch)
            if writer is None:
                writer = csv.DictWriter(sys.stdout,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            sys.stdout.flush()


if __name__=='__main__':
    main()
