# MIT. Jonathan Yantis 2026. Aggregate simulated data CC BY 4.0.
"""Save the actual ordinary packet and loss history for each supplemental gateway."""
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import sys,json,random
from loracell_residual import Swift,w,B,S,H,START,END,t,room
from loracell_pack_links import FIRST,LAST,draw

SEEDS=(61305,61319,61330,61342,61343,61353,61356,61359)
GATES=(8,12)
class City(w.Service):
    def subscribers(self):
        super().subscribers()
        assert len(self.enrolled)==416
        rng=random.Random(self.a.seed+789764)
        self.surge=set()
        for i in range(8,24):
            self.surge.update(rng.sample(sorted(set(self.users[i])-self.enrolled),52))
        self.enrolled.update(self.surge)
        self.scored_samples=416*40+832*20
        self.expected_samples=416*80+832*20
        self.slots=[]

    def prepare(self,beat):
        # Keep the clients registered and let earlier samples drain. Outside the
        # surge cancel only the new periodic offer before any transmission.
        now=self.tick*B
        quiet=not START+H//2<=now<END-H//2
        full={u:self.records[u][0] for u in self.surge if len(self.records[u])==4} if quiet else {}
        super().prepare(beat)
        if quiet:
            for u in self.surge:
                if (u,now) in self.issued:
                    self.issued.remove((u,now))
                    assert self.records[u].pop()==now
                    self.stats['samples']-=1
                    if u in full:
                        self.stats['sensor_overwritten']-=1
                        self.records[u].appendleft(full[u])

class Tracer(w.Ledger):
    def parcel_reception(self,sf,batch,width):
        self.original=batch.size if batch else 52
        return super().parcel_reception(sf,batch,width)
    def send(self,i,radio,up,now,width,sf,ends=None):
        x,y=self.edges[i]
        self.original=0
        prior=self.c['erased']
        super().send(i,radio,up,now,width,sf,ends)
        if x not in GATES or not FIRST<=now<LAST:return
        assert y==0 and sf==7 and width==w.F
        lost=(self.c['erased']!=prior) if self.original else draw(self.m.a.seed,137,x,now//S,up)<self.a.loss/100
        self.m.slots.append((now,GATES.index(x),int(up),self.original,int(lost)))

def execute(job):
    folder,seed=job
    orig=w.metrics
    def score(m):
        r=orig(m)
        r['slots']=sorted(m.slots)
        assert len(m.slots)==4*(LAST-FIRST)//(5*S)
        r['samples_30']=[sum(a<=at<a+H//2 for u,at in m.issued) for a in range(START,END,H//2)]
        assert r['samples_30']==[4160,12480,12480,4160],r['samples_30']
        r['plans_30']=[sum(len(g) for g in m.groups if a<=g[0].born<a+H//2) for a in range(START,END,H//2)]
        assert sum(r['plans_30'])==r['counts']['all_planned']
        return r
    with patch.object(w,'Service',City),patch.object(w.shared,'GroupCustody',Swift),patch.object(w,'Ledger',Tracer),patch.object(w,'metrics',score):
        r=w.trial(('busy','5','ring',seed))
    with (folder/f'city-{seed}.json').open('x') as f:json.dump(r,f,sort_keys=True)
    print(seed,r['samples_30'],r['plans_30'],r['counts']['all_verified'],flush=True)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable assertions')
    out=Path(sys.argv[1])
    out.mkdir(parents=True,exist_ok=True)
    with Pool(6) as p:p.map(execute,[(out,s) for s in SEEDS])
