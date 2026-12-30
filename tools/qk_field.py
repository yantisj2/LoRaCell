#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Passive field correlation. Observe the same scheduled RF attempts as the cell."""
import argparse
from collections import Counter,defaultdict
import random
from unittest.mock import patch

from qk_mobility import BEAT,SEEDS,frame,conv,sb,b,audit

EPOCH=18*BEAT


class Field(frame.Reply):
    def observe(self,work):
        self.setup_case(work,'short',1152 if work=='resident' else 1800,6)
        # Isolate receiver behavior. Stop accounting at each local router.
        self.bridge.hubs=set(range(len(self.cells)))
        self.bridge.parent.clear()
        self.bridge.rebuild()
        self.airlog=self
        self.found=defaultdict(dict)
        self.fade=random.Random(self.a.seed+381882)
        self.blocks={}
        self.watched=Counter()
        return self

    def trunk(self,*args):
        pass

    def downlink(self,*args):
        pass

    def upload(self,u,now,width,**kwargs):
        self.at=now
        self.collision=kwargs.get('collision',False)
        super().upload(u,now,width,**kwargs)

    def uplink(self,u,sf,us,posts,readings,mask,duplicate=False):
        if not readings or self.collision:
            return
        # One receiver per site in each trial, passively following primary
        # positions and any catch-up SF. All records in a packet share fate.
        i=self.home[u]
        key=i,self.tick
        if key not in self.blocks:
            self.blocks[key]=self.fade.random()<.01
        draws=(self.fade.random(),self.fade.random())
        self.watched[i]+=1
        for born in readings:
            row=self.found[u,born]
            row.setdefault('attempt',self.at+us)
            for loss in (2,10):
                for n,r in enumerate(draws):
                    if not self.blocks[key] and r>=loss/100:
                        row.setdefault((loss,n),self.at+us)

    def collected(self,reading,site,now):
        self.found[reading].setdefault('tower',now)
        super().collected(reading,site,now)


def trial(seed,work):
    m=conv.scenario('dense','double',seed,simulation=Field).observe(work)
    with patch.object(frame.packed,'grant_size',frame.grant):
        m.run().summary()
    audit(m)
    assert m.stats['samples']==len(m.enrolled)*80
    # Group authorized local probes into triplets without changing their
    # transmissions. Include reports never transmitted in the denominator.
    rows=defaultdict(dict)
    for (u,born),r in m.found.items():
        key=u,born//EPOCH
        assert key not in rows
        rows[key]=r
    rng=random.Random(seed+81003)
    tally=defaultdict(Counter)
    for i,users in enumerate(m.talkers):
        assert len(users)%3==0
        devices=rng.sample(users,len(users))
        for loss in (2,10):
            c=tally[work,m.cells[i]['role'],loss]
            for t in range(m.first//18,m.first//18+60):
                for pos in range(0,len(devices),3):
                    group=[rows[u,t] for u in devices[pos:pos+3]]
                    c['events']+=1
                    for span in (1,3):
                        limit=(t+span)*EPOCH
                        def heard(key):
                            return sum(row.get(key,limit)<limit for row in group)
                        k=str(3*span)+'m'
                        c['field_samples_'+k]+=heard((loss,0))
                        c['attempt_'+k]+=heard('attempt')==3
                        c['tower_'+k]+=heard('tower')==3
                        c['field_'+k]+=heard((loss,0))==3
                        c['either_'+k]+=max(heard((loss,0)),heard((loss,1)))==3
    return dict(tally)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    a=p.parse_args()
    from multiprocessing import Pool
    with Pool(a.workers) as pool:
        results=pool.starmap(trial,[(s,w) for s in SEEDS for w in ('resident','busy')],chunksize=1)
    tally=defaultdict(Counter)
    for result in results:
        for k,c in result.items():
            tally[k].update(c)
    rows=[]
    for (work,role,loss),c in sorted(tally.items()):
        row=dict(work=work,role=role,independent_loss_pct=loss,common_loss_pct=1,
                 seeds=' '.join(map(str,SEEDS)),events=c['events'])
        for k in sorted(c):
            if k!='events':
                row[k]=c[k]
                row[k+'_pct']=b.pct(c[k],c['events']*(3 if 'samples' in k else 1))
        rows.append(dict(row,license=sb.idle.LICENSE))
    sb.idle.write(rows)


if __name__=='__main__':
    main()
