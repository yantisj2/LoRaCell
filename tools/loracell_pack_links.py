# Copyright (c) 2026 Jonathan Yantis. MIT. Simulated measurements CC BY 4.0.
"""Mobile LC calendar, continuous routes and packet losses. All clocks are microseconds."""
from dataclasses import dataclass
from functools import lru_cache
import math
from qk_star import rf,Custody

S=1000000
H=3600*S
START=18*H
END=20*H
# Ten minutes of traffic on each margin. Three minutes suffice for an independent DM.
FIRST=START-600*S
LAST=END+600*S
GUARD=30000
CUT=START+900*S
BACK=CUT+900*S
DESK=25
ALL=29
def site(u):
    return (u-1)//8
def lead(i):
    return 1+8*i
def team(i):
    return 26+i

@dataclass(frozen=True)
class Profile:
    service:int
    fix:int
    access:int
    relay:int
    mail:int
    parcels:int
    down:int
    echo:bool
    banks:int=1
    leaders:bool=False
    fast:bool=True
    serial:bool=False
    attempts:int=2
    refresh:bool=False
    second:bool=False
    dms:int=4

# Packet capacity, coding, and repetition are independent of the loss trace.
PROFILES={
    'basic10':Profile(10,30,8,7,1,1,4,False,fast=False,serial=True),
    'basic5':Profile(5,30,8,7,1,1,2,False,fast=False,serial=True),
    'repeat30':Profile(5,30,8,8,3,2,4,True),
    'repeat15':Profile(5,15,8,8,3,2,5,True),
    'strong10':Profile(10,20,9,8,4,3,9,True),
    'strong20':Profile(5,20,9,7,3,2,5,True),
    'strong15':Profile(5,15,9,7,3,2,5,True),
    'dual15':Profile(5,15,9,8,3,2,5,True,2),
    'lean10':Profile(10,20,9,7,2,2,4,True,serial=True),
    'serial10':Profile(10,20,9,8,3,2,6,True,serial=True),
    'field20':Profile(5,20,9,7,3,2,5,True,attempts=3,second=True),
    'field15':Profile(5,15,9,7,3,2,5,True,attempts=3,second=True),
    'eco15':Profile(5,15,8,8,3,2,5,True,attempts=3,second=True),
    'compact':Profile(10,20,9,7,2,2,4,True,serial=True,attempts=3,second=True),
    'compact8':Profile(10,20,8,7,3,2,7,True,serial=True,attempts=3,second=True),
    'pulse20':Profile(5,20,9,7,3,2,5,True,attempts=4,refresh=True,second=True),
    'pulse15':Profile(5,15,9,7,3,2,5,True,attempts=4,refresh=True,second=True),
    'split15':Profile(5,15,9,8,3,2,5,True,2,attempts=4,refresh=True,second=True),
    'solo':Profile(10,20,9,7,2,2,6,True,serial=True,attempts=4,second=True),
    'solo8':Profile(10,20,8,7,3,3,7,True,serial=True,attempts=4,second=True),
    'light15':Profile(5,15,8,7,3,2,6,True,attempts=4,refresh=True,second=True),
    'pulse10':Profile(5,10,9,7,3,2,5,True,attempts=4,refresh=True,second=True),
    'split10':Profile(5,10,9,8,3,2,5,True,2,attempts=4,refresh=True,second=True),
    'mobile15':Profile(5,15,9,7,3,2,5,True,attempts=4,refresh=True,second=True,dms=8),
    'mobile10':Profile(5,10,9,7,3,2,5,True,attempts=4,refresh=True,second=True,dms=8),
    'leaders':Profile(5,15,9,7,3,2,5,True,leaders=True),
}

def slot(sf,length):
    tx=rf(sf,length)
    assert tx<=400000
    return tx+GUARD

class Calendar:
    """Grant, UL, feeder collection, processing, feeder distribution, DL.
    Separate parallel access lanes or one serial lane. The tower is half duplex.
    """
    def __init__(self,p,n,k):
        assert 1<=n<=3 and 1<=k<=8 and p.fix%p.service==0
        self.n,self.k,self.p=n,k,p
        self.steps=p.fix//p.service
        self.positions=math.ceil(k/self.steps)
        self.mail=min(p.mail,k+int(p.second))
        self.ul=slot(p.access,64)
        self.dl=slot(p.access,108)
        self.tr=slot(p.relay,216)
        self.grant=slot(9,160)
        # The same offsets apply in the second half of a frame, with a second grant only in refresh mode.
        self.us=(self.mail+self.positions)*self.ul
        self.ds=p.down*self.dl
        a=n if p.serial else 1
        self.start=275000
        self.u0=self.start+a*self.grant
        self.up=self.u0+a*self.us+35000
        self.legs=math.ceil(n/p.banks)*p.parcels*self.tr
        self.back=self.up+self.legs+300000
        self.d0=self.back+self.legs+35000
        self.stop=self.d0+a*self.ds
        self.slack=p.service*S-300000-self.stop
        self.paths=1 if p.serial else n
        self.reserved=(self.grant*(720 if p.refresh else 360)+a*(self.us+self.ds)*3600/p.service+
                       2*self.legs*3600/p.service)/S
        self.check()

    def at(self,i):
        lane=i if self.p.serial else 0
        return self.start+lane*self.grant,self.u0+lane*self.us,self.d0+lane*self.ds

    def trunk(self,i,j,up):
        return (self.up if up else self.back)+(i//self.p.banks*self.p.parcels+j)*self.tr

    def check(self):
        used={}
        def put(channel,start,width):
            assert all(t+w<=start or start+width<=t for t,w in used.get(channel,[])),channel
            used.setdefault(channel,[]).append((start,width))
        for i in range(self.n):
            grant,access,down=self.at(i)
            lane=0 if self.p.serial else i
            for start,width in [(grant,self.grant),(access,self.us),(down,self.ds)]:
                put(('tower',i),start,width)
                put(('channel',lane),start,width)
            for j in range(self.p.parcels):
                for way in (True,False):
                    at=self.trunk(i,j,way)
                    for resource in [('tower',i),('hub',i%self.p.banks),('channel',i%self.p.banks)]:
                        put(resource,at,self.tr)

def draw(seed,*keys):
    # Stable exogenous uniform draws indexed by link and virtual slot, never by traffic order.
    x=seed
    for k in keys:
        x=((x^int(k))*0x9e3779b1)&0xffffffff
    x=((x^(x>>16))*0x7feb352d)&0xffffffff
    x=((x^(x>>15))*0x846ca68b)&0xffffffff
    return (x^(x>>16))/4294967296

class Mobility:
    """Synthetic routes. No site coordinates or fitted path measurements."""
    def __init__(self,seed,scene):
        self.seed=seed
        self.scene=scene
        self.shift=int(draw(seed,43)*240)*5
        self.harsh=scene in ('stress','cut')
        self.phase={u:draw(seed,u,55)*2*math.pi for u in range(1,25)}

    def route(self,i,sec):
        # Along a 2 km corridor. Routes cross the overlap zone in both directions.
        p=(sec+self.shift+400*i)%2400
        x=min(p,2400-p)*2000/1200
        return x,100*math.sin((p+280*i)*math.pi/1200),int(600<=p<1800)

    def path(self,u,sec):
        x,y,_=self.route(site(u),sec)
        angle=sec*(2*math.pi/900)+self.phase[u]
        r=85+65*math.sin(angle*.6+self.phase[u])
        return x+r*math.cos(angle),y+r*math.sin(angle),r

    def coords(self,u,when):
        if u==DESK: return 35.0,-82.0
        x,y,_=self.path(u,when/S)
        return 35+y/111000,-82+x/91000

    @lru_cache(maxsize=4096)
    def access_loss(self,u,tick,sf):
        _,_,r=self.path(u,tick*10)
        shadow=(tick*10+self.shift+site(u)*80)%600<40
        # Sensitivity assumptions, not a measured relationship to SF.
        p={8:.055,9:.025,10:.015}[sf]+(r/150)**2*{8:.16,9:.07,10:.04}[sf]
        if shadow:
            p+=.14 if sf==8 else .085
        if self.harsh:
            p+=.05+(.16 if shadow else 0)
        return min(.95,p)

    def access(self,u,at,sf,kind,j):
        tick=at//(10*S)
        return draw(self.seed,kind,u,at//(5*S),j)>=self.access_loss(u,tick,sf)

    def common(self,i,at,j):
        # A multicast can be erased for all viewers.
        return draw(self.seed,77,i,at//(5*S),j)<(.04 if self.harsh else .015)

    def broken(self,i,at):
        tick=at//(10*S)*10
        _,_,hub=self.route(i,tick)
        delay=30 if self.harsh else 10
        if self.scene=='cut' and i==0 and CUT<=at<BACK:
            return True
        return self.route(i,tick-delay)[2]!=hub

    def feeder(self,i,at,sf,j,up):
        if self.broken(i,at):
            return False
        tick=at//(10*S)
        x,_,hub=self.route(i,tick*10)
        edge=abs(x-2000*hub)/1000
        p=(.10+.25*edge*edge) if sf==7 else (.05+.12*edge*edge)
        if self.harsh:
            p+=.08
        if (tick*10+self.shift+i*170)%900<40:
            p+=.28 if self.harsh else .14
        return draw(self.seed,90+int(up),i,at//(5*S),j)>=p
