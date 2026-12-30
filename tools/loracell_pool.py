#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Shared SR access at two venues. Preserve the existing causal QK-TDMA model."""
import argparse
from collections import Counter
import csv
from dataclasses import dataclass, replace
import hashlib
from heapq import heappop, heappush
from multiprocessing import Pool
import random
import sys
from unittest.mock import patch

import loracell_cadence as cd
from loracell_cadence import site, active, lc, t, b, B, H, S, START, END
from loracell_dynamic import PEAK
from loracell_routes import GapSet, rec

CUT = START + H//2
REPAIR = CUT + H//4
DETECT = 2  # missing 10 s service beats before substituting another board
SEEDS = lc.SEEDS
PLAN = cd.THREE
LICENSE = "CC BY 4.0, Jonathan Yantis"


@dataclass(frozen=True)
class Study:
    radios: int
    mode: str
    rate: int
    failure: bool
    mixed: bool = False
    catchup: bool = False
    fixed_size: bool = False

    @property
    def config(self):
        # One separate LoRa backhaul board per venue, six paired turns.
        return site.Setup(self.radios, 1, 6, 96 if self.fixed_size else 24*self.radios, self.rate//2)

    def grant(self,role,history,winners,packed):
        extra = int(self.mode!='fixed' and self.radios>1) + int(self.catchup)
        bits = (self.config.clients//self.radios-1).bit_length()
        if role!='SR' or (not extra and bits==5):
            return PLAN.grant(role,history,winners,packed)
        # One extra byte for the live calendar mask on each page.
        for depth in range(4,-1,-1):
            names = winners + (sum(list(history)[-depth:]) if depth else 0)
            size = 111+9+extra+(bits*names+7)//8
            if size<=152:
                return size,depth
        raise ValueError("shared page overflow")


def offered(study):
    """60% of endpoint draws favor one quarter of clients. Change each half hour."""
    def generate(m, rates, pattern, participants):
        rng = random.Random(m.a.seed+7915)
        people = [sum(participants[i::2], []) for i in range(2)]
        def pick(area, when, avoid=None):
            users = people[area]
            quarter = ((when-CUT)//(H//2)+area) % 4
            hot = rng.random() < .60
            count = len(users)//4
            while True:
                k = rng.randrange(count if hot else 3*count) + (0 if hot else count)
                rank = (quarter*count+k) % len(users)
                if study.mixed:
                    rank = (rank%study.radios)*(len(users)//study.radios) + rank//study.radios
                u = users[rank]
                if u != avoid:
                    return u
        for tick, batch in m.traffic.items():
            m.traffic[tick] = [p for p in batch if p.topic not in lc.sb.PRIVATE]
        for src,dst in site.traffic(study.config)(m,rates,False,rng):
            hour = 17 + rng.randrange(4)
            peak = (3*src+5*hour)%12
            block = rng.choices(range(12), [PEAK if k==peak else (12-PEAK)/11 for k in range(12)])[0]
            when = hour*H + block*(H//12) + rng.randrange(H//12)
            u = pick(src,when)
            v = pick(dst,when,u)
            for j in range(6):
                if j:
                    when += rng.choice((5,10,15,20,30,45,60,90))*S
                now = 17*H+(when-17*H)%(4*H)
                p = b.Post(now,u,'local' if m.home[u]==m.home[v] else 'routed',
                           {m.home[v]:(v,)},0,now+H)
                m.traffic[now//B].append(p)
                u,v = v,u
        for n,p in enumerate(sorted((p for ps in m.traffic.values() for p in ps),key=lambda p:p.born),1):
            p.serial = n
    return generate


def silent(study, tick):
    """Omit one complete calendar. Stagger phase against 3 and 18 beat polls."""
    if not study.failure or not CUT <= tick*B < REPAIR:
        return None
    k = tick-CUT//B
    if study.mode=='fixed' or k<DETECT or study.radios==1:
        return 0
    return 2*((k+k//18)%study.radios)


def retries(seats, clients):
    """One preassigned spare P position per sensor, after its ordinary turn."""
    rows = sorted(b.ROWS)
    place = {(tick,j):seats[8*b.ROWS[tick]+j+1] for tick in rows for j in range(7)}
    idle = {k for k,u in place.items() if u not in clients}
    table = {}
    for u in sorted(clients):
        primary = rows[seats.index(u)//8]
        # Prefer an odd offset to diversify exposure to alternate silent beats.
        choices = [(dt%2==0,dt,j,k) for k,j in idle
                   if 2 <= (dt:=(k-primary)%18) <= 8]
        if choices:
            _,_,j,k = min(choices)
            idle.remove((k,j))
            table[k,j] = u
    return table


class PoolTrial(cd.Cadence):
    off = None
    recovery_config = rec.POLICIES['mask']
    assigned_gaps = rec.Recovery.assigned_gaps

    def configure_pool(self, study):
        for req in self.request:
            assert not req
            req.default_factory = GapSet
        self.study_pool = study
        self.blocks = len(self.talkers[0])//24
        if self.blocks==1:
            self.configure_rounds(PLAN)
        else:
            # A larger population shares the same 72 positions per beat.
            self.configure_rounds(replace(PLAN,fixed=False))
            self.cadence = PLAN
            self.ranks = []
            for users in self.talkers:
                order = sorted(users,key=lambda u:(self.radio.estimate[u],u))
                count = 3*self.blocks
                self.ranks.append([order[j::count] for j in range(count)])
        self.index = {u:n for people in self.talkers for n,u in enumerate(people)}
        self.all_sites = list(self.sites['SR'])
        self.plan_trace = hashlib.sha256()
        for group in self.groups:
            p = group[0]
            self.plan_trace.update(str((p.born,p.sender,p.targets,
                                        [self.replies[x][1] for x in group[:-1]])).encode())
        self.by_radio = Counter()
        self.window_power = Counter()
        self.max_power = 0
        self.outage = Counter()
        if study.catchup:
            self.spare_positions = [retries(seats,set(people)) for seats,people
                                    in zip(self.users,self.talkers)]
        return self

    def assigned(self,start,plan):
        if self.blocks>1:
            first = 3*((self.tick*3+(self.wave_no-1)//3)%self.blocks)
            self.owners = [ranks[first:first+3] for ranks in self.ranks]
        return super().assigned(start,plan)

    def prepare(self, beat):
        for board in self.all_sites:
            self.window_power[board] -= self.by_radio.pop((board,self.tick-360),0)
        self.off = silent(self.study_pool,self.tick)
        self.sites['SR'] = [i for i in self.all_sites if i!=self.off]
        self.booking = {i:i for i in self.sites['SR']}
        if self.off is not None:
            if self.off:
                self.booking[0] = self.off
            assert 0 not in self.booking.values()
            self.outage[self.off] += 1
        assert len(self.booking)==len(set(self.booking.values()))
        super().prepare(beat)
        if self.study_pool.catchup and beat in b.ROWS:
            for i in self.sites['SR']:
                for j in range(7):
                    u = self.spare_positions[i].get((beat,j))
                    if u is None:
                        continue
                    assert self.primaries[i][j] not in self.enrolled and j not in self.loans[i]
                    self.primaries[i][j] = u
                    if self.records[u]:
                        self.check.add(u)

    def upload(self,u,*args,**kw):
        extra = kw.get('primary') and u not in self.primary
        before = self.stats['client_us']
        super().upload(u,*args,**kw)
        if extra and self.stats['client_us']>before:
            self.costs['catchup_air'] += self.stats['client_us']-before
            self.costs['catchup_tx'] += 1

    def hears(self,u):
        return self.home[u]!=self.off and super().hears(u)

    def receives(self,u):
        return self.home[u]!=self.off and super().receives(u)

    def tx(self,i,us,key):
        # Let grant encoding advance its ledger even if the service turn is dark.
        before = self.air[i]
        if i==self.off and key=='grant':
            grants = self.grant_cost.copy()
        super().tx(i,us,key)
        cost = self.air[i]-before
        if i==self.off and key!='relay':
            assert key in ('grant','mgmt','page'),key
            self.air[i] -= cost
            self.stats[key+'_us'] -= cost
            self.audit_access['SR'][key] -= cost
            if key=='grant':
                self.grant_cost = grants
            return
        if key!='relay':
            board = self.booking[i]
            window = self.by_radio
            window[board,self.tick] += cost
            self.window_power[board] += cost
            self.max_power = max(self.max_power,self.window_power[board])
            assert self.max_power<=1800*S

    def record(self,u,lane,before,collision):
        if self.stats['client_us']!=before:
            assert self.home[u]!=self.off
        return super().record(u,lane,before,collision)

    def trunk(self,role,start,width):
        if role[0]=='local-d' and self.study_pool.mode=='pool' and self.study_pool.radios>1:
            return self.crossbar(role[2],start,width)
        return super().trunk(role,start,width)

    def crossbar(self,j,at,width):
        # One RX per client. Keep five rounds on home pages for all group
        # listeners. In four private rounds every client can precompute the
        # tuned radio from its rank, page and round. No client queue oracle.
        for area in (0,1):
            ids = [i for i in self.sites['SR'] if i%2==area]
            if not ids:
                continue
            if j%2==0 or len(ids)==1:
                for i in ids:
                    self.pool_down(i,at,width)
                continue
            queues = {i:[] for i in ids}
            for i in ids:
                # Reclassify only already available work. Future jobs and
                # unannounced arrivals cannot enter the current downlink.
                pending = self.dl[i]
                while pending and pending[0][0]<=at:
                    due,n,pri,d = heappop(pending)
                    heappush(self.scheduled[i],(pri,due,n,d))
                leave = []
                while self.scheduled[i]:
                    entry = heappop(self.scheduled[i])
                    pri,due,n,d = entry
                    if d.post.expires<=at:
                        continue
                    if d.post.topic not in lc.sb.PRIVATE:
                        leave.append(entry)
                        continue
                    u = lc.sb.target(d)
                    k = (self.index[u]+i//2+j//2+self.tick)%len(ids)
                    board = ids[k]
                    if i!=board and due>at-12000:
                        leave.append(entry)
                    else:
                        heappush(queues[board],entry)
                for e in leave:
                    heappush(self.scheduled[i],e)
            for board in ids:
                if not queues[board]:
                    continue
                # The base packer still charges up to two objects and uses
                # the original job owner to return receipts and gap requests.
                original = self.scheduled[board]
                self.scheduled[board] = queues[board]
                self.pool_down(board,at,width)
                self.scheduled[board] = original
            for q in queues.values():
                for entry in q:
                    heappush(self.scheduled[entry[-1].site],entry)

    def pool_down(self,i,at,width):
        if self.dl[i] or self.scheduled[i] or self.robust_dl[i]:
            tick,off = divmod(at,site.QUANTUM)
            self.send_down(i,at,width,site.channel(i,tick,off+width>site.QUANTUM))


def trial(study,seed):
    cfg = study.config
    site.certify(cfg.cells,cfg.lanes,cfg.pairs)
    with site.venue(cfg), patch.object(lc.load,'demand',offered(study)):
        run = active.Run('sync','event','split',cfg.graph)
        with t.model(run.case()),patch.object(lc,'timetable',lambda _,s,k:site.calendar(cfg,run,s,k)), \
             patch.object(active,'Trial',PoolTrial):
            m = active.build(run,seed).configure_pool(study)
            assert m.guard==30000 and m.period==6 and m.radio.margin==m.radio.rx==0
            with patch.object(lc.frame.packed,'grant_size',study.grant):
                m.run().summary()
            lc.audit(m)
            assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
            assert len(m.landed)==m.stats['sensor_core']
            assert sum(m.outage.values())==(90 if study.failure else 0)
            return measure(m)


def measure(m):
    c = cd.measure(m)
    c['access_peak_us'] = m.max_power
    for group in m.groups:
        p = group[0]
        if not CUT<=p.born<REPAIR:
            continue
        dst = next(iter(p.targets))
        x = m.home[p.sender]
        if min(dst,x)!=0:
            continue
        c['affected'] += 1
        c['affected10'] += m.done.get(p.serial,END+H)-p.born <= B
        for q in group:
            receipt = m.receipts.get(q)
            c['affected_verified'] += receipt is not None and m.done.get(receipt.serial,END+H)<p.born+H
    return m.plan_trace.hexdigest(),c


FIELDS = ('all_planned all_verified all_ten dialogs return6 area_n area_ten area_proof '
          'bridge_n bridge_ten bridge_proof venue_weak_n venue_weak_ten regional_wanted '
          'regional60 regional_heard group_wanted group_heard samples fresh landed '
          'alarm_n alarm_done urgent_n urgent_verified affected affected10 affected_verified '
          'access_peak_us ctrl_us down_us client_us bus_missed retry catchup_air catchup_tx').split()


def run(arg):
    st,seed = arg
    trace,c = trial(st,seed)
    assert c['all_ten']==c['bridge_ten']+c['area_ten']
    return dict(radios=st.radios, clients=st.config.clients, policy=st.mode,
                target=st.rate, failure=int(st.failure), mixed=int(st.mixed), catchup=int(st.catchup),
                seed=seed, trace=trace, **{k:c[k] for k in FIELDS}, license=LICENSE)


def cases(panel):
    for r in (1,2,4):
        rate=2400*r
        if panel=='main':
            for cut in (False,True):
                yield Study(r,'fixed',rate,cut)
                if r>1:
                    yield Study(r,'pool',rate,cut)
                    if cut:
                        yield Study(r,'rotate',rate,True)
        if panel=='mixed' and r>1:
            for cut in (False,True):
                for mode in ('fixed','pool'):
                    yield Study(r,mode,rate,cut,True)
        if panel=='protect':
            for cut in (False,True):
                for mode in (('fixed','pool') if r>1 else ('fixed',)):
                    yield Study(r,mode,rate,cut,catchup=True)
        if panel=='check96' and r>1:
            for cut in (False,True):
                for mode in ('fixed','pool'):
                    yield Study(r,mode,4800,cut,catchup=True,fixed_size=True)
        if panel=='scale':
            for target in ((2400,4800,9600) if r==1 else (4800,9600) if r==2 else (4800,)):
                for cut in (False,True):
                    for mode in (('fixed','pool') if r>1 else ('fixed',)):
                        yield Study(r,mode,target,cut,catchup=True,fixed_size=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    parser.add_argument('--panel',choices=('main','mixed','scale','protect','check96'),default='main')
    a=parser.parse_args()
    if not __debug__ or a.workers<1 or len(set(a.seeds))!=len(a.seeds):
        parser.error("Use assertions, positive workers and distinct seeds")
    jobs=[(st,seed) for seed in a.seeds for st in cases(a.panel)]
    with Pool(a.workers,maxtasksperchild=5) as workers:
        writer=None
        for row in workers.imap(run,jobs):
            if writer is None:
                writer=csv.DictWriter(sys.stdout,fieldnames=list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)


if __name__=='__main__':
    main()
