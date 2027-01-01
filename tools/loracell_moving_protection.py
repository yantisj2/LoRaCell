# MIT. Original simulation data CC BY 4.0.
"""Replay actual adaptive suffix lengths against ordinary traffic and a loss sensitivity."""
from collections import Counter
import json,sys
from pathlib import Path
from multiprocessing import Pool
from unittest.mock import patch
import loracell_moving_city as city
from loracell_moving_city import Tracer,SEEDS,GATES,w,room,draw,S,t

def replay(job):
    base,r,seed,risk=job
    root=base/f'city-{seed}.json'
    old=json.loads((base.parent/'city'/root.name).read_text())
    stream=json.loads((base.parent/'runs'/f'adaptive-stress-{r}-{seed}.json').read_text())
    lengths={(int(x),at):size for x,changes in stream['air'].items() for at,size in changes}
    baseline={(GATES[g],at):size for at,g,up,size,lost in old['slots']}
    used={k:(n-(baseline[k]+4 if baseline[k] else 24))//48 for k,n in lengths.items()}
    check=Counter()
    class Replay(Tracer):
        def parcel_reception(self,sf,batch,width):
            copies,lost=super().parcel_reception(sf,batch,width)
            if self.amount and room(self.original):
                check['extended']+=1
                if not lost and self.error:
                    check['extra_loss']+=1
                    lost=1
            return copies,lost
        def send(self,i,radio,up,now,width,sf,ends=None):
            x=self.edges[i][0]
            self.amount=used.get((x,now),0)
            self.error=risk and draw(seed,811,x,now//10000)<.05
            super().send(i,radio,up,now,width,sf,ends)
            if self.amount:
                n=min(room(self.original),self.amount)
                if n:
                    new=(self.original+4 if self.original else 24)+n*48
                    assert new<=216 and t.tr.rf(sf,new)+30000<=width
                    cost=t.tr.rf(sf,new)-(t.tr.rf(sf,self.original) if self.original else 0)
                    check['added']+=cost
                    self.c['up_us' if up else 'hub_us']+=cost
                    self.m.air_by_board[ends[0]]+=cost
    with patch.object(city,'Tracer',Replay):
        city.execute((base,seed))
    test=json.loads(root.read_text())
    for k in ('trace','samples_trace','priority_trace','groups_trace','plans_30','samples_30'):
        assert test[k]==old[k]
    if not risk:
        assert test['slots']==old['slots'] and test['hist']==old['hist']
        assert check['added']==stream['c']['supplement']
        for k in ('all_planned','all_delivered','all_verified','alarm180','proof60','regional60','fresh','landed','urgent_verified'):
            assert test['counts'][k]==old['counts'][k]
    test['check']=check
    test.pop('slots')
    root.write_text(json.dumps(test,sort_keys=True))
    print(base,seed,check,flush=True)

if __name__=='__main__':
    if not __debug__:raise SystemExit('Assertions required')
    root=Path(sys.argv[1])
    radios=int(sys.argv[2])
    jobs=[]
    for risk in (0,1):
        base=root/f'replay-{radios}-{risk}'
        base.mkdir(exist_ok=False)
        jobs.extend((base,radios,seed,risk) for seed in SEEDS[:4])
    with Pool(4) as pool:pool.map(replay,jobs)
