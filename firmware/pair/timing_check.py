# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Host-side two-way relative timing screen for a prequalified QK5 bench pair."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from carrier import SPREAD, uplink, FIXTURE, TRAIN, calendar, layout

# Previous PPS-witnessed QK5 calibration, fixed before the diagnostic trial.
# Key: SF, data origin, data bytes. Values: forward (tower -> client) and
# reverse RxDone minus TxDone medians in us. BW500, CR 4/6, 16 B return.
# Exclude sparse classes (<30 complete calibration exchanges).
LINK={
    (5,'H',104):(14.253,7.860), (5,'T',104):(8.259,13.882),
    (6,'H',104):(48.274,71.911),
    (7,'H',104):(142.408,135.983), (7,'T',104):(136.390,142.021),
    (8,'H',104):(340.432,340.005), (8,'T',104):(340.447,340.105),
    (8,'T',108):(340.437,340.101),
    (9,'H',104):(756.559,780.118), (9,'T',98):(780.469,792.191),
    (9,'T',104):(780.480,756.175),
    (10,'H',40):(1640.609,1652.148), (10,'T',40):(1652.638,1640.212),
}
LIMIT_US=5
RESERVE_US=2  # Empirical margin after a 1.79 us error on the moved link.
PATH_US=1.25


def ticks(x,y):
    return (x-y+2**31)%2**32-2**31


def estimate(h,t,n,order,hz,rate,pattern='base'):
    """Return signed client lateness and change in half the effective RTT."""
    at,sf,size,a,b,air,_=layout(n,order,pattern)
    i=uplink(n,pattern)
    origin='T' if i else 'H'
    if len(h)!=16 or len(t)!=16 or h[:4]!=[sf,size,a,b] or h[:4]!=t[:4]:
        raise ValueError('schedule mismatch')
    if (t if i else h)[4:8]!=[1,1,1,2] or (h if i else t)[4:8]!=[1,1,2,1]:
        return 'incomplete'
    key=(sf,origin,size)
    if pattern in SPREAD or key not in LINK:
        return 'uncalibrated'
    if not (0<=h[12]<=h[13]<=5 and 0<=ticks(t[11],t[10])<=4):
        return 'trigger'
    # Work relative to the data command. Align each endpoint to its own
    # programmed TX slot. The Nordic uses the actual compare fork capture.
    gap=air+30000
    def tower(raw):
        return i*gap+ticks(raw,h[10])*1e6/hz
    def client(raw):
        return (1-i)*gap+ticks(raw,t[11])*1e6/rate
    # One leg is data and the other its returning receipt. Orient by tower.
    f=client(t[8+i])-tower(h[8+i])-LINK[key][0]
    r=tower(h[9-i])-client(t[9-i])-LINK[key][1]
    return (r-f)/2,(r+f)/2


def window(beat,rows,order,pattern='base'):
    """One ten-second decision. No past window can renew a missing result."""
    report=dict(beat=beat,status='RECHECK',skipped={},samples=[])
    c=rows.get(('H','C',beat))
    if not c or len(c)!=11 or c[0]!=1 or abs(c[4]-80000000)>40000:
        return dict(report,reason='tower reference')
    moments=[]
    pairs=[]
    for n in range(beat*30+1,beat*30+30):
        h=rows.get(('H','L',n))
        t=rows.get(('T','L',n))
        if h is None or t is None or len(t)!=16 or len(h)!=16:
            return dict(report,reason='missing log')
        at,_,_,_,_,air,_=layout(n,order,pattern)
        if t[6 if uplink(n,pattern) else 7]==1:
            moments.append((at+(0 if uplink(n,pattern) else air+30000),t[10]))
        pairs.append((n,h,t))
    if len(moments)<5 or moments[-1][0]-moments[0][0]<7000000:
        return dict(report,reason='insufficient TX span')
    # Fit rate only over the unchanged clock mapping of this beat.
    dt=moments[-1][0]-moments[0][0]
    rate=ticks(moments[-1][1],moments[0][1])*1e6/dt
    if abs(rate-16000000)>800:
        return dict(report,reason='client rate')
    skipped=Counter()
    for n,h,t in pairs:
        v=estimate(h,t,n,order,c[4],rate,pattern)
        if isinstance(v,str):
            skipped[v]+=1
        else:
            err,path=v
            report['samples'].append([n,round(err,6),round(path,6)])
    report['skipped']=dict(skipped)
    live=report['samples']
    if len(live)<5 or live[-1][0]-live[0][0]<21:
        return dict(report,reason='insufficient pairs')
    offsets=[v[1] for v in live]
    peak=max(map(abs,offsets))
    report.update(median_us=median(offsets),peak_us=peak,
                  path_peak_us=max(abs(v[2]) for v in live))
    if skipped['trigger'] or report['path_peak_us']>PATH_US:
        return dict(report,reason='trigger or path')
    return _screen(report,RESERVE_US)


def _screen(report,reserve):
    """Classify an evidence-complete window. Recheck even at the upper boundary."""
    peak=report['peak_us']
    if peak+reserve<=LIMIT_US:
        return dict(report,status='PASS')
    if peak-reserve>LIMIT_US:
        return dict(report,status='FAIL',reason='offset')
    return dict(report,reason='near limit')


class TimingCheck:
    """Score each beat when both boards finish it. Never use host or client PPS time."""
    def __init__(self,fixture):
        if not __debug__ or fixture!=FIXTURE:
            raise ValueError('require assertions and explicit calibrated fixture')
        self.plan=None
        self.records={}
        self.armed=set()
        self.ends=set()
        self.windows=[]
        self.last={'T':0,'H':0}

    def feed(self,r,m):
        if r=='plan':
            if self.plan is not None or m['version']!=5 or m['start']%10:
                raise ValueError('wrong or duplicate plan')
            if m.get('timing_fixture',FIXTURE) not in (None,FIXTURE):
                raise ValueError('capture uses a different calibration')
            calendar(m['beats'],m['order'],m.get('pattern','base'))
            self.plan=m
            return
        if r not in self.last:
            raise ValueError('unknown board')
        if m=='ARMED':
            if self.plan is None or r in self.armed:
                raise ValueError('arming context')
            self.armed.add(r)
            return
        if m.startswith('END '):
            if (r not in self.armed or r in self.ends or
                    m!=f"END {self.plan['id']} {self.plan['beats']*29} OK"):
                raise ValueError('incomplete run')
            self.ends.add(r)
            self.last[r]=30*(TRAIN+self.plan['beats'])
        elif m.startswith('L ') or (r=='H' and m.startswith('C ')):
            tag,token,num,*fields=m.split()
            n=int(num)
            pos=n if tag=='L' else 30*n
            if (r not in self.armed or r in self.ends or token!=self.plan['id']
                    or not 0<=pos<30*(TRAIN+self.plan['beats'])
                    or (tag=='L' and (pos<30*TRAIN or not pos%30))
                    or pos<self.last[r]):
                raise ValueError('unbound, duplicate or out-of-order event')
            self.last[r]=pos+1
            if pos>=30*TRAIN:
                self.records[r,tag,n]=list(map(int,fields))
        else:
            return
        while min(self.last.values())>=30*(TRAIN+len(self.windows)+1):
            b=TRAIN+len(self.windows)
            result=window(b,self.records,self.plan['order'],self.plan.get('pattern','base'))
            self.windows.append(result)
            self.records={k:v for k,v in self.records.items()
                          if (k[2] if k[1]=='C' else k[2]//30)>b}
            yield result

    def result(self):
        if self.ends!={'H','T'} or len(self.windows)!=self.plan['beats']:
            raise ValueError('missing end')
        counts=Counter(w['status'] for w in self.windows)
        return dict(id=self.plan['id'],fixture=FIXTURE,reserve_us=RESERVE_US,
                    decisions=dict(counts),windows=self.windows)


def diagnose(lines,fixture):
    monitor=TimingCheck(fixture)
    for line in lines:
        _,role,msg=json.loads(line)
        for _ in monitor.feed(role,msg):
            pass
    return monitor.result()


def verify_recording(result,recorded):
    """Check archived decisions under their original rule without relaxing today's screen."""
    if not isinstance(recorded,dict):
        raise ValueError('invalid timing recording')
    expected=result
    if 'reserve_us' not in recorded:
        # Original 1 us recordings did not encode the margin. Reproduce only
        # their decision fields. Preserve every sample and missing-data veto.
        old=[]
        for window in result['windows']:
            if window.get('reason') in (None,'offset','near limit'):
                fields={k:v for k,v in window.items() if k!='reason'}
                window=_screen(dict(fields,status='RECHECK'),1)
            old.append(window)
        expected=dict(result,windows=old,decisions=dict(Counter(w['status'] for w in old)))
        del expected['reserve_us']
    if recorded!=expected:
        raise ValueError('radio-only replay disagrees with recorded diagnostic')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture',type=Path)
    cli.add_argument('--fixture',choices=[FIXTURE],required=True)
    opts=cli.parse_args()
    with opts.capture.open() as trace:
        result=diagnose(trace,opts.fixture)
    print(json.dumps(result,indent=2))
    if set(result['decisions'])!={'PASS'}:raise SystemExit(1)
