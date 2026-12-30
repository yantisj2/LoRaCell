#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Replay repaired regional links through the same C queue and LAN controller."""
import argparse
import csv
import ctypes as ct
from dataclasses import replace
import hashlib
from multiprocessing import Pool
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import loracell_idle as sim

ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'tools/loracell_r2'
tr=sim.t.tr
CAP=192
U8,U32,U64=ct.c_uint8,ct.c_uint32,ct.c_uint64
SEEDS=sim.SEEDS
# The tail holds buffers AFTER the 3 ms exchange. It is not extra path delay.
PROFILES={'python':None,'r2':0,'retained':40000,'stalled':100000,
          'wide500':500000,'r2-500':500000,'tx5-500':500000}
original_measure=sim.measure


class Record(ct.Structure):
    _fields_=[('ready',U64),('expires',U64),('token',U32),('metadata',U32*5),
              ('kind',U8),('next',U8),('flags',U8),('hops',U8),('sealed',U8*48)]


class Queue(ct.Structure):
    _fields_=[('records',Record*CAP),('head',U8*5),('tail',U8*5),('count',U8*5),
              ('free_slot',U8),('used',U8),('peak',U8)]


class Batch(ct.Structure):
    _fields_=[('taken',U8*8),('expired',U8*CAP),('n',U8),('discarded',U8),('bytes',U8)]


class Wifi(ct.Structure):
    _fields_=[('starts',U64*32),('tx_span',U32),('rx_span',U32),('duration',U32),
              ('n',U8),('tx_limit',U8),('rx_limit',U8),('tx_peak',U8),('rx_peak',U8),
              ('waits',U32),('blocked',U32),('overflow',U32)]


def build(directory,cc='cc'):
    path=Path(directory)/'controller.so'
    subprocess.run([cc,'-std=c11','-Os','-fPIC','-shared','-Wall','-Wextra','-Werror',
                    str(SRC/'controller.c'),'-o',str(path)],check=True)
    return path


def library(path):
    # All simulator references live on the host. The controller owns indices.
    lib=ct.CDLL(str(path))
    for name,out,args in [
        ('lc_queue_bytes',U32,[]),('lc_wifi_bytes',U32,[]),
        ('lc_init',None,[Queue]),('lc_put',ct.c_int,[Queue,Record,ct.c_int]),
        ('lc_take',ct.c_int,[Queue,U32]),('lc_pack',None,[Queue,U64,U64,ct.c_int,Batch]),
        ('lc_wifi_init',ct.c_int,[Wifi,U32,U32,U32,U32]),
        ('lc_reserve',U64,[Wifi,U64,U64,U64])]:
        fn=getattr(lib,name)
        fn.argtypes=[ct.POINTER(k) if issubclass(k,ct.Structure) else k for k in args]
        fn.restype=out
    assert lib.lc_queue_bytes()==ct.sizeof(Queue) and lib.lc_wifi_bytes()==ct.sizeof(Wifi)
    assert ct.sizeof(Record)==96 and tr.COST==(48,48,48,24)
    return lib


class Lane:
    """The existing reroute loop drains or rotates one ordinary lane at a time."""
    def __init__(self,link,kind):
        self.link,self.kind=link,kind

    def __len__(self):
        return self.link.pool.count[self.kind]

    def popleft(self):
        return self.link.detach(self.link.lib.lc_take(self.link.pool,self.kind))

    def append(self,item):
        assert item[1]==self.kind and self.link.insert(item,False)


class Link(tr.Pipe):
    def __init__(self,lib,urgent):
        super().__init__()
        self.lib,self.urgent=lib,urgent
        self.pool=Queue()
        self.batch=Batch()
        self.lib.lc_init(self.pool)
        self.queue=[Lane(self,k) for k in range(4)]
        self.refs=[None]*CAP
        self.admitted=0

    @property
    def fast(self):
        return self.pool.count[4]

    def insert(self,item,urgent):
        ready,k,expiry,_,_=item
        assert 0<=k<4 and 0<=ready and 0<=expiry
        data=Record(ready=ready,expires=expiry,kind=k,token=self.admitted)
        slot=self.lib.lc_put(self.pool,data,urgent)
        if slot<0:
            return False
        assert self.refs[slot] is None
        self.refs[slot]=item
        self.admitted+=1
        return True

    def put(self,item,c):
        if not self.insert(item,self.urgent(item[-1])):
            c[tr.NAMES[item[1]]+'_drop']+=1
            return
        self.n+=1
        assert self.n==self.pool.used
        self.peak=self.pool.peak

    def detach(self,i):
        assert 0<=i<CAP
        item=self.refs[i]
        assert item is not None
        self.refs[i]=None
        return item

    def next_packet(self,now,cut,c):
        custody=self.custody
        retry=custody.due(cut)
        blocked=retry is not None or bool(custody.pending and custody.seq-min(custody.pending)>=8)
        b=self.batch
        assert self.n==self.pool.used
        self.lib.lc_pack(self.pool,now,cut,blocked,b)
        for i in b.expired[:b.discarded]:
            c[tr.NAMES[self.detach(i)[1]]+'_expired']+=1
        items=[self.detach(i) for i in b.taken[:b.n]]
        self.n-=b.n+b.discarded
        assert self.n==self.pool.used and not (blocked and items)
        self.packet=retry
        if items:
            assert b.bytes==24+sum(tr.COST[x[1]] for x in items)<=216
            self.packet=custody.insert(items,b.bytes,now)
            c['fresh_frames']+=1
            c['four_items']+=len(items)>=4
        return self.packet


class Controller(sim.LinkLedger):
    def __init__(self,m):
        super().__init__(m)
        self.lan={}
        for direction,links in ((True,self.up),(False,self.down)):
            for i,(x,y) in enumerate(self.edges):
                edge=(x,y) if direction else (y,x)
                assert not links[i].n and self.routes[edge] is links[i]
                links[i]=self.routes[edge]=Link(self.lib,m.urgent)
        assert len(self.routes)==2*len(self.edges)

    def local(self,at,cutoff,radio,site=-1,collector=False,dark=False):
        if not radio:
            return at
        self.c['bus_requests']+=1
        assert at>=self.floor>=0
        if site not in self.lan:
            w=self.lan[site]=Wifi()
            tx,rx={'wide500':(16,10),'tx5-500':(5,6)}.get(self.m.study_name,(4,6))
            assert self.lib.lc_wifi_init(w,tr.WIFI_US,self.tail,tx,rx)
        w=self.lan[site]
        for attempt in range(3):
            at=self.lib.lc_reserve(w,self.floor,at,cutoff)
            if not at:
                self.c['bus_deadline']+=1
                break
            self.c['bus_tries']+=1
            self.c['bus_retries']+=attempt>0
            self.c['bus_us']+=tr.WIFI_US
            if not dark and (self.edge_rng if collector else self.bus_rng).random()>=tr.WIFI_LOSS:
                return at
        self.c['bus_missed']+=1
        return None


def measure(m,name,seed):
    ref=original_measure(m,name,seed)
    counts=sim.Counter()
    digest=hashlib.sha256()
    start=sim.op.r.OUT
    end=start+m.scenario.duration*60*sim.S
    assert sim.START<=start<end<=sim.END
    for group in m.groups:
        if not sim.START<=group[0].born<sim.END:
            continue
        during=start<=group[0].born<end
        stop=group[0].born+sim.H
        for p in group:
            peer=next(iter(p.targets.values()))[0]
            weak='weak' in (m.radio.tier[p.sender],m.radio.tier[peer])
            ack=m.receipts.get(p)
            proof=m.done.get(ack.serial,stop) if ack else stop
            delivered=m.done.get(p.serial,stop)
            digest.update(str((p.serial,p.born,delivered,proof)).encode())
            if during:
                for tag in ('cut','cut_weak') if weak else ('cut',):
                    counts[tag+'_planned']+=1
                    counts[tag+'_verified']+=proof<stop
                    counts[tag+'_proof180']+=proof<stop and proof-p.born<=180*sim.S
    for p in sorted(m.alarms,key=lambda p:p.serial):
        if sim.START<=p.born<sim.END:
            landed=m.alarm_done.get(p,p.expires)
            digest.update(str((p.serial,p.born,landed)).encode())
            if start<=p.born<end:
                counts['cut_alarms']+=1
                counts['cut_alarm_ok']+=landed<p.expires
                if m.radio.tier[p.sender]=='weak':
                    counts['cut_weak_alarms']+=1
                    counts['cut_weak_alarm_ok']+=landed<p.expires
    c=m.router.c
    counts.update(c)
    lan=list(getattr(m.router,'lan',{}).values())
    assert all(w.tx_peak<=w.tx_limit and w.rx_peak<=w.rx_limit and not w.overflow for w in lan)
    peak=max(q.peak for q in m.router.routes.values())
    assert c['bus_requests']>0 and c['failed_tx']>0
    fields=('resident_trace resident_planned resident_verified resident_10 resident_60 '
            'home_leaf_planned home_leaf_verified weak_n weak_confirmed home_alerts home_alert_ok '
            'weak_alerts weak_alert_ok alarms alarms_done samples landed listeners heard '
            'tower_us backhaul_us network_status_us')
    extra=('cut_planned cut_verified cut_proof180 cut_weak_planned cut_weak_verified '
           'cut_weak_proof180 cut_alarms cut_alarm_ok cut_weak_alarms cut_weak_alarm_ok '
           'bus_requests bus_tries bus_retries bus_deadline bus_missed failed_tx '
           'post_drop receipt_drop group_drop sample_drop fresh_frames rf_tx retry moved cloned')
    return dict(home=name,seed=seed,profile=m.study_name,level=m.scenario.level,
                **{k:ref[k] for k in fields.split()},**{k:counts[k] for k in extra.split()},
                peak_queue=peak,tx_peak=max((w.tx_peak for w in lan),default=0),
                rx_peak=max((w.rx_peak for w in lan),default=0),
                waits=sum(w.waits for w in lan),blocked=sum(w.blocked for w in lan),
                outcomes=digest.hexdigest(),license=sim.op.LICENSE)


def simulate(job):
    home,level,seed,profile,path=job
    tail=PROFILES[profile]
    conf=replace(sim.PLANS['guard10'],short_status=True)
    case=replace(sim.op.CASES[home],level=level,mode='repair')
    with (patch.dict(sim.PLANS,{profile:conf}),patch.dict(sim.op.CASES,{home:case}),
          patch.object(sim,'measure',measure),patch.object(sim,'LinkLedger',Controller if tail is not None else sim.LinkLedger),
          patch.object(Controller,'lib',library(path) if tail is not None else None,create=True),
          patch.object(Controller,'tail',tail,create=True)):
        return sim.simulate((home,profile,seed))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--cc',default='cc')
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    p.add_argument('--homes',choices=sim.CASES,nargs='+',default=sim.CASES)
    p.add_argument('--levels',choices=('ten','plus'),nargs='+',default=['plus','ten'])
    p.add_argument('--profiles',choices=PROFILES,nargs='+',default=list(PROFILES))
    a=p.parse_args()
    if not __debug__ or a.workers<1:
        p.error('Use positive workers with assertions enabled.')
    with tempfile.TemporaryDirectory() as temp:
        path=build(temp,a.cc)
        jobs=[(h,l,s,k,path) for l in a.levels for s in a.seeds for h in a.homes for k in a.profiles]
        with Pool(a.workers,maxtasksperchild=6) as pool:
            w=None
            for row in pool.imap(simulate,jobs):
                if w is None:
                    w=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row)
                sys.stdout.flush()


if __name__=='__main__':
    main()
