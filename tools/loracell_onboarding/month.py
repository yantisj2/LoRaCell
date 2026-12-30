# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Sparse 30-day control calendar with actual resident RF geometries."""
import csv,tempfile,sys,math
from collections import Counter
from random import Random
from unittest.mock import patch
from admission import Scheduler,DAY,renewal
from network import Admission,rf,m,r2,t
from types import SimpleNamespace

class Collected(Exception):pass

def population(seed,lib):
    # Build this seed's enrolled roster and bidirectional link margins
    # with precisely the 24-site study constructor. Stop before slot playback.
    setup=m.Region.install
    def grab(a):
        setup(a)
        raise Collected(a)
    with patch.object(m.Region,'install',grab):
        try:m.run((seed,'plus',100,'shared',lib))
        except Collected as x:return x.args[0]

class Month(Admission):
    def __init__(self,model,seed,style):
        self.a=SimpleNamespace(a=model.a,forced=set())
        self.rng=Random(seed+980632)
        self.s=Scheduler(self,'roster',seed,rf)
        self.draw=Random(seed+87932)
        self.bans={}
        self.fades={}
        self.rx=model.radio
        self.records=0
        self.link_us=0
        self.cost=0
        self.silence=Counter()
        self.weak=set()
        self.style=style
        self.safe=False
        for i,users in enumerate(model.talkers):
            for u in sorted(users):
                start=renewal(self.draw)
                if style=='last':start=30*DAY-90
                self.s.add(i,u,'renew',start)
                if self.rx.tier[u]=='weak':self.weak.add(u)
        assert len(self.s.jobs)==352
    def up(self,i):
        # If all four home registries are down, towers close admission.
        return not (self.style=='cut' and 25*DAY<=self.a.tick<27*DAY)
    def partition(self,*unused):return False
    def allowed(self,*unused):return True
    def burst(self,i):return False
    def path(self,x):
        # Sample the same AR(1) shadow process at each attempted beat.
        u=x.u
        tick=self.a.tick
        if u not in self.fades:
            self.fades[u]=tick,self.rng.gauss(0,4)
        prev,level=self.fades[u]
        if prev!=tick:
            f=.65**((tick-prev)/18)
            level=level*f+math.sqrt(1-f*f)*self.rng.gauss(0,4)
            self.fades[u]=tick,level
        return self.rx.power[u]+level
    def exchange(self,x,when,back):
        # Unloaded SR feeder approximation. One 48-byte record each way.
        # Charge both complete 24+48 B frames. At least one beat to home
        # and back. The four-hour integrated runs include real R2 contention.
        assert not back
        self.records+=2
        self.link_us+=2*rf(7,72)
        self.s.commit(x)
        self.s.ready(x,when+10000000)
    def charge(self,i,us):self.cost+=us
    def finish(self,x):pass
    def simulate(self,seed):
        deadline=30*DAY
        windows=Counter(x.start//360 for x in self.s.jobs)
        active=sorted(self.s.arrivals,reverse=True)
        now=active[-1]
        while now<deadline:
            self.a.tick=now
            self.seen={}
            self.s.begin(now)
            if active and now==active[-1]:active.pop()
            if not self.s.live:
                if not active:break
                now=active[-1]
            else:now+=1
        elapsed=[(x.done-x.start)*10 for x in self.s.jobs if x.done>=0]
        c=self.s.count
        assert self.cost==c['signal_us']+c['reply_us']
        return dict(seed=seed,policy=self.style,n=352,done=len(elapsed),expired=352-len(elapsed),
            weak=len(self.weak),weak_expired=sum(x.u in self.weak and x.done<0 for x in self.s.jobs),
            busiest_hour=max(windows.values()),attempts=c['attempts'],collision_tx=c['colliders'],
            ul_us=c['ul_us'],dl_us=c['reply_us'],signal_us=c['signal_us'],link_us=self.link_us,
            control_us=c['ul_us']+self.cost+self.link_us,records=self.records,
            waits=' '.join(map(str,sorted(elapsed))),license='CC BY 4.0, Jonathan Yantis')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        lib=r2.build(d)
        out=None
        for seed in (*r2.SEEDS,*(61441+13*j for j in range(16))):
            model=population(seed,lib)
            for policy in ('early','cut','last'):
                row=Month(model,seed,policy).simulate(seed)
                if out is None:
                    out=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                    out.writeheader()
                out.writerow(row)
                sys.stdout.flush()
