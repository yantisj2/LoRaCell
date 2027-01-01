# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Direct mobile TAK, five-second position inputs and matched shorter service turns."""
import argparse
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

import loracell_moving as m
from loracell_moving import field, w, S, H, STEP, TOWERS, FIX, SEEDS

HALF = STEP // 2
RADIOS = dict(A=2, B=2, C=2, D=3, E=3)


class RapidCalendar:
    """Two half passes, one common access grant per board per 5 s.
    D has one general board plus a separate message channel, E splits packs.
    Offsets and durations include the same guards as the reference.
    """
    def __init__(self, variant):
        assert variant in ('B','C','D','E')
        self.__dict__.update(vars(field.Schedule(2 if variant == 'E' else 1, 8)))
        self.variant = variant
        self.events = [(HALF, 'poll', 0, 0)]
        self.used = defaultdict(list)
        self.fast_dl = set()
        self.paths = 1 + 3 * (RADIOS[variant]-1)

        def book(start, length, kind, i, j, resources):
            assert self.start <= start and start+length <= STEP-300000
            for key in resources:
                assert all(end <= start or start+length <= a for a,end in self.used[key]), key
                self.used[key].append((start,start+length))
            self.events.append((start,kind,i,j))

        for b in self.boards:
            access = ('access',b)
            priority = ('priority',b) if variant == 'D' else access
            packs = list(range(2*b,2*b+2)) if self.lanes == 1 else [b]
            listeners = [('pack',i) for i in packs]
            book(self.start,self.grant,'grant',b,0,[access,*listeners])
            index = 0
            for half in range(2):
                at = self.start+self.grant+half*HALF
                # j=0,1,2 reproduce the original message owners. j=3..5
                # keep every original position offer. j=6 is an extra rotating owner.
                if variant == 'B':
                    turns = [(i,half) for i in packs]+[(packs[half],2)]
                    turns += [(packs[0],3+half),(packs[1],3+half),(packs[half],5)]
                    count = (7,3)[half]
                elif variant == 'C':
                    turns = [(i,half) for i in packs]
                    if half == 0:
                        turns += [(i,j) for i in packs for j in (2,3,4,5)]
                    count = (4,6)[half]
                elif variant == 'D':
                    # Different packs transmit in parallel. No handset has
                    # to use two channels or listen during its own transmission.
                    turns = [(i,j) for j in (half,2 if not half else 6) for i in packs]
                    count = (7,4)[half]
                else:
                    turns = [(b,half),(b,2 if not half else 6),(b,3+half)]
                    if not half:
                        turns.append((b,5))
                    count = (6,4)[half]
                for k,(i,j) in enumerate(turns):
                    book(at+k*self.ul,self.ul,'ul',i,j,[priority,('pack',i)])
                length = len(turns)
                if variant == 'D' and half == 0:
                    for k in range(6):
                        i = packs[1-k%2]
                        book(at+k*self.ul,self.ul,'ul',i,3+k//2,[access,('pack',i)])
                    length = 6
                down = at+length*self.ul+35000
                for j in range(count):
                    fast = variant == 'D' and j < 2
                    if fast:
                        self.fast_dl.add((b,index))
                    book(down+j*self.dl,self.dl,'dl',b,index,
                         [priority if fast else access,*listeners])
                    index += 1

        for t in TOWERS:
            for j in range(4):
                for up in (True,False):
                    book(self.trunk(2*t,j,up),self.tr,'send' if up else 'recv',t,j,
                         ['gateway',('feeder',t)])
        self.stop = max(e for rows in self.used.values() for _,e in rows)
        self.slack = STEP-300000-self.stop
        self.reserved = max(sum(e-a for a,e in rows) for rows in self.used.values())*720/S
        self.events.sort()

    def trunk(self,i,j,up):
        # Two turns each way on each tower per half-pass, common half-duplex gateway.
        return 300000 + (j//2)*HALF + (2*(i//2)+j%2)*self.tr + (0 if up else 6*self.tr+300000)


class Rapid(m.Moving):
    def setup(self):
        super().setup()
        self.p = field.replace(self.p, service=2.5)
        if self.cal.variant == 'D':
            self.mail = [w.Inbox(self.c) for _ in self.cal.boards]
            self.copies = [w.Inbox(self.c) for _ in self.cal.boards]

    def uplink(self,sec,j,at,base):
        if j != 6:
            return super().uplink(sec,j,at,base)
        # Second rotating member slot. Avoid duplicating j=2, including check-in bursts.
        local = (base%H)//STEP
        u = self.sections[sec][1+(local+1 if local*STEP>=180*S else local*2+2)%7]
        if not self.granted[u]:
            return
        queue = self.pending[u]
        while queue and queue[0].expiry <= at:
            queue.popleft()
        f = queue.popleft() if queue else self.nodes[u].poll(at)
        if f:
            self.transmit(w.site(u),u,f,at,j)

    def fanout(self,t,f,at):
        if self.cal.variant == 'D' and f.kind != FIX:
            with patch.object(self,'dl',self.mail):
                return super().fanout(t,f,at)
        return super().fanout(t,f,at)

    def down(self,b,j,at,base):
        if (b,j) in self.cal.fast_dl:
            with patch.multiple(self,dl=self.mail,echo=self.copies):
                return super().down(b,j,at,base)
        return super().down(b,j,at,base)


def run(job):
    root,variant,scene,seed = job
    args = (root/variant,RADIOS[variant],scene,seed,'direct',True,False)
    if variant == 'A':
        m.run(args)
    else:
        m.run(args,calendar=RapidCalendar(variant),engine=Rapid)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--variants',nargs='+',choices=list(RADIOS),default=list(RADIOS))
    parser.add_argument('--seeds',nargs='+',type=int,default=SEEDS)
    parser.add_argument('--workers',type=int,default=6)
    a = parser.parse_args()
    if not __debug__:
        parser.error('Enable assertions')
    for v in a.variants:
        (a.root/v).mkdir(exist_ok=True)
    jobs = [(a.root,v,x,s) for s in a.seeds for x in ('route','stress') for v in a.variants]
    with Pool(a.workers) as workers:
        workers.map(run,jobs,chunksize=1)
