#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Delivery and per-radio LoRa TX accounting for the two-valley study."""
import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_cadence as sr
import loracell_pass as valley
from loracell_overlap import Overlap
from loracell_pass import active, pipe, mesh, t, lc, B, H, S, START, END

HILLS = valley.HUBS
TOWNS = tuple(range(6,12))
BUSY = tuple(h+6 for h in valley.HEAVY)
ALL = tuple(range(36))
MESH = ('us','mediumfast','longfast')
CARRIER = sum(t.b.q.QK) * 80  # 18 beats per cycle, 4 h of independent PPS
assert len(t.b.q.QK) == 18


def measure(m, peer=None):
    c = valley.measure(m,peer)
    for group in m.groups:
        if not START <= group[0].born < END:
            continue
        close = group[0].born + H
        for post in group:
            src, dst = m.home[post.sender], next(iter(post.targets))
            if peer:
                born = peer.birth.get(post,close)
                delivered = peer.done.get(post,close)
                ack = peer.ack.get(post,close)
            else:
                born = post.born
                delivered = m.done.get(post.serial,close) if post in m.generated else close
                receipt = m.receipts.get(post)
                ack = m.done.get(receipt.serial,close) if receipt else close
            tags = []
            if src == dst:
                tags.append('hill' if src in HILLS else 'town' if src in TOWNS else 'leaf')
                if src in BUSY:
                    tags.append('busy')
            else:
                if src in TOWNS and dst in TOWNS:
                    tags.append('between_towns')
                if t.PARENT[src]//3 != t.PARENT[dst]//3:
                    tags.append('valley')
            for tag in tags:
                c[tag+'_planned_dm'] += 1
                c[tag+'_quick_dm'] += delivered < close and delivered-born <= B
                c[tag+'_proof_dm'] += ack < close
    assert c['valley_planned_dm'] == c['pass_n'] and c['valley_proof_dm'] == c['pass_proof']
    assert sum(c[k+'_quick_dm'] for k in ('hill','town','leaf')) == c['lag_local_ten']
    if peer:
        c['boards'] = len(ALL)
        air = peer.stations
        c['station_us'] = sum(air.values())
        c['client_us'] = c['tx_us'] - c['station_us']
    else:
        air = m.air_by_board
        for i in ALL:
            air[i,0] += CARRIER
        c['carrier_us'] = CARRIER*len(ALL)
        c['station_us'] = sum(air.values())
        c['tx_us'] = c['station_us'] + c['client_us']
        c['status_us'] = m.router.status_us
        assert c['station_us'] == sum(c[k+'_us'] for k in ('carrier','ctrl','down','triangle','feeder'))
        assert len(air) == m.test.boards
        assert c['status_us'] <= c['feeder_us'] + c['triangle_us']
    c['busiest_us'] = max(air.values())
    assert c['busiest_us'] <= 4*H
    return c


class Ledger(pipe.Router):
    def __init__(self,m):
        super().__init__(m)
        self.status_us = 0
        m.air_by_board = Counter({(i,k):0 for i in t.PARENT for k in range(m.test.radios_at(i))})

    def send(self,i,radio,up,now,width,sf,ends=None):
        before = self.c['up_us' if up else 'hub_us']
        super().send(i,radio,up,now,width,sf,ends)
        cost = self.c['up_us' if up else 'hub_us'] - before
        self.m.air_by_board[ends[0]] += cost
        if cost == t.tr.rf(sf,52):
            self.status_us += cost


class Meter(active.Trial):
    def tx(self,site,us,key):
        before = self.air[site]
        super().tx(site,us,key)
        if key != 'relay':
            self.air_by_board[site,0] += self.air[site] - before


def simulate(name, graph, seed, beats=None):
    if name in MESH:
        peer = Overlap(mesh.Profile(name,'festival',graph),seed)
        peer.run()
        return measure(peer.m,peer)
    classic = name in valley.PLANS
    run = active.Run('busy2','festival',name,graph)
    timetable = valley.calendar if classic else upgraded_calendar
    with t.model(run.case()), patch.object(lc,'timetable',lambda _,s,k:timetable(run,s,k)), \
         patch.object(pipe,'Router',Ledger):
        with patch.object(active,'Trial',Meter if classic else Regional):
            m = active.build(run,seed)
        assert m.guard==30000 and m.period==6 and m.radio.rx==m.radio.margin==0
        if beats:
            m.stop = m.first + beats
        if not classic:
            m.install()
        with patch.object(lc.frame.packed,'grant_size',active.grant if classic else m.grant):
            m.run().summary()
        lc.audit(m)
        if beats:
            return m
        assert len(m.issued) == m.stats['samples'] == 80 * valley.CLIENTS
        assert len(m.landed) == m.stats['sensor_core']
        return measure(m)


def job(args):
    name, seed, folder = args
    if folder:
        path = folder / f'{name}-{seed}.json'
        if path.exists():
            return Counter(json.loads(path.read_text()))
    with valley.fixture('uneven','bypass') as graph:
        if name in MESH + valley.PLANS:
            c = simulate(name,graph,seed)
        else:
            with patch.object(t,'Case',Deployment):
                c = simulate(name,graph,seed)
    if folder:
        with path.open('x') as f:
            json.dump(c,f)
    return c


@dataclass(frozen=True)
class Build:
    towns: tuple
    rapid_feeders: bool = False
    rapid_core: bool = False


BUILDS = {
    'two': Build((6,9), True, True),
    'four': Build(BUSY),
    'four-feeders': Build(BUSY, True),
    'four-fast': Build(BUSY, True, True),
    'six': Build(TOWNS),
    'six-fast': Build(TOWNS, True, True),
}


@dataclass(frozen=True)
class Deployment(valley.Region):
    def __post_init__(self):
        assert self.plan in BUILDS and self.graph == 'unevenbypass'

    @property
    def upgraded(self):
        return BUILDS[self.plan].towns

    def radios_at(self,i):
        if i in HILLS:
            return 2 + int(i+6 in self.upgraded)
        return 1 + int(i in self.upgraded)

    def feeders(self,tick,pair):
        # A selected SR access board can no longer share an SF7 exchange.
        # Keep the rotating SF7 opportunities for the remaining children.
        for h in HILLS:
            edges = [e for e,i in enumerate(valley.LEAVES)
                     if t.PARENT[i]==h and i not in self.upgraded]
            lanes = min(self.radios_at(h)-1,len(edges))
            for k in range(lanes):
                yield edges[((2*tick+pair)*lanes+k)%len(edges)],k


# Board 1 shares the short feeder turns at the hilltop. Leave room for
# all four shapes of the legacy sensor/management calendar.
FEEDER = (110000,515000,920000,1325000,1730000,2135000,
          3200000,3605000,4010000,4415000,5250000,6260000,
          6665000,7070000,7850000,8255000,8660000,9065000)
CORE = tuple(350000+400000*j for j in range(24))


def upgraded_calendar(run,shapes,tick):
    case = run.case()
    plan = BUILDS[case.plan]
    events = []
    for e in pipe.schedule(run.sync(),shapes,tick):
        k,r,at,n,w = e
        if k=='R' and r[0]==9:
            backbone = r[1][0][0] >= len(valley.LEAVES)
            if plan.rapid_core if backbone else plan.rapid_feeders:
                continue
        events.append(e)
    def turn(at,entries):
        events.append(('R',(9,tuple(entries)),at,1,t.tr.rf(9,216)+sr.GUARD))
    if plan.rapid_feeders:
        for j,at in enumerate(FEEDER):
            turn(at,((i-6,j%2==0,1,1,20+j) for i in case.upgraded))
    if plan.rapid_core:
        rounds = t.ROUNDS[case.graph]
        for j,at in enumerate(CORE):
            pairs = rounds[j//2%len(rounds)]
            turn(at,((t.links(case).index((x,y)),j%2==0,case.radios_at(x)-1,
                      case.radios_at(y)-1,40+j) for x,y in pairs))
    return sorted(events,key=lambda e:e[2])


class Regional(Meter,sr.Cadence):
    """Run the original mixed MR/SR plan alongside independent SR calendars."""
    def install(self):
        self.cadence = sr.THREE
        self.hot = self.test.upgraded
        self.normal = [i for i in self.sites['SR'] if i not in self.hot]
        self.all_sr = self.sites['SR']
        self.eligible_sr = set()
        self.owners = []
        self.costs = Counter()
        self.first_attempt = {}
        self.dice_maps = sr.random.Random(self.a.seed+11646)
        self.merged = {}
        for i,people in enumerate(self.talkers):
            users = sorted(people,key=lambda u:(self.radio.estimate[u],u)) if i in self.hot else []
            if i in self.hot:
                assert len(users)==24
                self.eligible_sr.update(users)
            self.owners.append([users[j::3] for j in range(3)])

    def tx(self,i,us,key):
        if key=='grant':
            self.current_site = i
        super().tx(i,us,key)

    def grant(self,*args):
        fn = self.cadence.grant if self.current_site in self.hot else active.grant
        return fn(*args)

    def prepare(self,beat):
        self.sites['SR'] = self.all_sr
        for i in self.hot:
            self.reserved[i].clear()
        active.Trial.prepare(self,beat)
        key = id(self.events)
        if key not in self.merged:
            template = [e for e in self.events if e[0]!='R' or isinstance(e[1][0],str)]
            program = sr.program(self.cadence,template,self.frame['start_us'])
            # Every upgraded leaf uses its second radio for all feeders.
            for k,r,_,_,_ in self.events:
                if k=='R' and r[0] in (7,9):
                    for e,_,lo,hi,_ in r[1]:
                        x,y = self.router.edges[e]
                        assert (x not in self.hot or lo) and (y not in self.hot or hi)
            special = [('R',('town',k,r,n),at,1,w) for k,r,at,n,w in program]
            self.merged[key] = sorted(self.events+special,key=lambda e:e[2])
        self.events = self.merged[key]
        self.wave_no = 0
        self.sites['SR'] = self.normal
        self.dual.difference_update(self.eligible_sr)
        self.hot_vacant = defaultdict(dict)
        for i in self.hot:
            self.allocated[i].clear()
            self.rescue[i] = [u for u in self.rescue[i] if u in self.primary]
            for j in (14,15):
                self.hot_vacant['SR',j][i] = self.vacant['SR',j].pop(i)
        self.repeat_grant(self.hot,self.eligible_sr)

    def upload(self,u,*args,**kw):
        if self.home[u] in self.hot and kw.get('primary'):
            kw['sensor_only'] = True
        return active.Trial.upload(self,u,*args,**kw)

    def extra_copy(self,d):
        if d.site in self.hot:
            return sr.Cadence.extra_copy(self,d)
        return active.Trial.extra_copy(self,d)

    def receive_down(self,d,*args):
        if d.site in self.hot:
            return sr.Cadence.receive_down(self,d,*args)
        return active.Trial.receive_down(self,d,*args)

    def return_limit(self,role):
        return active.Trial.return_limit(self,role)

    def listen_peer(self,p,i,*args):
        # The original staggered listener may be serving clients at this
        # time. Never grant unbooked simultaneous RX to either endpoint.
        if i not in self.hot and self.partner[i] not in self.hot:
            return super().listen_peer(p,i,*args)

    def trunk(self,role,start,width):
        if role[0]!='town':
            return active.Trial.trunk(self,role,start,width)
        _,k,r,n = role
        if k=='S':
            for i in self.hot:
                self.catchup(i,start,width)
        elif k=='P':
            for i in self.hot:
                for j,u in enumerate(self.primaries[i]):
                    if u not in self.reserve and self.records[u]:
                        self.upload(u,start+j*width,width,primary=True)
        elif k=='F':
            for i in self.hot:
                users = [u for u in self.rescue[i] if self.records[u] and self.hears(u)]
                for u in users:
                    self.upload(u,start,width,primary=True,collision=len(users)>1,robust=True)
        elif r[0]=='access':
            self.wave_no += 1
            self.assigned(start,self.cadence)
        elif r[0]=='local-d':
            previous = self.dl_pos
            self.dl_pos = {('SR',start%B):r[2]}
            for i in self.hot:
                tick,offset = divmod(start,sr.site.QUANTUM)
                center = sr.site.channel(i-len(t.HUBS),tick,offset+width>sr.site.QUANTUM)
                self.send_down(i,start,width,center)
            self.dl_pos = previous
        elif r[0]=='return':
            # Preserve the two protected urgent positions, while ordinary
            # receipts occupy the recipient's next assigned uplink.
            saved = self.vacant,self.turns_now
            self.vacant,self.turns_now = self.hot_vacant,defaultdict(dict)
            active.Trial.trunk(self,r,start,width)
            self.vacant,self.turns_now = saved
        elif r[0] in ('map','rescue'):
            self.sites['SR'] = self.hot
            self.staggered = False
            active.Trial.trunk(self,r,start,width)
            self.staggered = True
            self.sites['SR'] = self.normal
        else:
            assert r[0]=='copy'


PLANS = MESH + valley.PLANS + tuple(BUILDS)
SPLITS = ('lag_local','lag_remote')
AREAS = ('busy','hill','town','leaf','between_towns','valley')
TX = ('station','client','tx','carrier','ctrl','down','feeder','triangle','status')


def report(mode,seeds,runs):
    c = Counter()
    for run in runs:
        c.update(run)
    boards = runs[0]['boards']
    assert all(r['boards']==boards for r in runs)
    hours = 2*len(seeds)
    network = ('meshcore' if mode=='us' else 'meshtastic') if mode in MESH else 'loracell'
    row = dict(mode=mode,network=network,seeds=' '.join(map(str,seeds)),hours=hours,
               full_hours=2*hours,radios=boards,clients=valley.CLIENTS)
    for k in valley.FIELDS + ['fresh']:
        row[k] = c[k]
    for tag in SPLITS:
        for suffix in ('n','ten','minute','ok','proof','proof60'):
            row[tag+'_'+suffix] = c[tag+'_'+suffix]
    for tag in AREAS:
        for suffix in ('planned_dm','quick_dm','proof_dm'):
            row[tag+'_'+suffix] = c[tag+'_'+suffix]
    for k in ('all_planned','all_delivered','all_verified','samples'):
        row[k+'_h'] = round(c[k]/hours,4)
    for k in TX:
        row[k+'_s_h'] = (round(c[k+'_us']/(2*hours*S),5)
                         if mode not in MESH or k in TX[:3] else None)
    row['mean_tx_pct'] = round(100*c['station_us']/(2*hours*H*boards),5)
    row['max_tx_pct'] = round(100*max(r['busiest_us'] for r in runs)/(4*H),5)
    row['license'] = 'CC BY 4.0, Jonathan Yantis'
    return row


def rows(plans,seeds,results,singles):
    populations = {}
    for name in plans:
        runs = []
        for seed in seeds:
            c = next(results)
            pop = tuple(c[k] for k in ('all_planned','lag_local_n','lag_remote_n','pass_n',
                                        'samples','alarm_n','urgent_n','regional_wanted','group_wanted'))
            assert populations.setdefault(seed,pop)==pop
            assert c['lag_local_ten']+c['lag_remote_ten']==c['all_ten']
            assert c['lag_local_proof']+c['lag_remote_proof']==c['all_verified']
            assert c['tx_us']==c['station_us']+c['client_us']
            runs.append(c)
            singles.append(report(name,[seed],[c]))
        yield report(name,seeds,runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--per-seed',type=Path)
    parser.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS)
    parser.add_argument('--plans',nargs='+',choices=PLANS,default=PLANS)
    parser.add_argument('--cache',type=Path,help='use a new folder for each model revision')
    args = parser.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        parser.error('use assertions, positive worker count and distinct seeds')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    jobs = [(name,seed,args.cache) for name in args.plans for seed in args.seeds]
    singles = []
    if args.workers==1:
        sr.write(sys.stdout,rows(args.plans,args.seeds,map(job,jobs),singles))
    else:
        with Pool(args.workers,maxtasksperchild=6) as pool:
            sr.write(sys.stdout,rows(args.plans,args.seeds,pool.imap(job,jobs),singles))
    if args.per_seed:
        with args.per_seed.open('w',newline='') as f:
            sr.write(f,singles)


if __name__=='__main__':
    main()
