# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Insert dormant readings in existing access rows and real custody queues."""
from unittest.mock import patch
from collections import defaultdict
from .base import b
from .rotation import Wheel,B,S,START,END,WIDTH
Trial=b.a.Trial
INSTALL,PREP,TRUNK,SCORE=Trial.install,Trial.prepare,Trial.trunk,b.score
FORWARD=b.Paced.forward
SENSOR=b.t.tr.SENSOR

def prepare(m,beat):
    PREP(m,beat)
    w=m.wheel
    turns=w.events.get(m.tick)
    if not turns:return
    blocked=defaultdict(set)
    bysite=defaultdict(list)
    scored=START<=m.tick*B<END
    for i,j,span,uid,t0,first,us in turns:
        for col in range(j,j+span):
            u=m.primaries[i][col]
            assert u not in m.enrolled and u not in m.reserve and col not in blocked[i]
            assert col not in m.loans[i] and not m.records[u] and u not in m.pending[i]
            blocked[i].add(col)
        bysite[i].append((j,span,uid,t0,first,us))
    for i,mask in blocked.items():
        if i in m.special:
            assert mask<=set(m.special[i])
            m.special[i]=[k for k in m.special[i] if k not in mask]
        if scored:
            w.c['ticket']+=len(bysite[i])
            w.c['held']+=len(mask)
    # The extra callbacks occupy zero time. They commit at the end of the
    # primary row, after all ordinary jobs there, inside the existing frame.
    events=[]
    for e in m.events:
        events.append(e)
        tag,r,at,n,width=e
        if tag=='P':
            sites=m.sites[r]
        elif tag=='R' and r[:2]==('town','P'):
            sites=m.hot
            n=r[3]
        else:continue
        here=[]
        for i in sites:
            if i in bysite:
                assert n==len(m.primaries[i]) and width==WIDTH[i>=4]
                here.append((i,sorted(bysite.pop(i))))
        if here:events.append(('R',('meters',here,n*width),at,1,0))
    assert not bysite
    m.events=events

def trunk(m,r,now,width):
    if r[0]!='meters':return TRUNK(m,r,now,width)
    w=m.wheel
    scored=START<=now<END
    for i,turns in r[1]:
        forwarded=0
        for j,span,u,t0,first,us in turns:
            assert not any(k in m.loans[i] for k in range(j,j+span))
            assert 0<=us<=span*WIDTH[i>=4]-30000 and t0<=now
            if scored:w.c['meter_us']+=us
            if not first:continue
            assert us and u not in w.first
            at=now+r[2]
            w.first[u]=at
            target=0 if w.cfg.sink=='central' else i if w.cfg.sink=='local' else m.router.parent[i]
            if i!=target:
                w.c['offload']+=1
                forwarded+=1
            m.router.forward(i,at,SENSOR,at+180*S,(target,),(-u,t0))
            w.c['sent']+=1
        w.c['offload_peak']=max(w.c['offload_peak'],forwarded)

def forward(router,site,at,kind,expiry,targets,body):
    if kind==SENSOR and isinstance(body,tuple) and body[0]<0 and site in targets:
        w=router.m.wheel
        uid=-body[0]
        if at<min(expiry,router.end):
            assert uid not in w.landed and uid in w.first and len(targets)==1
            assert at>=w.first[uid]
            w.landed[uid]=at
        return
    FORWARD(router,site,at,kind,expiry,targets,body)

def score(m):
    result=SCORE(m)
    w=m.wheel
    assert len(w.first)==w.c['sent'] and len(w.landed)<=w.c['sent']
    if w.cfg.sink=='local':assert w.first==w.landed
    return dict(**result,**w.metrics())

def run(args):
    seed,load,members,cfg=args
    def install(m):
        INSTALL(m)
        m.wheel=Wheel(m,cfg)
    with patch.object(Trial,'install',install),patch.object(Trial,'prepare',prepare),patch.object(Trial,'trunk',trunk),patch.object(b.Paced,'forward',forward),patch.object(b,'score',score):
        row=b.trial(('paced','ring',load,members,seed))
    return dict(**{"meter_"+k:v for k,v in vars(cfg).items()},**row)
