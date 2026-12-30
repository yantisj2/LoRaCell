# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Admission scheduler. The parent simulator supplies time, RF and home transport."""
from collections import Counter,defaultdict,deque
from dataclasses import dataclass,field
from math import ceil
from random import Random

DAY=8640                         # 10 s beats
WIDTH=332288                     # unused LR grant, in this MR/SR calendar only
SIGNAL=30000                     # incremental TX allowance on active control pages
GUARD=30000
CLAIM=(48,112,128,64,48,48)      # alternating UL, DL
FULL=(48,48)
SHORT=(24,26)                     # old index implicit on UL, individual confirmation on DL
LIMIT=8

def renewal(rng):
    return rng.randrange(24*DAY,27*DAY)

def adjust(divisor,busy,decoded):
    # CRC activity, never the number of undiscovered applicants.
    if not busy:return max(1,divisor//2)
    if not decoded:return min(1024,divisor*2)
    return divisor

@dataclass
class Task:
    site:int
    u:int
    kind:str
    start:int
    seq:int
    size:tuple
    step:int=0
    retry:int=0
    attempts:int=0
    done:int=-1
    due:int=0
    sf:int=9
    parts:set=field(default_factory=set)
    def active(self,now):
        return self.done<0 and self.start<=now

class Scheduler:
    """One signed window per active cell. Client waiting lists live on clients."""
    def __init__(self,model,policy,seed,rf):
        self.m=model
        self.policy=policy
        self.rf=rf
        self.rng=Random(seed+807161)
        self.jobs=[]
        self.arrivals=defaultdict(list)
        self.live=defaultdict(dict)
        self.queue=defaultdict(deque)
        self.inflight=defaultdict(dict)
        self.poll=defaultdict(deque)
        self.gate=defaultdict(lambda:1)
        self.count=Counter()
        self.wait={}
        self.reserved={}
        self.committed=set()
        self.received=set()
        self.offered=set()

    def add(self,i,u,kind,start):
        size=CLAIM if kind=='new' and self.policy!='invited' else SHORT if self.policy in ('short','burst') and kind=='boot' else FULL
        x=Task(i,u,kind,start,len(self.jobs),size)
        self.jobs.append(x)
        self.arrivals[start].append(x)
        return x

    def ready(self,x,at):
        if x.kind=='boot' and self.m.burst(x.site):
            return self.m.restore.ready(x,at)
        self.queue[x.site].append((x,x.attempts,at))

    def delivered(self,key,at):
        j,attempt,k,part=key
        x=self.jobs[j]
        if attempt!=x.attempts or x.done>=0 or k not in (x.step,x.step+1):return
        if (j,attempt,k) in self.received:return
        x.parts.add((k,part))
        if sum(a==k for a,b in x.parts)<ceil(x.size[k]/48):return
        self.received.add((j,attempt,k))
        if k==x.step:
            self.commit(x)
            self.m.exchange(x,at,True)
        else:self.ready(x,at)

    def commit(self,x):
        if x.step+2==len(x.size):
            self.count['reissued']+=x.seq in self.committed
            self.committed.add(x.seq)

    def width(self,n,sf):
        cost=self.rf(sf,n)
        assert cost<=400000
        return cost+GUARD

    def begin(self,tick):
        for x in self.arrivals.pop(tick,()):
            i=x.site
            self.live[i][x.seq]=x
            if x.kind=='new' and getattr(self.m,'arm',None)=='safe_booked':
                self.poll[i].append(x)
            if x.kind=='boot' and self.policy in ('short','roster'):
                self.poll[i].append(x)
                if self.policy=='short':
                    x.sf=9 if self.m.margin(x.u)<6 else 8 if self.m.margin(x.u)<12 else 7
        for i in list(self.live):
            if self.m.burst(i):
                self.m.restore.step(i,tick)
                continue
            if not self.live[i]:
                del self.live[i]
                continue
            if self.m.up(i):
                self.service(i,tick)

    def service(self,i,tick):
        c=self.count
        split=self.m.partition(i,tick)
        guest=self.m.allowed(i,tick,'new')
        group=(i,guest) if split else i
        # Start the event gate conservatively without an applicant count.
        if self.m.safe and group not in self.gate and guest:self.gate[group]=16
        spent=SIGNAL
        table=self.inflight[i]
        users=self.live[i]
        for j,x in list(table.items()):
            if tick>=x.due:
                del table[j]
                c['timeouts']+=1
        q=self.queue[i]
        for j,(until,k) in list(self.reserved.items()):
            if tick>=until:
                del self.reserved[j]
                self.wait.pop(j,None)
        while q:
            x,attempt,at=q[0]
            if x.seq not in table or x.attempts!=attempt:
                q.popleft()
                continue
            if at>tick*10000000:break
            # Batched sealed replies. No assumed ACK of a lost reply.
            size=x.size[x.step+1]
            sf=x.sf
            if spent+self.width(size,sf)>WIDTH:break
            batch=[]
            while q and len(batch)<5:
                z,n,ready=q[0]
                if z.seq not in table or z.attempts!=n:
                    q.popleft()
                    continue
                if (ready>tick*10000000 or z.sf!=sf or z.size[z.step+1]!=size or
                    size*(len(batch)+1)>240 or spent+self.width(size*(len(batch)+1),sf)>WIDTH):break
                batch.append(z)
                q.popleft()
            assert batch
            w=self.width(size*len(batch),sf)
            self.m.charge(i,w-GUARD)
            spent+=w
            c['reply_us']+=w-GUARD
            c['dl_frames']+=1
            for z in batch:
                del table[z.seq]
                if z.kind=='boot':self.offered.add(z.u)
                if z.step+2<len(z.size):
                    self.reserved[z.seq]=(tick+7,z.step+2)
                if self.m.decode(z,sf,False):
                    z.step+=2
                    if z.step==len(z.size):
                        assert z.seq in self.committed
                        z.done=tick+1
                        del users[z.seq]
                        self.m.finish(z)
                    else:
                        z.retry=tick+1
                        self.wait[z.seq]=tick+1
                else:c['lost_reply']+=1
        # The continuation uses an ephemeral selector, retained for bounded
        # time after the response even if the client never received it.
        used=set()
        def slots():
            return len(table)+sum(self.jobs[j].site==i for j in self.reserved)
        while len(table)<LIMIT:
            polled=None
            if self.poll[i]:
                polled=self.poll[i][0]
                size=polled.size[0]
                sf=polled.sf
            else:
                # A grant is generated from a successful exchange, not an
                # estimate of how many clients have decoded the downlink.
                polled=next((x for j,x in users.items() if j in self.reserved and j not in used),None)
                if polled is None and slots()>=LIMIT:break
                size=polled.size[self.reserved[polled.seq][1]] if polled else 48
                sf=polled.sf if polled else 9
            w=self.width(size,sf)
            if spent+w>WIDTH:break
            spent+=w
            if polled:
                if self.poll[i] and polled is self.poll[i][0]:self.poll[i].popleft()
                if polled.seq in self.reserved:
                    eligible=polled.seq in self.wait and polled.retry<=tick
                else:eligible=True
                contenders=[polled] if eligible and self.m.page(polled) else []
                used.add(polled.seq)
            else:
                # A public request turn, including residents that missed a poll.
                contenders=[]
                for j,x in users.items():
                    if j in used or j in table or x.retry>tick or j in self.reserved:continue
                    if not self.m.allowed(i,tick,x.kind):continue
                    if self.rng.randrange(self.gate[group])==0 and self.m.page(x):
                        x.step=0
                        contenders.append(x)
                        used.add(j)
                c['open']+=1
            ok=len(contenders)==1 and self.m.decode(contenders[0],sf,True)
            if not polled and self.policy!='random':
                self.gate[group]=adjust(self.gate[group],bool(contenders),ok)
                c['max_gate']=max(c['max_gate'],self.gate[group])
            for z in contenders:
                z.sf=sf
                z.attempts+=1
                z.parts.clear()
                # A response may require both directions of a real feeder.
                z.retry=tick+self.rng.randint(5,8)
                c['attempts']+=1
                c['ul_us']+=w-GUARD
                c['colliders']+=len(contenders)>1
                c['rf_miss']+=len(contenders)==1 and not ok
                c[z.kind+'_ul_us']+=w-GUARD
                if ok:
                    self.wait.pop(z.seq,None)
                    self.reserved.pop(z.seq,None)
                    z.due=z.retry
                    table[z.seq]=z
                    if i<4:
                        self.commit(z)
                        self.ready(z,tick*10000000+1548176)
                    else:self.m.exchange(z,tick*10000000+1548176,False)
            if not polled:
                break
        assert spent<=WIDTH and slots()<=LIMIT
        c['table_peak']=max(c['table_peak'],slots())
        c['window_us']+=spent
        c['signal_us']+=SIGNAL
        self.m.charge(i,SIGNAL)
