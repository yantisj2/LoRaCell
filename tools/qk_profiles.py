#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Mixed QK coverage areas, unicast and subscribed streams. Offline study only."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
import json
import math
import random

import qk_cell as q
import qk_delivery as dl
import qk_dwell
import qk_scale as scale


@dataclass(frozen=True)
class Profile:
    seats: int
    lanes: int
    down: int
    sf: int
    control: int
    slot_ms: int
    fallback: int
    backup_ms: int


# One area has one MR IP hub with optional LR and SR cells.
PROFILES = {'SR': Profile(128,1,5,5,7,110,7,140),
            'MR': Profile(64,2,4,7,8,140,9,260),
            'LR': Profile(32,2,2,9,9,240,10,370)}
TOPICS = ('weather','regional','event')


@lru_cache(maxsize=128)
def fixture_schedule(site):
    return qk_dwell.Schedule(hashlib.sha256(f'public-fixture-{site}'.encode()).digest())


@lru_cache(maxsize=65536)
def down_centers(site,beat):
    # A leaf venue can reassign two unused neighbor positions to downlink.
    return fixture_schedule(site).slots(beat)[1:1+qk_dwell.DATA+2]


def group_position(site,t,width,occupied,avoid):
    """Allocate a signed selector, keeping the first center out of a repeat."""
    for index in range(width*16):
        if index in occupied:
            continue
        row,column = divmod(index,width)
        center = down_centers(site,18*t+q.BEATS[row])[column]
        if center!=avoid:
            occupied.add(index)
            return center
    return None


def cell_shape(role,extra,sensing=False):
    p = PROFILES[role]
    lanes = p.seats*p.lanes
    down = {'SR':2,'MR':3,'LR':2}[role] if sensing else p.down
    selectors = 16*down
    # 16 B fixed fields + 64 B signature + 16 B tag. Selectors have two
    # mode bits in addition to the seat ID, including a group mode.
    width = (p.seats-1).bit_length()+2
    page = 96+math.ceil((lanes+2*extra)/8)+p.seats//8+selectors*width//8
    assert page<=255 and lanes%16==0
    assert q.rf(p.sf,88)+90000 <= p.slot_ms*1000
    assert q.rf(p.fallback,88)+90000 <= p.backup_ms*1000
    phase = (lanes//16+down+2*bool(extra))*p.slot_ms+2*p.backup_ms
    page_us = q.rf(p.control,page)
    return dict(role=role,sf=p.sf,control_sf=p.control,slots=selectors,
                page_us=page_us,page_bytes=page,mandatory_us=21*page_us,
                seats=p.seats,ul=lanes+2*extra,phase_ms=phase,
                max_us=max(page_us,q.rf(p.control,240),q.rf(p.sf,88),q.rf(p.fallback,88)))


def design(a):
    areas = a.areas.split(',')*a.copies
    cells, hubs, parents, link_sf, colors, zones = [], [], {}, {}, {}, []
    worst_row = longest = 0
    long_links = 0
    sensing = a.frame=='sensor' or a.adaptive
    for branch in areas:
        root = len(cells)
        members = {}
        for role in branch.split('-'):
            i = len(cells)
            members[role] = i
            extra = a.pair_lanes if role=='SR' and not any(c['role']=='SR' for c in cells) else 0
            cell = cell_shape(role,extra,a.frame=='sensor')
            if a.venue_plan and role=='SR':
                # The protected payload distinguishes private data and proof.
                # One group/private bit plus seven address bits, group 127 idle.
                cell.update(slots=112,page_bytes=240,phase_ms=cell['phase_ms']+220)
            if a.chat_repairs:
                # Local message sequence and a 32-entry repair bitmap.
                cell['page_bytes'] += 8
                cell['page_us'] = q.rf(cell['control_sf'],cell['page_bytes'])
                cell['mandatory_us'] = cell['page_us']*21
                cell['max_us'] = max(cell['max_us'],cell['page_us'])
            cells.append(cell)
            if role=='MR' or (role=='SR' and a.edge=='sr-ip') or (role=='LR' and a.edge=='lr-ip'):
                hubs.append(i)
            elif role=='LR':
                parents[i],link_sf[i],colors[i] = root,9,long_links%a.long_share
                long_links += 1
            else:
                parents[i] = root if a.edge=='direct' else members.get('LR',root)
                link_sf[i],colors[i] = 7,a.long_share
        zones.append(list(members.values()))
        phase = sum(cells[j]['phase_ms']*1000 for j in zones[-1])
        storm = sum(cell_shape(cells[j]['role'],0,True)['phase_ms']*1000 for j in zones[-1])
        if a.venue_plan and branch=='MR-LR-SR':
            storm += (5*110-2*140-240)*1000
        controls = 0
        for j in zones[-1]:
            if j in parents:
                sf = link_sf[j]
                phase += (2+int(a.frame=='sensor'))*(q.rf(sf,216)+90000)
                storm += 3*(q.rf(sf,216)+90000)
                controls += 2*(q.rf(sf,48)+90000)
                longest = max(longest,q.rf(sf,216))
        assert controls<=2800000
        worst_row = max(worst_row,phase,storm if a.adaptive else 0)
    if worst_row>7600000:
        raise ValueError('area exceeds the 7.6 second row')
    a.towers = len(cells)
    peak = max(longest,max(q.QK),max(c['max_us'] for c in cells))
    for i,cell in enumerate(cells):
        neighbours = (1+int(sensing))*int(i in parents)+list(parents.values()).count(i)
        assert cell['slots']//16+neighbours<=qk_dwell.WIDTH and neighbours<=qk_dwell.LINKS
    # Two-way exchanges first, followed by one extra child-to-parent
    # parcel per link on sensor rows. Both uplinks stage before RF turns.
    calendar = [c for row in range(16)
                for c in (row%a.long_share,a.long_share)*(2 if sensing else 1)]
    bridge = dict(hubs=hubs,heads=list(parents),parents=parents,link_sf=link_sf,
                  group_reserve=a.group_reserve,
                  links=len(parents),colors=colors,phases=a.long_share+1,calendar=calendar,
                  turns=len(calendar),pairs_per_block=len(calendar)//16,
                  extra_uplinks=[2,3] if sensing else [],record_bytes=min(192,max(0,a.ble_Bps-32)))
    return dict(cells=cells,zones=zones,bridge=bridge,cap_us=round(a.budget*1e6),
                mandatory_us=max(c['mandatory_us'] for c in cells),reserve_us=0,
                dwell=dict(fits=peak<=qk_dwell.LIMIT_US,max_window_us=peak),row_us=worst_row)


@dataclass(eq=False)
class Publication:
    born: int
    src: int
    topic: str
    members: dict
    ttl: int
    dst: int = -1
    closed: bool = False
    arrived: set = field(default_factory=set)
    length: int = 48
    heard: set = field(default_factory=set)
    index: dict = field(default_factory=dict)


@dataclass
class Replica:
    post: Publication
    targets: tuple
    returning: bool = False

    @property
    def born(self):
        return self.post.born

    @property
    def ttl(self):
        return self.post.ttl

    @property
    def length(self):
        return self.post.length


class Network:
    def __init__(self,a,info,seed):
        self.a,self.cells = a,info['cells']
        self.home,self.schedule,self.seats = [],[],[]
        self.counts = Counter()
        self.delay = defaultdict(list)
        self.queues = [[] for _ in self.cells]
        self.pending = []
        self.pair = None
        self.pair_rng = random.Random(seed+223)
        self.chat_rng = random.Random(seed+224)
        self.listen = random.Random(seed+225)
        self.sensor_rng = random.Random(seed+226)
        self.fades = random.Random(seed+227)
        self.gap_rng = random.Random(seed+228)
        self.retained = [[] for _ in self.cells]
        self.repair = set()
        self.gap_epoch = {}
        self.watermark = Counter()
        self.posts = []
        self.boost = set()
        self.storm = set()
        self.tracker = None
        self.sensor_due = defaultdict(list)
        self.readings = {}
        self.history = defaultdict(list)
        self.core = {site:zone[0] for zone in info['zones'] for site in zone}
        weights = []
        for i,c in enumerate(self.cells):
            role = c['role']
            users = range(len(self.home),len(self.home)+c['seats'])
            self.seats.append(users)
            if a.period:
                for u in users[len(users)-round(a.sensors*len(users)):]:
                    self.sensor_due[u%a.period].append(u)
            self.home.extend([i]*len(users))
            self.schedule.extend(list(users)*PROFILES[role].lanes)
            if role=='SR' and self.pair is None:
                self.pair = (users[0],users[1])
                self.schedule.extend(list(self.pair)*a.pair_lanes)
            weights.append(a.rates[role]*(1-a.local[role]))
        self.destinations = []
        for i in range(a.towers):
            others = [j for j in range(a.towers) if i!=j]
            w = [weights[j] for j in others]
            self.destinations.append((others,w if sum(w) else None))
        all_sites = list(range(a.towers))
        self.members = {
            'weather':self.subscribe(all_sites,a.weather_fraction),
            'regional':self.subscribe(all_sites,a.chat_fraction)}
        self.events = [self.subscribe(zone,a.event_fraction) for zone in info['zones']
                       if any(self.cells[i]['role']=='SR' for i in zone)]
        if a.day:
            from qk_traffic import Day
            self.tracker = Day(self,info)

    def subscribe(self,sites,fraction):
        # Fixed synthetic subscribers, all participating cells have at least two.
        return {i:self.seats[i][:max(2,round(fraction*len(self.seats[i])))] for i in sites}

    def record(self,m,field,t):
        if self.tracker:
            self.tracker.message(m,field,t)
        i = self.home[m.src]
        role = self.cells[i]['role']
        path = 'local' if i==self.home[m.dst] else 'routed'
        tags = [role,path,i]
        if getattr(m,'pair',False):
            tags.append('pair')
        for key in tags:
            self.counts[f'{key}_{field}'] += 1
            if field=='offered':
                self.counts[f'{key}_requested'] += m.need
        if field=='delivered':
            self.counts[f'{self.home[m.dst]}_received'] += 1
        if field!='offered':
            self.delay[f'{path}_{field}'].append(t-m.born)
            if getattr(m,'pair',False):
                self.delay[f'pair_{field}'].append(t-m.born)

    def complete(self,m,t,field):
        self.record(m,field,t)

    def offers(self,i,t,rng):
        a = self.a
        role = self.cells[i]['role']
        seats = self.seats[i]
        rate,local = a.rates[role]*a.load,a.local[role]
        if self.tracker:
            rate,local = self.tracker.load(i,t,rate,local)
        for _ in range(dl.arrivals(rate,rng)):
            src = rng.choice(seats)
            if rng.random()<local or a.towers==1:
                dst = seats[(src-seats.start+rng.randrange(1,len(seats)))%len(seats)]
            else:
                choices,weights = self.destinations[i]
                dest = rng.choices(choices,weights)[0]
                dst = rng.choice(self.seats[dest])
            m = scale.Message(t,src,dst,rng.random()<a.receipts)
            self.record(m,'offered',t)
            yield m
        if self.pair and self.home[self.pair[0]]==i:
            for _ in range(dl.arrivals(a.pair_rate,self.pair_rng)):
                direction = self.pair_rng.randrange(2)
                m = scale.Message(t,self.pair[direction],self.pair[1-direction],
                                  self.pair_rng.random()<a.receipts)
                m.pair = True
                self.record(m,'offered',t)
                yield m

    def publish(self,t,sources):
        a = self.a
        regional,event = a.regional,a.event
        if self.tracker:
            regional,event = self.tracker.start(t)
        if a.period:
            users = self.sensor_due[t%a.period]
            if self.tracker:
                users = self.tracker.sample_users(users,t)
            for u in users:
                role = self.cells[self.home[u]]['role']
                export = self.sensor_rng.random()<a.export
                self.counts[role+'_samples'] += 1
                self.counts[role+'_exports'] += export
                if a.history>1 or self.tracker and a.adaptive:
                    # Always carry the last N values, without receiver feedback.
                    # Third field models deduplication at the serving tower.
                    buf = self.history[u]
                    buf.append([t,export,False])
                    if len(buf)>(4 if self.tracker else a.history):
                        self.counts['superseded'] += not buf.pop(0)[2]
                    continue
                self.counts['superseded'] += u in self.readings
                self.readings[u] = (t,export,0,-1)
        if not a.groups:
            return
        def new(topic,members,src,ttl):
            p = Publication(t,src,topic,members,ttl)
            if topic=='regional':
                self.posts.append(p)
            self.counts[topic+'_posts'] += 1
            self.counts[topic+'_targets'] += len(members)
            self.counts[topic+'_listeners'] += sum(map(len,members.values()))-int(src>=0)
            if src<0:
                self.pending.append(p)
            elif len(sources[src])<a.depth:
                sources[src].append(p)
            else:
                self.counts[topic+'_source_overflow'] += 1
        if a.weather_every and t%a.weather_every==0:
            new('weather',self.members['weather'],-1,a.weather_every)
        for topic,rate,groups in (('regional',regional,[self.members['regional']]),
                                  ('event',event,self.events)):
            for group in groups:
                for _ in range(dl.arrivals(rate,self.chat_rng)):
                    site = self.chat_rng.choice(list(group))
                    new(topic,group,self.chat_rng.choice(group[site]),a.ttl)

    def sensor_slot(self,u,t,rng,stats,bridge):
        # Only an otherwise unused UL lane may carry a reading. Retry from
        # the next signed bitmap, never send an individual return packet.
        if self.a.chat_repairs and self.request_gap(u,t,stats):
            return
        if self.a.history>1 or self.tracker and self.a.adaptive:
            if u not in self.history or self.readings.get(u)==t:
                return
            buf = self.history[u]
            i = self.home[u]
            if self.tracker and not self.tracker.may_send(u,t,buf):
                return
            self.readings[u] = t
            stats['up_us'] += q.rf(self.cells[i]['sf'],24+16*len(buf))
            stats['up_tx'] += 1
            self.counts['sensor_tx'] += 1
            if rng.random()>=self.a.ul_loss:
                for item in buf:
                    if not item[2]:
                        self.collect(u,item[0],item[1],t,bridge)
                        item[2] = True
            return
        if u not in self.readings:
            return
        born,export,tries,last = self.readings[u]
        if last==t:
            return
        i = self.home[u]
        stats['up_us'] += q.rf(self.cells[i]['sf'],40)
        stats['up_tx'] += 1
        self.counts['sensor_tx'] += 1
        del self.readings[u]
        if rng.random()<self.a.ul_loss:
            if tries<self.a.sensor_retries:
                self.readings[u] = (born,export,tries+1,t)
            return
        self.collect(u,born,export,t,bridge)

    def collect(self,u,born,export,t,bridge):
        i = self.home[u]
        role = self.cells[i]['role']
        self.counts[role+'_collected'] += 1
        if self.tracker:
            self.tracker.sample(u,born,t,'collected')
        if export:
            ttl = self.a.period if self.a.fresh else self.a.ttl
            p = Publication(born,u,'sensor',{self.core[i]:()},ttl,length=self.a.record)
            self.accept(p,bridge,t)

    def inject(self,bridge,t):
        for p in self.pending:
            self.accept(p,bridge,t)
        self.pending.clear()

    def accept(self,p,bridge,t):
        self.counts[p.topic+'_accepted'] += 1
        self.counts[p.topic+'_admitted_targets'] += len(p.members)
        if p.born+p.ttl<=self.a.hours*20:
            self.counts[p.topic+'_eligible'] += len(p.members)
        self.forward(bridge,Replica(p,tuple(p.members)),0 if p.src<0 else self.home[p.src],t)

    def forward(self,bridge,replica,current,t):
        branches = defaultdict(list)
        p = replica.post
        for target in replica.targets:
            edge = bridge.next.get((current,target)) if bridge else None
            if edge:
                branches[edge].append(target)
                continue
            assert target not in p.arrived
            p.arrived.add(target)
            self.counts[p.topic+'_arrived'] += 1
            if p.born+p.ttl<=self.a.hours*20:
                self.counts[p.topic+'_eligible_arrived'] += 1
            self.counts[p.topic+'_all'] += len(p.arrived)==len(p.members)
            if p.topic=='sensor':
                role = self.cells[self.home[p.src]]['role']
                self.counts[role+'_core'] += 1
                if self.tracker:
                    self.tracker.sample(p.src,p.born,t,'core')
                self.counts[f'sensor_delay_{t-p.born}'] += 1
                if self.tracker:
                    timely = self.tracker.before_next(p.src,p.born,t)
                else:
                    timely = t-p.born<self.a.period
                self.counts[role+'_fresh'] += timely
                continue
            self.queues[target].append((t+1,p,0,None))
        for edge,targets in branches.items():
            bridge.push(edge,-1,Replica(p,tuple(targets)))

    def request_gap(self,u,t,stats):
        site = self.home[u]
        if self.gap_epoch.get(u)==t or not self.retained[site]:
            return False
        missing = [p for _,p,_,prev in self.retained[site]
                   if t>prev[0] and u!=p.src and u in p.members[site] and u not in p.heard]
        if not missing:
            return False
        self.gap_epoch[u] = t
        us = q.rf(self.cells[site]['sf'],32)
        self.counts['gap_requests'] += 1
        self.counts['gap_us'] += us
        stats['up_us'] += us
        stats['up_tx'] += 1
        if self.gap_rng.random()>=self.a.ul_loss:
            # One 32-entry block per request, oldest unsatisfied block first.
            base = min(p.index[site] for p in missing)
            self.repair.update((site,p) for p in missing if p.index[site]<base+32)
        return True

    def broadcast(self,site,t,heard,credit):
        a = self.a
        if self.retained[site]:
            cache = []
            for job in self.retained[site]:
                _,p,_,_ = job
                valid = t-p.born<p.ttl and self.watermark[site]-p.index[site]<a.cache
                if valid:
                    if (site,p) in self.repair:
                        self.queues[site].append(job)
                    else:
                        cache.append(job)
                self.repair.discard((site,p))
            self.retained[site] = cache
        if not self.queues[site]:
            return 0,0
        cost = q.rf(self.cells[site]['sf'],64)
        quota = self.tracker.quota(site,t) if self.tracker else a.group_slots
        limit = min(quota,self.cells[site]['slots'],credit//cost)
        used,remain = 0,[]
        occupied = set()
        for due,p,attempt,first in sorted(self.queues[site],key=lambda job:(job[2],job[1].born+job[1].ttl)):
            if t-p.born>=p.ttl:
                self.counts[p.topic+'_stale'] += 1
            elif due>t or used>=limit:
                remain.append((due,p,attempt,first))
            else:
                width = self.cells[site]['slots']//16
                center = group_position(site,t,width,occupied,first[1] if first else None)
                if center is None:
                    remain.append((due,p,attempt,first))
                    self.counts['repeat_channel_deferrals'] += 1
                    continue
                used += 1
                self.counts[p.topic+'_broadcast'] += attempt==0
                self.counts[p.topic+'_tx'] += 1
                self.counts['group_tx_us'] += cost
                regional = p.topic=='regional'
                copies = (a.chat_copies or a.broadcasts) if regional else a.broadcasts
                if regional and attempt==0:
                    self.watermark[site] += 1
                    p.index[site] = self.watermark[site]
                if attempt+1<copies and self.cells[site]['role'] in a.repeat_on:
                    remain.append((t+(a.chat_gap if regional and a.chat_gap else a.repeat_gap),
                                   p,attempt+1,(t,center)))
                elif regional and attempt+1<copies+a.chat_repairs:
                    self.retained[site].append((t+1,p,attempt+1,(t,center)))
                if regional and attempt>=copies:
                    self.counts['repair_tx'] += 1
                if self.listen.random()>=a.group_fade:
                    before = len(p.heard)
                    # A persistent obstruction can prevent recovery of an
                    # earlier miss. No decisions use the subscriber outcomes.
                    stuck = a.persistence**(t-first[0]) if attempt else 0
                    for u in p.members[site]:
                        if u!=p.src and heard[u] and self.listen.random()>=a.dl_loss:
                            if u in p.heard or not stuck or self.fades.random()>=stuck:
                                self.counts[p.topic+'_duplicates'] += u in p.heard
                                if regional and u not in p.heard:
                                    self.counts[f'chat_delay_{t-p.born}'] += 1
                                p.heard.add(u)
                    self.counts[p.topic+'_heard'] += len(p.heard)-before
                    if attempt:
                        self.counts[p.topic+'_recovered'] += len(p.heard)-before
        self.queues[site] = remain
        return used,used*cost

    def finish(self):
        # Listener-hours with at least one intended post, and a complete
        # lifetime for every post from that source hour. Include lost uploads.
        hours = defaultdict(list)
        for p in self.posts:
            if self.tracker:
                self.tracker.chat(p)
            hour = p.born//20
            if (hour+1)*20+self.a.ttl-1<=self.a.hours*20:
                hours[hour].append(p)
        for jobs in hours.values():
            for users in self.members['regional'].values():
                for u in users:
                    wanted = [p for p in jobs if p.src!=u]
                    if wanted:
                        self.counts['chat_hours'] += 1
                        self.counts['chat_complete'] += all(u in p.heard for p in wanted)
                        self.counts['chat_expected'] += len(wanted)
                        self.counts['chat_missing'] += sum(u not in p.heard for p in wanted)
        if self.tracker:
            self.tracker.reset()


def simulate(a):
    info = design(a)
    if info['mandatory_us']>info['cap_us']:
        raise ValueError('page shortfall')
    counts = Counter(offered=0,requested=0,delivered=0,proved=0,proof_custody=0)
    delays,peak = defaultdict(list),0
    for trial in range(a.trials):
        seed = a.seed+trial
        net = Network(a,info,seed)
        stats,times = scale.run('dense',a.budget,0,a,seed,info,net)
        net.finish()
        stats.update(net.counts)
        peak = max(peak,stats.pop('peak_us'))
        counts.update(stats)
        delays['proof'].extend(times)
        for key,v in net.delay.items():
            delays[key].extend(v)
    hours = a.hours*a.trials
    sites = Counter(c['role'] for c in info['cells'])
    def share(n,d):
        return round(100*n/d,3) if d else None
    def pct(k,d):
        return share(counts[k],counts[d])
    def throughput(prefix='',n=1):
        k = str(prefix)+'_' if prefix!='' else ''
        def rate(field):
            return round(counts[k+field]/(hours*n),3)
        return dict(offered_h=rate('offered'),delivered_h=rate('delivered'),
                    app_B_h=16*rate('delivered'),verified_h=rate('proved'),
                    delivery=pct(k+'delivered',k+'offered'),proof=pct(k+'proved',k+'requested'))
    assert sum(counts[r+'_delivered'] for r in sites)==counts['delivered']
    assert counts['local_delivered']+counts['routed_delivered']==counts['delivered']
    assert sum(counts[f'{i}_received'] for i in range(a.towers))==counts['delivered']
    assert sum(counts[f'site_{i}_tx_us'] for i in range(a.towers))==(
        counts['cell_us']+counts['bridge_control_us']+counts['bridge_trunk_us'])
    for key in ('samples','exports','collected','core','fresh'):
        counts[key] = sum(counts[r+'_'+key] for r in sites)
    assert counts['core']==counts['sensor_arrived']<=counts['sensor_accepted']<=counts['exports']
    assert counts['collected']<=counts['samples']
    assert sum(counts[k+'_admitted_targets']-counts[k+'_arrived'] for k in (*TOPICS,'sensor'))==sum(
        counts['bridge_group_'+k] for k in ('expired','overflow','open'))
    def sensors(prefix='',n=1):
        k = prefix+'_' if prefix else ''
        return dict(**{f+'_h':round(counts[k+f]/(hours*n),3)
                       for f in ('samples','collected','exports','core','fresh')},
                    local_pct=pct(k+'collected',k+'samples'),core_pct=pct(k+'core',k+'exports'),
                    fresh_pct=pct(k+'fresh',k+'exports'))
    lags = sorted((int(k.rsplit('_',1)[1]),v) for k,v in counts.items() if k.startswith('sensor_delay_'))
    seen = 0
    for lag,num in lags:
        seen += num
        if seen>=.95*counts['core']:
            break
    groups = {}
    for topic in TOPICS:
        k = topic+'_'
        assert counts[k+'heard']<=counts[k+'listeners']
        assert counts[k+'broadcast']<=counts[k+'arrived']<=counts[k+'admitted_targets']
        groups[topic] = dict(**{f+'_h':round(counts[k+f]/hours,3)
                                for f in ('posts','accepted','arrived','broadcast','tx','heard')},
                             cell_pct=pct(k+'arrived',k+'admitted_targets'),
                             mature_cell_pct=pct(k+'eligible_arrived',k+'eligible'),
                             all_cells_pct=pct(k+'all',k+'accepted'),
                             audience_pct=pct(k+'heard',k+'listeners'))
    by_role = {}
    for role,n in sites.items():
        indices = [i for i,c in enumerate(info['cells']) if c['role']==role]
        by_role[role] = dict(cells=n,**throughput(role,n),sensors=sensors(role,n),
                             tx_s_h=round(sum(counts[f'site_{i}_tx_us'] for i in indices)/1e6/n/hours,4))
    chat_delays = sorted((int(k.rsplit('_',1)[1]),v) for k,v in counts.items() if k.startswith('chat_delay_'))
    received,p95 = 0,None
    for d,num in chat_delays:
        received += num
        if received>=.95*counts['regional_heard']:
            p95 = 3*d
            break
    chat = dict(complete_hours_pct=pct('chat_complete','chat_hours'),
                full_window_pct=share(counts['chat_expected']-counts['chat_missing'],counts['chat_expected']),
                request_h=round(counts['gap_requests']/hours,2),repair_h=round(counts['repair_tx']/hours,2),
                p95_min=p95,group_s_h=round(counts['group_tx_us']/1e6/a.towers/hours,4),
                request_s_h=round(counts['gap_us']/1e6/a.towers/hours,4))
    day = {}
    if a.day:
        from qk_traffic import report
        day = report(counts)
    return dict(settings=vars(a).copy(),layout=info,clients=len(net.home),chat=chat,day=day,
                sensor_clients=sum(map(len,net.sensor_due.values())),counts=dict(counts),
                hours=hours,network=throughput(),mean_cell=throughput(n=a.towers),by_role=by_role,
                local=throughput('local'),routed=throughput('routed'),pair=throughput('pair'),
                sensors=sensors(),groups=groups,peak_s=peak/1e6,sensor_p95_epochs=lag if seen else None,
                p95_min={k:3*q.quantile(v,.95) for k,v in delays.items() if v})


def triple(s):
    values = list(map(float,s.split(',')))
    if len(values)!=3 or any(not math.isfinite(x) or x<0 for x in values):
        raise argparse.ArgumentTypeError('expected nonnegative SR,MR,LR values')
    return dict(zip(PROFILES,values))


def arguments(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--areas',default='MR,MR-LR-SR',help='comma-separated MR, MR-LR, MR-SR or MR-LR-SR areas')
    p.add_argument('--copies',type=int,default=6)
    p.add_argument('--edge',choices=['branch','direct','lr-ip','sr-ip'],default='branch')
    p.add_argument('--frame',choices=['balanced','sensor'],default='balanced')
    p.add_argument('--long-share',type=int,choices=[1,2,4,8],default=1,help='LR links sharing each RF schedule')
    p.add_argument('--rates',type=triple,default='800,400,160',help='private offers/h per SR,MR,LR cell')
    p.add_argument('--local',type=triple,default='.9,.5,.1',help='same-cell share for SR,MR,LR')
    p.add_argument('--load',type=float,default=1)
    p.add_argument('--pair-rate',type=float,default=0,help='extra offers/h between two clients of the first SR cell')
    p.add_argument('--pair-lanes',type=int,choices=range(16),default=0,help='additional SR uplinks per busy endpoint per epoch')
    p.add_argument('--depth',type=int,default=4,help='maximum queued new posts per endpoint')
    p.add_argument('--receipts',type=float,default=.1,help='private messages only')
    p.add_argument('--sensors',type=float,default=.75,help='fraction of seats producing readings')
    p.add_argument('--period',type=int,default=0,help='epochs between readings, zero disables')
    p.add_argument('--sensor-retries',type=int,default=2)
    p.add_argument('--history',type=int,choices=[1,2,3,4],default=1,
                   help='above one, replace sensor retries with a rolling sample window every epoch')
    p.add_argument('--export',type=float,default=1,help='fraction of samples forwarded to core')
    p.add_argument('--record',type=int,choices=[24,48],default=24,help='trusted or opaque sensor trunk record bytes')
    p.add_argument('--fresh',action='store_true',help='expire sensor exports at the next sample')
    p.add_argument('--groups',action='store_true')
    p.add_argument('--weather-every',type=int,default=5,help='weather update interval in epochs, zero disables')
    p.add_argument('--regional',type=float,default=12,help='regional chat posts per hour')
    p.add_argument('--event',type=float,default=24,help='posts per hour per SR area topic')
    p.add_argument('--weather-fraction',type=float,default=.5)
    p.add_argument('--event-fraction',type=float,default=.5)
    p.add_argument('--chat-fraction',type=float,default=.25)
    p.add_argument('--group-fade',type=float,default=.02)
    p.add_argument('--group-slots',type=int,default=4,help='maximum group broadcasts per cell per epoch')
    p.add_argument('--broadcasts',type=int,choices=[1,2],default=1)
    p.add_argument('--chat-copies',type=int,choices=range(1,9),help='regional chat proactive copies')
    p.add_argument('--chat-gap',type=int,choices=range(1,10),help='regional copy spacing in epochs')
    p.add_argument('--chat-repairs',type=int,choices=range(0,10),default=0,help='additional local copies on gap reports')
    p.add_argument('--day',action='store_true',help='changing traffic and a local storm')
    p.add_argument('--adaptive',action='store_true',help='use observed demand for local queue and slot changes')
    p.add_argument('--flex',action='store_true',help='preserve venue downlink capacity and combine sensor traffic')
    p.add_argument('--venue-plan',action='store_true',help='seven local downlinks per row on SR leaves')
    p.add_argument('--cache',type=int,choices=(32,64,128,256),default=32)
    p.add_argument('--repeat-on',type=lambda s:s.split(','),default='MR,LR,SR')
    p.add_argument('--repeat-gap',type=int,default=1,help='minimum epochs to wait for second local copy')
    p.add_argument('--persistence',type=float,default=0,help='residual per-epoch probability an initial miss persists')
    p.add_argument('--hours',type=int,default=24)
    p.add_argument('--trials',type=int,default=2)
    p.add_argument('--seed',type=int,default=1710)
    p.add_argument('--budget',type=float,default=scale.REFERENCE_S)
    p.add_argument('--ttl',type=int,default=20)
    p.add_argument('--page-loss',type=float,default=.05)
    p.add_argument('--ul-loss',type=float,default=.10)
    p.add_argument('--dl-loss',type=float,default=.06)
    p.add_argument('--trunk-loss',type=float,default=.05)
    p.add_argument('--ble-outage',type=float,default=0)
    p.add_argument('--ble-Bps',type=int,default=400)
    p.add_argument('--bridge-depth',type=int,default=128)
    p.add_argument('--group-reserve',type=int,default=0,help='queue positions reserved per direction for multicast')
    p.add_argument('--json',action='store_true')
    p.set_defaults(fault=False,routing='fixed',trunk_sf=9,reserve_ms=0,grants=2,
                   forward='pipeline',retry=2,pack_proofs=True)
    a = p.parse_args(argv)
    if any(b not in ('MR','MR-LR','MR-SR','MR-LR-SR') for b in a.areas.split(',')):
        p.error('invalid area')
    if min(a.hours,a.trials,a.copies,a.ttl,a.bridge_depth,a.depth)<1 or (a.areas.count('-')+a.areas.count(',')+1)*a.copies>64:
        p.error('use positive durations, depth and copies, up to 64 towers')
    if (a.pair_lanes or a.pair_rate) and 'SR' not in a.areas:
        p.error('busy pair needs an SR cell')
    if a.history>1 and (a.period!=1 or a.fresh):
        p.error('rolling history is evaluated with --period 1 and ordinary export lifetime')
    if a.adaptive and not a.day:
        p.error('adaptive experiments require --day')
    if a.flex and not a.adaptive:
        p.error('flex requires an adaptive run')
    if a.venue_plan and (not a.flex or not a.chat_repairs):
        p.error('venue plan requires flex and chat repairs')
    if a.day and (not a.groups or a.frame!='balanced' or a.period!=5 or a.sensors!=1 or
                  a.pair_lanes or 'MR-LR-SR' not in a.areas or a.edge!='branch' or a.fresh):
        p.error('day requires --groups --period 5 --sensors 1, balanced MR-LR-SR branch and ordinary lanes')
    if not 0<=a.group_reserve<a.bridge_depth:
        p.error('reserve must fit inside each bridge queue')
    if a.repeat_gap<1 or not set(a.repeat_on)<=PROFILES.keys():
        p.error('use a positive repeat gap and a comma-separated list of cell profiles')
    if min(a.ble_Bps,a.period,a.sensor_retries,a.weather_every,a.group_slots)<0 or not 0<a.budget<=3600:
        p.error('invalid count or budget')
    if any(not 0<=x<=1 for x in (*a.local.values(),a.receipts,a.sensors,a.export,a.page_loss,
        a.ul_loss,a.dl_loss,a.trunk_loss,a.ble_outage,a.group_fade,a.persistence)):
        p.error('probabilities must be in [0,1]')
    if any(not 0<x<=1 for x in (a.weather_fraction,a.event_fraction,a.chat_fraction)):
        p.error('subscription fractions must be in (0,1]')
    if any(not 0<=x<=100000 for x in (a.load,a.regional,a.event,a.pair_rate,*(v*a.load for v in a.rates.values()))):
        p.error('invalid offered load')
    return a


if __name__=='__main__':
    config = arguments()
    result = simulate(config)
    if config.json:
        print(json.dumps(result,separators=(',',':')))
    else:
        print(json.dumps({k:v for k,v in result.items() if k not in ('layout','counts','settings')},indent=2))
