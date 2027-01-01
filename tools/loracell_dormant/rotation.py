# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Dormant calendar. All appointments fixed before RF draws. No data ACK for meters."""
import math,random,hashlib
from collections import defaultdict,Counter
from dataclasses import dataclass
import qk_beats as q
from .base import b
S=q.SECOND
B=q.BEAT
H=3600*S
START,END=b.START,b.END
EPOCH=B*18
PERIOD=160
WIDTH=(76144,49344)
@dataclass(frozen=True)
class Config:
    total:int
    mode:str='steady'
    policy:str='four'
    sink:str='district'
    placement:str='edge'

def geometry(m):
    result=[]
    for i,seats in enumerate(m.users):
        width=q.PRIMARY[m.cells[i]['role']]
        blocks=[]
        for tick,row in q.ROWS.items():
            # Skip catchup position 0, all active IDs, and protected recovery.
            run=[]
            for j in range(width-1):
                u=seats[row*width+j+1]
                if u in m.enrolled or u in m.reserve:
                    if run:blocks.append((tick,run))
                    run=[]
                else:run.append(j)
            if run:blocks.append((tick,run))
        result.append(blocks)
    return result

def counts(total,placement):
    # IDs 1..416 are already assigned. MR has fewer open positions per cycle.
    n=total-416
    w=[1]*4+[5]*20
    if placement=='flat':w=[1]*24
    if placement=='hot':w[4]=15
    if placement=='hub':w[0]=6
    c=[round(n*sum(w[:i])/sum(w)) for i in range(25)]
    return [y-x for x,y in zip(c,c[1:])]

def lane_plan(blocks,ns,nw,min_epochs,span):
    # Determine the shortest round that fits both PHYs. Prefer long runs
    # for the weak positions. Hard cap is the 160-epoch reporting period.
    total=sum(len(row) for tick,row in blocks)
    pairs=sum(len(row)//span for tick,row in blocks)
    for rounds in range(min_epochs,PERIOD+1):
        k=math.ceil(nw/rounds)
        if k<=pairs and k*span+math.ceil(ns/rounds)<=total:break
    else:
        rounds=PERIOD
        k=min(pairs,round(nw*total/max(1,nw*span+ns)))
    lanes=[[],[]]
    for tick,row in sorted(blocks,key=lambda z:-len(z[1])):
        j=0
        while k and j+span<=len(row):
            lanes[1].append((tick,row[j],span))
            j+=span
            k-=1
        lanes[0].extend((tick,col,1) for col in row[j:])
    assert k==0
    return rounds,lanes

class Wheel:
    def __init__(self,m,cfg):
        if cfg.mode not in ('sync','steady') or cfg.policy not in ('four','fenced'):
            raise ValueError('Unsupported dormant schedule')
        if cfg.placement not in ('edge','flat','hot','hub') or cfg.sink not in ('central','local','district'):
            raise ValueError('Unknown site layout or collector')
        self.cfg=cfg
        self.seed=m.a.seed
        self.counts=counts(cfg.total,cfg.placement)
        assert sum(self.counts)+416==cfg.total<=32767 and len(m.enrolled)==416
        self.blocks=geometry(m)
        self.events=defaultdict(list)
        self.offered={}
        self.weak=set()
        self.site={}
        self.landed={}
        self.first={}
        self.epochs={}
        self.ages={}
        self.c=Counter()
        self.end=m.stop*B
        assert self.end==START+3*H
        self.steps=0
        self.cohort=hashlib.sha256()
        self.m=m
        for i,n in enumerate(self.counts):self.site_plan(i,n)
        assert self.steps==cfg.total-416
        self.cohort=self.cohort.hexdigest()
        self.c['primary_count']=sum(len(row) for bb in self.blocks for _,row in bb)

    def site_plan(self,i,n):
        m=self.m
        cfg=self.cfg
        geo=random.Random(self.seed*7937+i)
        layout=random.Random(self.seed*4123+i)
        bands=[[],[]]
        for _ in range(n):
            self.steps+=1
            uid=self.steps+416
            u=geo.choice(m.users[i])
            weak=m.radio.estimate[u]<6
            self.cohort.update(str((uid,i,u,weak)).encode())
            if weak:self.weak.add(uid)
            self.site[uid]=i
            bands[int(weak)].append((uid,u))
        span=2
        blocks=self.blocks[i]
        if cfg.policy=='fenced' and i>=4:
            # Leave a single unused primary for opportunistic chat in every SR row.
            remove={}
            for tick,row in blocks:
                if tick not in remove or len(row)<len(remove[tick]):
                    remove[tick]=row
            blocks=[(tick,row[:-1] if remove[tick] is row else row) for tick,row in blocks]
            blocks=[(tick,row) for tick,row in blocks if row]
        if i<4:
            # Fragmented MR vacancies. Limit slow tickets so every available
            # pair need not serve a disproportionately long list of owners.
            cells=sum(len(r) for _,r in blocks)
            pairs=sum(len(r)//2 for _,r in blocks)
            weak_cap=max(0, min(n,(pairs*n)//max(1,cells-pairs)))
            bands[1].sort(key=lambda item:m.radio.estimate[item[1]])
            bands[0].extend(bands[1][weak_cap:])
            bands[1]=bands[1][:weak_cap]
        # With no contiguous vacancies, retain normal PHY, count overflow.
        if not any(len(row)>=span for tick,row in blocks):
            bands[0].extend(bands[1]);bands[1]=[]
        rounds,lanes=lane_plan(blocks,len(bands[0]),len(bands[1]),1,span)
        self.epochs[i]=rounds
        for L,users in zip(lanes,bands):
            if users:
                layout.shuffle(L)
                layout.shuffle(users)
        if hasattr(m,'maps'):
            m.maps.load(i,rounds,cfg.mode=='steady',zip(lanes,bands))
        for band,users in enumerate(bands):
            if not users:continue
            L=lanes[band]
            for z,(uid,u) in enumerate(users):
                if z>=rounds*len(L):
                    self.offered[uid]=START
                    self.c['no_seat']+=1
                    continue
                # Every lane has a fixed list of owners. Spread the list across
                # a period, or serve all owners once before starting a repeat.
                tick,j,span_=L[z%len(L)]
                sf=(7 if i<4 else 6) if span_==1 else 9 if i<4 else 8
                airtime=q.q.rf(sf,40)
                assert airtime+30000<=span_*WIDTH[i>=4]
                copies=6 if band else 4
                rank=z//len(L)
                lane_size=(len(users)-1-z%len(L))//len(L)+1
                # Rotate meter assignments every eight hours. In steady mode
                # each lane packs successive checks for one owner and offsets
                # the starting phases across lanes. Synchronized capture uses
                # the same set of positions but interleaves retry rounds.
                if cfg.mode=='steady':
                    stride=1
                    checks=min(copies,PERIOD//lane_size)
                    origin=(rank*PERIOD//lane_size+(z%len(L))*73+i*37)%PERIOD
                else:
                    stride=rounds
                    origin=(rank+(z%len(L))*73+i*37)%rounds
                    checks=min(copies,(PERIOD-1-origin)//rounds+1)
                assert checks>0
                # One event per identity. The burst does not replace resident
                # traffic. In steady state wrap earlier/later report phases.
                born=origin if cfg.mode=='steady' else 0
                if cfg.mode=='steady' and born>=120:
                    born-=PERIOD
                    origin-=PERIOD
                t0=START+born*EPOCH
                if START<=t0<END:self.offered[uid]=t0
                self.c['cycle_checks']+=checks
                if checks<copies:self.c['clipped']+=1
                rng=random.Random(self.seed*100003+uid)
                power=m.radio.power[u]
                old=None
                heard=False
                for k in range(checks):
                    ep=origin+stride*k
                    slot=ep*18+tick
                    when=START+slot*B
                    # RF control is tested on every wake even on a TX repeat.
                    r=.65**stride if old is not None else 0
                    shadow=r*(old or 0)+math.sqrt(1-r*r)*rng.gauss(0,4)
                    old=shadow
                    def passes(rate,up=False):
                        return power+shadow+rng.gauss(0,4)-12*(rng.randrange(32)==0)-3*up>=q.q.THRESH[rate]
                    # Three opportunities to see timing. A cold wake must also
                    # decode the previous full map, plus the current grant.
                    grant=m.frame['grant_sf'][m.cells[i]['role']]
                    sync=any(passes(8 if (tick-d)%9==0 else 7) for d in range(3))
                    full=passes(grant) and rng.random()>=m.a.control_loss
                    ready=sync and full and (tick%6==0 or (passes(grant) and rng.random()>=m.a.control_loss))
                    ok=ready and passes(sf,True) and rng.random()>=m.a.access_loss
                    first=ok and not heard
                    if hasattr(m,'maps'):
                        first=m.maps.appointment(i,ep,tick,j,uid,span_,sf,k,born,ok,first)
                    heard|=ok
                    if uid in self.offered:
                        age=when+B-t0
                        if first:self.ages[uid]=age
                        c=self.c
                        c['wake8']+=1
                        c['tx8']+=int(ready)
                        c['grant_miss8']+=int(not ready)
                        c['tx_us8']+=airtime*int(ready)
                        c['miss8']+=int(ready and not ok)
                        c['dupe8']+=int(ok and not first)
                        c['first8']+=int(k==0 and first)
                        c['rescued8']+=int(k>0 and first)
                    if m.first*B<=when<self.end:
                        self.events[when//B].append((i,j,span_,uid,t0,first,airtime if ready else 0))
                    # If a steady report began immediately before warmup and
                    # wrapped the boundary, never count it twice.
        assert len(self.epochs)==i+1

    def metrics(self):
        eligible=set(self.offered)
        done=set(self.landed)&eligible
        here=set(self.first)&eligible
        assert done<=here<=self.ages.keys()<=eligible
        assert all(self.landed[u]>=self.first[u]>=self.offered[u] for u in done)
        assert self.c['first8']+self.c['rescued8']==len(self.ages)
        assert self.c['wake8']==self.c['tx8']+self.c['grant_miss8']
        assert self.c['tx8']==len(self.ages)+self.c['dupe8']+self.c['miss8']
        row={k:self.c[k] for k in ('no_seat','clipped','primary_count','cycle_checks','wake8','tx8','tx_us8','miss8','dupe8','grant_miss8','first8','rescued8','ticket','held','meter_us','offload','offload_peak','sent')}
        row.update(offered=len(eligible),cohort=self.cohort,
                   capmax=max(self.counts),slowest=max(self.epochs.values()),worst_hub=max(self.epochs[i] for i in range(4)),
                   weak=len(eligible&self.weak),weak8=len(self.weak&self.ages.keys()),access8=len(self.ages),
                   access=len(here),received=len(done),weak_received=len(done&self.weak))
        for name,sites in [('hub',range(4)),('town',range(4,8)),('outer',range(8,24)),('focus',[self.counts.index(max(self.counts))])]:
            scope={u for u in eligible if self.site[u] in sites}
            row.update({name+'_n':len(scope),name+'_access8':len(scope&self.ages.keys()),name+'_done':len(scope&done)})
        for minutes in (3,15,30,60,120,180):
            row['due'+str(minutes)]=sum(self.landed[u]-self.offered[u]<=minutes*60*S for u in done)
        assert len(eligible)>0
        if self.cfg.mode!='steady':
            assert len(eligible)==self.cfg.total-416
            assert len(here)==sum(age<=3*H for age in self.ages.values())
        else:
            assert len(here)==len(self.ages)
        return row
