# MIT. Copyright (c) 2026 Jonathan Yantis. Simulation data CC BY 4.0.
"""Optional access refinements to the matched two-radio recovery experiment."""
import argparse
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_atak_recovery import ScheduledPipe, Handover, Pipeline, BASE_TRAVEL, Overlap, m, w, S, H, STEP, SEEDS

BURST = 30*S


def checkin_turns(cal):
    """Trade three consecutive two-record broadcasts for four uplinks at each tower."""
    events = list(cal.events)
    for tower in range(3):
        slots = [e for e in events if e[1]=='dl' and e[2]==tower]
        drop = slots[4:7] if cal.variant=='B' else slots[1:4]
        start = drop[0][0]
        assert [e[0] for e in drop]==[start+k*cal.dl for k in range(3)]
        assert 4*cal.ul<=3*cal.dl
        for e in drop:
            events.remove(e)
        for k in range(4):
            events.append((start+k*cal.ul,'ul',2*tower+k%2,6+k//2))
    return sorted(events)


def owner(base,j):
    return ((base%H)//STEP*5+(0,4,1,None,None,None,2,3)[j])%8


class Burst(Handover):
    """Accelerate the planned hourly muster and one sender-side repeat, no queue oracle."""
    retry_after = 4*S

    def setup(self):
        super().setup()
        self.steady = self.cal.events
        self.checkin = checkin_turns(self.cal)
        self.cached = {}

    def prepare(self,base):
        super().prepare(base)
        self.cal.events = self.checkin if base%H<BURST else self.steady

    def uplink(self,sec,j,at,base):
        if 3<=j<=5:
            return super().uplink(sec,j,at,base)
        local = (base%H)//STEP
        if base%H<BURST:
            index = owner(base,j)
        else:
            repeat = local*STEP>=180*S
            index = 0 if j<=repeat else 1+(local*(2-repeat)+j-1-repeat)%7
        u = self.sections[sec][index]
        if not self.granted[u]:
            return
        q = self.pending[u]
        while q and q[0].expiry<=at:
            q.popleft()
        f = q.popleft() if q else self.nodes[u].poll(at)
        if f and f.kind in (w.CHAT,w.HELP,w.CANCEL) and not self.sent[f.seq]:
            self.cached[u] = (at,f)
        if not f and u in self.cached:
            then,old = self.cached[u]
            if old.seq in self.confirmed or at>=old.expiry or at-then>=10*S:
                del self.cached[u]
            elif at-then>=self.retry_after:
                del self.cached[u]
                self.c['message_echo'] += 1
                f = old
        if not f and index==0:
            recent = self.recent.get(self.order[sec],-100*S)
            if base-recent<15*S:
                old = self.held_fix.pop(u,None)
                if old and old.born>=recent:
                    self.c['recovery_echo'] += 1
                    f = old
        if f:
            self.transmit(w.site(u),u,f,at,j)


class EdgePipe(ScheduledPipe):
    """One opportunistic copy per custody sequence. No extra reserved slots."""
    def __init__(self,c):
        super().__init__(c)
        self.repeated = set()
        self.crossed = -100*S

    def pack(self,now,p):
        packet,retry = super().pack(now,p)
        if packet:
            return packet,retry
        self.repeated.intersection_update(self.link.pending)
        for seq,parcel in self.link.pending.items():
            if seq in self.repeated or now-parcel.sent<200000:
                continue
            eligible = any(f.kind!=w.FIX or (m.leader(f.src) and
                self.crossed<=f.born and now-self.crossed<15*S) for f in parcel.items)
            if eligible:
                self.repeated.add(seq)
                self.stats['spare_copy'] += 1
                # A supplemental copy does not postpone the normal timeout.
                return parcel,True
        return None,False


class EarlyEcho(w.Inbox):
    """Allow the usual single access echo in the next free guarded turn."""
    def add(self,f,at):
        super().add(f,at if f.kind==w.FIX else at-STEP)


class Edge(Burst):
    retry_after = 2*S

    def setup(self):
        super().setup()
        self.echo = [EarlyEcho(self.c) for _ in self.cal.boards]
        for t in range(3):
            for direction in (True,False):
                q = EdgePipe(self.c)
                self.trunks[2*t,direction] = self.trunks[2*t+1,direction] = q

    def prepare(self,base):
        super().prepare(base)
        if base in self.mob.crossings:
            i = 2*self.mob.crossings[base]
            for direction in (True,False):
                self.trunks[i,direction].crossed = base


def run(job):
    root,v,mode,scene,seed,blind = job
    folder = root/(mode+'-'+v)
    args = (folder,2,scene,seed,'direct',True,blind)
    with patch.object(m,'Travel',Overlap if mode in ('burst','edge') else BASE_TRAVEL):
        m.run(args,calendar=Pipeline(v),engine=Edge if mode.startswith('edge') else Burst)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--modes',nargs='+',choices=['burst','fallback','edge','edge-gap'],default=['burst','fallback'])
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
