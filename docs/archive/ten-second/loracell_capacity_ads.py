#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulated data CC BY 4.0.
"""Capacity in ordinary public site IDs. Paired mobile clients, no fast roaming."""
import argparse
from collections import Counter, defaultdict, deque
import csv
from dataclasses import dataclass, replace
from hashlib import sha256
from multiprocessing import Pool
from pathlib import Path
from random import Random

import loracell_highway as h
import loracell_site_beacons as public

S,B,START,END = h.S,h.B,h.START,h.END
LR = tuple(h.SITES[::2])
SR = h.STOPS
INTERVALS = (10,20,30,60,120)


@dataclass(frozen=True)
class Trial(h.Case):
    interval: int = 30
    mode: str = 'signal'
    traffic: str = 'mixed'

    def __post_init__(self):
        super().__post_init__()
        if (self.interval not in INTERVALS or self.layout!='three'
                or self.mode not in ('signal','load','guard','steady','paced')
                or self.traffic not in ('mixed','express','platoon')):
            raise ValueError(self)


def level(claims,cap,busy):
    """Only local bindings, outstanding offers and prior downlink sends."""
    if claims>=cap:
        return 3
    if 6*claims>=5*cap or busy>=.95:
        return 2
    if 3*claims>=2*cap or busy>=.84:
        return 1
    return 0


def broadcast(i,t,interval):
    # Common planned visits on a public center. Three LR sites have
    # independent appointments. SR sites use a second center once per 30 s.
    if i in SR:
        return 0 if t%3==SR.index(i) else None
    k = LR.index(i)
    period = interval//10
    return k//period if t%period==k%period else None


def packet(i,t,status):
    # One radio at each study site. Cell position and trunk mask are
    # inventory labels, independent of this public discovery schedule.
    region,network = h.op.DOMAINS[h.op.t.PARENT[i]].region,h.op.DOMAINS[h.op.t.PARENT[i]].network
    payload = public.FRAME.pack(public.REVISION,region,network,i,100+i,t%256,1,
                                public.Admission().bits()|1,i,0,0,0,0,0,0,0)
    return payload if status is None else public.advertise(payload,status)


class Mobile(h.Driver):
    def __init__(self,c,rank,u):
        super().__init__(c,rank,u)
        rng = Random(c.seed*96431+rank)
        self.rng = Random(c.seed*44716+u)
        self.stationary = c.traffic=='mixed' and rank<4
        self.speed = c.speed
        self.rest = 0
        if c.traffic=='mixed':
            self.speed = (rng.choice((40,50,60)) if rank<10 else
                          rng.choice((90,100,110,120,130)) if rank<18 else 110)
            self.rest = rng.randint(12,36) if rank<10 else rng.choice((0,0,12,30))
        self.trip = 12000 if rank<10 and c.traffic=='mixed' else 36000
        self.travel = (self.trip*360+self.speed*1000-1)//(self.speed*1000)
        self.cycle = self.travel+self.rest
        self.start = rng.randrange(self.cycle)
        if c.traffic=='platoon' or (c.traffic=='mixed' and rank>=18):
            self.start = 0
            self.stop = 0
            self.direction = 1
            self.rest = 0
            self.cycle = self.travel
        self.saved = {}
        self.defer = {}
        self.pacing = Random(c.seed*32531+u)
        self.previous = None
        self.activated = -1000
        self.count = Counter()
        self.scan_phase = rng.randrange(3)

    def clock(self,t):
        return self.travel+6 if self.stationary else (t+self.start)%self.cycle

    def position(self,t):
        if self.stationary:
            return self.stop*12000
        lap,step = divmod(t+self.start,self.cycle)
        return (self.stop*12000+self.direction*(lap*self.trip+
                min(self.trip,step*self.speed*1000/360)))%self.length

    def link(self,i,t):
        # Shared road obstruction across all towers. Short gaps do not
        # imply that the device is stationary.
        x = self.position(t)
        loss = 16 if 5400<=x<5850 else 22 if 28700<=x<29500 else 0
        return super().link(i,t)-loss

    def listen(self,t,slot,wires,shadow,loss,beat):
        # Draws do not depend on the interval, decoded IDs or decision.
        fade = self.rng.gauss(0,4)
        if self.rng.randrange(32)==0:
            fade -= 12
        erase = self.rng.random()<loss
        slow = self.clock(t)>=self.travel+6
        local = slow and slot==0 and (t+self.scan_phase)%4!=0
        i = next((k for k in wires if (k in SR)==local),None)
        if i is None:
            return 0
        self.count['listens'] += 1
        db = self.link(i,t+1)+shadow+fade
        if erase or db<h.cov.q.THRESH[8]:
            return 0
        raw = wires[i]
        site,_,phase,_,_,policy = public.decode(raw)
        assert phase==beat%256 and site[2]==i and policy.enrollment=='invite'
        before,val,n,_ = self.saved.get(i,(-1000,0.,0,None))
        if t-before>self.ttl(i):
            val,n = db,0
        self.values[i] = (t,.65*db+.35*val,n+1)
        self.saved[i] = (*self.values[i],public.pressure(raw))
        return 1

    def ttl(self,i):
        return 6 if i in SR else min(12,max(3,2*self.case.interval//10))

    def expiry(self,i):
        return self.ttl(i)+3

    def select(self,t,current):
        parked = self.clock(t)>=self.travel+6
        ranks = {}
        for i,(at,signal,n,load) in self.saved.items():
            age = t-at
            if age<=0 or age>self.ttl(i) or (i in SR and not parked):
                continue
            if self.case.mode=='steady' and i!=current:
                if t<self.defer.get(i,0):
                    continue
                if i in SR and (n<2 or signal<-108):
                    continue
            if i!=current and load==3 and (self.case.mode not in ('guard','steady','paced') or age<=3):
                continue
            penalty = (0,3,7,10)[load or 0]
            if self.case.mode in ('guard','steady','paced'):
                # Protect a working attachment. Capacity is a tie breaker
                # among fresh alternatives, never a reason to leave.
                penalty = 0 if i==current or age>3 else (0,1,3,0)[load or 0]
            ranks[i] = signal-penalty
        preferred = [i for i in ranks if i in SR]
        best = max(preferred or ranks,key=ranks.get,default=None)
        if best is None or best==current:
            return None
        if current in ranks and not preferred:
            if ranks[best]<ranks[current]+4:
                return None
            if self.values[best][2]<2:
                return None
        if self.case.mode in ('guard','steady','paced') and current in ranks and best not in SR:
            now = self.values[current][1]
            if best==self.previous and t-self.activated<12 and now>=-110:
                return None
        self.count['chosen'] += 1
        self.count['age'] += t-self.values[best][0]
        return best


def workload(m):
    """Preserve DM count, deadlines, peer identities and causal replies."""
    rng = Random(m.a.seed+1905661)
    guests = list(m.drivers)
    if not guests:
        return
    # Four quiet clients, twelve casual, eight active. Reassign the
    # conversations, retaining both inbound and outbound openers.
    rng.shuffle(guests)
    senders = guests[4:16]+guests[16:]*4+guests[16:20]
    assert len(senders)==48
    old = {g[0] for g in m.pairings}
    for k,batch in m.traffic.items():
        m.traffic[k] = [p for p in batch if p not in old]
    m.trace = sha256()
    for hour in range(17,21):
        offered = [g for g in m.pairings if g[0].born//h.op.H==hour]
        assert len(offered)==48
        rng.shuffle(senders)
        for j,(g,u) in enumerate(zip(offered,senders)):
            before = h.op.visitor(g[0],m.guests)
            shift = hour*h.op.H+rng.randrange(1200,1500)*S-g[0].born if j<16 else 0
            for p in g:
                p.born += shift
                p.expires += shift
                if p.sender==before:
                    p.sender = u
                else:
                    p.targets = {m.home[u]:(u,)}
            m.traffic[g[0].born//B].append(g[0])
            m.trace.update(str((g[0].born,g[0].sender,g[0].targets,
                                tuple(m.replies[x][1] for x in g[:-1]))).encode())


class Fleet(h.Highway):
    driver = Mobile

    def install(self):
        super().install()
        workload(self)
        self.ad_counts = Counter()
        self.sent_lr = {i:deque(maxlen=36) for i in LR}
        self.last_cell = {}

    def scan_events(self):
        for j in range(3):
            yield ('R',('public',j),public.OPEN+j*100000,1,100000)

    def snapshot(self,i):
        if self.config.mode=='signal':
            return None
        if i in SR:
            return 0
        seats = {u for u in self.guests if self.home[u]==i}
        seats.update(m.u for m in self.moving.values() if m.new==i and m.state!='request')
        recent = self.sent_lr[i]
        return level(len(seats),self.config.cap,sum(recent)/max(len(recent),1))

    def trunk(self,role,start,width):
        if role[0]=='public':
            slot = role[1]
            wires = {}
            for i in self.ids:
                if broadcast(i,self.tick,self.config.interval)!=slot:
                    continue
                value = self.snapshot(i)
                buf = packet(i,self.tick,value)
                assert h.rf(8,len(buf))==public.AIR
                wires[i] = buf
                self.tx(i,public.AIR,'mgmt')
                if i in LR:
                    self.ad_counts['ads'] += 1
                    self.ad_counts['busy_ads'] += bool(value)
                    self.ad_counts['full_ads'] += value==3
            assert sum(i in LR for i in wires)<=1
            for u,d in self.drivers.items():
                self.counters_road['ids'] += d.listen(self.tick-self.first,slot,wires,
                                                      self.radio.shadow[u],self.a.control_loss,self.tick)
            return
        before = self.counters_road['down_used']
        super().trunk(role,start,width)
        if role[0]=='macro' and role[2]=='down':
            self.sent_lr[role[1]].append(self.counters_road['down_used']-before)

    def motion(self):
        if self.config.mode=='steady':
            t = self.tick-self.first
            for u,m in list(self.moving.items()):
                # No reply after two actual attempts. Quit this request,
                # never abandon a committed or in-flight authorization.
                if m.state!='request' or getattr(m,'failed',0)<2 or m.due>self.tick*B:
                    continue
                d = self.drivers[u]
                d.defer[m.new] = t+6
                del self.moving[u]
                self.log_roam['moves'] -= 1
                self.study['departed'] += 1
        super().motion()
        if self.config.mode=='paced':
            # A handheld sees its own ID measurements and unanswered requests,
            # never the number of other vehicles. Do not delay a weak old link.
            for u,m in self.moving.items():
                if m.state!='request' or m.start!=self.tick*B:
                    continue
                d = self.drivers[u]
                at,power,_,_ = d.saved.get(m.old,(-1000,-200,0,None))
                fresh = self.tick-self.first-at<=3
                if u in self.offline or (m.old in LR and fresh and power>=-108):
                    m.due = (self.tick+d.pacing.randrange(5))*B

    def switch(self,m,now):
        prev = self.last_cell.get(m.u)
        if START<=now<END and prev and prev[0]==m.new and now-prev[1]<120*S:
            self.ad_counts['bounce'] += 1
        d = self.drivers[m.u]
        d.previous,d.activated = m.old,self.tick-self.first
        self.last_cell[m.u] = m.old,now
        super().switch(m,now)

def measure(m,name,seed):
    r = h.measure(m,name,seed)
    c = m.config
    # A trip boundary can be another lap without a stop.
    r['before_leg_end'] = r.pop('before_stop')
    totals = sum((d.count for d in m.drivers.values()),Counter())
    r.update(interval=c.interval,mode=c.mode,traffic=c.traffic,
             **{k:totals[k] for k in ('listens','chosen','age')},
             **{k:m.ad_counts[k] for k in ('ads','busy_ads','full_ads','bounce')})
    assert r['ads']==3*14400//c.interval
    users = Counter()
    fails = Counter()
    fast = Counter()
    for g in m.pairings:
        at = g[0].born
        if not START<=at<END:
            continue
        u = h.op.visitor(g[0],m.guests)
        d = m.drivers[u]
        for p in g:
            stop = at+h.op.H
            ack = m.receipts.get(p)
            proof = m.done.get(ack.serial,stop) if ack else stop
            users[u] += 1
            fails[u] += proof>=stop
            if d.speed>=90 and not d.stationary and d.clock(at//B-m.first)<d.travel:
                fast['highway'] += 1
                fast['confirmed'] += proof<stop
                fast['quick'] += proof<stop and proof-p.born<=180*S
    assert sum(users.values())==r['guest_planned']
    assert sum(fails.values())==r['guest_planned']-r['guest_verified']
    r.update(senders=len(users),affected=sum(bool(f) for f in fails.values()),
             worst=max(fails.values(),default=0),
             **{k:fast[k] for k in ('highway','confirmed','quick')})
    return r


def run(c):
    return h.run(c,Fleet,measure)


def cases(seed,modes,intervals,traffic,cap):
    for trial in traffic:
        for gap in intervals:
            for label in modes:
                yield Trial(seed,'park','three',120,cap=cap,interval=gap,mode=label,traffic=trial)


def check(rows):
    fields = 'seed interval mode traffic cap'.split()
    seen = set()
    traces = {}
    for r in rows:
        key = tuple(r[k] for k in fields)
        assert key not in seen
        seen.add(key)
        sig = tuple(r[k] for k in ('resident_trace','guest_trace','guest_planned','resident_planned',
                                   'weak','alarms','samples','listeners','ordinary','highway','road'))
        assert traces.setdefault((r['seed'],r['traffic']),sig)==sig
        for a,b in (('confirmed','highway'),('quick','confirmed'),('full_ads','busy_ads'),
                    ('busy_ads','ads'),('guest_verified','guest_planned'),('road_verified','road'),
                    ('fixed_verified','fixed'),('switched','starts'),('ordinary_verified','ordinary')):
            assert 0<=int(r[a])<=int(r[b])
    assert seen


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',type=int,nargs='+',default=h.SEEDS)
    p.add_argument('--modes',nargs='+',default=['signal','load'])
    p.add_argument('--traffic',nargs='+',default=['mixed'])
    p.add_argument('--intervals',type=int,nargs='+',default=INTERVALS)
    p.add_argument('--cap',type=int,default=12)
    args = p.parse_args()
    jobs = [c for s in args.seeds for c in cases(s,args.modes,args.intervals,args.traffic,args.cap)]
    if not __debug__ or len(set(jobs))!=len(jobs):
        p.error("Use distinct cases and enable assertions")
    rows = []
    with args.out.open('x',newline='') as f, Pool(args.workers) as pool:
        for r in pool.imap(run,jobs):
            if not rows:
                output = csv.DictWriter(f,fieldnames=r,lineterminator='\n')
                output.writeheader()
            output.writerow(r)
            rows.append(r)
            f.flush()
            print(r['seed'],r['mode'],r['interval'],r['traffic'],r['guest_verified'],
                  r['guest_proof180'],r['denied'],r['bounce'],flush=True)
    check(rows)


if __name__=='__main__':
    main()
