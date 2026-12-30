#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Sub-epoch chat, leases, feedback and sensor traffic. Offline 24-site study."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field, replace
import heapq
import json
import math
import random

import qk_cell as q
import qk_bridge
import qk_airplan
import qk_profiles as profiles
from qk_traffic import phase

SECOND = 1_000_000
BEAT = 10*SECOND
EPOCH = 18*BEAT
ROLES = ('SR','MR','LR')
PHY = profiles.PROFILES
# One timeline per MR-LR-SR area. Areas are spatially isolated.
# U = express UL, P = ordinary primary, D = flexible DL, F = fallback.
# R = relay in the indicated direction. Each entry is a run of slots.
ROW = (
    ('U','SR',7), ('D','SR',2), ('U','MR',2), ('U','LR',1),
    ('R','SR>',1), ('P','MR',4), ('D','MR',1), ('R','LR>',1),
    ('D','LR',1), ('P','SR',8), ('R','<LR',1), ('P','LR',2), ('F','SR',1),
    ('R','<SR',1), ('F','LR',2), ('D','MR',2), ('D','LR',2), ('D','SR',4),
    ('F','MR',2), ('R','SR>',1), ('F','SR',1), ('R','LR>',1))
FAST = {'SR':7,'MR':2,'LR':1}
PRIMARY = {'SR':8,'MR':4,'LR':2}
SF = {'SR':7,'LR':9}
ROWS = {b:i for i,b in enumerate(q.BEATS)}
TOPICS = ('regional','event','weather')
CATEGORIES = ('local','routed','regional','event','weather')
GRANT_BYTES = 128
# An area-wide control interval plus three shifted data phases.
START = 1_200_000
CONTROL = 460_000
CLOSE = 9_600_000


def timeline(edge_leases=False):
    t = START
    events = []
    local = Counter()
    tx = Counter()
    for kind,role,n in ROW:
        if kind=='R':
            sf = SF[role.strip('<>')]
            width = q.rf(sf,216)+90000
            tx[{'SR>':'SR','LR>':'LR','<LR':'MR','<SR':'LR'}[role]] += 1
        else:
            p = PHY[role]
            width = (p.backup_ms if kind=='F' else p.slot_ms)*1000
            assert width >= q.rf(p.fallback if kind=='F' else p.sf,88)+90000
            if kind=='D':
                tx[role] += n
        if kind=='P':
            local[role] += n
        events.append((kind,role,t,n,width))
        t += n*width
        if edge_leases and (kind,role)==('U','SR'):
            t += 80000  # First two positions permit SF7 with packed 112 B
            assert q.rf(7,112)+90000<=150000
    close = CLOSE+80000*edge_leases
    assert local==PRIMARY and t<=close
    grants = {r:q.rf(PHY[r].control,GRANT_BYTES) for r in ROLES}
    assert max(q.QK)+250000+90000<=CONTROL
    assert CONTROL+sum(grants.values())+3*90000<=START
    assert max(tx.values())+1<=9  # plus the grant, excluding QK
    assert 2*BEAT-200000-close>=10*SECOND
    assert max(q.rf(9,240),q.rf(10,88),q.rf(9,216),*grants.values())<=400000
    return events,dict(grant_us=grants,close_us=t,tx_slots=dict(tx),
                       min_channel_gap_us=2*BEAT-200000-close)


EVENTS,FRAME = timeline()


@dataclass(eq=False)
class Post:
    born: int
    sender: int
    topic: str
    targets: dict
    serial: int
    expires: int
    heard: set = field(default_factory=set)
    arrived: set = field(default_factory=set)
    leased: bool = False


@dataclass(eq=False)
class Delivery:
    post: Post
    site: int
    last: int = -1
    copies: int = 0
    requested: bool = False
    known: set = field(default_factory=set)
    channel: int = -1
    cold: bool = False  # Preserve the first private paging decision until job expiry.


def arguments(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=1710)
    p.add_argument('--hours',type=int,default=24)
    p.add_argument('--start-hour',type=int,default=0)
    p.add_argument('--talkers',type=int,default=4,help='venue conversation participants, 0 for original spread')
    p.add_argument('--lease',type=int,default=4,help='active lease in beats, zero for shared only')
    p.add_argument('--policy',choices=['shared','priority'],default='priority')
    p.add_argument('--rf',choices=['flat','terrain','protected','balanced'],default='balanced')
    p.add_argument('--margin-db',type=float,default=0,help='change to both access directions including QK')
    p.add_argument('--rx-db',type=float,default=0,help='extra uplink reception margin only')
    p.add_argument('--borrow',action='store_true',help='lend idle periodic lanes to shared chat access')
    p.add_argument('--repeat-weak',action='store_true',default=argparse.SUPPRESS,
                   help='repeat private posts to marginal listeners on another beat before waiting for feedback')
    p.add_argument('--paired-shadow',action='store_true',default=argparse.SUPPRESS,
                   help='advance the same slow shadow process per client across all policies')
    p.add_argument('--air-plan',choices=tuple(qk_airplan.PLANS),default=argparse.SUPPRESS,
                   help='alternate serialized beat layout with separately charged controls')
    p.add_argument('--guard-case',nargs=3,type=int,metavar=('MS','EXPRESS','PROTECTED'),
                   default=argparse.SUPPRESS,help='override shield60 data guard and SR uplink counts')
    p.add_argument('--edge-leases',action='store_true',help='permit SF7 for two marginal active SR talkers')
    p.add_argument('--elastic',choices=('off','quiet','batch'),default='off',
                   help='expand cold access after observed contention at an SR tower')
    p.add_argument('--loan-epochs',type=int,choices=(1,2,3,4),default=1)
    p.add_argument('--storm-db',type=float,default=0,help='extra common access attenuation at the busy SR and LR sites from 18:15 through 18:25')
    p.add_argument('--service',type=int,choices=(1,2,3,6,18),default=1,
                   help='beats between express grants, 1 gives every beat')
    p.add_argument('--sensors',choices=['day','full','only'],default='day')
    p.add_argument('--persistence',type=float,help='extra probability of persistent miss after 180 s, default .5 for flat or 0 with terrain')
    p.add_argument('--diversity',type=float,default=0,help='fraction of persistent misses cleared by changing the RF path')
    p.add_argument('--copies',type=int,choices=(2,3,4),default=2,
                   help='proactive copies per regional post on separate beats')
    p.add_argument('--repair',choices=['spaced','rapid','hybrid'],default='hybrid')
    p.add_argument('--ble-Bps',type=int,default=400)
    p.add_argument('--ip-ms',type=int,default=100)
    p.add_argument('--trunk-loss',type=float,default=.05)
    p.add_argument('--access-loss',type=float,default=.10)
    p.add_argument('--dl-loss',type=float,default=.06)
    p.add_argument('--control-loss',type=float,default=.05)
    p.add_argument('--common-loss',type=float,default=.02)
    p.add_argument('--json',action='store_true')
    a=p.parse_args(argv)
    if hasattr(a,'guard_case'):
        try:
            qk_airplan.frame(data_plan(a),ROW,a.ble_Bps)
        except ValueError as exc:
            p.error(str(exc))
    if hasattr(a,'air_plan') and (a.edge_leases or a.rf not in ('balanced','protected')):
        p.error('alternate layouts require protected fallback slots and their own grant widths')
    if a.elastic!='off':
        a.borrow = True
    if a.persistence is None:
        a.persistence = .5 if a.rf=='flat' else 0.
    if not (0<a.hours<=24 and 0<=a.start_hour<=24-a.hours and
            (a.talkers==0 or 2<=a.talkers<=128) and 0<=a.lease<=60 and a.ip_ms>=0 and a.ble_Bps>=100):
        p.error('invalid duration, talkers, lease or transport')
    # Downstream handoff and the next upstream staging share one BLE
    # connection. Reject an impossible rate instead of overlapping them.
    for role in SF:
        turns = [(at,w) for k,r,at,n,w in EVENTS if k=='R' and r.strip('<>')==role]
        _,(d,width),(u,_) = turns
        if 2*math.ceil(224*SECOND/a.ble_Bps)>u-d-width:
            p.error('BLE is too slow for two staging windows in this frame')
    if any(not 0<=x<=1 for x in (a.persistence,a.diversity,a.trunk_loss,a.access_loss,
                                   a.dl_loss,a.control_loss,a.common_loss)):
        p.error('probabilities must be in [0,1]')
    if not all(math.isfinite(v) and abs(v)<=30 for v in (a.margin_db,a.rx_db)):
        p.error('margin outside sensitivity range')
    if not 0<=a.storm_db<=40:
        p.error('invalid extra attenuation')
    if a.rf=='flat' and (a.margin_db or a.rx_db or a.storm_db):
        p.error('margin requires a coverage model')
    return a


def quiet_epochs(tick,u,maximum):
    """Number of quiet primaries before the next scheduled reading."""
    until_due = (u-tick//18)%5 or 5
    return min(maximum,until_due-1)


def fixture(a):
    # Replay the exact day generator, with independent, continuous arrival
    # offsets within each Poisson epoch. No future queue state is offered.
    base = profiles.arguments(['--day','--period','5','--groups','--sensors','1',
        '--load','.25','--receipts','0','--broadcasts','2','--bridge-depth','256',
        '--group-reserve','8','--adaptive','--flex','--depth','16','--cache','128',
        '--chat-repairs','7','--chat-gap','2','--venue-plan','--seed',str(a.seed)])
    plan = profiles.design(base)
    net = profiles.Network(base,plan,a.seed)
    bridge = qk_bridge.Bridge(base,plan,a.seed)
    demand = random.Random(a.seed)
    offsets = random.Random(a.seed+31000)
    remap = random.Random(a.seed+31001)
    traffic = defaultdict(list)
    serial = 0
    venue = net.tracker.venue
    for t in range((a.start_hour+a.hours)*20):
        def add(src,topic,targets):
            nonlocal serial
            serial += 1
            born = t*EPOCH+(0 if topic=='weather' else offsets.randrange(EPOCH))
            if t>=a.start_hour*20 and a.sensors!='only':
                post = Post(born,src,topic,targets,serial,born+(900 if topic=='weather' else 3600)*SECOND)
                traffic[born//BEAT].append(post)
        for i in range(base.towers):
            for m in net.offers(i,t,demand):
                if a.talkers and i==venue and phase(t) in ('venue','overlap'):
                    j = remap.randrange(a.talkers)
                    m.src = net.seats[i][j]
                    m.dst = net.seats[i][(j+remap.randrange(1,a.talkers))%a.talkers]
                dest = net.home[m.dst]
                add(m.src,'local' if i==dest else 'routed',{dest:(m.dst,)})
        sources = defaultdict(list)
        net.publish(t,sources)
        for ps in list(sources.values())+[net.pending]:
            for m in ps:
                add(m.src,m.topic,m.members)
        net.pending.clear()
    return net,bridge,traffic


def data_plan(a):
    name = getattr(a,'air_plan',None)
    plan = qk_airplan.PLANS.get(name)
    if not hasattr(a,'guard_case'):
        return plan
    guard,express,protected = a.guard_case
    if (name!='shield60' or a.ble_Bps<100 or not 1<=guard<=90
            or not 4<=express<=32 or not 0<protected<express):
        raise ValueError('need shield60, BLE >=100 B/s, guard 1..90 ms, 4..32 uplinks and a protected subset')
    return replace(plan,guard_ms=guard,sr_open_and_leased=express,sr_protected=protected)


class Simulation:
    def data_frame(self):
        return qk_airplan.frame(self.plan,ROW,self.a.ble_Bps)

    def __init__(self,a):
        self.a = a
        self.airlog = None
        self.plan = data_plan(a)
        if self.plan:
            self.events,self.frame = self.data_frame()
        else:
            self.events,self.frame = timeline(a.edge_leases)
        self.guard = self.frame.get('guard_us',90000)
        self.shield = self.plan and self.plan.protect_weak
        self.repeat_weak = getattr(a,'repeat_weak',False)
        self.slow = set()
        self.net,self.bridge,self.traffic = fixture(a)
        self.home,self.users = self.net.home,self.net.seats
        self.cells = self.net.cells
        self.sites = {r:[i for i,c in enumerate(self.cells) if c['role']==r] for r in ROLES}
        self.radio = None
        if a.rf!='flat':
            from qk_coverage import Coverage
            self.radio = Coverage(self)
        self.protected = self.radio and self.radio.protected
        self.reserve = self.radio.reserve if self.radio else set()
        self.rng,self.down,self.rf,self.control,self.sensor,self.link,self.contend = [
            random.Random(a.seed+50001+i) for i in range(7)]
        self.n = len(self.home)
        self.enrolled = None  # Full fixture unless an admission study selects a subset.
        self.stats = Counter()
        self.source = [deque() for _ in self.home]
        self.pending = [set() for _ in self.cells]
        self.retry = [0]*self.n
        self.fail = [0]*self.n
        self.request = [defaultdict(set) for _ in self.cells]
        self.talk = [dict() for _ in self.cells]
        self.last = [-100]*self.n
        self.dl = [[] for _ in self.cells]
        self.robust_dl = [[] for _ in self.cells]
        self.scheduled = [[] for _ in self.cells]
        self.links = {edge:[] for edge in self.bridge.paths}
        self.serial = 0
        self.window = [deque(maxlen=361) for _ in self.cells]
        self.charge = [0]*len(self.cells)
        self.peak = 0
        self.role_peak = Counter()
        self.site_peak = [0]*len(self.cells)
        self.weak_private = []
        self.records = [deque() for _ in self.home]
        self.storm = set(self.net.tracker.edge)
        self.first = a.start_hour*360
        self.stop = self.first+a.hours*360
        self.lat = defaultdict(list)
        self.posts = []
        self.hours = defaultdict(list)
        self.site_q = [0]*len(self.cells)
        self.air = [0]*len(self.cells)
        self.seen = [-1]*self.n
        self.tick = 0
        self.idle_until = [-1]*self.n
        self.periodic = [False]*self.n
        self.free_until = [-1]*self.n
        self.last_loan = [-36]*self.n
        self.busy_until = [-1]*len(self.cells)
        self.burst_until = [-1]*len(self.cells)
        self.drained = [-1]*self.n

    def tx(self,site,us,key):
        self.air[site] += us
        self.stats[key+'_us'] += us
        assert us<=400000

    def venue_offer(self,p):
        if p.sender<0 or p.topic not in ('local','routed'):
            return False
        origin = self.radio.original[p.sender] if self.radio else self.home[p.sender]
        return origin==self.net.tracker.venue and phase(p.born//EPOCH) in ('venue','overlap')

    def arrive(self,p):
        topic = p.topic
        c = self.stats
        self.posts.append(p)
        n = sum(map(len,p.targets.values()))-int(topic in ('regional','event'))
        if self.radio and topic in ('local','routed') and self.radio.tier[next(iter(p.targets.values()))[0]]=='weak':
            c['weak_private_wanted'] += 1
        c[topic+'_posts'] += 1
        c[topic+'_wanted'] += n
        c[phase(p.born//EPOCH)+'_'+topic+'_wanted'] += n
        if self.venue_offer(p):
            c['venue_pair_wanted'] += 1
        if topic=='regional':
            self.hours[p.born//(3600*SECOND)].append(p)
        if p.sender<0:
            self.route(p,0,tuple(p.targets),p.born)
        elif len(self.source[p.sender])>=16:
            c['source_overflow'] += 1
        else:
            self.source[p.sender].append(p)
            self.pending[self.home[p.sender]].add(p.sender)

    def route(self,p,site,targets,now):
        groups = defaultdict(list)
        for dest in targets:
            edge = self.bridge.next.get((site,dest))
            if edge:
                groups[edge].append(dest)
                continue
            ready = now+(self.a.ip_ms*1000 if site!=dest else 0)
            assert dest not in p.arrived
            p.arrived.add(dest)
            if ready<min(self.stop*BEAT,p.expires):
                self.stats[p.topic+'_cells'] += 1
            self.enqueue_dl(Delivery(p,dest),ready,0)
        for edge,targets in groups.items():
            self.forward(edge,now+(self.a.ip_ms*1000 if site!=edge[0] else 0),
                         (p,tuple(targets)),p.expires)

    def forward(self,edge,ready,body,expiry):
        queue = self.links[edge]
        is_chat = isinstance(body[0],Post)
        if len(queue)>=(256 if is_chat else 248):
            self.stats['relay_chat_drop' if is_chat else 'relay_reading_drop'] += 1
            return
        self.serial += 1
        heapq.heappush(queue,(ready,self.serial,is_chat,expiry,body))

    def trunk(self,role,start,width):
        upstream = role.endswith('>')
        limit = self.frame.get('parcel_bytes',{}).get(start%BEAT,216)
        child_role = role.strip('<>')
        sf = SF[child_role]
        stage = math.ceil(224*SECOND/self.a.ble_Bps)
        for child in self.sites[child_role]:
            parent = self.bridge.parent[child]
            edge = (child,parent) if upstream else (parent,child)
            heap = self.links[edge]
            cutoff = start-stage if upstream else start
            waiting = []
            while heap and heap[0][0]<=cutoff:
                record = heapq.heappop(heap)
                if record[3]>start:
                    waiting.append(record)
                else:
                    self.stats['relay_expiry'] += 1
            waiting.sort(key=lambda x:(not x[2],x[0],x[1]))
            size = 24
            batch = []
            for rec in waiting:
                length = 48 if rec[2] else 24
                if size+length<=limit:
                    size += length
                    batch.append(rec)
                else:
                    heapq.heappush(heap,rec)
            # Even an empty slot pays for link status / cumulative custody.
            assert q.rf(sf,size)+self.guard<=width
            self.tx(edge[0],q.rf(sf,size),'relay')
            if self.airlog:
                self.airlog.relay(edge,sf,size,batch)
            if not batch:
                continue
            self.stats['parcels'] += 1
            if self.link.random()<self.a.trunk_loss:
                self.stats['parcel_loss'] += 1
                for r in batch:
                    self.forward(edge,(self.tick+1)*BEAT,r[4],r[3])
                continue
            ready = start+width+(0 if upstream else stage)
            for _,_,chat,expiry,body in batch:
                if ready>=min(expiry,self.stop*BEAT):
                    self.stats['relay_late'] += 1
                elif chat:
                    self.route(body[0],edge[1],body[1],ready)
                else:
                    self.collected(body,edge[1],ready)

    def collected(self,reading,site,now):
        u,born = reading
        if site in self.bridge.hubs:
            self.stats['sensor_core'] += 1
            if self.radio:
                self.radio.sensors[self.radio.tier[u]+'_core'] += 1
            self.stats[phase(born//EPOCH)+'_core'] += 1
            self.lat['sensor'].append(now-born)
            origin = self.radio.original[u] if self.radio else self.home[u]
            if origin in self.storm:
                self.stats[phase(born//EPOCH)+'_edge_core'] += 1
            if now-born<180*SECOND:
                self.stats['on_time'] += 1
        else:
            self.forward((site,self.bridge.parent[site]),now,reading,born+3600*SECOND)

    def enqueue_dl(self,d,due,priority):
        self.serial += 1
        heapq.heappush(self.dl[d.site],(due,self.serial,priority,d))

    def copy_limit(self,topic):
        if topic=='regional':
            return 9
        if topic in ('event','weather'):
            return 5 if self.a.policy=='priority' else 2
        return 4

    def down_ready(self,d,now):
        return True

    def send_down(self,site,now,width,center,robust=False):
        jobs = self.scheduled[site]
        queue = self.dl[site]
        while queue and queue[0][0]<=now:
            due,num,pri,d = heapq.heappop(queue)
            # Prefer a robust repeat for groups or a marginal addressee.
            # Use the last DL position on the fallback PHY, no extra TX.
            protected = self.protected and 'down_sf' not in self.frame and (pri or (d.post.topic not in TOPICS and
                self.radio.estimate[d.post.targets[site][0]]<10))
            heapq.heappush(self.robust_dl[site] if protected else jobs,(pri,due,num,d))
        if robust and self.robust_dl[site]:
            jobs = self.robust_dl[site]
        elif not robust and self.robust_dl[site]:
            # Spill to a normal position after one beat to bound head-of-line delay.
            other = self.robust_dl[site]
            while other and other[0][1]+BEAT<=now:
                heapq.heappush(jobs,heapq.heappop(other))
        role = self.cells[site]['role']
        limit = 2 if self.plan and self.plan.pack and role=='SR' else 1
        batch = []
        while jobs and len(batch)<limit:
            pri,due,num,d = heapq.heappop(jobs)
            p = d.post
            if p.expires<=now:
                continue
            if not self.down_ready(d,now):
                self.enqueue_dl(d,(self.tick+1)*BEAT,pri)
                continue
            if d.channel==center:
                self.enqueue_dl(d,now+1,pri)
                continue
            batch.append((pri,d))
        if not batch:
            return
        sf = self.frame['access_sf'][role] if self.plan else self.cells[site]['sf']
        if robust:
            sf = self.plan.fallback(role) if self.plan else PHY[role].fallback
            self.stats['protected_down'] += 1
        if 'down_sf' in self.frame:
            sf = self.frame['down_sf'][role]
        tx = q.rf(sf,108 if len(batch)==2 else 64)
        assert tx+self.guard<=width
        self.tx(site,tx,'down')
        if self.airlog:
            self.airlog.downlink(sf,tx,batch)
        self.stats['down_packets'] += 1
        self.stats['double_down'] += len(batch)==2
        # One shared over-the-air fate for a receiver of two sealed objects.
        # A common fade on a group-bearing packet also takes its private part.
        bad = any(d.post.topic in TOPICS for _,d in batch) and self.rf.random()<self.a.common_loss
        outcomes = {}
        for pri,d in batch:
            self.receive_down(d,pri,now+tx,center,sf,bad,outcomes)

    def receive_down(self,d,pri,t,center,sf,bad,outcomes):
        p,site = d.post,d.site
        c = self.stats
        d.channel = center
        d.copies += 1
        topic = p.topic
        assert d.copies<=self.copy_limit(topic)
        c[topic+'_tx'] += 1
        if pri==2:
            c['repairs'] += 1
            for u in d.known:
                self.request[site][u].discard(d)
            d.known.clear()
        # Keep fade memory on the original physical timescale, irrespective
        # of grant cadence. Path decorrelation is a sensitivity parameter.
        stuck = 0.
        if d.last>=0 and topic in TOPICS:
            stuck = (1-self.a.diversity)*self.a.persistence**((t-d.last)/EPOCH)
        d.last = t
        if not bad:
            for u in p.targets[site]:
                if u==p.sender or u in p.heard or not self.receives(u):
                    continue
                if u not in outcomes:
                    outcomes[u] = (self.down.random()>=self.a.dl_loss
                                   and (not self.radio or self.radio.pass_rf(u,sf,False)))
                if not outcomes[u] or (stuck and self.rf.random()<stuck):
                    continue
                p.heard.add(u)
                dt = t-p.born
                assert dt>0
                if self.radio and topic=='regional':
                    self.radio.lat[self.radio.tier[u]].append(dt)
                self.lat[topic].append(dt)
                self.lat[phase(p.born//EPOCH)+'_'+topic].append(dt)
                if topic in ('local','routed'):
                    if self.radio and self.radio.tier[u]=='weak':
                        self.weak_private.append(dt)
                    if self.venue_offer(p):
                        self.lat['venue_pair'].append(dt)
                if topic=='local':
                    self.lat['leased' if p.leased else 'open'].append(dt)
        d.requested = False
        # Private gaps use the short history of addressed selectors in the
        # following grants. Group members wait for all planned copies.
        if topic in TOPICS and d.copies<(self.a.copies if topic=='regional' else 2):
            gap = 1 if topic=='regional' else 2
            self.enqueue_dl(d,(self.tick+gap)*BEAT,1)
        elif self.extra_copy(d):
            return
        elif (self.repeat_weak and self.radio and d.copies==1 and topic in ('local','routed')
              and self.radio.estimate[p.targets[site][0]]<6):
            # Blind repeat, even if the first reached its recipient. No extra
            # ACK. It uses an ordinary DL position and the original copy cap.
            self.stats['blind_private'] += 1
            self.enqueue_dl(d,(self.tick+2)*BEAT,1)
        elif d.copies<self.copy_limit(topic):
            self.feedback[site][d] = None

    def extra_copy(self,d):
        return False

    def receives(self,u):
        return self.hears(u)

    def hears(self,u):
        if self.seen[u]!=self.tick:
            self.seen[u] = self.tick
            self.heard[u] = ((not self.radio or self.radio.can_schedule(u))
                             and self.control.random()>=self.a.control_loss)
        return self.heard[u]

    def gaps(self):
        for i,feedback in enumerate(self.feedback):
            # A same-beat repair can complete while another listener still
            # needs the map. Keep one entry and recheck the cap on stale state.
            pending = {}
            for d in feedback:
                p = d.post
                if d.requested or p.expires<=self.tick*BEAT or d.copies>=self.copy_limit(p.topic):
                    continue
                # Clients learn a gap only from a later decoded grant. The
                # tower receives no simulator oracle about missed receptions.
                if p.topic in TOPICS:
                    waits = {'rapid':(1,1,1,1,1,1,1),'spaced':(3,6,12,18,36,54,72),
                             'hybrid':(1,3,9,18,36,54,72)}[self.a.repair]
                    if self.tick-d.last//BEAT<waits[d.copies-(self.a.copies if p.topic=='regional' else 2)]:
                        pending[d] = None
                        continue
                retry_map = False
                for u in p.targets[i]:
                    if u==p.sender or u in p.heard:
                        continue
                    if self.hears(u):
                        d.known.add(u)
                        self.request[i][u].add(d)
                        self.pending[i].add(u)
                    elif self.tick-d.last//BEAT<((120 if self.shield else 32) if p.topic in TOPICS else 4):
                        retry_map = True
                if retry_map:
                    pending[d] = None
            self.feedback[i] = pending

    def clean(self,u):
        site = self.home[u]
        fifo = self.source[u]
        while fifo and fifo[0].expires<=self.tick*BEAT:
            fifo.popleft()
            self.stats['source_expired'] += 1
        gaps = self.request[site].get(u)
        if gaps:
            gaps.difference_update([d for d in gaps if d.requested or u in d.post.heard
                                   or d.post.expires<=self.tick*BEAT])
        if not (fifo or gaps):
            self.pending[site].discard(u)
            return False
        return True

    def access(self,i,n):
        # Grants are computed from earlier successful uploads. A cold sender
        # can send a whole post in an unleased position, subject to collision.
        t = self.tick
        claims = defaultdict(list)
        if t%self.a.service:
            return claims
        leases = self.talk[i]
        for u in list(leases):
            if leases[u]<t:
                del leases[u]
        cap = min(6,n-1) if n>1 else int(t%2==0)
        if self.a.elastic!='off' and t<=self.busy_until[i]:
            # Reclaim inactive grants while cold senders are competing.
            leases = {u:end for u,end in leases.items() if t-self.last[u]<=1
                      or (self.shield and self.radio.estimate[u]<6)}
        # Borrowed positions are always open, keeping the lease map small.
        n += len(self.loans[i])
        granted = sorted(leases,key=lambda u:(-leases[u],u))[:cap]
        if self.plan and self.plan.sr_protected and self.cells[i]['role']=='SR':
            granted.sort(key=self.radio.estimate.__getitem__)
        if self.a.edge_leases and self.radio and self.cells[i]['role']=='SR':
            edge = sorted((u for u in granted if self.radio.estimate[u]<10),key=self.radio.estimate.__getitem__)[:2]
            granted = edge+[u for u in granted if u not in edge]
            self.slow.update(edge)
        for u in sorted(self.pending[i]):
            if not self.clean(u) or u in self.primary or not self.hears(u):
                continue
            if (self.a.policy=='priority' and not self.source[u] and
                    not any(d.post.topic not in TOPICS for d in self.request[i][u])):
                # A multicast repair storm cannot contend with first messages.
                # Send masks on the client's primary or piggyback them.
                continue
            if u in self.fallback:
                continue
            if u in granted:
                claims[granted.index(u)].append((u,True))
            elif self.retry[u]<=t and len(granted)<n:
                lo,hi = len(granted),n
                if self.shield and self.cells[i]['role']=='SR' and lo<self.plan.sr_protected:
                    # Weak senders favor a long position, when one is open.
                    if self.radio.estimate[u]<6 or self.fail[u]>=2:
                        hi = self.plan.sr_protected
                    else:
                        lo = self.plan.sr_protected
                claims[self.contend.randrange(lo,hi)].append((u,False))
        self.stats['leases'] += len(granted)
        return claims

    def upload(self,u,now,width,primary=False,leased=False,collision=False,robust=False,express_sf=None,
               sensor_only=False):
        i = self.home[u]
        if not self.hears(u):
            return
        fifo = self.source[u]
        gaps = self.request[i].get(u) if not sensor_only else None
        p = fifo[0] if not sensor_only and fifo and fifo[0].born<=now else None
        # Chat takes the first 40 B and a gap request needs 8 B. Sensor-only
        # slots carry up to four 16 B values with implicit sample offsets.
        requests = []
        if gaps:
            jobs = sorted((d for d in gaps if not d.requested and u not in d.post.heard),
                          key=lambda d:d.post.serial)
            if jobs:
                base = jobs[0].post.serial
                requests = [d for d in jobs if d.post.serial-base<32]
        # Two individually sealed objects from one busy SR client fit at
        # SF5. Select only data already queued when the grant is used.
        packed = (self.a.policy=='priority' and p and len(fifo)>1 and fifo[1].born<=now
                  and self.cells[i]['sf']==5 and not robust and not primary
                  and (express_sf is None or q.rf(express_sf,104+8*bool(requests))+self.guard<=width))
        triple = (packed and self.shield and express_sf==8 and len(fifo)>2 and fifo[2].born<=now
                  and q.rf(8,152)+self.guard<=width)
        size = 24+40*bool(p)+40*bool(packed)+40*bool(triple)+8*bool(requests)
        readings = self.records[u]
        num = min((88-size)//16,len(readings)) if primary else 0
        if not (num or p or requests):
            return
        size += num*16
        sf = self.cells[i]['sf'] if not robust else PHY[self.cells[i]['role']].fallback
        if robust and self.plan:
            sf = self.plan.fallback(self.cells[i]['role'])
        if express_sf is not None:
            sf = express_sf
        if leased and u in self.slow:
            sf = 7
            self.stats['edge_grants_used'] += 1
        us = q.rf(sf,size)
        assert us+self.guard<=width
        self.stats['client_us'] += us
        if self.airlog:
            count = int(bool(p))+int(bool(packed))+int(bool(triple))
            self.airlog.uplink(u,sf,us,[fifo[j] for j in range(count)],
                               [readings[j] for j in range(num)],bool(requests))
        if p:
            self.stats['express' if not primary else 'on_primary'] += 1
        if requests:
            self.stats['gap_tx'] += 1
        if p and readings and not num:
            self.stats['deferred_sensor'] += 1
        if collision or not self.ul_ok(u,sf):
            self.stats['collision_attempts' if collision else 'uplink_loss'] += 1
            if not primary:
                self.fail[u] = min(3,self.fail[u]+1)
                self.retry[u] = self.tick+1+self.contend.randrange(2**self.fail[u])
            return
        self.fail[u] = 0
        if p:
            self.accept_posts(u,[fifo.popleft() for _ in range(1+int(packed)+int(bool(triple)))],
                              leased,now,width)
        for d in requests:
            self.feedback[i].pop(d,None)
            d.requested = True
            self.enqueue_dl(d,now+width,2)
        if requests:
            gaps.difference_update(requests)
        if primary and num:
            # A successful periodic upload can advertise up to four idle
            # epochs. A surprise burst waits for the next retained primary.
            free = quiet_epochs(self.tick,u,self.a.loan_epochs) if self.periodic[u] and num==len(readings) else 0
            self.idle_until[u] = self.tick+18*free
            if self.a.elastic!='off':
                full = quiet_epochs(self.tick,u,4) if self.periodic[u] and num==len(readings) else 0
                self.free_until[u] = self.tick+18*full
                if num==len(readings):
                    self.drained[u] = self.tick
                if not self.periodic[u]:
                    self.burst_until[i] = self.tick+36
        for _ in range(num):
            born = readings.popleft()
            self.stats['collected'] += 1
            self.collected((u,born),i,now+width)
        if not (fifo or self.request[i].get(u)):
            self.pending[i].discard(u)

    def accept_posts(self,u,posts,leased,now,width):
        i = self.home[u]
        fifo = self.source[u]
        self.stats['triple_up'] += len(posts)==3
        for p in posts:
            p.leased = leased
            if p.topic=='local':
                self.stats[('leased' if leased else 'open')+'_uploaded'] += 1
            self.stats['leased_uploads'] += leased
            self.route(p,i,tuple(p.targets),now+width)
        self.stats['packed'] += len(posts)>1
        # Demand bit in the protected link header or a repeat talker.
        if self.a.lease and ((fifo and fifo[0].born<=now) or len(posts)>1 or self.tick-self.last[u]<=self.a.lease):
            self.talk[i][u] = self.tick+self.a.lease
        self.last[u] = self.tick

    def ul_ok(self,u,sf):
        return (self.rng.random()>=self.a.access_loss
                and (not self.radio or self.radio.pass_rf(u,sf,True)))

    def prepare(self,beat):
        row = ROWS.get(beat)
        self.primaries = [[] for _ in self.cells]
        self.primary = set()
        self.loans = [[] for _ in self.cells]
        self.borrowed = [dict() for _ in self.cells]
        if row is not None:
            for i,c in enumerate(self.cells):
                width = PRIMARY[c['role']]
                us = self.users[i][row*width:(row+1)*width]
                self.primaries[i] = us
                self.primary.update(us)
                if self.a.borrow and self.tick%self.a.service==0:
                    expand = self.tick<=self.busy_until[i]
                    burst = self.a.elastic!='off' and self.tick<=self.burst_until[i]
                    limit = 6 if expand else 2
                    for j,u in enumerate(us):
                        if u in self.reserve or len(self.loans[i])>=limit:
                            continue
                        idle = not burst and (self.free_until[u] if expand else self.idle_until[u])>=self.tick
                        # In batch mode allow at most one missed primary after
                        # a confirmed drain. Recheck on the next primary.
                        batch = (expand and self.a.elastic=='batch' and self.drained[u]==self.tick-18
                                 and self.last_loan[u]<self.tick-18)
                        if idle or batch:
                            self.loans[i].append(j)
                            self.last_loan[u] = self.tick
                            self.primary.discard(u)
                            self.stats['offered_loans'] += 1
                            self.stats['batch_loans'] += not idle
                for u in us:
                    if self.enrolled is not None and u not in self.enrolled:
                        continue
                    origin = self.radio.original[u] if self.radio else i
                    storm = origin in self.storm and phase(self.tick//18) in ('storm','overlap')
                    self.periodic[u] = self.a.sensors=='day' and not storm
                    if not self.periodic[u] or u%5==(self.tick//18)%5:
                        readings = self.records[u]
                        if len(readings)==4:
                            readings.popleft()
                            self.stats['sensor_overwritten'] += 1
                        readings.append(self.tick*BEAT)
                        self.stats['samples'] += 1
                        if self.radio:
                            self.radio.sensors[self.radio.tier[u]+'_samples'] += 1
                        self.stats[phase(self.tick//18)+'_samples'] += 1
                        if origin in self.storm:
                            self.stats[phase(self.tick//18)+'_edge_samples'] += 1
        self.fallback = set()
        self.rescue = [[] for _ in self.cells]
        self.channels = [0]*len(self.cells)
        for i,c in enumerate(self.cells):
            role = c['role']
            self.tx(i,self.frame['grant_us'][role],'grant')
            if beat==0:
                self.tx(i,c['page_us'],'page')
            if beat==9:
                # Two grant records/hour on average. Keep space for a full
                # batch even on a beat with no management work.
                k = min(5,profiles.dl.arrivals(2,self.sensor))
                if k:
                    self.tx(i,q.rf(c['control_sf'],48*k),'mgmt')
            self.site_q[i] = 5 if role=='SR' and beat in (0,9) else (6 if role=='SR' else 3)
            if self.protected:
                self.site_q[i] -= 1
                # First fallback position protects a scheduled weak primary,
                # or opens to clients with two failed attempts, with backoff.
                fixed = [u for u in self.primaries[i] if u in self.reserve]
                assert len(fixed)<=1
                if fixed:
                    self.rescue[i] = fixed
                elif row is not None:
                    self.rescue[i] = sorted(u for u in self.pending[i] if u not in self.primary
                        and self.fail[u]>=2 and self.retry[u]<=self.tick and self.source[u])
                self.fallback.update(self.rescue[i])

    def run(self):
        self.heard = [False]*self.n
        self.feedback = [{} for _ in self.cells]
        for tick in range(self.first,self.stop):
            self.tick = tick
            start = tick*BEAT
            occupied = Counter()
            self.slow.clear()
            self.prepare(tick%18)
            for p in sorted(self.traffic[tick],key=lambda x:x.born):
                self.arrive(p)
            self.gaps()
            fallbacks = Counter()
            for kind,role,at,n,width in self.events:
                if kind=='R':
                    self.trunk(role,start+at,width)
                    continue
                if kind=='F':
                    if not self.protected:
                        continue
                    fallbacks[role] += n
                for i in self.sites[role]:
                    if kind=='W':
                        self.wave(i,start+at,n,width,occupied)
                    elif kind=='S':
                        self.catchup(i,start+at,width)
                    elif kind=='F':
                        if fallbacks[role]==n:
                            users = [u for u in self.rescue[i] if self.clean(u) or self.records[u]]
                            users = [u for u in users if self.hears(u)]
                            for u in users:
                                self.stats['protected_up'] += 1
                                self.upload(u,start+at,width,primary=u in self.reserve and u in self.primary,
                                            collision=len(users)>1,robust=True)
                        if fallbacks[role]==2 and (self.dl[i] or self.scheduled[i] or self.robust_dl[i]):
                            self.send_down(i,start+at+(n-1)*width,width,self.center(i,self.site_q[i]),True)
                    elif kind=='U':
                        for pos,claims in self.access(i,n).items():
                            if pos>=n:
                                self.borrowed[i][self.loans[i][pos-n]] = claims
                                continue
                            extended = self.a.edge_leases and role=='SR'
                            time = start+at+pos*width+(40000*min(pos,2) if extended else 0)
                            duration = width+(40000 if extended and pos<2 else 0)
                            express_sf = None
                            if self.plan:
                                express_sf = self.frame['access_sf'][role]
                                if role=='SR' and self.plan.sr_protected:
                                    count = self.plan.sr_protected
                                    extra = self.plan.extended_us+self.guard-width
                                    time += extra*min(pos,count)
                                    if pos<count:
                                        duration += extra
                                        express_sf = 8 if self.shield else 7
                            contenders = [(u,l) for u,l in claims if self.request[i].get(u) or
                                          self.source[u] and self.source[u][0].born<=time]
                            if contenders and not contenders[0][1]:
                                occupied[i] += 1
                            for u,l in contenders:
                                self.upload(u,time,duration,leased=l,collision=len(contenders)>1,express_sf=express_sf)
                    elif kind=='P':
                        for j,u in enumerate(self.primaries[i]):
                            if j in self.loans[i]:
                                time = start+at+j*width
                                contenders = [v for v,_ in self.borrowed[i].get(j,())
                                    if self.request[i].get(v) or self.source[v] and self.source[v][0].born<=time]
                                self.stats['used_loans'] += bool(contenders)
                                occupied[i] += bool(contenders)
                                for v in contenders:
                                    self.upload(v,time,width,collision=len(contenders)>1)
                                continue
                            if u in self.reserve:
                                continue
                            if self.records[u] or u in self.pending[i] and self.clean(u):
                                self.upload(u,start+at+j*width,width,primary=True)
                    else:
                        for j in range(n):
                            index = self.channels[i]
                            if index>=self.site_q[i]:
                                break
                            self.channels[i] += 1
                            if self.dl[i] or self.scheduled[i] or self.robust_dl[i]:
                                self.send_down(i,start+at+j*width,width,self.center(i,index))
            if self.a.elastic!='off':
                # Busy indication uses occupied open positions, including CRC
                # failures. The controller cannot see silent client queues.
                for i in self.sites['SR']:
                    if occupied[i]>=3:
                        self.busy_until[i] = tick+6
                    self.stats['expanded_beats'] += self.busy_until[i]>tick
            for i in range(len(self.cells)):
                window = self.window[i]
                if len(window)==361:
                    self.charge[i] -= window[0]
                window.append(self.air[i])
                self.charge[i] += self.air[i]
                self.peak = max(self.peak,self.charge[i])
                if self.charge[i]>self.site_peak[i]:
                    self.site_peak[i] = self.charge[i]
                    role = self.cells[i]['role']
                    self.role_peak[role] = max(self.role_peak[role],self.charge[i])
                self.air[i] = 0
            assert self.peak<=1800*SECOND
        return self

    def center(self,i,index):
        return profiles.down_centers(i,self.tick)[index]

    def summary(self):
        s = self.stats
        for h,posts in self.hours.items():
            if (h+2)*360<=self.stop:
                for users in self.net.members['regional'].values():
                    for u in users:
                        wanted = [p for p in posts if u!=p.sender]
                        if wanted:
                            s['listener_hours'] += 1
                            s['complete_hours'] += all(u in p.heard for p in wanted)
        assert sum(len(p.heard) for p in self.posts)==sum(len(self.lat[k]) for k in CATEGORIES)
        assert s['sensor_core']<=s['collected']<=s['samples']
        return self


def pct(n,d):
    return round(100*n/d,5) if d else None


def metric(values,total):
    values.sort()
    def qtile(f):
        return round(values[math.ceil(f*len(values))-1]/SECOND,2) if values else None
    return dict(delivered=len(values),wanted=total,pct=pct(len(values),total),
                p50=qtile(.5),p95=qtile(.95),p99=qtile(.99),
                **{'within_'+str(x):pct(sum(v<=x*SECOND for v in values),total)
                   for x in (10,20,30,60,120,300)})


def result(runs):
    from qk_traffic import PHASES
    st = sum((r.stats for r in runs),Counter())
    hours = sum(r.a.hours for r in runs)
    keys = list(CATEGORIES)+['leased','open','sensor','venue_pair']
    keys += [p+'_'+k for p in PHASES for k in ('local','regional','event')]
    out = {}
    for k in keys:
        v = [t for r in runs for t in r.lat[k]]
        if k in ('leased','open'):
            # Acquisition mode is known only after a successful upload.
            # Count undelivered uploads, never assign a mode to unsent offers.
            out[k] = metric(v,st[k+'_uploaded'])
        else:
            out[k] = metric(v,st['samples' if k=='sensor' else k+'_wanted'])
        assert out[k]['delivered']<=out[k]['wanted']
    out['weak_private'] = metric([dt for r in runs for dt in r.weak_private],st['weak_private_wanted'])
    out['sensor']['per_hour'] = round(st['sensor_core']/hours,2)
    out['sensor']['offered_h'] = st['samples']/hours
    out['sensor']['edge_phases'] = {p:pct(st[p+'_edge_core'],st[p+'_edge_samples']) for p in PHASES}
    out['sensor']['before_180s'] = pct(st['on_time'],st['samples'])
    out['sensor']['phases'] = {p:pct(st[p+'_core'],st[p+'_samples']) for p in PHASES}
    air = {k:round(st[k+'_us']/24/hours/SECOND,4) for k in
           ('client','grant','relay','down','page','mgmt')}
    coverage = sum((r.radio.report() for r in runs if r.radio),Counter())
    if coverage:
        coverage['tiers'] = {}
        for tier in ('weak','middle','strong'):
            v = [t for r in runs for t in r.radio.lat[tier]]
            assert len(v)==coverage[tier+'_heard']
            coverage['tiers'][tier] = dict(regional=metric(v,coverage[tier+'_wanted']),
                sensor_pct=pct(coverage[tier+'_core'],coverage[tier+'_samples']))
    return dict(settings=[vars(r.a) for r in runs],frame=runs[0].frame,metrics=out,counts=dict(st),coverage=coverage,
                role_peak_s={k:max(r.role_peak[k] for r in runs)/SECOND for k in ROLES},
                venue_peak_s=max(r.site_peak[r.net.tracker.venue] for r in runs)/SECOND,
                listener_hours_pct=pct(st['complete_hours'],st['listener_hours']),
                s_per_site_h=air,peak_s=max(r.peak for r in runs)/SECOND)


if __name__=='__main__':
    args = arguments()
    report = result([Simulation(args).run().summary()])
    print(json.dumps(report if args.json else report['metrics'],separators=(',',':')))
