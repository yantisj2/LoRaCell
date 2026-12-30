# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation results CC BY 4.0.
"""Single-board access and staged regional links for the ranked demand study."""
from collections import Counter
from dataclasses import dataclass
from unittest.mock import patch

from loracell_equal import Fleet, Ledger, Selective, active, pipe, t, lc, sr, GRAPHS, LEVELS, CORE

# The link block in the middle permits a post to traverse a feeder, a
# disjoint set of backbone exchanges, then the destination feeder in one beat.
@dataclass(frozen=True)
class Shape:
    core:int
    town:int
    small:int
    neighbors:bool
    extra:int=0
    copies:int=2
    rapid:bool=False
    hubs:int=0
    repair:int=4
    delayed:bool=False
    trim:int=0
    robust:int=0  # Last N MR downlinks run SF10 instead of SF9.
    retry:bool=False
    gather:bool=False

PLANS={
    'flow':Shape(3,3,3,True),
    'local':Shape(3,3,3,False),
    'carry':Shape(4,3,3,False),
    'serve':Shape(3,4,3,False),
    'quick':Shape(3,2,3,False),
    'spread':Shape(3,3,4,False),
    'three':Shape(3,3,4,False,0,3),
    'early':Shape(3,3,4,False,0,3,True),
    'fill':Shape(4,3,3,False,6,3,True),
    'fast':Shape(3,3,4,False,6,3,True),
    **{f'core{h}':Shape(3,3,4,False,6,3,True,h) for h in (2,3,4)},
    'repair':Shape(4,3,3,False,6,3,True,0,6),
    'settle':Shape(4,3,3,False,6,4,True,0,6,True),
    'bridge':Shape(4,3,3,False,6,4,True,1,6,True),
    'trunk':Shape(5,3,3,False,6,4,True,0,6,True,2),
    'sprint':Shape(5,3,2,False,6,4,True,0,6,True,1),
    'bridgeplus':Shape(4,3,4,False,6,4,True,1,6,True,1),
    **{f'heal{h}':Shape(3,3,4,False,6,4,True,h,6,True) for h in (2,3,4)},
    'range':Shape(4,3,3,False,6,4,True,0,6,True,robust=2),
    'rangefast':Shape(3,3,4,False,6,4,True,0,6,True,robust=2),
    'range1':Shape(4,3,3,False,6,4,True,1,6,True,robust=2),
    **{f'range{h}':Shape(3,3,4,False,6,4,True,h,6,True,robust=2) for h in (2,3,4)},
    'retry':Shape(4,3,3,False,6,4,True,0,6,True,retry=True),
    **{f'retry{h}':Shape(3,3,4,False,6,4,True,h,6,True,retry=True) for h in (2,4)},
}


@dataclass(frozen=True)
class Shared(Fleet):
    def __post_init__(self):
        assert self.plan in PLANS and self.graph in GRAPHS and self.load in LEVELS

    @property
    def upgraded(self):
        return tuple(range(4,8))

    @property
    def dual(self):
        return ()

    def radios_at(self,i):
        if PLANS[self.plan].hubs==1:
            return 1+int(i==(1 if self.graph=='line' else 0))
        return 1+int(i<PLANS[self.plan].hubs)

    def feeders(self,tick,pair):
        # Placeholder for the original grant and protection planner. Only
        # the final compiled appointments are ever executed.
        for h in t.HUBS:
            yield 4+4*pair+h,0


def template(a,shapes,tick):
    # Reserve the legacy MR holes while computing eligible rescue windows.
    events=[]
    for k,r,at,n,w in pipe.schedule(a.sync(),shapes,tick):
        if k=='R' and r[0]==9:
            if r[1][0][-1]!=8:
                continue
            r=(9,tuple((e,up,0,0,pos) for e,up,x,y,pos in r[1]))
            at=7750000 if r[1][0][1] else 8900000
        events.append((k,r,at,n,w))
    return sorted(events,key=lambda e:e[2])


def layout(m):
    spec=PLANS[m.test.plan]
    start=m.frame['start_us']
    end=9700000
    w7,w9=[t.tr.rf(sf,216)+sr.GUARD for sf in (7,9)]
    block=2*(spec.small+spec.town)*w7+2*spec.core*w9
    mr,quiet,town=[],[],[]
    for event in m.events:
        k,r,at,n,w=event
        if k=='R' and r[0]=='town':
            # Preserve full-size grants, sensors and the two alarm slots.
            # The six remaining access groups give each rank two UL chances.
            if r[2][0]=='access' and r[2][2]%3==2:
                continue
            town.append(event)
            continue
        if k=='R' and r[0] in (7,9):
            continue
        role=r[1] if k=='R' else r
        if role=='MR':
            if k=='R' and r[0]=='guest' and not spec.neighbors:
                continue
            if k=='R' and r[0] in ('local-d','return') and r[2]>=6-spec.trim:
                continue
            if k=='R' and r[0]=='local-d' and r[2]>=6-spec.robust:
                event=(k,r,at,n,t.tr.rf(10,64)+sr.GUARD)
            mr.append(event)
        if role=='SR' and (k!='R' or r[0]!='local-u'):
            quiet.append(event)
    # Remove optional access windows only as needed, never an allocated
    # sensor, downlink, receipt, fallback or priority appointment.
    duration=lambda e:e[3]*e[4]
    def trim(appointments,tags,room):
        for tag,index in tags:
            if sum(map(duration,appointments))<=room:
                break
            appointments[:]=[e for e in appointments if not
                (e[0]=='R' and e[1][0]==tag and e[1][2]==index)]
        assert sum(map(duration,appointments))<=room,(sum(map(duration,appointments)),room)
    trim(mr,[('local-u',1),('local-u',0),('fast',1),('fast',0)],end-start-block)
    # Cut at an existing MR boundary. Never split or shorten a transmission.
    left=start
    candidates=[]
    for i,e in enumerate(mr):
        left+=duration(e)
        candidates.append((abs(left-4150000),left,i+1))
    def place(items,gaps):
        out=[]
        j=0
        for x,y in gaps:
            while j<len(items) and x+duration(items[j])<=y:
                k,r,at,n,w=items[j]
                out.append((k,r,x,n,w,at))
                x+=n*w
                j+=1
        return out if j==len(items) else None
    for _,left,split in sorted(candidates):
        mid=left+spec.small*w7
        core=mid+spec.town*w7
        tail=core+2*spec.core*w9
        rmid=tail+spec.town*w7
        right=rmid+spec.small*w7
        small=place(quiet,[(start,left),(mid,rmid),(right,end)])
        fast=place(town,[(start,mid),(core,tail),(rmid,end)])
        if small and fast:
            break
    else:
        raise AssertionError((m.test.plan,start,sum(map(duration,quiet)),sum(map(duration,town))))
    hubs=place(mr[:split],[(start,left)])+place(mr[split:],[(right,end)])
    # Fill real residual spaces with complete private/group downlinks.
    # New positions use the assigned-uplink return path like positions 0-8.
    holes=[(start,mid),(core,tail),(rmid,end)]
    slots=[]
    for lo,hi in holes:
        at=max([lo]+[a+n*w for k,r,a,n,w,_ in fast if lo<=a<hi])
        while at+sr.DOWN<=hi:
            slots.append(at)
            at+=sr.DOWN
    for j,at in enumerate(slots[:spec.extra]):
        fast.append(('R',('town','R',('local-d','SR',9+j),1),at,1,sr.DOWN,0))
    events=[]
    pos={}
    for k,r,at,n,w,old in hubs+small+fast:
        events.append((k,r,at,n,w))
        if k=='D' or k=='F':
            for j in range(n):
                if (r,old+j*w) in m.dl_pos:
                    pos[r,at+j*w]=m.dl_pos[r,old+j*w]
        if k=='R' and r[0]=='local-d':
            pos[r[1],at]=r[2]
    rounds=t.ROUNDS[m.test.graph]
    for j in range(spec.core):
        pairs=rounds[(m.tick*spec.core+j)%len(rounds)]
        for v in (0,1):
            # Collect toward the summit before distributing to the spokes.
            collect=spec.rapid and m.test.graph=='star' and (spec.core==3 or spec.gather)
            index=v*spec.core+j if collect else 2*j+v
            entries=tuple((t.links(m.test).index(e),bool(v) if collect else not v,0,0,20+index) for e in pairs)
            if spec.hubs==1:
                # One extra hub board can talk to an otherwise idle neighbor
                # during an existing round. The ring has no idle endpoints.
                if m.test.graph=='star':
                    other=rounds[(m.tick*spec.core+j+1)%len(rounds)][0]
                    entries+=((t.links(m.test).index(other),not v,1,0,60+index),)
                elif m.test.graph=='line' and pairs==((1,2),):
                    entries+=((t.links(m.test).index((0,1)),not v,0,1,60+index),)
            events.append(('R',(9,entries),core+index*w9,1,w9))
    # Supplemental transfers only on links with two equipped ends, outside
    # the primary backbone block. No parallel transmissions on the same edge.
    extra=[tuple(e for e in row if max(e)<spec.hubs) for row in rounds]
    extra=[row for row in extra if row]
    if extra:
        p=0
        for a,b in zip(CORE[::2],CORE[1::2]):
            if b+w9>end or (a<tail and b+w9>core):
                continue
            for v,at in enumerate((a,b)):
                entries=tuple((t.links(m.test).index(e),not v,1,1,40+2*p+v) for e in extra[p%len(extra)])
                events.append(('R',(9,entries),at,1,w9))
            p+=1
    for kind,number,up,down in (('quiet',spec.small,left,rmid),('town',spec.town,mid,tail)):
        for j in range(number):
            row=0 if kind=='town' else 1+(m.tick*number+j)%4
            for v,at in enumerate((up,down)):
                entries=tuple((row*4+h,not v,0,0,2*j+v+(10 if kind=='town' else 0)) for h in t.HUBS)
                events.append(('R',(7,entries),at+j*w7,1,w7))
    events.sort(key=lambda e:e[2])
    validate(m,events,start)
    return events,pos


def validate(m,events,start):
    # The two SR calendars have different access opportunities. Validate
    # every physical endpoint rather than applying a whole-role exclusion.
    occupied=Counter()
    for k,r,at,n,w in events:
        assert at+n*w<=9700000
        if k=='R' and r[0] in (7,9):
            assert w==t.tr.rf(r[0],216)+sr.GUARD and w-sr.GUARD<=400000
            users=[(i,b) for edge,_,lo,hi,_ in r[1] for i,b in zip(m.router.edges[edge],(lo,hi))]
        else:
            role=r[1] if k=='R' else r
            sites=m.hot if k=='R' and r[0]=='town' else m.normal if role=='SR' else t.HUBS
            users=[(i,0) for i in sites]
        for i,b in users:
            assert at>=start or b>0
            assert b<m.test.radios_at(i) and occupied[i,b]<=at,(i,b,at,occupied[i,b])
            occupied[i,b]=at+n*w


class GroupCustody(t.tr.Custody):
    def due(self,cutoff):
        normal=super().due(cutoff)
        if normal:
            return normal
        return next((p for p in self.pending.values() if cutoff-p.sent>=t.B and
                     any(item[1]==t.tr.GROUP for item in p.items)),None)


class Recovery:
    def copy_limit(self,topic):
        if topic in lc.sb.PRIVATE:
            return self.repair_limit
        if topic=='regional' and self.delayed:
            return 11
        return super().copy_limit(topic)

    def enqueue_dl(self,d,due,priority):
        if (self.delayed and d.post.topic=='regional' and priority==1 and d.copies==3):
            # One scheduled copy after a missed control burst. Count every
            # transmission, irrespective of the actual receiver outcomes.
            due=max(due,(self.tick+9)*t.B)
        super().enqueue_dl(d,due,priority)


class Packed(Recovery,Selective):
    def extra_copy(self,d):
        if super().extra_copy(d):
            return True
        # One delayed copy after normal cold/warm copies. This decision only
        # sees the estimated link margin, never actual delivery or true tier.
        if (PLANS[self.test.plan].retry and d.post.topic in lc.sb.PRIVATE
                and not getattr(d,'optional',False) and not getattr(d,'held',False)
                and d.copies<self.repair_limit and self.radio.estimate[lc.sb.target(d)]<6):
            d.held=True
            self.enqueue_dl(d,(self.tick+12)*t.B,1)
            return True
        return False

    def install(self):
        super().install()
        self.compiled={}
        spec=PLANS[self.test.plan]
        self.a.copies=spec.copies
        self.delayed=spec.delayed
        self.repair_limit=spec.repair
        if spec.rapid:
            for queue in self.router.up+self.router.down:
                queue.custody=GroupCustody()

    def return_limit(self,role):
        # Cadence moves these receipts immediately to the assigned queue.
        # No additional return slot or implicit confirmation is granted.
        return super().return_limit(role)+(2*PLANS[self.test.plan].extra if role=='SR' else 0)

    def prepare(self,beat):
        super().prepare(beat)
        key=id(self.events),self.tick%4,self.tick%3
        if key not in self.compiled:
            self.compiled[key]=layout(self)
        self.events,self.dl_pos=self.compiled[key]
        self.frame=dict(self.frame,sr_wave_us=[at for k,r,at,n,w in self.events if k=="W" and r=="SR"])

    def listen_peer(self,p,i,*args):
        if i in t.HUBS and not PLANS[self.test.plan].neighbors:
            return
        super().listen_peer(p,i,*args)

    def trunk(self,role,start,width):
        if (role[:2]==('local-d','MR') and role[2]>=6-PLANS[self.test.plan].robust):
            assert width==t.tr.rf(10,64)+sr.GUARD
            original=self.frame
            self.frame=dict(original,down_sf=dict(original['down_sf'],MR=10))
            try:
                return super().trunk(role,start,width)
            finally:
                self.frame=original
        if role[0]=='rescue' and role[1]=='MR' and not PLANS[self.test.plan].neighbors:
            self.staggered=False
            try:
                return super().trunk(role,start,width)
            finally:
                self.staggered=True
        return super().trunk(role,start,width)


def run_model(plan,g,l,seed,beats=None):
    a=active.Run('busy2',l,plan,g)
    with patch.object(t,'Case',Shared),t.model(a.case()),patch.object(pipe,'Router',Ledger), \
         patch.object(lc,'timetable',lambda _,s,k:template(a,s,k)):
        with patch.object(active,'Trial',Packed):
            m=active.build(a,seed)
        m.install()
        if beats:
            m.stop=m.first+beats
        with patch.object(lc.frame.packed,'grant_size',m.grant):
            m.run().summary()
        lc.audit(m)
    assert m.guard==30000 and m.period==6 and m.radio.rx==m.radio.margin==0
    assert len(m.air_by_board)==m.test.boards
    assert sum(m.air_by_board.values())==sum(m.stats[k+'_us'] for k in ('grant','page','relay','mgmt','down'))
    return m
