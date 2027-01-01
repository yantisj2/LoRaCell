# MIT. Copyright 2026 Jonathan Yantis. Simulated results CC BY 4.0.
"""48 independent native field clients on a mobile star with two municipal gateways."""
import argparse,hashlib,json,math,tempfile
from collections import Counter,defaultdict,deque
from pathlib import Path
from multiprocessing import Pool
from unittest.mock import patch
import loracell_pack48 as field
import loracell_packs as w
import loracell_pack_links as links
from loracell_pack48 import STEP,TOWERS,DESK,ALL,client,S,H,FIRST,LAST,START,END,rf
from loracell_packs import FIX,ACK,POINT,HELP,CANCEL,CHAT,coverage
from loracell_moving_city import room,SEEDS

def pack(u):return (u-1)//8
def leader(u):return u!=DESK and u%8==1
def minutes(at):return (at-START)//(60*S)
def signature(x):return hashlib.sha256(repr(x).encode()).hexdigest()

class Travel(field.Route):
    """Exchange whole sections at longitudinal crossings. Keep group identities."""
    def __init__(self,seed,scene,cal,swap=True):
        super().__init__(seed,scene,cal)
        self.seats={}
        self.exchanges={}
        self.crossings={}
        order=list(range(6))
        turns=0
        for base in range(FIRST,LAST,STEP):
            sec=base//S
            for t in TOWERS:
                if self.gate(t,base)!=self.gate(t,base-STEP):
                    self.crossings[base]=t
            if swap:
                for a,b in ((0,1),(1,2)):
                    x,y,_=self.route(a,sec)
                    xx,yy,_=self.route(b,sec)
                    if abs(x-xx)<.01:
                        assert abs(y-yy)<=200
                        i,j=2*a+turns%2,2*b+turns%2
                        self.exchanges[base]=(order[i],order[j])
                        order[i],order[j]=order[j],order[i]
                        turns+=1
            self.seats[base]=tuple(order)
    def gate(self,t,at):return self.route(t,at//(10*S)*10)[2]
    def location(self,u,at):
        return self.seats[at//STEP*STEP].index(pack(u))//2
    def path(self,u,sec):
        t=self.location(u,round(sec*S))
        x,y,_=self.route(t,sec)
        angle=sec*(2*math.pi/900)+self.phase[u]
        r=85+65*math.sin(angle*.6+self.phase[u])
        return x+r*math.cos(angle),y+r*math.sin(angle),r

def cadence(rate,towers):
    # Measured spaces/min at this gateway, divided over attached towers.
    # Two leaders per tower. Allow extra capacity for addressed traffic.
    share=rate/max(1,towers)
    return 10 if share>=24 else 15 if share>=12 else 30

class Waiting:
    def __init__(self,model,kind):
        self.model,self.kind=model,kind
    def add(self,f,at):
        self.model.to_field(f,at)

class Residual:
    """Bounded supplement to a protected ordinary parcel. One optional repeat."""
    def __init__(self,mode,c):
        self.mode,self.c=mode,c
        self.q={}
        self.last=Counter()
    def add(self,f,ready):
        key=(f.src,f.kind,0 if f.kind==FIX else f.seq)
        if key in self.q and self.q[key][0].born>f.born:return
        if key not in self.q and len(self.q)>=64:
            victim=None
            if self.mode=='guarded' and f.kind!=FIX:
                victim=next((k for k in self.q if k[1]==FIX and not leader(k[0])),None)
                if victim is None:victim=next((k for k in self.q if k[1]==FIX),None)
            if victim is None:
                self.c['overflow_side']+=1
                return
            self.c['evictions']+=1
            del self.q[victim]
        self.q[key]=f,ready,0
    def take(self,now,limit,interval,reduced=False):
        ready=[]
        for k,(f,when,repeat) in list(self.q.items()):
            if now>=f.expiry:
                del self.q[k]
                continue
            if now<when:continue
            order=(0,repeat,w.order(f))
            if self.mode in ('leaders','guarded'):
                order=(0,int(f.kind not in (HELP,CANCEL)),w.order(f))
                if f.kind==FIX and not leader(f.src) and (reduced or self.mode=='leaders'):
                    del self.q[k]
                    self.c['shed']+=1
                    continue
            if f.kind==FIX:
                if self.mode=='fixed':
                    order=(1,repeat,w.order(f))
                else:
                    age=now-self.last[f.src]
                    # Refresh a due leader, then serve the longest-waiting source.
                    group=1 if leader(f.src) and age>=interval*S else 2
                    order=(group,self.last[f.src],w.order(f))
            ready.append((order,k))
        out=[]
        for _,k in sorted(ready)[:limit]:
            f,_,repeat=self.q.pop(k)
            if f.kind==FIX:self.last[f.src]=now
            if not repeat and (self.mode=='fixed' or f.kind!=FIX) and (self.mode!='leaders' or f.kind in (HELP,CANCEL,ACK)):
                self.q[k]=f,now+5*S,1
            out.append(f)
        return out

class Moving(field.Large):
    def board(self,u):
        return self.order.index(pack(u))//(2//self.lanes)
    def setup(self):
        self.order=self.mob.seats[FIRST]
        super().setup()
        self.disabled=Counter()
        self.trunks=self.q
        self.q={(i,False):Waiting(self,i) for i in self.sites}
        self.side={(g,up):Residual(self.mode,self.c) for g in range(2) for up in (0,1)}
        self.history=defaultdict(lambda:deque(maxlen=24))
        self.stats=defaultdict(Counter)
        self.air=defaultdict(list)
        self.transfer=[]
        self.swaps=[]
        self.granted=defaultdict(bool)
        self.reassign()
    def reassign(self):
        self.sections=[self.packs[i] for i in self.order]
        self.members={b:tuple(u for u in self.users if self.board(u)==b) for b in self.cal.boards}
        assert all(len(group)==16//self.lanes for group in self.members.values())
        self.fan={}
        for u in self.users:
            for kind,targets in ((FIX,self.viewers[u]),(POINT,self.packs[pack(u)])):
                self.fan[u,kind]={self.board(v) for v in targets if v not in (u,DESK)}
    def grant(self,b,at,base):
        super().grant(b,at,base)
        for u in self.members[b]:
            if self.disabled[pack(u)]>base:self.granted[u]=False
    def route(self,i,f,at):
        t=self.order.index(i)//2
        if f.kind in (FIX,POINT):self.fanout(t,f,at+35000)
        self.trunks[t*2,True].add(f,at+35000)
    def to_field(self,f,at):
        t=self.order.index(pack(f.dst))//2
        if self.mode=='direct':self.trunks[2*t,False].add(f,at)
        else:self.side[self.gates[t],0].add(f,at)
    def desk(self,f,at):
        with patch.object(self,"q",self.dispatch):self.received(DESK,f,at)
        if f.kind==FIX and f.dst==ALL:
            src=self.order.index(pack(f.src))//2
            targets=[t for t in TOWERS if t!=src]
            if self.mode=='direct':
                for t in targets:self.trunks[2*t,False].add(f,at+300000)
            else:
                for g in set(self.gates[t] for t in targets):self.side[g,0].add(f,at+300000)
    def deliver_packet(self,i,up,f,at):
        t=i//2
        if up:
            if self.mode=='direct':self.desk(f,at)
            else:self.side[self.gates[t],1].add(f,at+35000)
        else:self.fanout(t,f,at+35000)
    def hop(self,i,j,up,base):
        # Use the physical pipe only for scheduled link service.
        pending=self.q
        self.q=self.trunks
        try:super().hop(i,j,up,base)
        finally:self.q=pending
    def municipal(self,event):
        now,g,up,size,lost=event
        cap=room(size)
        hist=self.history[g,up]
        rate=60*sum(hist)/max(1,len(hist)*5)
        step=cadence(rate,self.gates.count(g))
        hist.append(cap)
        if self.mode=='direct':return
        c=self.stats[minutes(now)]
        c[f'free{up}']+=cap
        if up and self.gates.count(g):c[f'tier{step}']+=1
        reduced=rate<32*max(1,self.gates.count(g))
        if self.mode=='guarded' and up and self.gates.count(g):c['restricted']+=int(reduced)
        batch=self.side[g,up].take(now-40000,cap,step,reduced)
        if not batch:return
        n=(size+4 if size else 24)+48*len(batch)
        tx=rf(7,n)
        assert n<=216 and tx+30000<=self.cal.tr
        cost=tx-(rf(7,size) if size else 0)
        c[f'used{up}']+=len(batch)
        self.c['supplement']+=cost
        self.air[8+4*g].append((now,n))
        if lost:return
        at=now+self.cal.tr-30000
        for f in batch:
            if at>=f.expiry:continue
            if up:self.desk(f,at)
            else:
                for t in TOWERS:
                    if self.gates[t]!=g:continue
                    if f.kind==FIX:
                        if self.order.index(pack(f.src))//2==t:continue
                    elif self.order.index(pack(f.dst))//2!=t:continue
                    self.trunks[t*2,False].add(f,at+35000)

    def prepare(self,base):
        self.gates=[self.mob.gate(t,base) for t in TOWERS]
        if base in self.mob.exchanges:
            self.order=self.mob.seats[base]
            self.reassign()
            for i in self.mob.exchanges[base]:
                self.disabled[i]=base+(15 if self.mob.harsh else 5)*S
                for u in self.packs[i]:self.granted[u]=False
                if START<=base<END:self.swaps.append((base,i*8+1))
        if base in self.mob.crossings and START<=base<END:
            t=self.mob.crossings[base]
            for i in self.order[2*t:2*t+2]:self.transfer.append((base,i*8+1))

    def run(self):
        self.setup()
        self.dispatch=self.q
        self.city_steps=defaultdict(list)
        for e in self.city['slots']:
            self.city_steps[e[0]//STEP*STEP].append(e)
        recent=[deque() for _ in TOWERS]
        for base in range(FIRST,LAST,STEP):
            self.prepare(base)
            self.submit(base)
            prev=self.tower_tx.copy()
            events=self.cal.events+[(e[0]-base,'city',e,0) for e in self.city_steps[base]]
            for offset,kind,i,j in sorted(events):
                at=base+offset
                if kind=='grant':self.grant(i,at,base)
                elif kind=='ul':self.uplink(i,j,at,base)
                elif kind=='dl':self.down(i,j,at,base)
                elif kind=='city':self.municipal(i)
                elif kind=='poll':self.submit(at)
                else:self.hop(2*i,j,kind=='send',base)
            for t in TOWERS:
                recent[t].append(self.tower_tx[2*t]-prev[2*t])
                if len(recent[t])>720:recent[t].popleft()
                self.c['site_hour_us']=max(self.c['site_hour_us'],sum(recent[t]))
        row=self.score()
        for prefix,seq in [('gateway',self.transfer),('packmove',self.swaps)]:
            for at,u in seq:
                delay=next((a-at for a,b in self.tracks[u,DESK] if b>=at),None)
                self.c[prefix+'_n']+=1
                if delay is not None:
                    self.hist[prefix][math.ceil(delay/100000)]+=1
                    self.c[prefix+'_60']+=delay<=60*S
        for e in self.events:
            if not START<=e.born<END or e.kind==POINT:continue
            s=self.stats[minutes(e.born)]
            s['plans']+=1
            s['early']+=e.id in self.confirmed and self.confirmed[e.id]-self.ready[e.id]<=60*S
        self.c['essential_min']=END-START
        for (u,v) in [(u,v) for u in self.users for v in self.viewers[u]]:
            if v==DESK and not leader(u):tag='member'
            else:
                self.c['essential_min']=min(self.c['essential_min'],coverage(self.tracks[u,v],60))
                if v!=DESK:continue
                tag='leader'
            events=self.tracks[u,v]
            self.c[tag+'_fresh']+=coverage(events,60)
            for a in range(START,END,300*S):
                self.stats[minutes(a)][tag]+=coverage(events,60,a,a+300*S)
        self.c['site_budget_ok']=int(self.c['site_hour_us']<=1800*S)
        assert len(self.transfer)==36
        if self.mob.exchanges:assert len(self.swaps)==24
        assert self.c['dm_n']==getattr(self,'expected_dm',816) and self.c['offers_fix']==25920
        self.c['total_tx']=self.c['radio_us']+self.c['supplement']
        row.update(towers=3,users=16,radios=self.lanes+1,mode=self.mode,
            city_trace=self.city['trace'],city_slots=signature(self.city['slots']),
            motion=signature((self.mob.seats,self.mob.crossings)),stats=self.stats,air=self.air)
        return row

def run(job, *, calendar=None, engine=Moving):
    folder,r,scene,seed,mode,swap,blind=job
    fn=folder/f'{mode}-{scene}-{r}-{seed}.json'
    assert not fn.exists()
    city=json.loads((folder.parent/'city'/f'city-{seed}.json').read_text())
    lib=client.library(folder.parent/'field8'/'companion.so')
    cal=calendar if calendar is not None else field.Schedule(r-1,8)
    plans=field.offers(8,seed)
    mob=Travel(seed,scene,cal,swap)
    p=field.replace(w.PROFILES['mobile15'],parcels=4,down=10)
    with patch.dict(w.PROFILES,{'movingboost':p}),patch.multiple(w,DESK=DESK,ALL=ALL,site=pack,
            lead=lambda i:i*8+1,team=lambda i:50+i,plans=lambda *_:plans,Calendar=lambda *_:cal,
            Mobility=lambda *_:mob),tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        a=engine('movingboost',scene,6,8,seed,lib,Path(tmp),blind)
        a.mode,a.city=mode,city
        physical=lambda u:a.order.index(pack(u))//2
        try:
            with patch.multiple(links,site=physical,DESK=DESK),patch.object(field,'physical',physical),patch.object(client,'coords',mob.coords):
                row=a.run()
                row['radios']=r  # An extra priority radio need not add another position lane.
        finally:a.close()
    with fn.open('x') as f:json.dump(row,f,sort_keys=True)
    c=row['c']
    print(fn.name,w.passes(c),c['dm_60'],c['dm_ack'],c['point60'],c['point180'],round(100*c['essential_min']/(2*H),2),
          round(100*c['leader_fresh']/(12*H),2),round(100*c['member_fresh']/(84*H),2),flush=True)

if __name__=='__main__':
    if not __debug__:raise SystemExit('Assertions required')
    a=argparse.ArgumentParser()
    a.add_argument('folder',type=Path)
    a.add_argument('--radios',type=int,nargs='+',choices=(2,3),default=[2,3])
    a.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    a.add_argument('--modes',nargs='+',choices=('fixed','adaptive','direct','leaders','guarded'),default=['adaptive','fixed','direct'])
    a.add_argument('--scenes',nargs='+',choices=('route','stress'),default=['route','stress'])
    a.add_argument('--workers',type=int,default=6)
    a.add_argument('--stable',action='store_true')
    a.add_argument('--blind',action='store_true')
    args=a.parse_args()
    args.folder.mkdir(parents=True,exist_ok=True)
    with Pool(args.workers) as pool:
        for r in args.radios:
            jobs=[(args.folder,r,x,s,m,not args.stable,args.blind) for s in args.seeds for x in args.scenes for m in args.modes]
            pool.map(run,jobs,chunksize=1)
