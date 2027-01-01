# MIT. Copyright (c) 2026 Jonathan Yantis. Simulation data CC BY 4.0.
"""Shared municipal radio experiment. Reserve one access wave, never any ordinary downlinks."""
import argparse,random,tempfile
from collections import Counter,defaultdict
from pathlib import Path
from unittest.mock import patch
import loracell_windows as w
import loracell_native_tak as n
from loracell_windows import t,B,S,H,START,END
from lc_tak.client import FIX,ACK,CHAT,CANCEL,HELP,POINT,DESK,audience

UL=t.tr.rf(8,64)+30000
DL=t.tr.rf(8,108)+30000
assert 6*UL+DL<=724640 and max(UL,DL)<=w.F

def holes(i):
    # The hub's other lane is busy. Only the outer-site board is available.
    assert i in n.SITES
    shift=w.F if i==8 else 0
    return [(w.UP+shift,'return'),(w.DOWN+shift,'return'),
            (w.UP+shift+5*S,'message'),(w.DOWN+shift+5*S,'return')]

def calendar(m,i):
    intervals=[]
    for kind,r,at,k,width in m.events:
        if r=='SR' or (kind=='R' and r[1]=='SR') or (
                kind=='R' and r[0] in (7,9) and any(i in m.router.edges[e] for e,*_ in r[1])):
            intervals.append((at,at+k*width))
    slots=holes(i)
    for at,role in slots:
        length=UL if role=='message' else DL
        assert all(at>=end or at+length<=start for start,end in intervals)
        intervals.append((at,at+length))
    return [('R',('aux',i,role),at,1,UL if role=='message' else DL) for at,role in slots]

class Field(n.Field):
    def __init__(self,m,params):
        super().__init__(m,params)
        self.mode=params.mode
        self.skip=set()
        self.echo=defaultdict(dict)
        self.extra=self.mode!='resident'
        self.noise=random.Random(m.a.seed+700074)
        self.access_noise=random.Random(m.a.seed+700075)
        self.control=random.Random(m.a.seed+700076)
        if self.extra:
            # Choose unused surveyed positions in numerical order. No realized losses enter selection.
            for i in n.SITES:
                options=[u for u in sorted(m.users[i]) if u not in m.enrolled and m.radio.estimate[u]>=12]
                if len(options)<6:raise ValueError(('coverage',m.a.seed,i,len(options)))
                self.crew[i]=tuple(options[:6])
            self.radio={1+6*j+k:u for j,i in enumerate(n.SITES) for k,u in enumerate(self.crew[i])}
            assert not set(self.radio.values())&m.enrolled
        self.count['min_db100']=int(min(m.radio.estimate[u] for u in self.radio.values())*100)
        self.count['added_users']=12 if self.extra else 0
        for node in self.nodes.values():
            assert params.lib.lc_messages(node.ptr,8)==1 and params.lib.lc_points(node.ptr,4)==1
        self.layout={}

    def prepare(self):
        m=self.m
        key=id(m.events)
        if key not in self.layout:
            aux=[event for i in n.SITES for event in calendar(m,i)]
            desk=[('R',('desk',),k*S+50000,1,0) for k in range(10)]
            self.layout[key]=sorted(m.events+desk+aux,key=lambda e:e[2])
        m.events=self.layout[key]
        for team in self.crew.values():
            m.check.update(team)
            m.listen.update(team)
        if self.extra:
            # The extra receivers do not consume the background clients' random draws.
            with patch.object(m.radio,'noise',self.noise),patch.object(m,'control',self.control):
                for u in self.radio.values():m.hears(u)

    def transmit(self,i,u,at,f):
        m=self.m
        with patch.object(m.radio,'noise',self.noise),patch.object(m,'rng',self.access_noise):
            return super().transmit(i,u,at,f)

    def message(self,i,at,index):
        lead=1 if i==8 else 7
        slot=(at%H)//B
        u=lead+((3*slot+index)%6 if slot<18 else 0)
        q=self.replies[u]
        if self.m.hears(self.radio[u]):
            while q and q[0].expiry<=at:q.popleft()
            f=q.popleft() if q else self.nodes[u].poll(at)
            if f:self.transmit(i,u,at,f)

    def upload(self,i,at,width):
        if i not in n.SITES or at%B!=w.ACCESS:return False
        assert 6*UL+DL<=width
        for j in range(2):self.message(i,at+j*UL,j)
        lead=1 if i==8 else 7
        for j in range(4):
            u=lead+(at//B*4+j)%6
            born=at//B*B
            f=self.nodes[u].submit(FIX,audience(u),born//S,born)
            if START<=born<END:self.count['fix_offers']+=1
            if self.m.hears(self.radio[u]):self.transmit(i,u,at+(j+2)*UL,f)
        self.broadcast(i,at+6*UL,DL)
        return True

    def broadcast(self,i,at,width):
        m=self.m
        batch=[]
        q,echo=self.dl[i],self.echo[i]
        def rank(f):
            return (0 if f.kind in (HELP,CANCEL,ACK) else 1 if f.kind==CHAT else 2 if f.kind==POINT
                    else 3 if f.src in n.LEADS else 4,f.born,f.seq)
        for queue in (q,echo):
            for key,(f,_) in list(queue.items()):
                if f.expiry<=at:del queue[key]
            for key in sorted(queue,key=lambda k:rank(queue[k][0])):
                f,ready=queue[key]
                if ready<=at and len(batch)<2:
                    del queue[key]
                    batch.append(f)
                    if queue is q and len(echo)<32:
                        echo[key]=f,at+S
        if not batch:return
        tx=t.tr.rf(8,108 if len(batch)==2 else 64)
        assert tx+m.guard<=width
        m.tx(i,tx,'down')
        m.stats['down_packets']+=1
        m.stats['double_down']+=len(batch)==2
        if START<=at<END:self.count['broadcast_us']+=tx
        if self.noise.random()<m.a.common_loss:return
        with patch.object(m.radio,'noise',self.noise):
            for u,v in self.radio.items():
                if n.site(u)!=i or not m.receives(v) or self.noise.random()<m.a.dl_loss or not m.radio.pass_rf(v,8,False):continue
                for f in batch:
                    if f.src!=u and (f.dst>DESK or f.dst==u):self.receive(u,f,at+tx)

    def score(self,c,hist):
        super().score(c,hist)
        assert c['fix_offers']==5760 and c['viewer_us']==(84 if self.full else 74)*(END-START)
        c['fix_n']=c['fix_offers'] if self.full else c['fix_offers']//6
        c['crew_peak']=max(self.m.router.up[i-4].peak for i in n.SITES)
        c['worst_src'],c['worst_dst']=min(
            ((u,v) for u in self.radio for v in self.nodes if v!=u and
             ((v==DESK and self.full) or (v!=DESK and n.site(u)==n.site(v)) or u in n.LEADS)),
            key=lambda k:n.fresh_time(self.seen[k],60))

class Service(n.Service):
    def trunk(self,role,start,width):
        if role[0]=='aux':
            _,i,kind=role
            if kind=='message':
                return self.crews.message(i,start,2)
            return self.crews.broadcast(i,start,width)
        return super().trunk(role,start,width)

class Swift(w.shared.GroupCustody):
    def due(self,cutoff):
        regular=super().due(cutoff)
        if regular:return regular
        return next((p for p in self.pending.values() if cutoff-p.sent>=5*S and
                     any(getattr(item[-1],'atak',False) or getattr(item[-1],'topic',None)=='alarm'
                         for item in p.items)),None)

def evaluate(job,mode,folder):
    with tempfile.TemporaryDirectory(dir=folder) as db:
        params=argparse.Namespace(path=Path(db),tracking='full',mode=mode,lib=n.library(folder/'companion.so'),instances={})
        try:
            with patch.object(n,'Field',Field),patch.object(w,'Service',Service),patch.object(Service,'params',params),\
                    patch.object(w.shared,'GroupCustody',Swift if mode!='ordinary' else w.shared.GroupCustody):
                row=w.trial(job)
        finally:
            for node in params.instances.values():node.close()
    return row
