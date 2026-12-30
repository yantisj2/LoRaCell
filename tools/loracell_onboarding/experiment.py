# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Static eligible paths and optional, locally funded, shared backup windows."""
from collections import defaultdict,Counter
from dataclasses import replace
import loracell_transition as m
from loracell_transition import t,B,S,op
from loracell_idle import rf
W=rf(9,216)+30000
assert W==355888
RING=((0,1),(2,3),(0,3),(1,2))
def window(at,first,up,num):
    return ('R',(9,tuple((i,up,1,1,70+num) for i in (first,first+1))),at,1,W)
# Spare windows on hub board 1. Board 0 pairs on the *other* matching.
def bonus_slots(events):
    regular=[(at,r[1][0][0],r[1][0][1]) for k,r,at,n,w in events if k=='R' and r[0]==9 and r[1][0][2]==0]
    first,edge,_=regular[0]
    yield window(first-W,42-edge,False,0)
    for j,(at,i,d) in enumerate(regular):
        yield window(at,42-i,d,j+1)
    yield window(first+6*W,42-edge,True,7)

def paths(events):
    turns=defaultdict(list)
    for k,r,at,n,w in events:
        if k!='R' or r[0]!=9:continue
        for i,up,lo,hi,tag in r[1]:
            assert w==W and n==1
            x,y=RING[i-20]
            turns[(x,y) if up else (y,x)].append((at-lo*40000,at+w-30000+hi*t.tr.WIFI_US))
    assert len(turns)==8
    return turns

def eta(path,now,turns,backlog):
    # Ignore speculative turns and unknown distant queues. Add one lost turn
    # per four full chat records already queued at the ingress.
    for x,y in zip(path,path[1:]):
        beat,at=divmod(now,B)
        seq=turns[x,y]
        j=next((i for i,(cut,end) in enumerate(seq) if cut>=at),len(seq))
        carry,idx=divmod(j+backlog,len(seq))
        now=(beat+carry)*B+seq[idx][1]
        backlog=0
    return now

def repair(leg,s):
    x,y=leg.path[leg.pos:leg.pos+2]
    if not s.transit or leg.switches or s.mode!='repair' or {x,y}!={0,3}:return None
    path=op.path(x,leg.path[-1],True)
    assert leg.pos+len(path)-1<=4 and len(set(path))==len(path)
    return op.r.Leg(leg.body,path,0,1)

def split_feed(events):
    # Keep all six 132.976 ms town appointments. Make one late UL and
    # one early DL for packets missing the original upload block.
    out=list(events)
    ids=[j for j,(k,r,*_) in enumerate(out) if k=='R' and r[0]==7 and r[1][0][0]<4]
    assert len(ids)==6
    a,b=ids[0],ids[-1]
    left,right=out[a],out[b]
    assert left[1][1][0][1] and not right[1][1][0][1]
    assert left[3:]==right[3:] and left[4]==rf(7,216)+30000
    out[a]=(left[0],right[1],*left[2:])
    out[b]=(right[0],left[1],*right[2:])
    return out

def setup(name,Ledger,log):
    assert name in ('route','lend','both','split','timed','splitroute','guard')
    use_route=name in ('route','both','timed','splitroute','guard')
    lend=name in ('lend','both','timed','guard')
    class Region(m.Region):
        def prepare(self,beat):
            super().prepare(beat)
            if not hasattr(self,'revised'):
                assert self.router.edges[20:]==RING
                self.cost_tables={}
                self.revised={}
            ident=id(self.events)
            if ident not in self.revised:
                self.cost_tables[ident]=paths(self.events)
                extra=list(bonus_slots(self.events)) if lend else []
                events=sorted(self.events+extra,key=lambda e:e[2])
                if name in ('split','timed','splitroute','guard'):
                    events=split_feed(events)
                # The hybrid plan already checks the leaf-only retry windows.
                # Filter these on a recheck since validate assigns those to all SR sites.
                check=[e for e in events if not(e[0]=='R' and isinstance(e[1][0],tuple))]
                op.shared.validate(self,check,self.frame['start_us'])
                for k,r,at,n,w in extra:
                    links={i for i,*_ in r[1]}
                    for k2,r2,a,n2,w2 in self.events:
                        if k2=='R' and r2[0]==9 and a<at+w and at<a+w2:
                            assert links.isdisjoint(i for i,*_ in r2[1])
                self.revised[ident]=events
            self.events=self.revised[ident]
            self.route_turns=self.cost_tables[ident]

    class Router(Ledger):
        def stage_leg(self,now,kind,expiry,targets,leg):
            if (use_route and leg.pos==0 and not leg.switches and len(leg.path)==3
                and self.m.scenario.transit and not self.m.scenario.alternate(now)
                and not isinstance(leg.body,op.Notice)):
                x,y,z=leg.path
                alt=(x,6-x-y-z,z)
                assert abs(x-z)==2
                def cost(p):
                    q=self.routes[p[:2]]
                    return eta(p,now,self.m.route_turns,q.n//4+int(q.custody.due(now) is not None))
                log['opportunities']+=1
                if cost(alt)<cost(leg.path):
                    log['changed']+=1
                    leg=replace(leg,path=alt)
            return super().stage_leg(now,kind,expiry,targets,leg)

        def turn(self,role,now,width):
            if not hasattr(self,'bank'):
                self.bank=Counter()
                self.pending_credit=Counter()
                self.period=-1
            if self.period!=now//B:
                for hub,amount in self.pending_credit.items():
                    self.bank[hub]=min(4*S if name=='guard' else S,self.bank[hub]+amount)
                self.pending_credit.clear()
                self.period=now//B
            self.bonus=role[1][0][-1]>=70
            return super().turn(role,now,width)

        def send(self,i,radio,up,now,width,sf,ends=None):
            if not lend:
                return super().send(i,radio,up,now,width,sf,ends)
            src,board=ends[0]
            q,rev=(self.up[i],self.down[i]) if up else (self.down[i],self.up[i])
            cut=now-board*40000
            before=self.c['rf_tx']
            retry=self.c['retry']
            saved=self.c['echo_saved']
            ghost=getattr(q,'ghost',0)
            if self.bonus:
                # During repair all neighbors share the bank on surviving paths.
                # Any regular attempt retains its normal eligibility.
                protected=self.m.scenario.alternate(now)
                if name=='guard' and not protected:return
                if protected and i==22:return
                floor=0 if protected else W
                if self.bank[src]<floor+width+rf(sf,24):return
                due=q.custody.due(cut)
                if not due:
                    if not q.n or (q.custody.pending and q.custody.seq-min(q.custody.pending)>=8):return
                    if not any(q.pool.count[k] and q.pool.records[q.pool.head[k]].ready<=cut
                               and q.pool.records[q.pool.head[k]].expires>now for k in range(5)):return
            elif ghost:
                if rev.custody.dirty or q.reports or now-q.last>=60*S:
                    q.ghost=ghost=0
                else:
                    q.ghost-=1
            super().send(i,radio,up,now,width,sf,ends)
            if self.c['echo_saved']>saved:
                rev.ghost=self.c['echo_saved']-saved
            if self.c['rf_tx']==before:
                if not self.bonus and ghost and src in t.HUBS and not (i==22 and self.m.scenario.alternate(now)):
                    if q.packet is None and not rev.custody.dirty:
                        self.pending_credit[src]+=rf(sf,24)
                        log['earned_us']+=rf(sf,24)
                return
            if self.bonus:
                b=q.packet
                assert b is not None and sf==9
                charge=rf(sf,b.size)
                self.bank[src]-=charge+30000+rf(sf,24)
                assert self.bank[src]>=floor
                log['added_tx']+=1
                log['add_us']+=charge
                log['reserve_us']+=charge+30000+rf(sf,24)
                log['add_retry']+=self.c['retry']>retry
                if op.r.OUT<=now<op.r.OUT+self.m.scenario.duration*60*S:
                    log['add_out_us']+=charge
                for _,kind,*_ in b.items:
                    log['add_data' if kind==0 else 'add_receipt' if kind==1 else 'add_other']+=1
    return Region,Router,repair
