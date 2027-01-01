# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Offline B/C recovery study. Same traffic, two radios per tower, no changes to pilot defaults."""
import argparse
import math
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_rapid import Rapid, RapidCalendar, HALF, S, STEP, H, FIX, SEEDS, field, m, w

BASE_TRAVEL = m.Travel


class Pipeline(RapidCalendar):
    def trunk(self,i,j,up):
        # Stagger the two opportunities for each tower. The second uplink
        # follows both message slots and 35 ms staging. The last downlink
        # can carry the desk reply to that uplink after 300 ms.
        offset = ((285000,870000) if up else (1270000,1680000))[j%2]
        return HALF*(j//2)+offset+(i//2)*self.tr


class ScheduledPipe(w.Pipe):
    def pack(self,now,p):
        link = self.link
        for seq,item in list(link.pending.items()):
            if all(f.expiry<=now for f in item.items):
                del link.pending[seq]
        due = [x for x in link.pending.values() if now-x.sent>=HALF]
        # Never use a receiver's private decode state at the sender.
        # An eight-deep selective window must still advance past its oldest parcel.
        full = link.pending and link.seq-min(link.pending)>=8
        fast = any(f.kind!=FIX and ready<=now<f.expiry for f,ready in self.items.values())
        if due:
            def priority(x):
                return (0 if full or now-x.sent>=2*STEP else
                        1 if any(f.kind!=FIX for f in x.items) else 2,x.sent,x.seq)
            item = min(due,key=priority)
            if not fast or priority(item)[0]<2:
                item.sent = now
                return item,True
        if full:
            return None,False
        batch = self.take(now,4)
        if not batch:
            return None,False
        return link.insert(batch,24+48*len(batch),now),False


class Overlap(BASE_TRAVEL):
    """Pre-authorized old gateway holds its existing slots for 30 seconds.
    Same one transmission and loss draw. The new gateway gets no free copy.
    """
    def feeder(self,i,at,sf,j,up):
        tower = i//self.cal.per_tower
        tick = at//(10*S)
        x,_,gateway = self.route(tower,tick*10)
        old = self.route(tower,tick*10-30)[2]
        if old==gateway or abs(x-1000)>75:
            return super().feeder(i,at,sf,j,up)
        assert sf==7
        edge = abs(x-2000*old)/1000
        loss = .10+.25*edge*edge+(.08 if self.harsh else 0)
        if (tick*10+self.shift+tower*170)%900<40:
            loss += .28 if self.harsh else .14
        return m.links.draw(self.seed,90+int(up),tower,at//STEP,j)>=loss


class Feed(Rapid):
    def setup(self):
        super().setup()
        for i in self.sites:
            for direction in (True,False):
                if i%2==0:
                    self.trunks[i,direction] = ScheduledPipe(self.c)
                else:
                    self.trunks[i,direction] = self.trunks[i-1,direction]

    def score(self):
        row = super().score()
        for e in self.events:
            if e.kind!=w.POINT and m.START<=e.born<m.END and e.id in self.confirmed:
                lag = self.confirmed[e.id]-self.ready[e.id]
                self.hist[e.category][math.ceil(lag/100000)] += 1
        return row


class Handover(Feed):
    def setup(self):
        super().setup()
        self.invited = set()
        self.transition = {}
        self.recent = {}
        self.held_fix = {}

    def prepare(self,base):
        super().prepare(base)
        if base in self.mob.crossings:
            t = self.mob.crossings[base]
            for k in self.order[2*t:2*t+2]:
                self.recent[k] = base
        for k in self.mob.exchanges.get(base,()):
            self.transition[k] = base
            self.recent[k] = base

    def grant(self,b,at,base):
        # Short notice of a planned transfer in the last two grants.
        # The new board still needs to be heard. Charge 160B instead of 152B.
        moving = {k for t in (base+STEP,base+2*STEP)
                  for k in self.mob.exchanges.get(t,()) if self.order.index(k)//2==b}
        fits = base%(60*S)!=0
        size = 160 if not fits or moving else 152
        tx = w.rf(9,size)
        assert tx+m.links.GUARD<=self.cal.grant
        self.c['grant_tx'] += tx
        self.tower_tx[2*b] += tx
        for u in self.members[b]:
            k = m.pack(u)
            got = self.mob.access(u,at,9,2,0)
            if fits and got and k in moving:
                for t in (base+STEP,base+2*STEP):
                    if k in self.mob.exchanges.get(t,()):
                        self.invited.add((u,t))
            ready = self.disabled[k]<=base
            if not ready and (u,self.transition[k]) in self.invited:
                ready = True
                if base==self.transition[k] and got:
                    self.c['fast_attach'] += 1
            self.granted[u] = ready and (got or (base%(10*S)!=0 and self.granted[u]))
            self.c['grant_miss'] += not self.granted[u]

    def uplink(self,sec,j,at,base):
        k = self.order[sec]
        start = self.recent.get(k,-100*S)
        if base-start>=15*S:
            return super().uplink(sec,j,at,base)
        u = self.sections[sec][0]
        # A newly scheduled leader position is generated just once, at the
        # same source time as the control. Retain a copy across a missed grant.
        if j>=3 and field.assignment(sec,base//STEP,j,True)==0:
            f = self.nodes[u].submit(FIX,m.ALL,base//S,base)
            self.c['offers_fix'] += m.START<=base<m.END
            self.held_fix[u] = f
            if self.granted[u]:
                self.transmit(k,u,f,at,j)
            return
        before = self.node_tx[u]
        super().uplink(sec,j,at,base)
        if j==0 and self.granted[u] and before==self.node_tx[u]:
            f = self.held_fix.pop(u,None)
            if f and f.born>=start:
                self.transmit(k,u,f,at,j)
                self.c['recovery_echo'] += 1


ENGINES = {'feed':Feed, 'overlap':Handover}


def run(job):
    root,v,mode,scene,seed,blind = job
    folder = root/(mode+'-'+v)
    args = (folder,2,scene,seed,'direct',True,blind)
    bridge = BASE_TRAVEL if mode=='feed' else Overlap
    with patch.object(m,'Travel',bridge):
        m.run(args,calendar=Pipeline(v),engine=ENGINES[mode])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--modes',nargs='+',choices=ENGINES,default=list(ENGINES))
    ap.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    ap.add_argument('--workers',type=int,default=6)
    ap.add_argument('--blind',action='store_true')
    a = ap.parse_args()
    if not __debug__:
        ap.error('Assertions required')
    for v in 'BC':
        for mode in a.modes:
            (a.root/(mode+'-'+v)).mkdir(exist_ok=True)
    jobs = [(a.root,v,mode,scene,seed,a.blind) for seed in a.seeds
            for scene in ('route','stress') for v in 'BC' for mode in a.modes]
    with Pool(a.workers) as pool:
        pool.map(run,jobs,chunksize=1)
