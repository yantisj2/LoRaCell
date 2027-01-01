# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Bind the R2 queues, regional payload limits, Wi-Fi and dormant map to one replay."""
from collections import Counter
from contextlib import contextmanager
import ctypes as ct
from pathlib import Path
import subprocess
from unittest.mock import patch
import loracell_r2 as r
from .base import b
from . import mixed

SRC=Path(__file__).resolve().parents[1]/'loracell_r2'
U=ct.c_uint32
P=ct.c_void_p
I=ct.c_int
START_EPOCH=320  # Leave one warmup rotation before the first measured cycle.
GEN=1

class Turn(ct.Structure):
    _fields_=[('cycle',U),('uid',ct.c_uint16),('slot',ct.c_uint16),
              ('attempt',r.U8),('span',r.U8),('sf',r.U8),('pad',r.U8)]

def build(folder,cc='cc'):
    path=Path(folder)/'meter.so'
    subprocess.run([cc,'-std=c11','-Os','-shared','-fPIC','-Wall','-Wextra','-Werror',
                    str(SRC/'regional.c'),str(SRC/'dormant.c'),'-o',str(path)],check=True)
    return path

def library(path):
    lib=r.library(path)
    assert ct.sizeof(Turn)==12
    for name,ret,args in (
        ('lc_map_bytes',ct.c_size_t,[U]),
        ('lc_map_init',I,[P,ct.c_size_t,U,U,U,I,U,U]),
        ('lc_map_add',I,[P,U,U,U,U,P,U]),
        ('lc_map_seal',I,[P,P,ct.c_size_t]),
        ('lc_turn_at',I,[P,U,U,U,ct.POINTER(Turn)]),
        ('lc_accept',I,[P,U,U,U,U,U,U,I]),
        ('lc_put_copy',I,[ct.POINTER(r.Queue),ct.POINTER(r.Record)]),
        ('lc_pack_limit',I,[ct.POINTER(r.Queue),r.U64,r.U64,I,U,ct.POINTER(r.Batch)])):
        fn=getattr(lib,name)
        fn.argtypes=args
        fn.restype=ret
    return lib

class Maps:
    """The simulator owns allocation. C holds each serving radio's local owners only."""
    def __init__(self,lib,limit):
        self.lib=lib
        self.limit=limit
        self.arenas={}
        self.scratch=ct.create_string_buffer(4096)
        self.c=Counter()
        self.out=Turn()

    def allocate(self,i,n):
        return ct.create_string_buffer(n),self.scratch

    def load(self,i,rounds,periodic,groups):
        n=self.lib.lc_map_bytes(self.limit)
        assert n and i not in self.arenas
        arena,scratch=self.allocate(i,n)
        self.arenas[i]=arena
        assert self.lib.lc_map_init(arena,n,self.limit,3 if i<4 else 7,rounds,periodic,GEN,160)
        used=0
        for lanes,users in groups:
            for z,(tick,col,span) in enumerate(lanes):
                ids=[u for u,_ in users[z::len(lanes)]][:rounds]
                if not ids:continue
                shift=(z*73+i*37)%(160 if periodic else rounds)
                if used+len(ids)>self.limit:raise ValueError(f'cell {i} exceeds configured meter cap')
                assert self.lib.lc_map_add(arena,tick,col,span,shift,
                       (ct.c_uint16*len(ids))(*ids),len(ids))
                used+=len(ids)
                self.c['lanes']+=1
        assert self.lib.lc_map_seal(arena,scratch,len(scratch))
        self.c['assigned']+=used
        self.c['largest']=max(self.c['largest'],used)

    def appointment(self,i,ep,beat,col,uid,span,sf,k,born,decoded,expected):
        # Independent reference position and RF outcomes come from the Python
        # planner. The C controller must independently resolve identity and accept.
        epoch=START_EPOCH+ep
        buf=self.arenas[i]
        out=self.out
        assert self.lib.lc_turn_at(buf,epoch,beat,col,out)
        assert (out.uid,out.span,out.sf,out.attempt)==(uid,span,sf,k)
        cycle=(START_EPOCH+born)//160+1
        assert out.cycle==cycle
        self.c['appointments']+=1
        if not decoded:return False
        accepted=self.lib.lc_accept(buf,epoch,beat,col,uid,GEN,cycle,1)
        assert accepted==int(expected)
        self.c['accepted' if accepted else 'duplicates']+=1
        return bool(accepted)

class Regional(r.Link):
    def insert(self,item,urgent):
        if item[1]!=4:return super().insert(item,urgent)
        assert urgent
        data=r.Record(ready=item[0],expires=item[2],kind=4,token=self.admitted)
        slot=self.lib.lc_put_copy(self.pool,data)
        if slot<0:return False
        assert self.refs[slot] is None
        self.refs[slot]=item
        self.admitted+=1
        return True

    def next_packet(self,now,cut,c):
        if hasattr(self,'prepared'):
            pkt=self.prepared
            del self.prepared
            return pkt
        retry=self.custody.due(cut)
        pending=self.custody.pending
        blocked=retry is not None or bool(pending and self.custody.seq-min(pending)>=8)
        batch=self.batch
        assert self.n==self.pool.used
        assert self.lib.lc_pack_limit(self.pool,now,cut,blocked,self.limit,batch)
        for i in batch.expired[:batch.discarded]:
            c[r.tr.NAMES[self.detach(i)[1]]+'_expired']+=1
        items=[self.detach(i) for i in batch.taken[:batch.n]]
        self.n-=batch.n+batch.discarded
        assert self.n==self.pool.used and not (blocked and items)
        if items:
            assert batch.bytes==24+sum(r.tr.COST[x[1]] for x in items)<=self.limit
            return self.custody.insert(items,batch.bytes,now)
        return retry

@contextmanager
def controller(lib,cap,hold):
    initial=b.Paced.__init__
    original=b.score
    def init(router,m):
        initial(router,m)
        router.lib=lib
        router.lan={}
        router.tail=hold
        m.study_name='tx5-500' # selects 5 TX and 6 RX, duration is explicit
        m.maps=Maps(lib,cap)
        for up,links in ((True,router.up),(False,router.down)):
            for i,(x,y) in enumerate(router.edges):
                edge=(x,y) if up else (y,x)
                prior=links[i]
                assert prior is router.routes[edge] and not prior.n
                q=Regional(lib,m.urgent)
                q.limit=getattr(prior,'limit',216)
                q.custody=prior.custody
                links[i]=router.routes[edge]=q
        assert len(router.routes)==2*len(router.edges)
    def result(m):
        row=original(m)
        c=m.maps.c
        if hasattr(m,'wheel'):
            assert len(m.maps.arenas)==24
            assert c['assigned']+m.wheel.c['no_seat']==m.wheel.cfg.total-416
            assert c['appointments']==m.wheel.c['cycle_checks']
            assert c['accepted']<=c['assigned']
        links=list(m.router.routes.values())
        lan=list(m.router.lan.values())
        assert lan and all(w.tx_peak<=5 and w.rx_peak<=6 and not w.overflow for w in lan)
        assert all(q.n==q.pool.used and q.peak<=192 for q in links)
        row.update({f'c_{k}':c[k] for k in ('appointments','accepted','duplicates','assigned','lanes','largest')})
        row.update(cap=cap,hold_us=hold,queue_peak=max(q.peak for q in links),
                   queue_admit=sum(q.admitted for q in links),
                   queue_drop=sum(m.router.c[k+'_drop'] for k in r.tr.NAMES),
                   wifi_tries=m.router.c['bus_tries'],wifi_missed=m.router.c['bus_missed'],
                   wifi_tx=max(w.tx_peak for w in lan),wifi_rx=max(w.rx_peak for w in lan),
                   wifi_overflow=sum(w.overflow for w in lan))
        return row
    with (patch.object(b.Paced,'__init__',init),patch.object(b.Paced,'local',r.Controller.local),
          patch.object(b,'PACK',Regional.next_packet),patch.object(mixed,'SCORE',result),
          patch.object(b,'score',result)):
        yield

def simulate(job):
    seed,load,members,cfg,cap,hold,path=job
    with controller(library(path),cap,hold):
        if cfg is None:
            return dict(meter_total=416,meter_mode='base',meter_policy='none',meter_sink='district',
                        meter_placement='edge',**b.trial(('paced','ring',load,members,seed)))
        return mixed.run((seed,load,members,cfg))
