#!/usr/bin/env python3
# MIT. Original simulation outputs CC BY 4.0. See PROVENANCE.md.
"""Outer-site service profiles. One QK grant per ten seconds in every arm."""
import hashlib
import random
import math
from collections import Counter, defaultdict
from dataclasses import replace
from unittest.mock import patch

import loracell_waves as waves
from loracell_groups import ordered, pack, Queue, shared, t, lc, d, dl, START, END, H, S, B
from loracell_recovery import RECOVERY

F, C = waves.F, waves.C
UP, DOWN = 2_310_000, 2_910_000
ACCESS = 1_550_000
TOWN = (3_370_000, 6_580_000)
TAK_SITES = (8, 12)
LOAD = {'light':'eighth', 'busy':'plus', 'sensors':'eighth', 'spread':'eighth', 'atak':'eighth'}
PROFILES = ('5','10','30','30-single','stock')
BASE = shared.layout


def client_rows(rows, holes, start, old, pos, outer=False):
    """Keep all client positions. Interleave previous-beat return slots in small gaps."""
    if not outer:
        return list(waves.place(rows, holes, start, old, pos))
    fixed = {}
    for kind, offset in (('W',ACCESS), ('D',DOWN+2*F)):
        indices = [j for j,e in enumerate(rows) if e[0]==kind]
        for k,j in enumerate(indices[:2]):
            fixed[j] = offset+k*5*S
    last = max(j for j,e in enumerate(rows) if e[0]=='W')
    fixed[last] = waves.END_US-rows[last][3]*rows[last][4]
    out, rest, returns = [], [], []
    gaps = list(holes)

    def put(event, at):
        kind, role, original, n, w = event
        out.append((kind,role,at,n,w))
        if kind in ('D','F'):
            for i in range(n):
                if (role,original+i*w) in old:
                    pos[role,at+i*w] = old[role,original+i*w]
        elif kind=='R' and role[0]=='local-d':
            pos[role[1],at] = role[2]
        return at+n*w

    for j,e in enumerate(rows):
        if j in fixed:
            x = fixed[j]
            gaps.append((x,put(e,x)))
        elif e[0]=='R' and e[1][0]=='return':
            returns.append(e)
        else:
            rest.append(e)
    x = start
    for a,b in sorted(gaps)+[(waves.END_US, waves.END_US)]:
        assert x<=a
        for pool in (rest,returns):
            while pool and x+pool[0][3]*pool[0][4]<=a:
                x = put(pool.pop(0), x)
        x = b
    assert not rest and not returns
    for kind in ('W','D'):
        ordered_offsets = [e[2] for e in sorted(out,key=lambda e:e[2]) if e[0]==kind]
        assert any(x+5*S in ordered_offsets for x in ordered_offsets), (kind,ordered_offsets)
    return out


def booked(profile, tick, lane, second):
    """Return the outer site within its two-site lane, or None for no bulk service."""
    assert profile in PROFILES[:-1]
    if profile=='5':
        return lane
    if second:
        return None
    if profile=='10':
        return lane
    # Stagger the two sites sharing each hub board on different frames.
    # 30 books two consecutive parcels in the same pass. 30-single books one.
    phase = tick%3
    if phase<2 and (profile=='30' or lane==phase):
        return phase
    return None


def calendar(m):
    """Equal offsets on all 18 frame shapes, fixed backbone and busy town turns."""
    base, old = BASE(m)
    if m.profile=='stock':
        return base, old
    rows = waves.access(base)
    start = m.frame['start_us']
    outer = [(v+k*5*S,v+k*5*S+2*F) for v in (UP,DOWN) for k in (0,1)]
    town = [(v,v+3*F) for v in TOWN]
    events, pos = [], {}
    for i,holes in enumerate((outer+town,outer,town)):
        events.extend(client_rows(rows[i],sorted(holes),start,old,pos,i==1))
    assert sorted(pos.values())==sorted(old.values())
    # Three two-way town turns. All four hubs use board 0.
    def turn(at,sf,entries):
        if entries:
            events.append(('R',(sf,tuple(entries)),at,1,F if sf==7 else C))
    for k,v in enumerate(TOWN):
        for j in range(3):
            turn(v+j*F,7,[(h,k==0,0,0,30+3*k+j) for h in t.HUBS])
    for k in (0,1):
        for direction,offset in enumerate((UP, DOWN)):
            for lane in (0,1):
                site = booked(m.profile,m.tick,lane,k)
                emergency = False
                if k and m.profile.startswith('30') and m.tick%3!=lane:
                    # On a skipped frame leave a turn for time-critical traffic only.
                    site, emergency = lane, True
                if site is None:
                    continue
                slot = (90 if emergency else 10)+4*k+2*direction+lane
                entries = [(4*(1+site+2*board)+h,direction==0,0,board,slot)
                           for board in (0,1) for h in t.HUBS]
                turn(offset+k*5*S+lane*F,7,entries)
    # 18 SF9 backbone turns on dedicated hub boards, identical across profiles.
    times = [a+C*j for a,n in ((275000,4),(3260000,10),(8190000,4)) for j in range(n)]
    core = waves.order(m.test.graph)*2+waves.order(m.test.graph,1)
    for j,(at,links) in enumerate(zip(times,core,strict=True)):
        turn(at,9,[(m.router.edges.index((a,b)),up,1,1,120+j) for a,b,up in links])
    events.sort(key=lambda e:e[2])
    shared.validate(m,events,start)
    return events,pos


class Ledger(shared.Ledger):
    def forward(self,site,at,kind,expiry,targets,body):
        if getattr(body,'atak',False) and site in targets:
            if at<min(expiry,self.end):
                self.m.crews.arrive(site,at,body)
            return
        return super().forward(site,at,kind,expiry,targets,body)

    def send(self,i,radio,up,now,width,sf,ends=None):
        q = (self.up if up else self.down)[i]
        key = 'up_us' if up else 'hub_us'
        before, seq = self.c[key], q.custody.seq
        super().send(i,radio,up,now,width,sf,ends)
        if START<=now<END and self.edges[i][0]>=8:
            c = self.m.metered
            c['outer_us'] += self.c[key]-before
            c['outer_tx'] += self.c[key]!=before
            if up and not self.urgent_only:
                c['slots'] += 1
                if q.custody.seq>seq:
                    batch = q.custody.pending[seq]
                    assert batch.size<=216
                    c['packed'] += len(batch.items)
                    c['payload'] += batch.size-24
                elif self.c[key]!=before:
                    c['no_new_tx'] += 1

    def turn(self,role,now,width):
        sf, entries = role
        self.urgent_only = sf==7 and entries[0][-1]>=90
        if self.urgent_only:
            # Protect alarms and urgent messages without admitting ordinary work
            # in the off frames. Allow pending custody feedback in either direction.
            for e,up,*_ in entries:
                q = (self.up if up else self.down)[e]
                q.only_priority = True
        try:
            super().turn(role,now,width)
        finally:
            if self.urgent_only:
                for e,up,*_ in entries:
                    (self.up if up else self.down)[e].only_priority = False


def next_packet(q, now, cut, counts):
    if not getattr(q,'only_priority',False):
        return pack(q,now,cut,counts)
    retry = q.custody.due(cut)
    if retry:
        return retry if any(q.urgent(item[-1]) for item in retry.items) else None
    if not q.fast:
        return None
    hidden = q.queue
    try:
        q.queue = [[] for _ in hidden]
        return pack(q,now,cut,counts)
    finally:
        q.queue = hidden


class Service(ordered.Small):
    recovery_config = RECOVERY
    profile = workload = None

    def subscribers(self):
        super().subscribers()
        if self.workload in ('sensors','spread'):
            rng = random.Random(self.a.seed+789764)
            # Keep the native group and conversation rosters unchanged.
            for i in range(8,24):
                free = sorted(set(self.users[i])-self.enrolled)
                extra = rng.sample(free,52) if self.workload=='spread' else free[:52]
                assert len(extra)==52
                self.enrolled.update(extra)

    def install(self):
        super().install()
        self.metered = Counter()
        if self.workload=='atak':
            from loracell_window_tak import Crews
            self.crews = Crews(self,TAK_SITES,ACCESS,DOWN+2*F)
        else:
            self.crews = None

    def prepare(self,beat):
        super().prepare(beat)
        if self.crews:
            self.crews.prepare()

    def wave(self,i,now,n,width,occupied):
        if self.crews and self.crews.upload(i,now,width):
            return
        super().wave(i,now,n,width,occupied)

    def send_down(self,site,now,*args,**opts):
        if not self.crews or (site,now%B) not in self.crews.skip:
            return super().send_down(site,now,*args,**opts)

    def trunk(self,role,start,width):
        if self.crews and role[0]=='crew':
            self.crews.broadcast(role[1],start,width)
            return
        super().trunk(role,start,width)


def signature(items):
    return hashlib.sha256(repr(sorted(items)).encode()).hexdigest()


def metrics(m):
    reference = d.observe(m)
    c = Counter(reference['counts'])
    hist = defaultdict(Counter)
    for group in m.groups:
        if not START<=group[0].born<END:
            continue
        end = group[0].born+H
        for p in group:
            dst = next(iter(p.targets))
            outer = m.home[p.sender]>=8 or dst>=8
            c['outer_n'] += outer
            c['outer_remote_n'] += outer and m.home[p.sender]!=dst
            got = m.done.get(p.serial,end) if p in m.generated else end
            proof = m.receipts.get(p)
            ack = m.done.get(proof.serial,end) if proof else end
            if got<end:
                lag = got-p.born
                assert lag>0
                hist['dm'][math.ceil(lag/100000)] += 1
                c['dm10'] += lag<=10*S
                if outer and m.home[p.sender]!=dst:
                    hist['outer'][math.ceil(lag/100000)] += 1
            if ack<end:
                assert got<ack and proof.heard=={p.sender}
                hist['proof'][math.ceil((ack-p.born)/100000)] += 1
                c['proof60'] += ack-p.born<=60*S
    assert c['proof60']==c['lag_all_proof60'] and c['dm10']==c['lag_local_ten']+c['lag_remote_ten']
    assert sum(hist['dm'].values())==c['all_delivered']
    assert sum(hist['proof'].values())==c['all_verified']
    assert len(m.issued)==m.stats['samples']==getattr(m,'expected_samples',80*len(m.enrolled))
    for key in m.issued:
        u,at = key
        if START<=at<END and key in m.landed:
            lag = m.landed[key]-at
            assert lag>=0
            hist['sample'][math.ceil(lag/100000)] += 1
            c['fresh'] += lag<180*S
    assert sum(hist['sample'].values())==c['landed']
    c['alarm180'] = sum(m.alarm_done.get(p,p.born+H)-p.born<=180*S for p in m.alarms if START<=p.born<END)
    c['clients'] = len(m.enrolled)
    c['tower_us'] = sum(m.air_by_board.values())
    c['client_us'] = m.stats['client_us']
    c['peak_us'] = m.peak
    c['feed_us'] = m.router.stage['feeder']
    c['relay_us'] = m.stats['relay_us']
    c['q_peak'] = max(q.peak for q in m.router.up+m.router.down)
    c.update(m.metered)
    if m.crews:
        m.crews.score(c,hist)
    return dict(trace=reference['trace'],samples_trace=signature(m.issued),
                groups_trace=signature((p.born,p.sender,repr(p.targets)) for p in m.group_offer),
                priority_trace=signature((p.born,p.sender,repr(p.targets)) for p in m.alarms|m.urgent_posts),
                crew_trace=m.crews.trace if m.crews else '', clients=c['clients'],counts=c,hist=hist)


def trial(job):
    load,profile,graph,seed = job
    assert load in LOAD and profile in PROFILES
    assert load!='atak' or profile in ('5','10','30')
    plan = 'range4'
    spec = replace(shared.PLANS[plan],gather=True)
    with patch.dict(t.LOADS,dl.LEVELS), patch.dict(shared.PLANS,{plan:spec}), \
            patch.object(shared,'Packed',Service), patch.object(Service,'profile',profile), \
            patch.object(Service,'workload',load), patch.object(Queue,'next_packet',next_packet), \
            patch.object(lc.load,'demand',d.demand), patch.object(shared,'Ledger',Ledger), \
            patch.object(shared,'layout',calendar):
        m = shared.run_model(plan,graph,LOAD[load],seed)
        result = metrics(m)
    return dict(workload=load,profile=profile,graph=graph,seed=seed,hours=2,boards=m.test.boards,**result)


if __name__=='__main__':
    import sys
    if not __debug__:
        raise SystemExit('Assertions required')
    row = trial((*sys.argv[1:4],int(sys.argv[4])))
    print(row['counts'])
