#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Bounded virtual clients and scenario events. Offline simulator, no serial or RF access."""
import argparse
from collections import Counter, deque
import ctypes as ct
from dataclasses import dataclass
import json
from pathlib import Path
from struct import Struct
import subprocess
import sys
import tempfile

import loracell_r2 as controller

HERE=Path(__file__).resolve().parent
ACTIVE,PENDING=0,1
SECOND=1_000_000
EVENT=Struct('!HHHBB')
OPS=('set','backhaul','fade','restart')


class Seat(ct.Structure):
    _fields_=[('session',ct.c_uint16),('revision',ct.c_uint16),('sequence',ct.c_uint16),
              ('serving',ct.c_uint8),('wanted',ct.c_uint8)]


class Pool(ct.Structure):
    _fields_=[('seats',ct.POINTER(Seat)),('bits',ct.POINTER(ct.c_uint32)),
              ('n',ct.c_uint16),('words',ct.c_uint16),('cursor',ct.c_uint16*2)]


def build(folder):
    """Compile the small participant state machine separately from the real queue."""
    path=Path(folder)/'virtual.so'
    subprocess.run(['cc','-std=c11','-Os','-Wall','-Wextra','-Werror','-fPIC','-shared',
                    str(HERE/'loracell_r2/virtual.c'),'-o',str(path)],check=True)
    lib=ct.CDLL(str(path))
    p,u=ct.POINTER(Pool),ct.c_uint
    for name,args in [('vc_bytes',[u]),('vc_init',[p,u,ct.c_void_p,u]),('vc_set',[p,u,u,u]),
                      ('vc_next',[p,u]),('vc_accept',[p,u,u]),('vc_send',[p,u])]:
        fn=getattr(lib,name)
        fn.argtypes=args
        fn.restype=u
    assert ct.sizeof(Seat)==8
    return lib


class Fleet:
    """An isolated alias space per run. Never use an alias as a real credential."""
    def __init__(self,lib,n):
        self.lib=lib
        self.pool=Pool()
        if type(n)!=int or not 1<=n<=2048:
            raise ValueError('expected 1..2048 clients')
        self.size=lib.vc_bytes(n)
        self.storage=(ct.c_uint32*(self.size//4))()
        if not lib.vc_init(self.pool,n,self.storage,self.size):
            raise ValueError('invalid storage')

    def seat(self,uid):
        if type(uid)!=int or not 1<=uid<=self.pool.n:
            raise ValueError('unknown alias')
        return self.pool.seats[uid-1]

    def assign(self,first,count,target):
        if any(type(x)!=int or x<0 or x>65535 for x in (first,count,target)) or not self.lib.vc_set(
                self.pool,first,count,target):
            raise ValueError('invalid virtual range or generation exhausted')

    def select(self,lane):
        if lane not in (ACTIVE,PENDING):
            raise ValueError('invalid lane')
        return self.lib.vc_next(self.pool,lane)

    def accept(self,uid,revision):
        self.seat(uid)
        if type(revision)!=int or not 1<=revision<=65535:
            return False
        return bool(self.lib.vc_accept(self.pool,uid,revision))

    def send(self,uid):
        self.seat(uid)
        return self.lib.vc_send(self.pool,uid)


@dataclass(frozen=True)
class Event:
    beat:int
    op:str
    first:int
    count:int
    target:int=0

    def pack(self):
        fields=self.beat,self.first,self.count,self.target
        if (any(type(x)!=int or not 0<=x<=65535 for x in fields) or self.target>255 or
                self.op not in OPS or not self.count):
            raise ValueError('invalid event')
        if self.op=='set':
            if not self.first or self.first+self.count>2049:
                raise ValueError('bad client range')
        elif self.first or self.target or (self.op=='restart' and self.count!=1):
            raise ValueError('bad outage')
        return EVENT.pack(self.beat,self.first,self.count,OPS.index(self.op),self.target)


def decode(data,n,beats):
    if len(data)%EVENT.size or len(data)>64*EVENT.size:
        raise ValueError('need at most 64 complete events')
    result=[]
    for beat,first,count,op,target in EVENT.iter_unpack(data):
        if op>=len(OPS) or beat>=beats or (result and beat<result[-1].beat):
            raise ValueError('unknown operation, time or order')
        e=Event(beat,OPS[op],first,count,target)
        e.pack()
        if (e.op=='set' and first+count-1>n) or (e.op!='set' and beat+count>beats):
            raise ValueError('outside scenario')
        result.append(e)
    return result


def scenario(n,beats):
    """One cold start, a migration, a backhaul cut, loss, departures and a return wave."""
    if n<4 or beats<20:
        raise ValueError('need at least four participants and twenty beats')
    half=n//2
    return [Event(0,'set',1,n,1),Event(beats//3,'set',1,half,2),
            Event(beats//3,'backhaul',0,beats//4),Event(beats//2,'fade',0,2),
            Event(2*beats//3,'set',1,half//2,0),Event(3*beats//4,'restart',0,1),
            Event(4*beats//5,'set',1,half//2,3)]


@dataclass(frozen=True)
class Beat:
    # Physical uplinks and conditional returns to the tower for tower-originated
    # data. A missing return never proves the client received that packet.
    uplink:int=0x7fff
    returned:int=0x3fff
    five:bool=False


def radio_positions(plan):
    # Pack in chronological order per direction. Every conditional grant
    # slot follows the corresponding request, including the SF9 swap.
    directory=str(controller.ROOT/'firmware/pair')
    if directory not in sys.path:
        sys.path.insert(0,directory)
    import carrier
    pattern=plan.get('pattern','base')
    if pattern not in carrier.PATTERNS:
        raise ValueError('unknown field calendar')
    if pattern in carrier.SPREAD:
        raise ValueError('PHY trials cannot provide service grants')
    if pattern=='five3':
        # This diagnostic calendar puts a downlink before its request.
        raise ValueError('3/18 RF experiment cannot provide ordered virtual grants')
    up=[j for j in range(1,30) if carrier.uplink(j,pattern)]
    down=[j for j in range(1,30) if not carrier.uplink(j,pattern)]
    assert len(up)==15 and len(down)==14 and all(a<b for a,b in zip(up,down))
    return up,down


def _mask(samples,start,positions):
    return sum(samples[start+j]<<i for i,j in enumerate(positions))


def physical(paths,twin,node,manifest):
    directory=str(controller.ROOT/'firmware/pair')
    if directory not in sys.path:
        sys.path.insert(0,directory)
    import diagnostics as diag
    import field_series
    target=diag.binding(twin,node,1)
    diag.desired_image(twin,target,manifest,1)
    docs=[json.loads((p/'tower.json').read_text()) for p in paths]
    studies=field_series.series(docs,target)
    if any(w['origin']!='bench' for w in studies):
        raise ValueError('expected physical observations')
    stream=[]
    for doc in docs:
        p,h,_=diag.events(doc,target)
        up,down=radio_positions(p)
        samples={n:r[4 if n%30 in up else 5] for (tag,n),r in h.items() if tag=='L'}
        for b in range(diag.TRAIN,diag.TRAIN+p['beats']):
            stream.append(Beat(_mask(samples,30*b,up),_mask(samples,30*b,down),
                               p.get('pattern')=='five'))
    return stream


class Exercise:
    """One logical controller. Actual turns gate synthetic work, never vice versa."""
    def __init__(self,lib,queue_lib,n,events,beats,*,admissions=3,parcels=4,copies=1):
        if (not 1<=beats<=65535 or not 1<=admissions<=14 or
                not 1<=parcels<=8 or not 1<=copies<=100):
            raise ValueError('outside fixture bounds')
        self.clients=Fleet(lib,n)
        self.lib=queue_lib
        self.q=controller.Queue()
        self.lib.lc_init(self.q)
        self.beats=beats
        self.tick=0
        self.commands=deque(decode(b''.join(e.pack() for e in events),n,beats))
        self.outage=self.fade=0
        self.admissions,self.parcels,self.copies=admissions,parcels,copies
        self.stats=Counter()
        self.echo=deque()
        self.trace=[]

    def apply(self):
        t=self.tick
        while self.commands and self.commands[0].beat==t:
            e=self.commands.popleft()
            if e.op=='set':
                self.clients.assign(e.first,e.count,e.target)
            elif e.op=='backhaul':
                self.outage=max(self.outage,t+e.count)
            elif e.op=='fade':
                self.fade=max(self.fade,t+e.count)
            elif e.op=='restart':
                # A cold queue reset with bindings restored. This does not
                # claim an embedded controller can retain volatile queues.
                self.stats['reset_loss']+=self.q.used
                self.stats['echo_reset']+=len(self.echo)
                self.lib.lc_init(self.q)
                self.echo.clear()

    def offer(self,uid,serial,now):
        seat=self.clients.seat(uid)
        # One primary per decoded UL. More copies are *additional synthetic*
        # feeder traffic to this queue, never extra decodes of one packet.
        for i in range(self.copies):
            self.stats['offered']+=1
            token=self.stats['offered']
            item=controller.Record()
            item.ready=now
            item.expires=now+180*SECOND
            item.kind=controller.tr.SENSOR if token%5<2 else controller.tr.DATA
            item.token=token
            item.metadata[0]=uid
            item.metadata[1]=seat.serving
            item.metadata[2]=seat.session
            item.metadata[3]=serial
            item.metadata[4]=i
            urgent=token%37==0
            if urgent:
                self.stats['priority_offered']+=1
            accepted=self.lib.lc_put(self.q,item,int(urgent))>=0
            if not accepted:
                self.stats['rejected']+=1
                self.stats['priority_rejected']+=urgent
            self.stats['peak']=max(self.stats['peak'],self.q.used)

    def forward(self,now,limit):
        for _ in range(limit):
            batch=controller.Batch()
            self.lib.lc_pack(self.q,now,now,self.tick<self.outage,batch)
            self.stats['expired']+=batch.discarded
            if not batch.n:
                break
            assert self.tick>=self.outage and batch.bytes<=216
            self.stats['parcels']+=1
            for i in batch.taken[:batch.n]:
                item=self.q.records[i]
                self.stats['forwarded']+=1
                if item.metadata[4] or item.kind!=controller.tr.DATA:
                    continue
                self.stats['echo_created']+=1
                if len(self.echo)==controller.CAP:
                    self.stats['echo_overflow']+=1
                else:
                    self.echo.append((*item.metadata[:3],item.expires))

    def deliver(self,now,observed):
        while self.echo:
            uid,old,session,expiry=self.echo.popleft()
            seat=self.clients.seat(uid)
            if now>=expiry:
                self.stats['echo_expired']+=1
            elif seat.session!=session or not seat.serving:
                self.stats['echo_stale']+=1
            else:
                self.stats['rerouted']+=old!=seat.serving
                self.stats['echo_confirmed' if observed else 'echo_unconfirmed']+=1
                break

    def step(self,row):
        if self.tick>=self.beats or not (0<=row.uplink<=0x7fff and 0<=row.returned<=0x3fff):
            raise ValueError('outside fixture')
        self.apply()
        c=self.stats
        up=row.uplink if self.tick>=self.fade else 0
        ack=row.returned if self.tick>=self.fade else 0
        c['observed_ul']+=row.uplink.bit_count()
        c['observed_return']+=row.returned.bit_count()
        c['synthetic_erasure']+=row.uplink.bit_count()-up.bit_count()
        now=self.tick*10*SECOND
        # A second service window trades later departures for earlier
        # delivery of new work. The frame budget and event clock stay fixed.
        first=(self.parcels+1)//2 if row.five else self.parcels
        self.forward(now,first)
        grants=(self.admissions+1)//2 if row.five else self.admissions
        attempted=set()
        for j in range(15):
            if row.five and j==7:
                now+=5*SECOND
                self.forward(now,self.parcels-first)
            admission=j<grants or (row.five and 7<=j<7+self.admissions-grants)
            heard=bool(up&(1<<j))
            confirmed=bool(ack&(1<<j))
            uid=self.clients.select(PENDING) if admission else 0
            if uid and uid not in attempted:
                attempted.add(uid)
                c['requests']+=1
                seat=self.clients.seat(uid)
                if heard and confirmed:
                    moved=bool(seat.serving)
                    if not self.clients.accept(uid,seat.revision):
                        raise RuntimeError('stale grant')
                    c['roams' if moved else 'joins']+=1
                else:
                    c['grant_misses']+=1
                continue
            uid=self.clients.select(ACTIVE)
            if uid:
                serial=self.clients.send(uid)
                if not serial:
                    raise RuntimeError('alias sequence exhausted')
                c['sent']+=1
                if heard:
                    c['arrived']+=1
                    self.offer(uid,serial,now)
            else:
                c['idle']+=1
            if j<14:
                self.deliver(now,confirmed)
        self.trace.append((self.tick,self.q.used,len(self.echo)))
        self.tick+=1

    def report(self):
        c=self.stats.copy()
        c['queued']=self.q.used
        c['echo_pending']=len(self.echo)
        c['active']=sum(bool(self.clients.seat(i+1).serving) for i in range(self.clients.pool.n))
        c['pending']=sum(self.clients.seat(i+1).wanted!=self.clients.seat(i+1).serving
                         for i in range(self.clients.pool.n))
        assert c['offered']==c['arrived']*self.copies
        assert c['offered']==sum(c[k] for k in ('rejected','expired','forwarded','reset_loss','queued'))
        assert c['echo_created']==sum(c['echo_'+k] for k in
            ('confirmed','unconfirmed','stale','expired','overflow','reset','pending'))
        assert c['requests']+c['sent']+c['idle']==self.tick*15
        assert c['requests']==c['joins']+c['roams']+c['grant_misses']
        assert c['peak']<=controller.CAP
        return dict(beats=self.tick,storage_bytes=self.clients.size,feeders=self.copies,
                    admissions=self.admissions,parcels_per_beat=self.parcels,counts=dict(c))


def run(lib,queue_lib,n,events,stream,**options):
    model=Exercise(lib,queue_lib,n,events,len(stream),**options)
    for beat in stream:
        model.step(beat)
    return model.report()



def prefix(lines,length):
    """Read only a contiguous prefix of complete beats. No simulated substitutions."""
    plan=None
    complete={}
    for line in lines:
        _,role,msg=json.loads(line)
        if role=='plan':
            if plan or msg.get('beats')!=length or 'field_bytes' not in msg:
                raise ValueError('unexpected capture plan')
            plan=msg
            up,down=radio_positions(plan)
        elif role=='H' and msg.startswith('L '):
            v=msg.split()
            n=int(v[2])
            if (not plan or v[1]!=plan['id'] or len(v)!=19 or n in complete or not n%30
                    or not 3<=n//30<3+length or v[7] not in ('0','1') or v[8] not in ('0','1')):
                raise ValueError('invalid provisional radio row')
            complete[n]=int(v[7 if n%30 in up else 8])
        elif role=='H' and msg.startswith('END ') and not msg.endswith(' OK'):
            raise ValueError('radio ended early')
    if not plan:
        return
    for beat in range(3,3+length):
        n=beat*30
        if not all(n+i in complete for i in range(1,30)):
            break
        yield Beat(_mask(complete,n,up),_mask(complete,n,down),plan.get('pattern')=='five')


def follow(paths,length,models,twin,node,manifest,timeout=90):
    """Provisional progress on stderr. Require final twin replay before returning."""
    from time import monotonic,sleep
    observed=[]
    for path in paths:
        cursor=0
        deadline=monotonic()+timeout
        while True:
            log=path/'radio.jsonl'
            if log.exists():
                body=log.read_bytes()
                # Exclude the last, possibly partial, line.
                lines=body.split(b'\n')[:-1]
                current=list(prefix(lines,length))
                if len(current)<cursor or cursor and observed[-cursor:]!=current[:cursor]:
                    raise ValueError('capture changed during replay')
                for beat in current[cursor:]:
                    observed.append(beat)
                    for model in models:
                        model.step(beat)
                    if model.tick%5==0:
                        print(json.dumps(dict(provisional=[m.report() for m in models])),file=sys.stderr,flush=True)
                if len(current)>cursor:
                    deadline=monotonic()+timeout
                    cursor=len(current)
                if (path/'tower.json').exists() and cursor==length:
                    break
            if monotonic()>=deadline:
                raise TimeoutError('no fresh complete beat or final capture')
            sleep(1)
    if physical(paths,twin,node,manifest)!=observed:
        raise ValueError('provisional outcomes differ from completed captures')
    return [model.report() for model in models]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',nargs='*',type=Path)
    p.add_argument('--twin',type=Path)
    p.add_argument('--node',default='solo')
    p.add_argument('--manifest',type=Path)
    p.add_argument('--clients',type=int,default=100)
    p.add_argument('--beats',type=int,default=120,help='length of ideal synthetic input')
    p.add_argument('--follow',type=int,metavar='BUSY_BEATS',
                   help='follow growing capture directories of the given busy length, in order')
    p.add_argument('--events',type=Path,help='JSON list of beat, op, first, count, target objects')
    p.add_argument('--feeders',type=int,nargs='+',default=[1,4,16])
    p.add_argument('--admissions',type=int,default=3)
    p.add_argument('--parcels',type=int,default=4)
    a=p.parse_args()
    if not __debug__ or (a.paths and not (a.twin and a.manifest)) or not 1<=a.beats<=65535:
        p.error('need assertions, valid beat count and a reviewed twin and manifest for physical captures')
    if a.follow is not None and (not a.paths or not 2<=a.follow<=60):
        p.error('follow requires capture paths and a length from 2 to 60')
    if not a.follow:
        stream=physical(a.paths,a.twin,a.node,a.manifest) if a.paths else [Beat()]*a.beats
    count=a.follow*len(a.paths) if a.follow else len(stream)
    events=([Event(**e) for e in json.loads(a.events.read_text())] if a.events
            else scenario(a.clients,count))
    with tempfile.TemporaryDirectory() as tmp:
        lib=build(tmp)
        queue=controller.library(controller.build(tmp))
        options=dict(admissions=a.admissions,parcels=a.parcels)
        if a.follow:
            models=[Exercise(lib,queue,a.clients,events,count,copies=k,**options) for k in a.feeders]
            rows=follow(a.paths,a.follow,models,a.twin,a.node,a.manifest)
        else:
            rows=[run(lib,queue,a.clients,events,stream,copies=k,**options) for k in a.feeders]
    print(json.dumps(dict(origin='physical masks' if a.paths else 'ideal masks',clients=a.clients,
            simulated_events=[vars(e) for e in events],event_bytes=EVENT.size*len(events),trials=rows),indent=2))


if __name__=='__main__':
    main()
