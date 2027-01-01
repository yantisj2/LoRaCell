# MIT. Simulation outputs CC BY 4.0.
"""Synthetic compact position and leader-to-dispatch workload for the service study."""
import hashlib
import math
import random
from collections import Counter, defaultdict, deque
from typing import NamedTuple
from loracell_groups import t, B, S, START, END

class Packet(NamedTuple):
    site: int
    user: int
    born: int
    fix: bool
    atak = True

    @property
    def expiry(self):
        return self.born+(120 if self.fix else 180)*S


def fresh_time(updates,limit):
    # Union of all fresh intervals. An older out-of-order update cannot rewind a track.
    total, end = 0,START
    for at,born in sorted(updates):
        assert at>=born
        right=min(END,born+limit*S)
        total+=max(0,right-max(at,end))
        end=max(end,right)
    return total


class Crews:
    def __init__(self,m,sites,access,down):
        self.m,self.sites,self.access,self.down = m,sites,access,down
        self.interval=int(m.profile)
        self.crew={i:tuple(m.talkers[i][:6]) for i in sites}
        self.others=dict(zip(sites,sites[::-1]))
        self.leads={c[0] for c in self.crew.values()}
        self.offers=[]
        self.outbox=defaultdict(deque)
        self.attempts=Counter()
        self.last=Counter()
        self.desk={}
        self.returned={}
        self.dl=defaultdict(dict)
        self.seen=defaultdict(list)
        # Same offered packets in all arms, including silent/missed service windows.
        rng=random.Random(m.a.seed+761111)
        for i,crew in self.crew.items():
            assert len(crew)==6 and t.PARENT[i]==0
            for minute in range(m.first//6,m.stop//6):
                p=Packet(i,crew[0],minute*60*S+rng.randrange(60*S),False)
                self.offers.append(p)
                self.outbox[i].append(p)
                for half in range(2):
                    for j,u in enumerate(crew):
                        self.offers.append(Packet(i,u,(minute*60+half*30+j*5)*S,True))
        self.trace=hashlib.sha256(repr(self.offers).encode()).hexdigest()

    def prepare(self):
        m=self.m
        self.active={}
        self.skip=set()
        extra=[]
        for i,crew in self.crew.items():
            if self.interval==30 and m.tick%3!=(i-8)//4:
                continue
            m.check.update(crew)
            m.listen.update(crew)
            for j in range(2 if self.interval==5 else 1):
                at=self.down+j*5*S
                ((k,r,x,n,w),)=[e for e in m.events if e[:3]==('D','SR',at)]
                assert n==2 and w==t.tr.rf(8,108)+m.guard
                self.active[i,self.access+j*5*S]=True
                extra.append(('R',('crew',i),at,1,n*w))
                self.skip.update((i,at+a*w) for a in range(n))
        # Substitute these broadcasts for the two original downlinks, even if idle.
        m.events=sorted(extra+m.events,key=lambda e:e[2])

    def send(self,p,at):
        m=self.m
        if not m.hears(p.user):
            return
        m.audit(p.user)
        before=m.stats['client_us']
        tx=t.tr.rf(8,64)
        m.stats['client_us']+=tx
        m.decoded=m.ul_ok(p.user,8)
        m.stats['uplink_loss']+=int(not m.decoded)
        m.record(p.user,'scheduled',before,False)
        if not p.fix:
            self.last[p]=at
            self.attempts[p]+=1
        if m.decoded and at+tx<p.expiry:
            if p.fix:
                self.enqueue(p.site,p,at+tx)
            m.router.forward(p.site,at+tx,t.tr.DATA,p.expiry,(0,),p)

    def upload(self,i,now,width):
        if (i,now%B) not in self.active:
            return False
        queue=self.outbox[i]
        while queue and (queue[0].expiry<=now or queue[0] in self.returned or self.attempts[queue[0]]>=4):
            queue.popleft()
        if queue and queue[0].born<=now and now-self.last[queue[0]]>=10*S:
            self.send(queue[0],now)
        # One 30-second fix per member. A missed appointment drops that fix.
        step=t.tr.rf(8,64)+self.m.guard
        n=self.interval//5
        assert (n+1)*step<=width
        crew=self.crew[i]
        for j in range(n):
            born=(now//(5*S)-j)*5*S
            if born>=self.m.first*B:
                self.send(Packet(i,crew[born//(5*S)%6],born,True),now+(j+1)*step)
        return True

    def enqueue(self,i,p,at):
        key=p.user if p.fix else p
        current=self.dl[i].get(key)
        if not current or current[0].born<p.born:
            self.dl[i][key]=(p,at)

    def arrive(self,i,at,p):
        assert at<p.expiry
        if i!=0:
            assert i==(self.others[p.site] if p.fix else p.site)
            self.enqueue(i,p,at)
            return
        self.desk.setdefault(p,at)
        if p.fix:
            self.seen[p.user,-1].append((at,p.born))
            if p.user not in self.leads:
                return
        kind=t.tr.DATA if p.fix else t.tr.RECEIPT
        dest=self.others[p.site] if p.fix else p.site
        self.m.router.forward(0,at+300000,kind,p.expiry,(dest,),p)

    def broadcast(self,i,at,width):
        m=self.m
        q=self.dl[i]
        for start in (at,at+width//2):
            for k,(p,_) in list(q.items()):
                if p.expiry<=start:
                    del q[k]
            def rank(k):
                p,_=q[k]
                return p.fix,p.user not in self.leads,p.born
            keys=sorted((k for k in q if q[k][1]<=start),key=rank)[:2]
            if not keys:
                return
            batch=[q.pop(k)[0] for k in keys]
            tx=t.tr.rf(8,108 if len(batch)>1 else 64)
            assert tx+m.guard<=width//2
            m.tx(i,tx,'down')
            m.stats['down_packets']+=1
            m.stats['double_down']+=len(batch)==2
            bad=any(p.fix for p in batch) and m.rf.random()<m.a.common_loss
            for u in self.crew[i]:
                if (bad or not m.receives(u) or m.down.random()<m.a.dl_loss
                        or not m.radio.pass_rf(u,8,False)):
                    continue
                for p in batch:
                    if start+tx>=p.expiry:
                        continue
                    if p.fix and p.user!=u:
                        self.seen[p.user,u].append((start+tx,p.born))
                    if not p.fix and p.user==u:
                        self.returned.setdefault(p,start+tx)

    def score(self,c,hist):
        assert set(self.desk)<=set(self.offers)
        for p in self.offers:
            if not START<=p.born<END:
                continue
            key='fix' if p.fix else 'tak'
            c[key+'_n']+=1
            if p in self.desk:
                lag=self.desk[p]-p.born
                assert 0<lag<p.expiry-p.born
                hist[key][math.ceil(lag/100000)]+=1
                c[key+'_desk']+=1
            if p in self.returned:
                assert self.desk[p]<self.returned[p]<p.expiry and not p.fix
                lag=self.returned[p]-p.born
                hist['tak_ack'][math.ceil(lag/100000)]+=1
                c['tak_ack']+=1
                c['tak60']+=lag<=60*S
        for i,crew in self.crew.items():
            for src in crew:
                viewers=[u for u in crew if u!=src]+[-1]
                if src in self.leads:
                    viewers.extend(self.crew[self.others[i]])
                for u in viewers:
                    c['viewer_us']+=END-START
                    for limit in (60,120):
                        cost=fresh_time(self.seen[src,u],limit)
                        c['fresh%d_us'%limit]+=cost
                        if u==-1:
                            c['desk%d_us'%limit]+=cost
        assert c['viewer_us']==84*(END-START) and c['fix_n']==2880 and c['tak_n']==240
