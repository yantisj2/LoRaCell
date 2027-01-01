# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""QK5 bench calendar, USB owner adapter and independent two-ended scoring."""
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
import secrets
import time

from capture import build_command, read_lines
from score import distribution, rf

# Default only for this bench pair, RF chain and Done timestamp calibration.
FIXTURE='htv4-t096-done-v1'
TRAIN=3
LIMIT=60
SFS=(0,8,10,9,7,10,5,8,10,9,7,10,8,9,10,7,6,10,9,8,10,7,9,10,8,5,10,9,7,10)
SECOND=1000000


# Range / mixed / short from loracell_active.SPREAD. Diagnostic PHY
# trials use fixed slot classes, without the model's adaptive scheduling.
SPREAD={'sr':(8,7,5),'mr':(9,8,7),'lr':(10,9,8)}
FIVE=('five','five3',*SPREAD)
PATTERNS=('base','swap','alternate',*FIVE)


def report_type(pattern):
    return {'five3':19,'sr':20,'mr':21,'lr':22}.get(pattern,17)


def uplink(n,pattern='base'):
    # Keep SF, size and center tied to the RF position. Only exchange roles.
    reverse=(pattern in FIVE and n%30 in (22,27)) or (pattern=='five3' and n%30 in (3,18))
    return bool(n%2) != reverse


def swapped(beat,pattern):
    if pattern not in PATTERNS:
        raise ValueError('Unknown field calendar')
    return pattern=='swap' or (pattern=='alternate' and (beat-TRAIN)%2==1)


def layout(n,order,pattern='base'):
    beat,i=divmod(n,30)
    b=beat%18
    index=16-i if i in (7,9) and swapped(beat,pattern) else i
    sf=SFS[index] if i else 7 if b%9 else 8
    size=40 if sf==10 else 104
    if not i:
        size=108 if not b else 76
    elif i==1:
        size=106 if b==9 else 108
    elif i==3:
        size=44 if not b else 75 if b==9 else 98
    if pattern in SPREAD and i:
        if i==1 or i%15 in (7,12):
            sf=8
        else:
            sf=SPREAD[pattern][2-i%3]
            size=40 if i%3 else 64
    start=n//3*SECOND+(80000,376000,680000)[i%3]
    return (start,sf,size,order[(i+beat)%32],order[(i+beat+16)%32],
            rf(sf,size,7 if not i and not b else 6),rf(sf,16))


def calendar(beats,order,pattern='base'):
    if not __debug__ or not 1<=beats<=LIMIT or sorted(order)!=list(range(32)):
        raise ValueError('bad plan')
    slots=[]
    for n in range((beats+TRAIN)*30):
        if n<TRAIN*30 and n%30:
            continue
        t,sf,size,a,b,air,ack=layout(n,order,pattern)
        role='T' if uplink(n,pattern) else 'H'
        slots.append((t,role,a,air,n,0))
        if n%30:
            slots.append((t+air+30000,'H' if role=='T' else 'T',b,ack,n,1))
    return slots


def audit(slots):
    # Bound occupancy in every sliding 10 s interval separately per transmitter.
    prev=-1000000
    busy=Counter()
    visits=defaultdict(list)
    for t,role,ch,air,n,k in slots:
        assert t-prev>=30000 and air<185000
        prev=t+air
        visits[role,ch].append((t,t+air))
        busy[t//10000000]+=air
    def maximum(ranges):
        best=0
        for a,b in ranges:
            for start in (a,b-10000000):
                best=max(best,sum(max(0,min(y,start+10000000)-max(x,start)) for x,y in ranges))
        return best
    worst=max(maximum(v) for v in visits.values())
    if worst>400000 or max(busy.values())>5000000:
        raise ValueError('excessive scheduled occupancy')
    return dict(max_center_10s_us=worst,max_beat_us=max(busy.values()),
                centers={r:len({c for x,c in visits if x==r}) for r in 'TH'})


def tower_edge(history, report, received):
    """Estimate a coarse USB arming window, never an RF deadline.

    Require three consecutive PPS counts with consistent host phase and
    valid tower UTC. USB latency biases these estimates late, so take the
    earliest phase of the three. The tower enforces its own PPS window.
    """
    _,_,_,fix,utc,age,_,_,sats,edges,*_=report.split()
    est=received-int(age)/1e6
    second=round(est)
    phase=est-second
    if (fix!='1' or int(sats)<1 or not 0<=int(age)<1000000 or abs(phase)>=.375
            or (second-int(utc))%86400>1):
        history.clear()
        return None
    if history and (second!=history[-1][0]+1 or int(edges)!=history[-1][1]+1):
        history.clear()
    history.append((second,int(edges),phase))
    history[:]=history[-3:]
    phases=[x[2] for x in history]
    if len(history)==3 and max(phases)-min(phases)<.025:
        return second+min(phases)
    return None


def arm(ports,path,beats,*,client_mode=6,timing_fixture=FIXTURE,watch=False,observe=None):
    """Run the calibrated HTV4/T096 bench. Only the tower is armed on PPS.

    A different path or radio needs its own validation. Set timing_fixture=None
    to collect without making a calibrated timing decision. Mode 5 disables
    holdover for original firmware and strict loss-control experiments.
    """
    if watch and (client_mode!=6 or beats not in (2,7)):
        raise ValueError('QK9 requires a snapshot or six-report watch')
    if client_mode not in (5,6,7,8):
        raise ValueError("Unknown client policy")
    assert __debug__ and set(ports)=={'H','T'}
    monitor=None
    if timing_fixture is not None:
        from timing_check import TimingCheck
        monitor=TimingCheck(timing_fixture)
        if path.with_suffix('.timing.json').exists():
            raise FileExistsError('timing output exists')
    buffers={r:bytearray() for r in ports}
    with path.open('x') as f:
        def log(role,msg):
            f.write(json.dumps([time.time_ns(),role,msg])+'\n')
            f.flush()
            if observe and role=='H' and msg.startswith('D '):
                observe(msg)
            if monitor and (role=='plan' or msg=='ARMED' or msg.startswith(('L ','END '))
                            or (role=='H' and msg.startswith('C '))):
                for w in monitor.feed(role,msg):
                    print('Timing',w['beat'],w['status'],len(w['samples']),
                          w.get('peak_us'),w.get('reason',''),flush=True)
        def receive():
            for role,p in ports.items():
                for msg in read_lines(p,buffers[role]):
                    log(role,msg)
                    if any(x in msg.lower() for x in ('panic','guru meditation','fatal','assert failed')):
                        raise RuntimeError(msg)
                    yield role,msg
        for p in ports.values():
            p.timeout=.009
            p.reset_input_buffer()
        stop=time.monotonic()+40
        seen=set()
        edge=None
        history=[]
        while time.monotonic()<stop:
            for role,msg in receive():
                if msg.startswith(f'QK1 {role} IDLE '):
                    seen.add(role)
                    if role=='H':
                        edge=tower_edge(history,msg,time.time())
            # Keep the Nordic's first unsynchronized RX window short. The
            # tower needs at least three seconds after its own arming edge.
            if (len(seen)==2 and edge and 0<=time.time()-edge<1.1
                    and 7<=(-round(edge))%10<=9):
                break
        else:
            raise RuntimeError('tower lock or idle ports unavailable')
        start=round(edge)+(-round(edge))%10
        token=secrets.randbelow(2**32-1)+1
        cmd,order=build_command(start%86400,'D',beats,token,secrets.token_bytes(32),version=5)
        local=f'QK{client_mode}'.encode()+cmd[3:]
        if watch:
            cmd=local=b'QK9'+cmd[3:]
        budget=audit(calendar(beats,order))
        log('plan',dict(start=start,beats=beats,version=5,id=f'{token:08x}',order=list(order),
                        client_mode=client_mode,timing_fixture=timing_fixture,watch=watch,**budget))
        done=set()
        armed=set()
        try:
            if ports['T'].write(local)!=len(local):
                raise IOError('client arm failed')
            until=time.time()+2
            while time.time()<until and 'T' not in armed:
                for role,msg in receive():
                    if msg=='ARMED':armed.add(role)
                    if msg=='REFUSED' or msg.startswith('END '):raise RuntimeError(msg)
            if armed!={'T'}:raise RuntimeError('client listener did not start')
            target=edge+.875
            while target<time.time()+.05:target+=1
            while time.time()<target:time.sleep(.001)
            if time.time()-target>.015 or ports['H'].write(cmd)!=len(cmd):raise IOError('tower arm failed')
            while time.time()<start+10*(beats+TRAIN)+5:
                for role,msg in receive():
                    if msg=='ARMED':armed.add(role)
                    if msg=='REFUSED':raise RuntimeError(role+' refused')
                    if msg.startswith('END '):
                        if msg!=f'END {token:08x} {beats*29} OK':raise RuntimeError(role+' '+msg)
                        done.add(role)
                    if role=='T' and msg.startswith('P ') and int(msg.split()[2])%30==0:
                        print(msg,flush=True)
                if len(done)==2:
                    if monitor:
                        with path.with_suffix('.timing.json').open('x') as output:
                            json.dump(monitor.result(),output,indent=2)
                    return
                if time.time()>start-2 and len(armed)!=2:raise RuntimeError('tower not armed')
            raise TimeoutError('missing END')
        finally:
            if len(done)!=2:
                for p in ports.values():
                    try:p.write(b'!\n')
                    except OSError:pass
            os.fsync(f.fileno())


def summarize(ns):
    values=sorted(abs(x)/1000 for x in ns)
    return dict(abs_us=distribution(values),within_1=sum(v<=1 for v in values),
                outside_5=sum(v>5 for v in values),
                rms_us=math.sqrt(sum(x*x for x in values)/len(values)) if values else None)


def replay_clock(events,beats,client_mode=5,pattern='base'):
    """Repeat the causal fit from received reports alone, using the Python model.

    Compare with the client's phase reports and deadlines. No PPS supplies a
    training point. Each tenth PPS is scored before its new carrier arrives.
    """
    from phase import fit
    anchors=[]
    seen=set()
    phases=[]
    commands=[]
    held=[]
    held_beats=[]
    permit=False
    for b in range(TRAIN+beats):
        c=events['T','C',b]
        if c[0]:
            # A valid carrier may release up to three earlier captures once.
            for i in range(max(0,b-3),b):
                old=events['T','C',i]
                if not old[0] or i in seen:
                    continue
                path=6328037 if i%9 else 12726105
                reference=i*10**10+80000000+path+c[4+b-i]
                anchors.append((old[1],reference))
                seen.add(i)
            anchors=anchors[-4:]
            assert c[8]==len(anchors)
        # A single loss consumes the permission. An observed packet with
        # conflicting contents cannot be treated as an absent carrier.
        carry=client_mode!=5 and not c[0] and permit and c[12] in (0,512,66)
        permit=False
        armed=bool(c[0] and len(anchors)>=3) or carry
        assert c[9]==(b+1 if armed else 0)
        if len(anchors)<3:
            continue
        base,ns=anchors[-1]
        samples=[]
        for tick,ref in anchors:
            gap=((base-tick)&0xffffffff)/16e6
            samples.append((-gap,(ref-ns)/1000+gap*1e6))
        step,rate=fit(samples)
        def difference(tick,want_ns):
            dt=((tick-base)&0xffffffff)/16e6
            return (ns-want_ns)+step*1000+dt*(1e9+rate*1000)
        if c[0] and [ref//10**10 for _,ref in anchors]==list(range(b-4,b)):
            path=6328037 if b%9 else 12726105
            prior=difference(c[1],b*10**10+80000000+path+209600)
            permit=abs(math.floor(prior+.5))<=2500
        for sec in range(b*10+1,b*10+11):
            raw,valid,error=events['T','P',sec]
            if valid:
                phases.append(abs(difference(raw,sec*10**9)-error))
        for n in range(b*30+1,b*30+30):
            row=events['T','L',n]
            sent=row[4] if uplink(n,pattern) else row[5]
            if not armed:
                assert not sent
            if sent:
                start,sf,size,_,_,air,_=layout(n,range(32),pattern)
                command=start if uplink(n,pattern) else start+air+30000
                commands.append(abs(difference(row[10],command*1000)))
        # Offline only. Withhold the NEXT carrier in isolation, even if it
        # actually arrived. Use no information from the next ten seconds
        # except reference ticks at scoring time. No delivery credit.
        if armed and c[0] and b+1<TRAIN+beats:
            held_beats.append(b+1)
            for sec in range(b*10+11,b*10+21):
                raw,valid,_=events['T','P',sec]
                if valid:
                    held.append(difference(raw,sec*10**9))
    return dict(pps_difference_ns=distribution(phases),target_residual_ns=distribution(commands),
                offline_one_miss=dict(beats=len(held_beats),unscored=len(held_beats)*10-len(held),
                                      **summarize(held)))


def score(path):
    """Reconcile two boards, including missing/blocked replies, with external PPS scoring."""
    rows=[json.loads(line)[1:] for line in path.read_text().splitlines()]
    plan,=[m for r,m in rows if r=='plan']
    beats=plan['beats']
    pattern=plan.get('pattern','base')
    order=plan['order']
    client_mode=plan.get('client_mode',5)
    assert client_mode in (5,6,7,8)
    slots=calendar(beats,order,pattern)
    assert plan['version']==5 and plan['start']%10==0
    limit=audit(slots)
    stop=(TRAIN+beats)*10
    events={}
    ready=set()
    ends={}
    for r,m in rows:
        if r=='plan':continue
        assert r in 'HT' and len(r)==1
        if m=='ARMED':
            assert r not in ready
            ready.add(r)
        if m.startswith('END '):
            assert r not in ends
            ends[r]=m
        if m[:2] not in ('P ','C ','L '):continue
        kind,token,seq,*data=m.split()
        key=(r,kind,int(seq))
        assert r in ready and r not in ends and token==plan['id'] and key not in events
        events[key]=tuple(map(int,data))
    expected={('T','P',i) for i in range(1,stop+1)}
    expected.update((r,'C',b) for b in range(stop//10) for r in 'TH')
    expected.update((r,'L',n) for n in range(90,stop*3) if n%30 for r in 'TH')
    assert set(events)<=expected
    missing=expected-set(events)
    ended=len(ends)==2 and all(x==f"END {plan['id']} {beats*29} OK" for x in ends.values())
    pulses={}
    errors=[]
    bad_pps=[]
    for sec in range(1,stop+1):
        if ('T','P',sec) not in events:continue
        raw,valid,err=events['T','P',sec]
        pulses[sec]=raw
        if sec>30:
            if valid and sec-1 in pulses and 15992000<=((raw-pulses[sec-1])&0xffffffff)<=16008000:
                errors.append(err)
            else:
                bad_pps.append(sec)
    charged=Counter()
    pilots=0
    muted=[]
    coast=[]
    injected=[]
    hold_tx=[]
    hold_counts=Counter()
    lost_carriers=[]
    paused=0
    phase=[]
    encodings={}
    for beat in range(stop//10):
        h=events.get(('H','C',beat))
        t=events.get(('T','C',beat))
        _,sf,length,_,_,air,_=layout(beat*30,order)
        # Separate all three PHY formats even when SF or payload size
        # alone matches. Keep acquisition and missing pilots in the plan.
        cr=7 if beat%18==0 else 6
        key=f'SF{sf}_BW500_CR4{cr}_{length}B'
        group=encodings.setdefault(key,dict(air_us=air,planned=0,received=0,
                                            lag=[],header=[],body=[],done=[]))
        group['planned']+=1
        if h:
            group['lag'].append(h[5]/1000)
            assert h[0]==1 and 79960000<=h[4]<=80040000
            assert ((((h[2]-h[3])&0xffffffff)*1000000000+h[4]//2)//h[4])-(80000+air)*1000==h[5]
            if beat>=TRAIN:charged['H']+=air
        if t:
            assert len(t)==(11 if client_mode==5 else 14)
            if client_mode!=5:
                assert t[11]==client_mode
                skip=(client_mode==7 and beat%7==5) or (client_mode==8 and beat in (5,6))
                assert t[13]==int(skip)
                if skip:
                    assert t[:3]==(0,0,0) and not t[12]
                    injected.append(beat)
            if not t[0]:
                lost_carriers.append(beat)
                if t[9]:coast.append(beat)
        if t and beat>=TRAIN and not t[9]:muted.append(beat)
        if not t or not h or not t[0]:continue
        pilots+=1
        group['received']+=1
        if beat>=TRAIN and not t[9]:paused+=1
        for k in range(1,min(beat,3)+1):
            prior=events.get(('H','C',beat-k))
            if prior:assert t[4+k]==prior[5]
        if beat and beat*10 in pulses and beat*10+1 in pulses:
            a=pulses[beat*10]
            width=(pulses[beat*10+1]-a)&0xffffffff
            if 15992000<=width<=16008000:
                measured=((t[1]-a)&0xffffffff)*1e9/width
                phase.append(measured-80000000-h[5]-(6328037 if sf==7 else 12726105))
                group['header'].append(phase[-1]/1000)
                group['body'].append(((t[2]-t[1])&0xffffffff)*1e6/width)
                # RxDone minus HTV4 TxDone, relative to each local PPS.
                # This includes radio-specific latency and path delay.
                done=((t[2]-a)&0xffffffff)*1e6/width
                group['done'].append(done-80000-h[5]/1000-air)
    for group in encodings.values():
        group['tx_lag_us']=distribution(group.pop('lag'))
        group['header_residual_us']=distribution(group.pop('header'))
        group['header_to_done_us']=distribution(group.pop('body'))
        group['rx_minus_tx_done_us']=distribution(group.pop('done'))
    counts=Counter()
    by_sf=defaultdict(Counter)
    by_origin=defaultdict(Counter)
    launch=[]
    guards=[]
    commands=0
    tower_close=[]
    tower_exceptions=[]
    compare_by_sf=defaultdict(list)
    timeouts=[]
    failures=[]
    channels=set()
    missing_data=[]
    missing_receipt=[]
    unsent=[]
    for n in range(90,stop*3):
        if n%30==0:continue
        at,sf,size,a,b,air,ack=layout(n,order,pattern)
        origin='H' if not uplink(n,pattern) else 'T'
        dest='T' if origin=='H' else 'H'
        tx=events.get((origin,'L',n))
        rx=events.get((dest,'L',n))
        for row in (tx,rx):
            if row:
                assert len(row)==16 and row[:4]==(sf,size,a,b)
                assert row[4] in (0,1) and row[5] in (0,1)
        data_tx=bool(tx and tx[4] and tx[6]==1)
        delivered=bool(data_tx and rx and rx[4] and rx[6]==2)
        return_tx=bool(rx and rx[5] and rx[7]==1)
        received=bool(delivered and return_tx and tx[5] and tx[7]==2)
        if tx and rx:assert not return_tx or delivered
        if not data_tx:unsent.append(n)
        if n//30 in muted and tx and rx:
            assert not delivered and not return_tx and (origin=='H' or not data_tx)
        if not delivered:missing_data.append(n)
        elif not received:missing_receipt.append(n)
        if data_tx:
            charged[origin]+=air
            channels.add(a)
        if return_tx:
            charged[dest]+=ack
            channels.add(b)
            # Both captures come from the responder. Measure time left
            # after RxDone until its scheduled return command. No RF inference.
            tick_rate=None
            if dest=='T':
                second=at//SECOND
                if second in pulses and second+1 in pulses:
                    width=(pulses[second+1]-pulses[second])&0xffffffff
                    if 15992000<=width<=16008000:tick_rate=width
            elif ('H','C',n//30) in events:
                tick_rate=events['H','C',n//30][4]
            if tick_rate:
                guards.append(((rx[10]-rx[8])&0xffffffff)*1e6/tick_rate)
        if tx and rx and data_tx and not delivered and n//30 not in muted:
            failures.append([n,'data',rx[6]])
        if tx and rx and return_tx and not received:
            failures.append([n,'receipt',tx[7]])
        tables=[counts,by_sf[sf],by_origin[origin]]
        if n//30 in coast:tables.append(hold_counts)
        for table in tables:
            table.update(planned=1,data_tx=int(data_tx),delivered=int(delivered),
                         receipt_tx=int(return_tx),confirmed=int(received))
        # Independent interval interpolation of the hardware compare fork.
        # Neither measurement enters the on-board fit or its command deadline.
        if (origin=='H' and data_tx) or (dest=='H' and return_tx):
            before,after=(tx if origin=='H' else rx)[12:14]
            assert 0<=before<=after
            tower_close.append(after)
            if after>5:tower_exceptions.append([n,before,after])
        if (origin=='T' and data_tx) or (dest=='T' and return_tx):
            commands+=1
            row=tx if origin=='T' else rx
            due=at+(air+30000 if dest=='T' else 0)
            sec,us=divmod(due,SECOND)
            target,fired=row[10:12]
            assert ((fired-target)&0xffffffff)<=4
            if sec in pulses and sec+1 in pulses:
                width=(pulses[sec+1]-pulses[sec])&0xffffffff
                if 15992000<=width<=16008000:
                    elapsed=(fired-pulses[sec])&0xffffffff
                    error=elapsed*1e9/width-us*1000
                    launch.append(error)
                    if n//30 in coast:hold_tx.append(error)
                    compare_by_sf[sf].append(error)
                    if abs(error)>5000:timeouts.append(n)
    planned=sum(a[3] for a in slots if a[4]>=90)
    tx_total=sum(charged.values())
    observed=[events['T','P',s][2] for b in muted for s in range(10*b+1,10*b+11)
              if ('T','P',s) in events and events['T','P',s][1] and s not in bad_pps]
    blocked=29*len(muted)
    coast_pps=[events['T','P',s][2] for b in coast for s in range(10*b+1,10*b+11)
               if ('T','P',s) in events and events['T','P',s][1] and s not in bad_pps]
    replay=replay_clock(events,beats,client_mode,pattern) if not missing else None
    if replay:
        for key,count,tolerance in [('pps_difference_ns',len(errors),.501),
                                    ('target_residual_ns',commands,64.501)]:
            stats=replay[key]
            assert (not count and stats is None) or (stats and stats['n']==count and stats['max']<=tolerance)
    return dict(complete=ended and not missing,ends=ends,missing_rows=len(missing),replay=replay,
                seconds=beats*10,calendar=limit,scheduled_rf_s=planned/1e6,
                sent_model_rf_s=tx_total/1e6,model_pct=tx_total/(beats*100000),
                sent_model_s_by_role={k:v/1e6 for k,v in charged.items()},centers=len(channels),
                counts=dict(counts),by_sf=dict(by_sf),by_origin=dict(by_origin),
                client_mode=client_mode,injected=injected,
                holdover=dict(beats=coast,counts=dict(hold_counts),pps=summarize(coast_pps),
                              compare=summarize(hold_tx)),
                missed_carriers=lost_carriers,muted_beats=muted,muted_pps=summarize(observed),
                blocked_exchanges=blocked,other_planned=counts['planned']-blocked,
                pilots=pilots,planned_pilots=beats+TRAIN,unarmed_good_pilots=paused,
                unscored_pps=beats*10-len(errors),invalid_pps=bad_pps,
                pps=summarize(errors),compare=summarize(launch),header=summarize(phase),
                by_carrier_encoding=encodings,
                tower_bracket_upper_us=distribution(tower_close),tower_5us_exceptions=tower_exceptions,
                compare_by_sf={sf:summarize(v) for sf,v in compare_by_sf.items()},
                commands=commands,unscored_commands=commands-len(launch),
                late_or_early_sequences=timeouts,rx_failures=failures,
                responder_margin_us=distribution(guards),
                minimum_return_gap_us=min(guards,default=None),unsent=unsent,
                missing_data=missing_data,missing_receipt=missing_receipt)


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('capture',type=Path)
    result=score(cli.parse_args().capture)
    print(json.dumps(result,indent=2))
    if (not result['complete'] or result['unscored_pps'] or result['unscored_commands']
            or result['tower_5us_exceptions'] or result['pps']['outside_5'] or result['compare']['outside_5']
            or result['counts']['confirmed']!=result['counts']['planned']):
        raise SystemExit(1)
