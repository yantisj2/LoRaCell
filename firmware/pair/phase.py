# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Score hardware edge logs against local PPS. No host-clock timestamps enter the fit."""
import argparse
import math
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
from statistics import median
from score import score, layout, distribution, rf

HZ={'H':80000000,'T':16000000}
MASK=2**32-1


@dataclass(frozen=True)
class Anchor:
    n: int
    origin: str
    sf: int
    center: int
    air: int
    carrier: bool
    # Microseconds relative to the current second, on separate PPS clocks.
    tx_end: float
    header: float
    rx_end: float
    target: int
    # Free-running counter of the receiver. No receiver PPS in the predictor.
    raw: int

    def lag(self,edge):
        return self.header-self.tx_end+self.air if edge=='header' else self.rx_end-self.tx_end

    @property
    def key(self):
        return self.origin,self.sf


def read(path):
    report=score(path)
    assert report['ended'] and report['board_reports']==2*report['planned']
    rows=[json.loads(s)[1:] for s in path.read_text().splitlines()]
    plan,=[msg for role,msg in rows if role=='plan']
    assert plan.get('version') in (3,4)
    first='H' if plan['direction']=='D' else 'T'
    info={}
    for role,msg in rows:
        if role=='plan' or msg[:2] not in ('F ','E '):
            continue
        tag,token,seq,*values=msg.split()
        key=tag,role,int(seq)
        assert token==plan['id'] and key not in info
        info[key]=list(map(int,values))
    count=plan['count']
    assert len(info)==4*count
    anchors=[]
    periods=defaultdict(list)
    pps=defaultdict(list)
    for n in range(count):
        sf,air,delay=layout(plan,n)
        for role in 'HT':
            epoch,period,*edges=info['F',role,n]
            assert len(edges)==4 and abs(period-HZ[role])<=HZ[role]//2000
            assert 0<=epoch<=MASK and all(0<=t<=MASK for t in edges)
            if n%2:
                assert epoch==pps[role][-1] and period==periods[role][-1]
            else:
                if n:
                    assert (epoch-pps[role][-1])&MASK==period
                periods[role].append(period)
                pps[role].append(epoch)
        for i in (0,1):
            src,dst=(first,'H' if first=='T' else 'T')
            if i:
                src,dst=dst,src
            a,b=info['E',src,n],info['E',dst,n]
            assert a[-2]==b[-2]==3 and a[-1]==b[-1]==1
            if not (a[4+i] and b[4+i] and a[6+i*4]==1 and b[6+i*4]==2):
                continue
            def stamp(r,offset):
                values=info['F',r,n]
                tick=values[2+i*2+offset]
                delta=(tick-values[0])&MASK
                assert 0<delta<values[1], (r,n,i,values)
                return tick,delta*1e6/values[1]
            target=80000+n%2*500000+i*delay
            _,tx=stamp(src,1)
            raw,header=stamp(dst,0)
            _,end=stamp(dst,1)
            span=rf(sf,16) if i else air
            assert target<header<end and abs(tx-target-span)<5000
            anchors.append(Anchor(n,src,sf,a[2+i],span,plan['version']==4 and not i and n%20==0,
                                  tx,header,end,target,raw))
    return dict(anchors=anchors,periods=periods,pps=pps,report=report,plan=plan)


def fit(samples):
    """PToB-style 12-anchor line. Two reweightings at 500 ns, no residual clipping."""
    rate=step=0.
    for iteration in range(3):
        w=x=y=xx=xy=0.
        for t,v in samples:
            weight=1. if not iteration else .5/max(.5,abs(v-step-t*rate))
            w+=weight
            x+=weight*t
            y+=weight*v
            xx+=weight*t*t
            xy+=weight*t*v
        denom=w*xx-x*x
        if denom<=0:
            raise ValueError('insufficient span')
        rate=(w*xy-x*y)/denom
        step=(y-rate*x)/w
    return step,rate


def predict(data,cal,carrier_only,*,history_size=12):
    """PPS is held out at the receiver. Each subsequent observation releases the last one."""
    history=[]
    errors=[]
    pending=None
    anchors={a.n:a for a in data['anchors'] if a.origin=='H' and (a.carrier or not carrier_only)}
    step=20 if carrier_only else 1
    for sec,edge in enumerate(data['pps']['T']):
        # Score before seeing this second's traffic. Last three reports only.
        if len(history)>=3 and sec-history[-1][0]<62:
            samples=[]
            for when,raw in history:
                dt=((edge-raw)&MASK)/HZ['T']
                if dt>130:
                    continue
                samples.append((-dt,(when-sec+dt)*1e6))
            if len(samples)>=3:
                phase,rate=fit(samples)
                errors.append(abs(phase))
        for n in (sec*2,sec*2+1):
            if n not in anchors:
                continue
            a=anchors[n]
            if history and sec-history[-1][0]>=62:
                history=[]
            if pending and n-pending.n<=3*step:
                b=pending
                when=b.n//2+(b.tx_end-b.air+cal[b.key])*1e-6
                history.append((when,b.raw))
                history=history[-history_size:]
            pending=a
    return summary(errors)


def summary(errors):
    return dict(absolute_us=distribution(errors),
                rms_us=math.sqrt(sum(x*x for x in errors)/len(errors)) if errors else None,
                within_1=sum(x<=1 for x in errors),
                outside_5=sum(x>5 for x in errors))


def middle(values):
    """Center the 5th to 95th percentile range across the two observed timing modes."""
    x=sorted(values)
    k=len(x)//20
    return (x[k]+x[-1-k])/2 if len(x)>=20 else median(x)


def compare(training,holdout):
    if not __debug__:
        raise RuntimeError("Assertions required")
    assert training.resolve()!=holdout.resolve()
    a,b=read(training),read(holdout)
    assert a['plan']['id']!=b['plan']['id']
    assert a['plan']['start']+a['plan']['count']/2<=b['plan']['start']
    results={}
    for edge in ('header','done'):
        groups=defaultdict(list)
        for x in a['anchors']:
            groups[x.key].append(x.lag(edge))
        cal={k:median(v) for k,v in groups.items()}
        rows={}
        for k in sorted(cal):
            eligible=[x for x in b['anchors'] if x.key==k]
            rows[k[0]+str(k[1])]=dict(bias_us=cal[k],trained=len(groups[k]),
                centers=len({x.center for x in eligible}),
                **summary([abs(x.lag(edge)-cal[k]) for x in eligible]))
        # Diagnostic only. Never train on the verification trace. Shrink
        # channel medians using one vote per independently observed profile.
        deviations=defaultdict(list)
        for x in a['anchors']:
            deviations[x.origin,x.center,x.sf].append(x.lag(edge)-cal[x.key])
        biases=defaultdict(list)
        for (role,center,sf),values in deviations.items():
            biases[role,center].append(median(values))
        offsets={k:median(v) for k,v in biases.items() if len(v)>=4}
        corrected=[abs(x.lag(edge)-cal[x.key]-offsets.get((x.origin,x.center),0))
                   for x in b['anchors']]
        results[edge+'_with_center']=dict(**summary(corrected),offsets=len(offsets))
        results[edge]=rows
        if edge=='header':
            # Fixed before the second physical run. Report all variants.
            centered={k:middle(v) for k,v in groups.items()}
            results['centered_bias_us']={r+str(s):v for (r,s),v in centered.items()}
            results['centered_phase']=summary([abs(x.lag(edge)-centered[x.key]) for x in b['anchors']])
            results['centered_carrier']=summary([abs(x.lag(edge)-centered[x.key])
                                                 for x in b['anchors'] if x.carrier])
            results['centered_prediction']={str(length):predict(b,centered,True,history_size=length)
                                            for length in (4,6,8,12)}
            results['centered_dense']=predict(b,centered,False)
            results['prediction_all']=predict(b,cal,False)
            results['prediction_carrier']=predict(b,cal,True)
            results['carrier_phase']=summary([abs(x.lag(edge)-cal[x.key]) for x in b['anchors'] if x.carrier])
        results[edge+'_phase']=summary([abs(x.lag(edge)-cal[x.key]) for x in b['anchors']])
    results['pps_seconds']=len(b['pps']['T'])
    results['oscillator_ppm']={r:distribution([(t-HZ[r])*1e6/HZ[r] for t in periods])
                               for r,periods in b['periods'].items()}
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('training',type=Path)
    parser.add_argument('holdout',type=Path)
    args=parser.parse_args()
    print(json.dumps(compare(args.training,args.holdout),indent=2))
