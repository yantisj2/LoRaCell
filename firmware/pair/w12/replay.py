#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Replay authenticated bench transcripts. No serial access or visit keys."""
from pathlib import Path
from statistics import median
import argparse
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from carrier import layout


def require(ok,why):
    if not ok:
        raise ValueError(why)


def elapsed(x,y):
    return (x-y+2**31)%2**32-2**31


def tower_rows(entries,token):
    """A newer tower adds one display heartbeat before END. It is never RF evidence."""
    rows=entries[2:-1]
    if rows and rows[-1][2].startswith('U '):
        _,owner,line=rows.pop()
        tag,run,writes,errors,worker=line.split()
        require(owner=='H' and tag=='U' and run==token and worker in ('0','1') and
                all(n.isascii() and n.isdecimal() and int(n)<2**32 for n in (writes,errors)),
                'display row')
    return rows


def replay(folder,unit):
    """Keep missing pilots/returns visible. Only compare matched radio edges."""
    status=json.loads((folder/'visit.json').read_bytes())
    entries=[json.loads(x) for x in (folder/'tower.jsonl').read_text().splitlines()]
    _,kind,p=entries[0]
    token=p['id']
    require(kind=='plan' and p['beats']==2 and p['pattern']=='base' and
            p['field_bytes']==16 and p['client_dbm']==-9 and
            sorted(p['order'])==list(range(32)), 'unexpected plan')
    require(entries[1][2]=='ARMED' and entries[-1][2]==f'END {token} 58 OK','unfinished tower')
    h={}
    for _,owner,line in tower_rows(entries,token):
        what,run,turn,*raw=line.split()
        key=(what,int(turn))
        require(owner=='H' and run==token and what in ('C','L','R') and key not in h,'tower row')
        h[key]=list(map(int,raw))
    mode=status['mode']
    require(mode in (0,1,2) and unit in status['boots'],'role')
    invited=([],[126],[124,126,130,148])[mode] if unit==status['active'] else []
    require([n for n in range(90,150) if n%30 and h['L',n][4:6]==[1,1]]==status['confirmed']
            and set(status['confirmed'])<=set(([],[126],[124,126,130,148])[mode]),'unexpected return')
    rows=[s.split() for s in (folder/(unit+'.txt')).read_text().splitlines()]
    # A tower can hear a reply even when local capture fails. Require a
    # terminal status, then keep those cases out of the timing population.
    require(rows and all(len(a)>=2 and a[0]=='W12' for a in rows),'receiver rows')
    ended=[a for a in rows if a[1] in ('COMPLETE','REFUSED')]
    require(ended==[rows[-1]],'unfinished receiver')
    complete=ended[0]==['W12','COMPLETE']
    require(complete or (ended[0][1]=='REFUSED' and len(ended[0])==3),'invalid terminal status')
    fit=update=None
    pilots=0
    captures=[]
    turns=[]
    edge=None
    for a in rows:
        if a[1]=='EDGE':
            require(fit is not None and invited and edge is None,'unexpected command')
            goal,lo,hi=map(int,a[2:])
            require(0<=elapsed(lo,goal)<=elapsed(hi,goal)<8000,'edge bracket')
            edge=dict(goal=goal,lo=lo,hi=hi)
            continue
        if a[1] not in ('RX','UPDATE','FIT','RTT'):
            continue
        require(a[0]=='W12' and a[2]==token,'crossed sessions')
        if a[1]=='RX':
            b,ch,tick,lag,used=map(int,a[3:])
            require(not fit and b==pilots and b<5 and ch==p['order'][b] and
                    h['C',b][0]==1 and lag==(h['C',b-1][5] if b else 0) and
                    used==max(0,b-1) and 0<=tick<2**32,'unmatched pilot')
            captures.append(tick)
            pilots+=1
        elif a[1]=='UPDATE':
            require(pilots==5 and not fit and not update and len(a)==7,'unexpected pilot update')
            error,base,applied,accepted=map(int,a[3:])
            require(accepted in (0,1),'invalid update status')
            if accepted:
                step=(abs(error)+10)//20
                require(abs(error)<=5000 and abs(base)<=50000 and abs(applied)<=50000 and
                        applied==base-(step if error>=0 else -step),'incorrect oscillator update')
            # Keep blocked sessions in the acquisition counts. A missing
            # fit can reflect a rejected input before a prediction existed.
            update=dict(accepted=bool(accepted),innovation_ns=error,base_ppb=base,
                        applied_ppb=applied if accepted else None)
        elif a[1]=='FIT':
            require(pilots==5 and fit is None and a[6]==('INVITED' if invited else 'RX_ONLY'),'fit')
            rate=int(a[7])
            if update is not None:
                require(update['accepted'] and update['innovation_ns']==int(a[3]) and
                        update['applied_ppb']==rate,'fit does not match pilot update')
            require(abs(rate)<=50000 and abs(int(a[8]))<=3000,'rate or phase')
            # The last two equal-PHY pilots are exactly one beat apart
            # apart from measured sender lag. This raw-rate reference
            # neither enters the fit nor changes the receiver schedule.
            period=10000000+(h['C',4][5]-h['C',3][5])/1000
            raw=elapsed(captures[4],captures[3])/80-period
            require(abs(raw)<=1000,'invalid pilot interval')
            fit=dict(rate_ppb=rate,phase_ns=int(a[8]),uncompensated_us=raw,
                     holdout_us=(int(a[3])+210000-h['C',4][5])/1000)
        else:
            require(fit is not None,'untrained reply')
            n,sf,rx,tx,rx_ns,tx_ns,lead=map(int,a[3:])
            require(len(turns)<len(invited) and n==invited[len(turns)] and
                    lead==status['lead'] and 0<=lead<=80000,'unexpected turn')
            at,phy,size,down,up,air,ack=layout(n,p['order'])
            t=h['L',n]
            hz=h['C',4][4]
            require(len(t)==16 and t[:4]==[phy,size,down,up] and sf==phy and
                    abs(hz-80000000)<40000,'profile')
            w_delay=elapsed(tx,rx)/80*(1+rate/1e9)
            require(25000<w_delay<55000 and abs((tx_ns-rx_ns)/1000-w_delay)<.15,'turnaround')
            item=dict(n=n,sf=sf,confirmed=n in status['confirmed'],lead_us=lead/80,
                      tx_done_error_us=tx_ns/1000-(at+air+30000+ack))
            if edge is not None:
                item.update(open_us=elapsed(edge['lo'],edge['goal'])/80,
                            close_us=elapsed(edge['hi'],edge['goal'])/80,
                            radio_us=elapsed(tx,edge['hi'])/80*(1+rate/1e9)-ack)
                edge=None
            turns.append(item)
            if not item['confirmed']:
                continue
            require(t[4:8]==[1,1,1,2] and ('R',n) in h,'missing tower events')
            fwd=rx_ns/1000-(at+elapsed(t[8],t[10])*1e6/hz)
            rev=at+elapsed(t[9],t[10])*1e6/hz-tx_ns/1000
            item.update(effective_rtt_us=fwd+rev,apparent_phase_us=(fwd-rev)/2,
                        tower_rx_error_us=rev+item['tx_done_error_us'],rssi_dbm=h['R',n][0]/2)
    require(edge is None,'edge without TxDone')
    require(not update or update['accepted']==bool(fit),'inconsistent pilot update')
    require(not complete or (fit and len(turns)==len(invited)),'incomplete timing evidence')
    matched=[t['n'] for t in turns if t['confirmed']]
    confirmed=status['confirmed'] if invited else []
    return dict(unit=unit,id=token,start=p['start'],image=status['sha'],pilots=pilots,
                complete=complete,matched=len(matched),
                unmatched=[n for n in confirmed if n not in matched],
                update=update,fit=fit,invited=len(invited),confirmed=len(confirmed),
                turns=turns)


def centered(train,tests):
    """Prior board/SF medians. A diagnostic residual carries no TX authority."""
    ids={r['id'] for r in train}
    require(len(ids)==len(train) and len({r['id'] for r in tests})==len(tests),'duplicate visit')
    require(not ids.intersection(r['id'] for r in tests),'calibration/test overlap')
    require(max(r['start'] for r in train)<min(r['start'] for r in tests),'time order')
    def key(r,t):
        return r['unit'],r['image'],t['sf']
    groups={}
    reverse={}
    for r in train:
        for t in r['turns']:
            if t['confirmed']:
                groups.setdefault(key(r,t),[]).append(t['apparent_phase_us'])
                # Remove the training visit's actual command error before
                # estimating the profile-dependent receive delay.
                reverse.setdefault(key(r,t),[]).append(t['tower_rx_error_us']-t['tx_done_error_us'])
    for r in tests:
        for t in r['turns']:
            cohort=groups.get(key(r,t),[])
            if cohort and t['confirmed']:
                error=t['apparent_phase_us']-median(cohort)
                arrival=t['tower_rx_error_us']-median(reverse[key(r,t)])
                t.update(calibration_count=len(cohort),centered_us=error,arrival_residual_us=arrival,
                         screen='outside' if abs(error)>5 else 'recheck' if abs(error)>3 else 'clear')
    return tests


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('unit')
    cli.add_argument('visits',nargs='+',type=Path)
    cli.add_argument('--calibrate',action='append',type=Path,default=[])
    a=cli.parse_args()
    require(Path(a.unit).name==a.unit,'invalid receiver name')
    samples=[replay(d,a.unit) for d in a.visits]
    training=[replay(d,a.unit) for d in a.calibrate]
    require(len({r['id'] for r in samples+training})==len(samples+training),'duplicate visit')
    print(json.dumps(centered(training,samples) if training else samples,indent=2))
