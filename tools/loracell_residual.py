# MIT. Copyright (c) 2026 Jonathan Yantis. Simulated data CC BY 4.0.
"""Non-preemptive TAK records in unused airtime on two SF7 outer links."""
import argparse,random,tempfile
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch
from loracell_muni_tak import Field,Service,Swift,holes,w,n,B,H,S,START,END,t,DESK,FIX,ACK,HELP,CANCEL,CHAT,POINT,audience

SHORT=t.tr.rf(7,64)+30000
FAN=t.tr.rf(7,204)+30000
assert 2*SHORT<=w.F and FAN<=w.F
def schedule(m,i):
    taken=[]
    for k,r,at,num,width in m.events:
        if r=='SR' or (k=='R' and r[1]=='SR') or (
                k=='R' and r[0] in (7,9) and any(i in m.router.edges[e] for e,*_ in r[1])):
            taken.append((at,at+num*width))
    def free(at,d):
        return at>=m.frame['start_us'] and at+d<=9700000 and all(
            at>=end or at+d<=start for start,end in taken)
    out=[]
    def add(at,d,kind,j):
        assert free(at,d),(m.tick,i,kind,at,d)
        taken.append((at,at+d))
        out.append(('R',('residual',i,kind,j),at,1,d))
    for j,(at,_) in enumerate(holes(i)):
        if j%2:
            add(at,FAN,'fan',j//2)
        else:
            for p in range(2):
                add(at+p*SHORT,SHORT,'fix',j+p)
    mail=0
    for at in m.frame['sr_wave_us']:
        if free(at-SHORT,SHORT) and mail<2:
            add(at-SHORT,SHORT,'mail',mail)
            mail+=1
    assert mail>=1
    return out

def priority(f):
    return (0 if f.kind in (HELP,CANCEL,ACK) else 1 if f.kind==CHAT else 2 if f.kind==POINT
            else 3 if f.src in n.LEADS else 4,f.born,f.src,f.seq)

class Buffer:
    """No custody feedback for appended objects. Repetition uses only the sender's clock."""
    def __init__(self,urgent=False):
        self.urgent=urgent
        self.q={}
        self.peak=0
        self.drops=0
    def add(self,f,ready):
        k=(f.kind,f.src,0 if f.kind==FIX else f.seq)
        if k in self.q and self.q[k][0].born>f.born:return
        if k not in self.q and len(self.q)>=48:
            self.drops+=1
            return
        self.q[k]=(f,ready,0)
        self.peak=max(self.peak,len(self.q))
    def take(self,now,count):
        choices=[]
        for k,(f,ready,repeat) in list(self.q.items()):
            if now>=f.expiry:
                del self.q[k]
            elif ready<=now:
                choices.append((int(self.urgent and f.kind==FIX),repeat,priority(f),k))
        out=[]
        for _,repeat,_,k in sorted(choices)[:count]:
            f=self.q.pop(k)[0]
            out.append(f)
            if not repeat:
                self.q[k]=f,now+5*S,1
        return out

def room(length):
    # The independent suffix is outside incumbent custody. It includes a four-byte
    # length/type field. An idle slot gets its own 24-byte link envelope.
    return (216-(length+4 if length else 24))//48 if length<216 else 0

DECIDE=START-H//2

def admit(up,down):
    # Each uplink must carry 24 fixes/min plus eight places for bursts and recovery.
    # The reduced service shares one leader per team with dispatch and the other team.
    if min(up)<12*30 or min(down)<12*30:return 'closed'
    return 'full' if min(up)>=32*30 else 'leaders'

class Residual(Field):
    def __init__(self,m,params):
        super().__init__(m,params)
        self.protect=params.mode.startswith('sparePlus')
        self.deferred=defaultdict(int)
        self.queue=defaultdict(lambda:Buffer(self.protect))
        self.local=defaultdict(lambda:Buffer(self.protect))
        self.mail_seq=defaultdict(int)
        self.mask=params.mode.endswith('blind')
        self.auto='Auto' in params.mode
        self.learn=defaultdict(int)
        self.active=not self.auto
        if self.auto:
            from heapq import heapify
            self.calendar=[e for e in self.calendar if e[0]>=DECIDE]
            heapify(self.calendar)
        if self.protect or params.mode.endswith('strong'):
            for i in n.SITES:
                eligible=[u for u in sorted(m.users[i]) if u not in m.enrolled and m.radio.estimate[u]>=16]
                if len(eligible)<6:raise ValueError(('short',m.a.seed,i,len(eligible)))
                self.crew[i]=tuple(eligible[:6])
            self.radio={1+6*j+k:u for j,i in enumerate(n.SITES) for k,u in enumerate(self.crew[i])}
        self.count['min_db100']=int(min(m.radio.estimate[u] for u in self.radio.values())*100)

    def prepare(self):
        m=self.m
        if self.auto and m.tick*B==DECIDE:
            up=[self.learn[i,0] for i in n.SITES]
            down=[self.learn[0,i] for i in n.SITES]
            level='full' if self.mode=='sparePlusAutoAll' else admit(up,down)
            self.active=level!='closed'
            self.full=level=='full'
            self.count.update(learn_up8=up[0],learn_up12=up[1],learn_down8=down[0],learn_down12=down[1],
                              active=int(self.active),full=int(self.full))
        if not self.active:
            if START<=m.tick*B<END:self.count['fix_offers']+=8
            return
        key=id(m.events)
        if key not in self.layout:
            extras=[e for i in n.SITES for e in schedule(m,i)]
            self.layout[key]=sorted(m.events+extras+[('R',('desk',),k*S+50000,1,0) for k in range(10)],key=lambda e:e[2])
        m.events=self.layout[key]
        self.ok={}
        with patch.object(m.radio,'noise',self.noise):
            for u,physical in self.radio.items():
                self.ok[u]=m.radio.can_schedule(physical) and self.control.random()>=m.a.control_loss

    def upload(self,*args):return False

    def route(self,src,dst,at,f):
        assert (src==0 and dst in n.SITES) or (src in n.SITES and dst==0)
        self.queue[src,dst].add(f,at)

    def enqueue(self,i,f,at):
        self.local[i].add(f,at)

    def receive(self,u,f,at):
        if self.mask and f.kind==ACK:
            self.count['discarded']+=1
            return
        super().receive(u,f,at)

    def event(self,i,kind,j,at):
        m=self.m
        lead=1 if i==8 else 7
        if kind=='fan':
            batch=self.local[i].take(at,4)
            if not batch:return
            tx=t.tr.rf(7,12+48*len(batch))
            assert tx+30000<=FAN
            m.tx(i,tx,'down')
            m.stats['down_packets']+=1
            if START<=at<END:self.count['broadcast_us']+=tx
            if self.noise.random()<m.a.common_loss:return
            with patch.object(m.radio,'noise',self.noise):
                for u,v in self.radio.items():
                    if n.site(u)!=i or not self.ok[u] or self.noise.random()<m.a.dl_loss or not m.radio.pass_rf(v,7,False):continue
                    for f in batch:
                        if u!=f.src and (f.dst>DESK or f.dst==u):self.receive(u,f,at+tx)
            return
        if kind=='fix':
            u=lead+(m.tick*4+j)%6
            born=at//(5*S)*5*S
            f=self.nodes[u].submit(FIX,audience(u),born//S,born)
            if START<=born<END:self.count['fix_offers']+=1
            if self.protect and self.ok[u] and at-self.deferred[u]>=30*S:
                # Borrow at most one scheduled fix per user per 30s during defined bursts.
                offset=at%H
                if offset<60*S or 1200*S<=offset<1260*S:
                    pending=self.nodes[u].poll(at)
                    if pending:
                        f=pending
                        self.deferred[u]=at
                        if START<=at<END:self.count['fix_deferred']+=1
        else:
            assert kind=='mail'
            u=lead+(self.mail_seq[i]%6 if at%H<180*S else 0)
            self.mail_seq[i]+=1
            if START<=at<END:self.count['mail_turns']+=1
            if not self.ok[u]:return
            q=self.replies[u]
            while q and q[0].expiry<=at:q.popleft()
            f=q.popleft() if q else self.nodes[u].poll(at)
        if not f or not self.ok[u]:return
        assert f.born<=at<f.expiry and f.src==u
        if f.kind not in (FIX,ACK):self.sent[f.seq]+=1
        tx=SHORT-30000
        before=m.stats['client_us']
        m.stats['client_us']+=tx
        with patch.object(m.radio,'noise',self.noise):
            m.decoded=self.access_noise.random()>=m.a.access_loss and m.radio.pass_rf(self.radio[u],7,True)
        m.stats["uplink_loss"]+=int(not m.decoded)
        m.record(self.radio[u],'scheduled',before,False)
        if START<=at<END:
            self.count['access_us']+=tx
            self.count['access_attempts']+=1
        if m.decoded and at+tx<f.expiry:self.arrived_at_tower(i,f,at+tx)

    def score(self,c,hist):
        super().score(c,hist)
        values=[*self.queue.values(),*self.local.values()]
        c['side_peak']=max((x.peak for x in values),default=0)
        c['side_refused']=sum(x.drops for x in values)
        c['screen_estimate']=self.count['min_db100']

class SpareService(Service):
    def trunk(self,role,start,width):
        if role[0]=='residual':
            return self.crews.event(*role[1:],start)
        return super().trunk(role,start,width)

class SpareLedger(w.Ledger):
    def __init__(self,m):
        super().__init__(m)
        self.noise2=random.Random(m.a.seed+199888)
    def parcel_reception(self,sf,batch,width):
        self.regular_size=batch.size if batch else 52
        return super().parcel_reception(sf,batch,width)
    def send(self,i,radio,up,now,width,sf,ends=None):
        x,y=self.edges[i]
        if x not in n.SITES:
            return super().send(i,radio,up,now,width,sf,ends)
        assert sf==7 and y==0
        key='up_us' if up else 'hub_us'
        before,erased=self.c[key],self.c['erased']
        self.regular_size=0
        super().send(i,radio,up,now,width,sf,ends)
        original=self.c[key]-before
        size=self.regular_size
        assert original==(t.tr.rf(sf,size) if size else 0)
        src,dst=ends[0][0],ends[1][0]
        limit=room(size)
        assert 0<=limit<=4
        if now<DECIDE:self.m.crews.learn[src,dst]+=limit
        if START<=now<END:
            self.m.metered['free_up' if up else 'free_down']+=limit
            self.m.metered['free_%d_%d'%(src,dst)]+=limit
        batch=self.m.crews.queue[src,dst].take(now-40000,limit)
        if not batch:return
        length=(size+4 if size else 24)+48*len(batch)
        tx=t.tr.rf(7,length)
        assert length<=216 and tx+30000<=width and tx>=original
        extra=tx-original
        self.c[key]+=extra
        self.m.air_by_board[ends[0]]+=extra
        self.m.metered['tak_relay_us']+=extra
        if START<=now<END:
            self.m.metered['used_up' if up else 'used_down']+=len(batch)
        # Existing radio draw applies to the whole extended packet. Extra slots
        # use an independent stream at this link's current erasure rate.
        lost=(self.c['erased']!=erased) if size else self.noise2.randrange(100)<self.a.loss
        if not size:
            self.c['rf_tx']+=1
            self.c['erased']+=lost
        if not lost:
            for f in batch:
                if now+width-30000<f.expiry:self.m.crews.arrive(dst,now+width-30000,f)

def evaluate(job,mode,folder):
    with tempfile.TemporaryDirectory(dir=folder) as db:
        params=argparse.Namespace(path=Path(db),tracking='leaders' if 'Leads' in mode else 'full',mode=mode,lib=n.library(folder/'companion.so'),instances={})
        try:
            with patch.object(n,'Field',Residual),patch.object(w,'Service',SpareService),patch.object(SpareService,'params',params),\
                    patch.object(w,'Ledger',SpareLedger),patch.object(w.shared,'GroupCustody',Swift):
                row=w.trial(job)
        finally:
            for node in params.instances.values():node.close()
    return row
