#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Replay one municipal ring into finite, scheduled inter-region peering links."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from itertools import product
from multiprocessing import Pool
from pathlib import Path
import random
from unittest.mock import patch

from loracell_balanced import policy
from loracell_interregion import Domain, lookup, parcel
from loracell_muni_tak import Swift
import loracell_qos as q

w = q.w
S, H, START, END = w.S, w.H, w.START, w.END
A, B, C, D = Domain(5,34), Domain(8,17), Domain(9,17), Domain(10,34)
SEEDS = (61305,61319,61330,61342)
# Native conversation load, community kiosk DMs/h, public bulletin posts/h.
MIX = {'balanced': ('half', 540, 60), 'sensors': ('sensors', 240, 36),
       'chat': ('plus', 3600, 240), 'placed': ('sensors', 240, 36)}
NATIVE = ('all_planned all_verified urgent_n urgent_verified regional_wanted '
          'regional_heard samples fresh alarm_n alarm180').split()


@dataclass(frozen=True)
class Offer:
    kind: str
    born: int
    ready: int | None
    dst: Domain
    origin: int


def source(m):
    """Only the local collector and actual QoS branches can release native exports."""
    assert m.case.sink=='district'
    for p in sorted(m.alarms,key=lambda p:(p.born,p.sender)):
        home = m.home[p.sender]
        assert p.sender in m.authorized[home]
        at = m.alarm_done.get(p) if m.router.parent[home]==0 else m.regional_done.get((p,0))
        assert at is None or m.alarm_done[p]<=at<p.expires
        for dst in (B,C):
            yield Offer('alert',p.born,at,dst,p.sender)
    for u,at in sorted(m.issued):
        if m.router.parent[m.home[u]]==0:
            yield Offer('sample',at,m.landed.get((u,at)),C,u)


def native(mix,seed,shed):
    load = MIX[mix][0]
    offers = []
    stages = Counter()
    normal = w.metrics
    setup = w.Service.events_setup
    def roster(m,mode,episodes):
        assert mode=='full'
        return setup(m,'placed-full' if mix=='placed' else mode,episodes)
    def measure(m):
        offers.extend(source(m))
        stages['reassigned'] = m.usage['reassigned']
        stages['miss_margin_db100'] = ''
        stages['miss_rescue_attempts'] = 0
        for p in m.alarms:
            if START<=p.born<END:
                stages['alarm_up'] += p in m.ups
                if p not in m.ups:
                    margin = round(100*m.radio.estimate[p.sender])
                    old = stages['miss_margin_db100']
                    stages['miss_margin_db100'] = min(old,margin) if old!='' else margin
                    stages['miss_rescue_attempts'] += m.attempts[p]
        return normal(m)
    with (q.service(q.Policy(tuple(w.t.HUBS),shed_repeats=shed)),policy('idle'),
          patch.object(w.Service,'events_setup',roster),
          patch.object(w.shared,'GroupCustody',Swift),patch.object(w,'metrics',measure),
          patch.dict(w.LOAD,{'half':'half','plus':'plus'})):
        row = w.trial((load,'5','ring',seed))
    c = row['counts']
    assert c['slots']==23040 and c['alarm_n']==384
    return offers, {k:c[k] for k in NATIVE}|dict(stages),row['trace']


# A second, separately authorized municipal service at each border.
TO = {'alert': (B,C), 'urgent': (B,C), 'resident': (B,C), 'group': (C,), 'sample': (C,)}
REPLY = {'alert','urgent','resident'}
RANK = {'alert':0, 'urgent':1, 'resident':3, 'group':4, 'sample':5}
LINKS = ((A,B),(A,D),(D,B),(B,C))
TURNS = LINKS+tuple((y,x) for x,y in reversed(LINKS))
CUT, RESTORE = START+H//2, START+3*H//4
SLOT, PERIOD = 600_000, 5*S
ARMS = {'fifo': (0,False,False), 'eight': (8,False,False),
        'reserve24': (48,False,False), 'reserve32': (56,False,False),
        'burst': (72,False,False), 'cut': (56,True,False),
        'backup': (56,True,True), 'share': (56,True,True)}


QUEUE_SIZE = 192
CRITICAL = frozenset(('alert','urgent'))
# These are preauthorized bilateral radio legs, never permissions learned from traffic.
DETOUR = frozenset(((A,D),(D,A),(D,B),(B,D)))


@dataclass(frozen=True)
class Municipal:
    """Reserve inside one peer queue. No alternate radio path unless explicitly enabled."""
    backup: bool = False
    alert_slots: int = 32
    urgent_slots: int = 24
    share_spare: bool = False

    def __post_init__(self):
        if any(type(v) is not bool for v in (self.backup, self.share_spare)):
            raise ValueError('Use a boolean for municipal backup and sharing')
        if self.share_spare and not self.backup:
            raise ValueError('Sharing requires municipal backup')
        if (any(type(n) is not int or n <= 0 for n in (self.alert_slots,self.urgent_slots))
                or self.alert_slots+self.urgent_slots >= QUEUE_SIZE):
            raise ValueError('Reserve must fit inside the peer queue with room for ordinary work')


def permitted(kind,dst,reply=False):
    return dst in TO.get(kind,()) and (not reply or kind in REPLY)


def plan(detour):
    """Static bilateral fixture. Install only explicit paths, including the reverse."""
    table = {}
    for dst in (B,C):
        route = (A,D,B) if detour else (A,B)
        if dst==C:
            route += (C,)
        for path in (route,route[::-1]):
            for site,hop in zip(path,path[1:]):
                assert (site,hop) in TURNS
                goal = path[-1]
                table[site,goal] = lookup(site,goal,border=True,defaults=(),networks={},
                       regions={goal.region:(hop,)},live={hop},allowed={hop})
    return table


ROUTES = (plan(False),plan(True))


def demand(offers,mix,seed):
    rng = random.Random(seed+921404)
    _,dm,posts = MIX[mix]
    result = list(offers)
    for hour in range(17,21):
        for kind,rate in (('resident',dm),('group',posts)):
            for j in range(rate):
                born = hour*H+rng.randrange(H)
                dest = B if kind=='resident' and j%2 else C
                result.append(Offer(kind,born,born,dest,j))
    # Independent dispatcher commands concurrent with each event, even if
    # sensors never reach a hub. The command roster is a separate fixture.
    for j,p in enumerate(x for x in offers if x.kind=='alert' and x.dst==B):
        result.append(Offer('urgent',p.born,p.born,(B,C)[j%2],j))
    return result


class Network:
    """A bounded queue per peer radio, shared across all outgoing neighbors."""
    def __init__(self,offers,arm=None,*,policy=None,cut=False,allowed=TURNS):
        # Named arms reproduce the original experiments. Ordinary deployments
        # do not synthesize an outage or allocate an alternate by default.
        if arm is None:
            cfg = policy if policy is not None else Municipal()
            self.reserve = cfg.alert_slots+cfg.urgent_slots
            self.alert_slots = cfg.alert_slots
            self.cut,self.backup,self.share = cut,cfg.backup,True
            self.share_spare = cfg.share_spare
        else:
            if policy is not None or cut:
                raise ValueError('Use a named comparison or a municipal configuration')
            self.reserve,self.cut,self.backup = ARMS[arm]
            self.alert_slots = self.reserve-24 if self.reserve>=48 else 0
            self.share,self.share_spare = arm=='share',True
        approved = frozenset(allowed)
        self.allowed = frozenset((x,y) for x,y in TURNS if (x,y) in approved and (y,x) in approved)
        self.deployment = arm is None
        self.backup = self.backup and DETOUR.issubset(self.allowed)
        self.active_legs = self.allowed if self.backup else self.allowed-DETOUR
        self.offers = offers
        self.queue = {x:{} for x in (A,B,C,D)}
        self.seen = {x:set() for x in self.queue}
        self.arrival,self.proof,self.handoff = {},{},{}
        self.c = Counter()
        self.air = Counter()
        self.expires = [o.born+180*S for o in offers]

    def enqueue(self,site,key,at):
        i,reply = key
        o = self.offers[i]
        if not permitted(o.kind,o.dst,reply) or at>=self.expires[i]:
            return False
        jobs = self.queue[site]
        rank = 2 if reply and o.kind=='resident' else RANK[o.kind]
        limit = QUEUE_SIZE
        if rank>=2:
            limit -= self.reserve
        elif rank==1:
            limit -= self.alert_slots
        if len(jobs)>=limit:
            return False
        if self.share:
            rank = min(rank,3)
        jobs[key] = (rank if self.reserve else 0,at)
        self.c['queue_peak'] = max(self.c['queue_peak'],len(jobs))
        return True

    def receive(self,site,key,at):
        i,reply = key
        o = self.offers[i]
        if at>=self.expires[i] or not permitted(o.kind,o.dst,reply):
            return False
        if key in self.seen[site]:
            return True
        if site==(A if reply else o.dst):
            if reply:
                assert self.arrival[i]<at
                self.proof[i] = at
            else:
                self.arrival[i] = at
                if o.kind in REPLY and not self.enqueue(site,(i,True),at+30_000):
                    self.c['proof_refused'] += START<=o.born<END
        elif not self.enqueue(site,key,at):
            return False
        if site==B and not reply and o.dst==C:
            self.handoff[i] = at
        self.seen[site].add(key)
        return True

    def turn(self,x,y,now,data_ok,ack_ok):
        jobs = self.queue[x]
        if not jobs or (x,y) not in self.active_legs:
            return
        # After recovery, drain previously accepted work at D on its original leg.
        isolated = self.cut and CUT+3*w.B<=now<RESTORE+3*w.B
        # Only old comparison arms keep trying a declared-down leg. Resume on
        # the scheduled recovery, retaining original deadlines in the meantime.
        if self.deployment and isolated and (x,y) in ((A,B),(B,A)):
            return
        alternate = self.backup and (x==D or isolated)
        candidates = []
        for key,(rank,ready) in jobs.items():
            i,reply = key
            if not ready<=now<self.expires[i]:
                continue
            o = self.offers[i]
            table = ROUTES[alternate and (self.share_spare or o.kind in CRITICAL)]
            if table.get((x,A if reply else o.dst))==y:
                candidates.append((rank,ready,key))
        if not candidates:
            return
        selected,sizes = [],[]
        for _,_,key in sorted(candidates):
            n = 24 if self.offers[key[0]].kind=='sample' else 48
            if sum(sizes)+n>192:
                continue
            selected.append(key)
            sizes.append(n)
            if sum(sizes)==192:
                break
        size,air = parcel(*sizes)
        feedback = w.t.tr.rf(9,24)
        assert size<=216 and air+feedback+60_000<=SLOT
        self.air[x] += air
        scored = START<=now<END
        if scored:
            self.c['tx_us'] += air
            if D in (x,y):
                self.c['detour_us'] += air
                self.c['routine_detour'] += sum(self.offers[i].kind not in CRITICAL for i,_ in selected)
        self.c['parcels'] += scored
        self.c['alternate_tx'] += scored and D in (x,y)
        if not data_ok or (self.cut and {x,y}=={A,B} and CUT<=now<RESTORE):
            self.c['lost_data'] += scored
            return
        self.air[y] += feedback
        if scored:
            self.c['tx_us'] += feedback
            if D in (x,y):
                self.c['detour_us'] += feedback
        self.c['lost_ack'] += scored and not ack_ok
        # Feedback covers only accepted records. A lost bitmap leaves retry
        # work in custody. Duplicate arrivals cannot originate a second proof.
        for key in selected:
            if self.receive(y,key,now+air) and ack_ok:
                del jobs[key]

    def run(self,seed):
        rng = random.Random(seed+412085)
        due = sorted((o.ready,i) for i,o in enumerate(self.offers)
                     if o.ready is not None and o.ready<self.expires[i])
        pos = 0
        assert SLOT*len(TURNS)<=PERIOD
        for tick in range(START-H,END+H,PERIOD):
            for jobs in self.queue.values():
                for key in [key for key in jobs if tick>=self.expires[key[0]]]:
                    del jobs[key]
            while pos<len(due) and due[pos][0]<=tick:
                at,i = due[pos]
                if not self.enqueue(A,(i,False),at):
                    o = self.offers[i]
                    self.c[o.kind+'_refused'] += START<=o.born<END
                pos += 1
            for j,(x,y) in enumerate(TURNS):
                # Draw against the calendar even in idle and failed slots.
                self.turn(x,y,tick+j*SLOT,rng.randrange(100)>=3,rng.randrange(100)>=3)

    def score(self):
        counts = Counter()
        delays = []
        paired = Counter()
        for i,o in enumerate(self.offers):
            if not START<=o.born<END:
                continue
            tag = o.kind
            ready = o.ready is not None and o.ready<self.expires[i]
            arrival = self.arrival.get(i)
            proof = self.proof.get(i)
            counts[tag+'_n'] += 1
            counts[tag+'_ready'] += ready
            counts[tag+'_180'] += arrival is not None
            if arrival is not None:
                assert ready and o.born<=o.ready<arrival<self.expires[i]
                if o.dst==C:
                    assert self.handoff[i]<arrival
            if tag in REPLY:
                counts[tag+'_proof180'] += proof is not None
                counts[tag+'_proof60'] += proof is not None and proof-o.born<=60*S
                if proof is not None:
                    assert arrival is not None and arrival<proof<self.expires[i]
            if tag=='alert':
                paired[o.born,o.origin] += arrival is not None
                path = 'direct' if o.dst==B else 'transit'
                counts[path+'_n'] += 1
                counts[path+'_180'] += arrival is not None
                counts[path+'_proof180'] += proof is not None
                counts['handoff_180'] += i in self.handoff
                counts['handoff_60'] += i in self.handoff and self.handoff[i]-o.born<=60*S
                counts['alert_60'] += arrival is not None and arrival-o.born<=60*S
                if arrival is not None:
                    delays.append(arrival-o.born)
                if CUT<=o.born<RESTORE:
                    counts['window_n'] += 1
                    counts['window_180'] += arrival is not None
        assert counts['direct_n']==counts['transit_n']==len(paired)==384
        counts['both_180'] = sum(n==2 for n in paired.values())
        assert counts['transit_180']<=counts['handoff_180']<=counts['transit_n']
        counts['alert_p95_ms'] = (sorted(delays)[(95*len(delays)-1)//100]+999)//1000 if delays else ''
        counts['meets'] = int(1000*counts['alert_180']>=999*counts['alert_n'])
        counts['peak_peer_us'] = max(self.air.values())
        assert counts['peak_peer_us']<=1800*S and self.c['queue_peak']<=192
        for name in ('queue_peak parcels alternate_tx lost_data lost_ack proof_refused'.split()
                     + [kind+'_refused' for kind in TO]):
            counts[name] = self.c[name]
        return dict(sorted(counts.items()))


def replay(mix,seed,data,shed=False):
    offers,native_counts,trace = data
    all_offers = demand(offers,mix,seed)
    signature = w.signature((o.born,o.kind,o.origin,o.dst.region,o.ready or -1) for o in all_offers)
    for arm in (('share',) if shed else ARMS):
        model = Network(all_offers,arm)
        model.run(seed)
        yield dict(mix=mix,seed=seed,arm=arm,shed_repeats=int(shed),hours=2,trace=trace,peer_trace=signature,
                   **{'native_'+k:v for k,v in native_counts.items()},**model.score())


def trial(job):
    # Use separate rows because the native arrivals can change with admission.
    mix,seed,shed = job
    return list(replay(mix,seed,native(mix,seed,shed),shed))


def municipal_trial(job):
    mix,seed,cases = job
    offers,native_counts,trace = native(mix,seed,True)
    demands = demand(offers,mix,seed)
    results = []
    for label,cfg in cases:
        model = Network(demands,policy=cfg,cut=True)
        model.run(seed)
        counts = model.score()
        assert counts['queue_peak']<=QUEUE_SIZE
        assert cfg.backup or not model.c['alternate_tx']
        assert cfg.share_spare or not model.c['routine_detour']
        results.append(dict(mix=mix,seed=seed,arm=label,hours=2,trace=trace,
                            alert_slots=cfg.alert_slots,urgent_slots=cfg.urgent_slots,
                            backup=int(cfg.backup),share_spare=int(cfg.share_spare),
                            tx_us=model.c['tx_us'],detour_us=model.c['detour_us'],
                            routine_detour=model.c['routine_detour'],**counts))
    return results


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    p.add_argument('--mix',nargs='+',choices=MIX,default=list(MIX))
    p.add_argument('--workers',type=int,default=1)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--source',choices=('both','bounded','default'),help='Replay the original comparison arms')
    mode.add_argument('--backup',action='store_true',help='Enable the authorized municipal detour for alerts, urgent DMs and receipts')
    mode.add_argument('--compare-backup',action='store_true',help='Test backup, reserve sizes and sharing against identical outages')
    p.add_argument('--share-spare',action='store_true',help='Also permit routine work in spare detour turns')
    args = p.parse_args(argv)
    if args.source is None and 'placed' in args.mix and len(args.mix)==1:
        p.error('Use --source bounded for the alternate roster experiment')
    if args.share_spare and not args.backup:
        p.error('--share-spare requires --backup')
    jobs = [(mix,seed,shed) for shed in (False,True)
            for mix,seed in product(args.mix,args.seeds)
            if (not shed and args.source!='default') or
               (shed and args.source!='bounded' and mix!='placed')]
    worker = trial
    if args.source is None:
        cases = (('primary',Municipal()),('priority',Municipal(True)),('shared',Municipal(True,share_spare=True)),
                 ('small',Municipal(True,24,24)),('compact',Municipal(True,32,16)))
        if not args.compare_backup:
            cases = (cases[2 if args.share_spare else int(args.backup)],)
        jobs = [(mix,seed,cases) for mix,seed in product(args.mix,args.seeds) if mix!='placed']
        worker = municipal_trial
    if not __debug__ or not jobs or len(set(jobs))!=len(jobs) or args.workers<1:
        p.error('Use assertions, distinct cases and a positive worker count')
    with args.out.open('x',newline='') as f, Pool(args.workers) as pool:
        for j,rows in enumerate(pool.imap(worker,jobs)):
            if not j:
                writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
            print(*jobs[j][:2],[(r['arm'],r['alert_180'],r['alert_proof180']) for r in rows],flush=True)


if __name__=='__main__':
    main()
