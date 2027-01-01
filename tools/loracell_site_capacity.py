#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation tables CC BY 4.0.
"""Measure one service between two peer sites. All radio counts are per site."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from loracell_recovery import RecoveryOps, RECOVERY
from loracell_repair_order import OrderedRepairs
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_site as v
from loracell_dedicated import applications, readings, save, fill, Swift, SEEDS, policy, w
from loracell_site import t, tr, lc, active, B, S, H, START, END


@dataclass(frozen=True)
class Profile:
    cells: int
    lanes: int
    pairs: int
    clients: int
    rate: int
    service: str
    path: str
    packing: str = 'standard'
    repair: bool = True

    @property
    def graph(self):
        return f'paired{self.cells}x{self.lanes}x{self.pairs}'

    def __post_init__(self):
        if not (1 <= self.cells <= 4 and self.lanes >= 0 and self.cells+self.lanes <= 8
                and self.clients % self.cells == 0 and 4 <= self.clients//self.cells <= 128
                and self.pairs in (2, 4, 6) and self.path in ('site', 'peer')
                and (self.path == 'peer') == bool(self.lanes)
                and self.service in ('dm', 'sensors', 'link')
                and self.packing in ('standard','full')
                and (self.service != 'link' or self.lanes)
                and (self.rate in (1,2,3,4) if self.service=='sensors' else
                     self.rate in (24,48) if self.service=='link' else
                     self.rate > 0 and self.rate % 3 == 0)):
            raise ValueError('invalid site profile')


def opportunities(pairs):
    # Repeat both halves exactly five seconds apart. Keep the start of the
    # authorization frame clear. No double booking even on a full reversal.
    times = [half*5*S + 510000 + j*900000 + d*405000
             for half in (0,1) for j in range(pairs//2) for d in (0,1)]
    assert len(times)==2*pairs and times[-1]+w.C <= B
    assert min(b-a for a,b in zip(times,times[1:])) >= max(v.QUANTUM,w.C)
    return times


def certify(p):
    # Two distinct sites, one common 32-carrier pool. As in the original
    # venue proof, reserve both ordinary and straddling access bursts.
    n = 2*p.cells
    assert len(set(v.ORDER)) == 32
    assert min(b-a for a,b in zip(sorted(v.ORDER), sorted(v.ORDER)[1:])) >= 2
    for tick in range(32):
        offsets = list(range(n))
        for i in range(n+p.lanes):
            offsets.extend((n+2*i,n+2*i+1))  # previous straddler, current
        carriers = [v.ORDER[(tick+offset)%32] for offset in offsets]
        assert len(set(carriers)) == len(carriers)
    assert tr.rf(9,216)+30000 == w.C <= v.QUANTUM
    return len(carriers)


def calendar(p, run, shapes, tick):
    rows = [e for e in v.pipe.schedule(run.sync(),shapes,tick)
            if not (e[0]=='R' and e[1][0] in (7,9))]
    if p.lanes:
        for j,at in enumerate(opportunities(p.pairs)):
            paths = tuple((i,j%2==0,i+1,i+1,8+j//2) for i in range(p.lanes))
            rows.append(('R',(9,paths),at,1,w.C))
    return sorted(rows,key=lambda r:r[2])


def flows(p):
    def generate(m,rates,local,rng):
        for site in (0,1):
            yield from [(site,site if not p.lanes else 1-site)] * (p.rate*4//6)
    return generate


class Trial(active.Trial):
    def install(self):
        applications(self)
        # Repeated downlinks can leave two requests with the same serial.
        # Use the established tie-break instead of the allocator's set order.
        for inbox in self.request:
            assert not inbox
            inbox.default_factory = OrderedRepairs

    def prepare(self,beat):
        self.router.floor = self.tick*B-40000
        super().prepare(beat)
        readings(self,beat)

    def collected(self,reading,site,now):
        target = 1-site%2 if self.params.lanes else site%2
        self.router.forward(site,now,tr.SENSOR,now+180*S,(target,),reading)

    def tx(self,site,us,key):
        # Dedicated relay airtime belongs on its own board. Keep the base
        # access-radio rolling limit, charge each relay independently below.
        super().tx(site,us,key)
        if key=='relay':
            self.air[site] -= us


class Repair(RecoveryOps,Trial):
    # Use the normal bounded receipt cache and probes. No MR hub slots here.
    recovery_config = replace(RECOVERY,recovery=False)


class Router(v.LocalRouter):
    def __init__(self,m):
        super().__init__(m)
        self.airtime = defaultdict(deque)
        self.rolling = Counter()
        self.relay_peak = 0

    def send(self,i,radio,up,now,width,sf,ends=None):
        key = 'up_us' if up else 'hub_us'
        before = self.c[key]
        super().send(i,radio,up,now,width,sf,ends)
        delta = self.c[key]-before
        assert 0 <= delta <= width-30000
        board = ends[0]
        q = self.airtime[board]
        while q and q[0][0] <= now-H-B:
            self.rolling[board] -= q.popleft()[1]
        q.append((now,delta))
        self.rolling[board] += delta
        self.relay_peak = max(self.relay_peak, self.rolling[board])
        assert self.relay_peak <= 1800*S


def score(m,p,seed):
    counts = Counter()
    for g in m.groups:
        if not START<=g[0].born<END:
            continue
        close = g[0].born+H
        for msg in g:
            src = m.home[msg.sender]
            dst = next(iter(msg.targets))
            assert (src%2 != dst%2) == bool(p.lanes)
            route = 'peer' if p.lanes else 'lan' if src!=dst else 'cell'
            counts['planned'] += 1
            counts[route] += 1
            end = m.done.get(msg.serial,close) if msg in m.generated else close
            proof = m.receipts.get(msg)
            ack = m.done.get(proof.serial,close) if proof else close
            if end<close:
                assert msg.born<m.ups[msg]<=msg.at_cell<end and msg.heard==set(msg.targets[dst])
                counts['delivered'] += 1
                counts['ten'] += end-msg.born<=10*S
            if ack<close:
                assert end<ack and proof.heard=={msg.sender}
                counts['verified'] += 1
                counts['proof60'] += ack-msg.born<=60*S
    assert not (m.alarms or m.group_offer or m.urgent_posts)
    assert len(m.issued)==m.stats['samples']==2*p.clients*80*m.batch
    assert len(m.landed)==m.stats['sensor_core']
    for u,born in m.issued:
        if START<=born<END:
            counts['samples'] += 1
            if (u,born) in m.landed:
                lag = m.landed[u,born]-born
                assert lag>=0
                counts['landed'] += 1
                counts['fresh'] += lag<180*S
    assert counts['samples']==2*p.clients*40*m.batch
    assert bool(counts['planned']) == (p.service=='dm')
    return counts


def saturated(m,p):
    """Always-ready source, one SF9 lane per matched pair, both directions."""
    r = m.router
    seen = set()
    sent = 0
    counts = Counter()
    kind = tr.SENSOR if p.rate==24 else tr.DATA
    limit = (8 if p.packing=='full' else 7) if p.rate==24 else 4
    def received(item,up,i,at):
        _,k,expires,_,serial = item
        assert serial not in seen and k==kind
        seen.add(serial)
        if START<=at<END and at<expires:
            counts['forward' if up else 'reverse'] += 1
    times = opportunities(p.pairs)
    with patch.object(r,'deliver',received):
        for tick in range(m.first,m.stop):
            m.tick = tick
            for j,offset in enumerate(times):
                now = tick*B+offset
                up = j%2==0
                queues = r.up if up else r.down
                for q in queues:
                    while q.n<limit:
                        sent += 1
                        q.put((now-r.stage_us,kind,now+H,(),sent),r.c)
                entries = [(i,up,i+1,i+1,8+j//2) for i in range(p.lanes)]
                r.turn((9,entries),now,w.C)
    max_records = (END-START)//B*p.pairs*p.lanes*limit
    assert 0 < counts['forward'] <= max_records and 0 < counts['reverse'] <= max_records
    assert len(seen) <= sent and m.stats['relay_us']==r.c['up_us']+r.c['hub_us']
    return dict(**vars(p),level=f'{p.cells}+{p.lanes}',graph=p.path,seed=m.a.seed,hours=2,sites=2,
                **counts,ceiling=max_records,relay_peak_us=r.relay_peak,
                **{k:r.c[k] for k in ('bus_tries','bus_missed','bus_retries',
                                      'rf_tx','erased','retry','filled')})


def trial(job):
    p,seed = job
    certify(p)
    run = active.Run('busy2','event','split',p.graph)
    with v.venue(p), patch.object(t,'flows',lambda _:flows(p)), t.model(run.case()), \
            patch.object(v.pipe,'Router',Router), patch.object(active,'Trial',Repair if p.repair else Trial), \
            patch.object(lc,'timetable',lambda _,s,k:calendar(p,run,s,k)), policy('idle'), \
            patch.object(w.Queue,'next_packet',fill if p.packing=='full' else w.next_packet):
        m = active.build(run,seed)
        assert m.guard==30000 and m.radio.rx==m.radio.margin==0 and m.expedite
        assert len(m.enrolled)==2*p.clients
        m.params = p
        m.batch = p.rate if p.service=='sensors' else 0
        for q in m.router.up+m.router.down:
            assert isinstance(q,w.Queue)
            q.custody = Swift()
        if p.service=='link':
            return saturated(m,p)
        m.install()
        with patch.object(lc.frame.packed,'grant_size',active.grant):
            m.run().summary()
        lc.audit(m)
        c = score(m,p,seed)
        r = m.router
        assert m.stats['relay_us'] == r.c['up_us']+r.c['hub_us']
        assert p.lanes or not r.c['rf_tx']
        return dict(**vars(p),level=f'{p.cells}+{p.lanes}',graph=p.path,seed=seed,hours=2,sites=2,
                    **{k:c[k] for k in ('planned','cell','lan','peer','delivered','ten','verified',
                                        'proof60','samples','landed','fresh')},
                    access_peak_us=m.peak,relay_peak_us=r.relay_peak,
                    **{k:r.c[k] for k in ('bus_tries','bus_missed','bus_retries','intra_ip',
                                         'rf_tx','erased','retry','filled')},
                    q_peak=max(q.peak for q in r.up+r.down))


def profiles(suite):
    if suite == 'speed':
        for lanes in (2,4):
            for rate in (3000,3600,4200,4500):
                yield Profile(4,lanes,6,96,rate,'dm','peer')
        for rate in (5100,5250):
            yield Profile(4,2,6,96,rate,'dm','peer')
        for rate in (750,900,1050):
            yield Profile(1,0,2,24,rate,'dm','site')
    elif suite == 'spacing':
        for lanes,pairs in ((2,6),(3,4),(3,6),(4,4)):
            for rate in ((5100,5250) if lanes==4 else (4800,5400)):
                yield Profile(4,lanes,pairs,96,rate,'dm','peer')
        for rate in (1350,1500,1650):
            yield Profile(1,0,2,24,rate,'dm','site')
        for rate in (600,900,1200,1500):
            yield Profile(1,1,2,24,rate,'dm','peer')
    elif suite == 'tuning':
        for lanes,pairs in ((1,4),(1,6),(2,4),(4,4),(4,6)):
            yield Profile(4,lanes,pairs,96,4800,'dm','peer')
        for rate in (5400,6000,6600):
            yield Profile(4,4,4,96,rate,'dm','peer')
            yield Profile(4,0,2,96,rate,'dm','site')
        for batch in (2,3):
            yield Profile(4,4,4,512,batch,'sensors','peer','full')
            yield Profile(4,0,2,512,batch,'sensors','site')
        for lanes in (0,4):
            yield Profile(4,lanes,2,96,4800,'dm','peer' if lanes else 'site',repair=False)
    elif suite == 'links':
        for lanes,pairs in product((1,4),(2,4,6)):
            for size,packing in ((48,'standard'),(24,'standard'),(24,'full')):
                yield Profile(4,lanes,pairs,96,size,'link','peer',packing)
    elif suite == 'access':
        for cells in (1,2,4):
            for rate in (600,1200,1800,2400,3600,4800):
                yield Profile(cells,0,2,24*cells,rate*cells,'dm','site')
            if cells!=4: yield Profile(cells,0,2,96,1800,'dm','site')
    elif suite == 'cross':
        for cells,lanes in ((1,1),(2,1),(2,2),(4,1),(4,2),(4,3),(4,4),(3,5),(2,6),(1,7)):
            yield Profile(cells,lanes,2,96,4800,'dm','peer')
        for lanes,pairs in ((1,2),(1,4),(1,6),(2,4),(4,2),(4,4),(4,6)):
            for rate in (1200,2400,7200,9600):
                yield Profile(4,lanes,pairs,96,rate,'dm','peer')
    elif suite == 'meters':
        for cells,lanes in ((1,0),(2,0),(4,0),(1,1),(4,1),(4,2),(4,4)):
            for batch in (1,4):
                yield Profile(cells,lanes,2,128*cells,batch,'sensors','peer' if lanes else 'site')
        for pairs,packing in product((2,4,6),('standard','full')):
            if (pairs,packing)!=(2,'standard'):
                yield Profile(4,4,pairs,512,4,'sensors','peer',packing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('suite',choices=('access','cross','meters','links','tuning','spacing','speed','custom'))
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    parser.add_argument('--service',choices=('dm','sensors','link'),default='dm')
    parser.add_argument('--cells',type=int,default=4)
    parser.add_argument('--lanes',type=int,default=4)
    parser.add_argument('--pairs',type=int,default=2)
    parser.add_argument('--clients',type=int,default=96)
    parser.add_argument('--rates',nargs='+',type=int,help='DMs/h/site or readings per appointment or link bytes')
    parser.add_argument('--packing',choices=('standard','full'),default='standard')
    parser.add_argument('--no-repair',action='store_true')
    args=parser.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        parser.error('Require assertions, positive worker count and distinct seeds')
    if args.suite=='custom':
        if not args.rates:
            parser.error('specify --rates for a custom sweep')
        cases=[Profile(args.cells,args.lanes,args.pairs,args.clients,rate,args.service,
                       'peer' if args.lanes else 'site',args.packing,not args.no_repair)
               for rate in args.rates]
    else:
        cases=list(profiles(args.suite))
    if len(set(cases))!=len(cases):
        parser.error('duplicate workload')
    args.output.mkdir(parents=True)
    with Pool(args.workers) as pool:
        save(args.output/'trials.csv',pool.imap(trial,product(cases,args.seeds)))


if __name__=='__main__':
    main()
