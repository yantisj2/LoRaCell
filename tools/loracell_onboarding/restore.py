# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""A short, fixed access pause at the restarting site. No backbone slot moves."""
from collections import defaultdict,deque
from admission import GUARD,SIGNAL
LENGTH=5
UP=(1600000,3840000)
DOWN=(8200000,9600000)

class Restore:
    def __init__(self,a):
        self.a=a
        self.s=a.s
        self.issued=set()
        self.last={}
        self.to_send=defaultdict(deque)
        self.repeat=defaultdict(deque)
        self.roster=defaultdict(list)
        self.granted=set()

    def ready(self,x,at):
        if x.seq not in self.last or self.last[x.seq]!=x.attempts:return
        self.to_send[x.site].append((x,at,x.attempts))

    def audit(self,i):
        sim=self.a.a
        assert sim.frame['start_us']<=UP[0] and DOWN[1]<=9700000
        # All ordinary access on the booting radio is suspended. Include
        # optional protection turns, even when unused, in the conflict check.
        for kind,role,at,n,w in sim.events:
            if kind!='R' or role[0] not in (7,9):continue
            if any(i==site and b==0 for edge,_,lo,hi,_ in role[1]
                   for site,b in zip(sim.router.edges[edge],(lo,hi))):
                for lo,hi in (UP,DOWN):
                    assert at+n*w<=lo or at>=hi,(i,at,w,lo,hi)

    def step(self,i,tick):
        self.audit(i)
        s=self.s
        c=s.count
        # Signed boot generation and a bounded mask of roster positions.
        self.a.charge(i,SIGNAL)
        c['signal_us']+=SIGNAL
        pos=UP[0]
        roster=self.roster[i]
        if not roster:
            roster.extend(x for x in s.live[i].values() if x.kind=='boot')
            assert len(roster)<=48
        # Only a tower's real verification state determines repeat polling.
        # Alerting devices first within a round. A round precedes its retries.
        todo=sorted((x for x in roster if x.seq not in self.issued),
                    key=lambda x:(self.last.get(x.seq,-1),x.seq))
        for x in todo:
            w=s.width(24,9)
            if pos+w>UP[1]:break
            pos+=w
            self.last[x.seq]=x.attempts
            if not self.a.page(x):continue
            x.attempts+=1
            self.last[x.seq]=x.attempts
            x.parts.clear()
            c['attempts']+=1
            c['ul_us']+=w-GUARD
            c['boot_ul_us']+=w-GUARD
            x.sf=9
            if not self.a.decode(x,9,True):
                c['rf_miss']+=1
                continue
            self.issued.add(x.seq)
            at=tick*10000000+pos
            if i<4:
                s.commit(x)
                self.ready(x,at)
            else:self.a.exchange(x,at,False)
        c['window_us']+=pos-UP[0]+SIGNAL
        # The DL uses only results present by this beat's start, plus
        # on-site checks completed in this beat's earlier proof block.
        # A second copy on a later beat is unconditional and uses a new hop.
        pos=DOWN[0]
        due=self.to_send[i]
        repeat=self.repeat[i]
        while True:
            ready=tick*10000000+(UP[1] if i<4 else 0)
            q=due if due and due[0][1]<=ready else repeat
            if not q or q[0][1]>ready:break
            batch=[]
            while (q and q[0][1]<=ready and len(batch)<5 and
                    pos+s.width(26*(len(batch)+1),9)<=DOWN[1]):
                batch.append(q.popleft())
            if not batch:break
            w=s.width(26*len(batch),9)
            pos+=w
            self.a.charge(i,w-GUARD)
            c['dl_frames']+=1
            c['reply_us']+=w-GUARD
            for x,at,attempt in batch:
                assert x.seq in s.committed and attempt==x.attempts
                if q is due:repeat.append((x,(tick+1)*10000000,attempt))
                if self.a.decode(x,9,False):
                    if x.done<0:
                        x.done=self.a.reopen[i]+LENGTH
                        x.step=2
                        self.a.finish(x)
                        del s.live[i][x.seq]
                else:c['lost_reply']+=1
                self.granted.add(x.seq)
                self.s.offered.add(x.u)
        c['window_us']+=pos-DOWN[0]
        c['roster_peak']=max(c['roster_peak'],len(self.issued & {x.seq for x in roster}))
        if tick+1==self.a.reopen[i]+LENGTH:
            # During the final burst beat transfer missed verifications to
            # a bounded retry poll. Selection uses only transmitted grants.
            for x in roster:
                if x.done<0:x.retry=tick+1
                if self.a.safe and x.seq not in self.granted:
                    self.s.poll[i].append(x)
            due.clear()
            repeat.clear()
