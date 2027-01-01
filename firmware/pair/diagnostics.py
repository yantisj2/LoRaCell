#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Read-only QK9 bench observations. No port discovery or config authority."""
import argparse
import sqlite3
import controller_diagnostics as ledger
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import re
import struct
from statistics import median
import subprocess
import sys
import tempfile
import time

import carrier
import field
from carrier import layout, TRAIN
import timing_check as timing

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'tools'))
import loracell_twin as twin
from loracell_config import require
from qk_cell import rf

POSITIONS=(4,6,13,19,29)
SCHEMA='loracell.bench-observation/1'


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),
                                     allow_nan=False).encode()).hexdigest()


def binding(path,name,generation,version=1):
    raw,plans=twin.read(path)
    label,nodes=next(iter(plans.items()))
    doc=twin.desired(label,raw,nodes)
    require(name in raw and 0<generation<2**32,'Unknown node or desired generation')
    spec=doc['nodes'][name]
    radio=spec['interfaces'].get('lora0',[])
    access=[x for x in radio if x.startswith('access cell ')]
    require(spec['pps'] and 'no shutdown' in radio and len(access)==1,
            'Select an enabled PPS access radio')
    require(0<version<2**32,'Invalid schedule version')
    # The first captures use the schema default schedule version of 1.
    schedule={} if version==1 else dict(plan_version=version)
    return dict(plan=label,desired_sha256=digest(doc),desired_generation=generation,**schedule,
                hostname=name,interface='lora0',access=access[0],
                **{k:spec[k] for k in ('site','node','home')})


def desired_image(path,target,manifest=None,version=1):
    """Compare the review compiler's exact unsigned payload, never infer what is installed."""
    from loracell_config_binary import unsigned
    require(target.get('plan_version',1)==version,'Schedule version mismatch')
    name=target['hostname']
    raw,plans=twin.read(path)
    nodes=plans[target['plan']]
    require(digest(twin.desired(target['plan'],raw,nodes))==target['desired_sha256'],
            'Desired state changed during capture')
    payload=unsigned(name,raw[name],target['desired_generation'],version)
    checksum=hashlib.sha256(payload).hexdigest()
    if manifest:
        m=json.loads(manifest.read_bytes())
        require(m['schema']==1 and m['generation']==target['desired_generation'] and
                m['plan_version']==version and sorted(m['plans'][target['plan']])==sorted(raw)
                and m['files'][name]['payload_sha256']==checksum,'Config manifest mismatch')
        for n,text in raw.items():
            image=unsigned(n,text,m['generation'],version)
            require(hashlib.sha256(image).hexdigest()==m['files'][n]['payload_sha256'],
                    'Other radio changed in manifest')
    return dict(payload_sha256=checksum,plan_version=version,manifest_match=True if manifest else None,
                installed_generation=None,sites=len({(n.home.region,n.home.network,n.site) for n in nodes}))


def _up(n,p):
    return carrier.uplink(n,p.get('pattern','base'))


def report_type(p):
    return carrier.report_type(p.get('pattern'))+(32 if p.get('client_dbm') in field.FIXED else 0)


def record(n,text,p):
    b,j=divmod(n,30)
    size=p.get('field_bytes',50)
    require(j==1 and TRAIN<b<TRAIN+p['beats'] and size in (16,50)
            and len(text)==2*size and re.fullmatch('[0-9a-f]+',text),
            'Invalid report position or size')
    x=bytes.fromhex(text)
    ref=int(p['id'],16)%256
    extended=size==50
    require(x[:3]==bytes([report_type(p),ref,b-1]) and (not extended or x[24:27]==bytes([18,ref,b-1])),
            'Wrong request, sample beat or type')
    flags,pos=x[3:5]
    require(flags>>6==field.step(p.get('client_dbm',-9)), 'Client drive echo mismatch')
    require((flags>>4)&3==min(3,carrier.PATTERNS.index(p.get('pattern','base')))
            and bool(flags&8)==p.get('last_visit',False),'Field calendar or stop echo mismatch')
    flags&=7
    require(flags in (1,2,4) and x[15]==int(flags!=1) and (not extended or x[27]<=31),
            'Invalid carrier or timing flags')
    dl,good,crc,other,up,expected,acks=x[8:15]
    valid,sent=struct.unpack_from('<II',x,16) if extended else (0,0)
    require((dl,up)==((0,0) if flags==4 else (14,15)) and good+crc+other==dl
            and up==expected and acks<=expected and (not extended or valid.bit_count()==good)
            and not valid & ~sum(1<<j for j in range(1,30) if not _up(j,p)) and not sent & ~valid,
            'Inconsistent link counters or maps')
    require((not pos and not (good or acks) and x[5:8]==bytes(3)) or
            (0<pos<30 and pos>=valid.bit_length()-1 and
             (acks if _up(pos,p) else (valid & (1<<pos) if extended else good))), 'Invalid last reception')
    signal=None
    if pos:
        _,sf,_,ch,alt,*_=layout((b-1)*30+pos,p['order'],p.get('pattern','base'))
        require(x[5]==((sf-5)<<5 | (alt if _up(pos,p) else ch)), 'Wrong SF or center')
        signal=dict(position=pos,sf=sf,center=x[5]&31,rssi_dbm=-x[6]/2,
                    snr_db=struct.unpack_from('b',x,7)[0]/4)
    return dict(beat=b-1,carrier={1:'locked',2:'holdover',4:'muted'}[flags],
                last_rx=signal,downlink=dict(expected=dl,valid=good,crc=crc,incomplete=other),
                uplink=dict(sent=up,receipts_expected=expected,receipts=acks),
                valid_map=valid if extended else None,receipt_sent_map=sent if extended else None)


def tower_trigger(n,row,pattern='base'):
    # Check every actual tower transmission, including unselected positions.
    # A missed uplink has no conditional return to check.
    if row[4+carrier.uplink(n,pattern)] and not 0<=row[12]<=row[13]<=timing.LIMIT_US:
        return [n,row[12],row[13]]
    return None


def compressed(beat,x,h,order,pattern='base',*,fixed=False):
    """Reconstruct both client Done captures relative to its TX compare."""
    result=dict(status='RECHECK',samples=[])
    if fixed or pattern in carrier.SPREAD:
        # Elapsed sender TxDone to receipt RxDone. At the client the two
        # residuals share a compare origin, so it cancels in the difference.
        # Keep native ticks. No propagation, clock or path correction.
        elapsed=[]
        for k,pos in enumerate(POSITIONS):
            n=beat*30+pos
            row=h.get(('L',n))
            if not x[27]&(1<<k) or not row or row[4:6]!=[1,1]:
                continue
            client=carrier.uplink(n,pattern)
            if client:
                rx,tx=struct.unpack_from('<hh',x,30+4*k)
                ticks=16*(30000+layout(n,order,pattern)[-1])+rx-tx
            else:
                ticks=timing.ticks(row[9],row[8])
            hz=16000000 if client else 80000000
            require(0<ticks<hz//4,'Invalid receipt interval')
            elapsed.append(dict(seq=n,sf=row[0],sender='T' if client else 'H',
                                nominal_hz=hz,tx_done_to_rx_done_ticks=ticks))
        return dict(result,reason='uncalibrated fixed drive' if fixed else 'uncalibrated PHY trial',receipt_intervals=elapsed)
    c=h.get(('C',beat))
    if not c or c[0]!=1 or abs(c[4]-80000000)>40000 or x[27]!=31 or x[3]==4:
        return dict(result,reason='reference or missing pairs')
    lo,*_,air,_=layout(beat*30+POSITIONS[0],order)
    span=layout(beat*30+POSITIONS[-1],order)[0]-lo-air-30000
    rate=16000000+struct.unpack_from('<h',x,28)[0]*1e6/span
    if span<7000000 or abs(rate-16000000)>800:
        return dict(result,reason='client rate')
    for k,pos in enumerate(POSITIONS):
        n=beat*30+pos
        row=h.get(('L',n))
        if row is None:
            return dict(result,reason='missing tower log')
        _,sf,size,a,b,air,ack=layout(n,order,pattern)
        rx,tx=struct.unpack_from('<hh',x,30+4*k)
        if carrier.uplink(pos,pattern):
            pair=[1,1,1,2,air*16+tx,(air+30000+ack)*16+rx]
        else:
            pair=[1,1,2,1,rx-30000*16,ack*16+tx]
        client=[sf,size,a,b,*pair,0,0,0,0,0,0]
        v=timing.estimate(row,client,n,order,c[4],rate,pattern)
        if isinstance(v,str):
            return dict(result,reason=v)
        result['samples'].append([n,round(v[0],6),round(v[1],6)])
    result.update(peak_us=max(abs(s[1]) for s in result['samples']),
                  path_peak_us=max(abs(s[2]) for s in result['samples']))
    for n in range(beat*30+1,beat*30+30):
        row=h.get(('L',n))
        if row is None:
            return dict(result,reason='missing tower log')
        problem=tower_trigger(n,row,pattern)
        if problem:
            return dict(result,reason='tower trigger',trigger=problem)
    if result['path_peak_us']>timing.PATH_US:
        return dict(result,reason='trigger or path')
    return timing._screen(result,timing.RESERVE_US)


def write(path,obj):
    with path.open('x') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def capture(path,target,origin):
    # Drop the client witness and idle USB chatter before any decoding.
    events=[]
    radio=[]
    probes=[]
    closures=[]
    for line in path.read_text().splitlines():
        stamp,r,m=json.loads(line)
        if r=='H' and isinstance(m,str) and m.startswith('R '):
            radio.append(m)
        if r=='H' and isinstance(m,str) and m.startswith('F '):
            probes.append(m)
        if r=='H' and isinstance(m,str) and m.startswith('Z '):
            closures.append(m)
        if r=='plan' or (r=='H' and (m=='ARMED' or m.startswith(('C ','L ','D ','END ')))):
            events.append([stamp,m])
    body=dict(schema=SCHEMA,origin=origin,binding=target,events=events)
    if closures:
        body['closures']=closures
    if probes:
        body['probes']=probes
    if radio:
        body['radio']=radio
    return dict(body,sha256=digest(body))


def virtual(path,beats,fault=0):
    """Drive both compiled schedulers and feed the client's RF bytes to the tower."""
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'qk'
        wire=Path(tmp)/'wire'
        subprocess.run(['cc','-std=c11','-O2','-I../htv4/main','-I../../tools/loracell_r2',
                        'carrier_replay.c','plan.c','vendor/monocypher.c','../htv4/main/status.c','-o',exe,'-lm'],
                       cwd=HERE,check=True)
        cmd,order=carrier.build_command(10,'D',beats,0xcafeabcd,b'virtual',version=5)
        p=dict(id='cafeabcd',start=10,order=list(order),beats=beats,watch=True,version=5,
               client_mode=6,timing_fixture=carrier.FIXTURE,**carrier.audit(carrier.calendar(beats,order)))
        with path.open('x') as f:
            print(json.dumps([0,'plan',p]),file=f)
            for r in 'TH':
                args=[exe,r,str(fault),'QK9'+cmd.decode()[3:].rstrip(),wire]
                for msg in subprocess.check_output(args,text=True).splitlines():
                    print(json.dumps([0,r,msg]),file=f)


def collect(mode,target,folder,attach=None,fault=0):
    require(mode in ('snapshot','watch'),'Bad operation')
    beats=2 if mode=='snapshot' else 7
    folder.mkdir(mode=0o700)
    path=folder/'witness.jsonl'
    origin='bench' if attach else 'virtual'
    write(folder/'request.json',dict(operation=mode,binding=target,origin=origin))
    if attach:
        # The application supplies a reviewed, exclusive two-device context.
        # No user-provided module names, serial port guessing or generic raw commands.
        def show(m):
            _,_,_,rssi,_,text=m.split()
            if re.fullmatch('[0-9a-f]{100}',text):
                x=bytes.fromhex(text)
                print(f'Provisional tower report for beat {x[2]}  DL {x[9]}/{x[8]}  '
                      f'UL receipts {x[14]}/{x[13]}  return {int(rssi)/2} dBm',flush=True,
                      file=sys.stderr)
        with redirect_stdout(sys.stderr), attach() as ports:
            carrier.arm(ports,path,beats,watch=True,observe=show)
    else:
        virtual(path,beats,fault)
    body=capture(path,target,origin)
    write(folder/'tower.json',body)
    return body


def events(doc,target):
    body={k:v for k,v in doc.items() if k!='sha256'}
    require(doc['schema']==SCHEMA and doc['sha256']==digest(body),'Observation integrity failure')
    require(doc['binding']==target,'Desired plan, generation or selected radio changed')
    require(doc['origin'] in ('bench','virtual'),'Unknown source')
    (_,p),*lines=doc['events']
    require('field_bytes' not in p or p['field_bytes'] in (16,50),'Bad field profile')
    if 'client_dbm' in p:
        require('field_bytes' in p,'Client drive requires an authenticated visit')
        field.step(p['client_dbm'])
    if p.get('client_dbm') in field.FIXED:
        require(p.get('rf_profile')==field.fixed_profile(p['client_dbm']), 'Pair profile and drive differ')
    else:
        require('rf_profile' not in p, 'Unexpected fixed-drive profile')
    require(p.get('pattern','base') in carrier.PATTERNS and
            ('field_bytes' in p or ('pattern' not in p and 'last_visit' not in p)) and
            type(p.get('last_visit',False)) is bool,'Bad field options')
    duration=2<=p['beats']<=60 if 'field_bytes' in p else p['beats'] in (2,7)
    require(p['watch'] is True and p['version']==5 and p['client_mode']==6 and duration
            and p['timing_fixture']==(None if 'rf_profile' in p else carrier.FIXTURE) and p['start']%10==0 and
            re.fullmatch('[0-9a-f]{8}',p['id']) and int(p['id'],16),'Not a QK9 session')
    budget=carrier.audit(carrier.calendar(p['beats'],p['order'],p.get('pattern','base')))
    require(all(p[k]==v for k,v in budget.items()),'Schedule budget changed')
    stop=TRAIN+p['beats']
    require(lines[0][1]=='ARMED' and lines[-1][1]==f"END {p['id']} {29*p['beats']} OK",
            'Incomplete tower session')
    h,received={},{}
    last=-1
    for stamp,m in lines[1:-1]:
        tag,token,seq,*fields=m.split()
        n=int(seq)
        require(token==p['id'] and tag in ('L','C','D'),'Wrong session or unknown row')
        tick=n*30 if tag=='C' else n
        order=tick*2+(tag!='D')
        require(last<order and 0<=tick<stop*30,'Duplicate or misordered row')
        last=order
        if tag=='D':
            rssi,snr,text=fields
            require(-255<=int(rssi)<=0 and -128<=int(snr)<=127,'Invalid tower signal')
            report=record(n,text,p)
            report['host_rx_ns']=stamp if doc['origin']=='bench' else None
            report['host_delay_ms']=round(stamp/1e6-(p['start']+n//30*10)*1000,3) if stamp else None
            report['tower_rx']=dict(rssi_dbm=int(rssi)/2,snr_db=int(snr)/4,
                                    position=n,center=layout(n,p['order'],p.get('pattern','base'))[3],sf=8)
            if p.get('field_bytes')==16:
                report['timing']=dict(status='unmeasured',reason='summary only',samples=[])
            else:
                report['timing']=compressed(n//30-1,bytes.fromhex(text),h,p['order'],p.get('pattern','base'),
                                            fixed='rf_profile' in p)
            if doc['origin']=='virtual' and 'rf_profile' not in p and p.get('pattern') not in carrier.SPREAD and report['timing']['status']!='unmeasured' and report['timing'].get('reason')!='tower trigger':
                report['timing'].update(status='RECHECK',reason='virtual radio')
            received[report['beat']]=report
            continue
        row=list(map(int,fields))
        if tag=='L':
            require(TRAIN*30<n and n%30 and len(row)==16 and
                    row[:4]==list(layout(n,p['order'],p.get('pattern','base'))[1:5]) and
                    row[4] in (0,1) and row[5] in (0,1) and
                    (row[5]==row[4] if _up(n,p) else row[4]==1),'Slot mismatch')
        else:
            require(len(row)==11 and row[0]==1,'Carrier mismatch')
        h[tag,n]=row
    for beat in received:
        require(h.get(('L',(beat+1)*30+1),[])[4:7]==[1,1,2],
                'Report lacks a matching tower reception')
    seen=set()
    for sample in doc.get('radio',[]):
        tag,token,number,rssi,snr=sample.split()
        seq=int(number)
        require(tag=='R' and token==p['id'] and seq not in seen and
                ('L',seq) in h and h['L',seq][5] and 'field_bytes' in p and
                -255<=int(rssi)<=0 and -128<=int(snr)<=127,'Invalid tower RF sample')
        seen.add(seq)
    require(not doc.get('probes') or p.get('pattern') in carrier.FIVE,'Unscheduled diagnostic')
    return p,h,received


def closed_watch(doc,following,target):
    """Reconcile a full field watch with the next authenticated first snapshot.

    Use consecutive activations of the same locally bound client. This is
    evidence about the previous watch only, never another receipt attempt.
    """
    p,h,_=events(doc,target)
    q,_,_=events(following,target)
    a=replay(doc,target)
    b=replay(following,target)
    z=following.get('closures',[])
    require(len(z)==1 and p.get('pattern') in carrier.FIVE and q.get('pattern') in carrier.FIVE
            and p['id']!=q['id'] and doc['origin']==following['origin']
            and p.get('rf_profile')==q.get('rf_profile')
            and not p['last_visit'] and p['order'][0]==q['order'][0]
            and p['start']+(p['beats']+TRAIN)*10+12<=q['start']<p['start']+1800
            and any(row.split()[2]==str(30*TRAIN+7) for row in following['probes'])
            and b['five_seconds']['snapshots'] and a['tower']['logged']==29*p['beats'],
            'Incomplete or unrelated closing watch')
    tag,new,old,text=z[0].split()
    require(tag=='Z' and new==q['id'] and old==p['id'] and re.fullmatch('[0-9a-f]{60}',text),
            'Wrong closing record')
    counts=bytes.fromhex(text)
    returns=[0]*30
    confirmed=[0]*30
    for (tag,n),row in h.items():
        if tag=='L':
            returns[n%30]+=row[5]
    for j,c in enumerate(counts):
        require(c<=returns[j] and (not c or _up(j,p)), 'Impossible client receipt count')
        confirmed[j]=c if _up(j,p) else returns[j]
    observed=[w for w in a['rows'] if w['status']=='observed']
    known=sum(w['uplink']['receipts'] for w in observed)
    gaps=set(range(TRAIN,TRAIN+p['beats']))-{w['beat'] for w in observed}
    possible=sum(v[5] for (tag,n),v in h.items() if tag=='L' and n//30 in gaps and _up(n,p))
    require(known<=sum(counts)<=known+possible,'Client summaries disagree')
    return dict(session=p['id'],witness=q['id'],planned=29*p['beats'],confirmed=sum(confirmed),
                uplink_confirmed=sum(counts),downlink_confirmed=sum(confirmed)-sum(counts),
                by_slot=confirmed[1:],tower_returns=returns[1:])


def five_windows(doc,p,h):
    # Only a later authenticated uplink proves that the client received a
    # downlink echo. Count repeated old echoes once, including after a gap.
    total=p['beats']*2
    base=30*TRAIN
    received,down,rounds=set(),set(),set()
    immediate=0
    for line in doc.get('probes',[]):
        tag,token,seq,seen,echo,raw=line.split()
        n,d,u=int(seq),int(seen),int(echo)
        w=(n-base)//15
        x=bytes.fromhex(raw)
        sent=sum(_up(j,p) for j in range(1,n%30))
        require(tag=='F' and token==p['id'] and n==base+w*15+7 and
                0<=w<total and w not in received and h.get(('L',n),[])[4:5]==[1] and
                len(x)==16 and x[:3]==bytes([report_type(p),int(token,16)&255,n//30]) and
                x[3]>>3==(field.step(p['client_dbm'])*8+6+int(p.get('last_visit',False))) and
                x[3]&7 in (1,2) and x[15]==int((x[3]&7)==2) and
                x[8]==n%30-1-sent and sum(x[9:12])==x[8] and
                x[12]==x[13]==sent and x[14]<=x[13],
                'Invalid five-second snapshot')
        received.add(w)
        if d!=255:
            require(0<=d<w and h.get(('L',base+15*d+12),[])[4:5]==[1],
                    'Unsent downlink echo')
            down.add(d)
        if u!=255:
            require(d!=255 and 0<=u<=d and h.get(('L',base+15*u+7),[])[4:5]==[1],
                    'Unobserved uplink echo')
            immediate+=int(u==d==w-1)
            rounds.add(u)
    return dict(planned=total,snapshots=len(received),echo_eligible=total-1,
                downlinks_echoed=len(down),round_trips=len(rounds),
                next_window=immediate,final_without_return_window=1)


def replay(doc,target):
    p,h,received=events(doc,target)
    rows=[]
    for b in range(TRAIN,TRAIN+p['beats']-1):
        item=received.get(b)
        if not item:
            rows.append(dict(beat=b,status='missing'))
            continue
        item['status']='observed'
        faults=[]
        returns=down_returns=0
        for j in range(1,30):
            row=h.get(('L',30*b+j))
            if row is None:
                item['status']='partial'
                faults.append([j,'missing tower log'])
            elif _up(j,p):
                returns+=row[5]
                if not row[4]:
                    faults.append([j,'uplink not received' if item['uplink']['sent'] else 'muted'])
            elif item['valid_map'] is None:
                down_returns+=row[5]
            else:
                mask=1<<j
                got=bool(mask & item['valid_map'])
                sent=bool(mask & item['receipt_sent_map'])
                require(not row[5] or sent,'Receipt without matching client TX')
                if not got:
                    faults.append([j,'downlink not received' if item['downlink']['expected'] else 'muted'])
                elif not sent:
                    faults.append([j,'receipt not sent'])
                elif not row[5]:
                    faults.append([j,'receipt not received'])
        if item['status']=='observed':
            if item['valid_map'] is None:
                d=item['downlink']
                require(down_returns<=d['valid'],'More downlink returns than valid receives')
                faults.extend([[None,'downlink not received']]*(d['expected']-d['valid']))
                faults.extend([[None,'downlink receipt absent']]*(d['valid']-down_returns))
            lost=returns-item['uplink']['receipts']
            require(lost>=0,'Client received more receipts than tower sent')
            # Only the downlink has exact bitmaps. Keep unspecific losses unlocated.
            faults.extend([[None,'uplink receipt not received']]*lost)
        item['exceptions']=[]
        for j,reason in faults:
            detail=dict(position=j,reason=reason)
            if j is not None:
                n=b*30+j
                row=h.get(('L',n))
                _,sf,_,data_ch,ack_ch,*_=layout(n,p['order'],p.get('pattern','base'))
                detail.update(seq=n,sf=sf,data_center=data_ch,receipt_center=ack_ch)
                if row:
                    detail.update(tower_rx_irq=row[6 if _up(j,p) else 7])
            item['exceptions'].append(detail)
        rows.append(item)
    air=carrier.calendar(p['beats'],p['order'],p.get('pattern','base'))
    expected=29*p['beats']
    links=[(n,v) for (tag,n),v in h.items() if tag=='L']
    confirmed=sum(v[5] for n,v in links if not _up(n,p))
    # Restrict two-ended confirmation rates to complete reported intervals.
    # The final busy beat never has a subsequent client observation.
    covered={w['beat']:w for w in rows if w['status']=='observed'}
    covered_dl=sum(v[5] for n,v in links if not _up(n,p) and n//30 in covered)
    covered_ul=sum(w['uplink']['receipts'] for w in covered.values())
    return dict(origin=doc['origin'],binding=target,session=p['id'],start=p['start'],
                **(dict(pattern=p['pattern'],last_visit=p.get('last_visit',False),
                        signal_samples=len(doc.get('radio',[]))) if 'pattern' in p else {}),
                **(dict(client_dbm=p['client_dbm']) if 'client_dbm' in p else {}),
                **(dict(five_seconds=five_windows(doc,p,h)) if p.get('pattern') in carrier.FIVE else {}),
                **(dict(phy_trial=dict(profile=p['pattern'],range_mixed_short_sf=list(carrier.SPREAD[p['pattern']]),
                                      probe_turns=24*p['beats'],diagnostic_turns=5*p['beats']))
                   if p.get('pattern') in carrier.SPREAD else {}),
                reported_turns=dict(planned=29*len(covered),confirmed=covered_dl+covered_ul,
                                    outside_coverage=expected-29*len(covered)),
                transport='QFA' if 'rf_profile' in p else 'QKA' if 'field_bytes' in p else 'QK9',record_bytes=p.get('field_bytes',50),
                sha256=doc['sha256'],received=len(received),expected=len(rows),rows=rows,
                calendar=dict(max_center_10s_us=p['max_center_10s_us'],guard_us=30000,
                              busy_us=sum(a for t,r,ch,a,n,k in air if n>=TRAIN*30),
                              busy_beats=p['beats'],extra_rf_us=0),
                tower=dict(planned=expected,logged=len(links),carrier_logs=len(h)-len(links),
                           trigger_exceptions=[bad for n,v in links if (bad:=tower_trigger(n,v,p.get('pattern','base')))],
                           downlink_planned=p['beats']*14,downlink_confirmed=confirmed,
                           uplink_planned=p['beats']*15,uplink_received=sum(v[4] for n,v in links if _up(n,p))))


def verify(doc,target,witness):
    """Blind replay first. Only then open client evidence and reconcile by position."""
    p=doc["events"][0][1]
    result=replay(doc,target)
    require(capture(witness,target,doc['origin'])==doc,'Wrong witness or changed tower log')
    rows={}
    for line in witness.read_text().splitlines():
        _,side,m=json.loads(line)
        if side!='T' or not m.startswith(('L ','D ','C ')):
            continue
        tag,session,s,*values=m.split()
        key=tag,int(s)
        require(session==result['session'] and key not in rows,'Mismatched client log')
        rows[key]=values[-1] if tag=='D' else list(map(int,values))
    if p.get('pattern') in carrier.FIVE:
        # Validate a prefix of client counters at the instant of each
        # snapshot. Do not treat a missing echo as proof of non-delivery.
        seen=returned=last_up=255
        _,h,_=events(doc,target)
        probes={int(s.split()[2]):s.split() for s in doc.get('probes',[])}
        for w in range(2*p['beats']):
            n=30*TRAIN+15*w+7
            if n in probes:
                _,_,_,d,u,raw=probes[n]
                require((int(d),int(u))==(seen,returned),'Echo differs from USB witness')
                x=bytes.fromhex(raw)
                before=range(n-n%30+1,n)
                dl=[rows['L',k] for k in before if not _up(k,p)]
                ul=[rows['L',k] for k in before if _up(k,p)]
                require(x[9]==sum(r[4] for r in dl) and x[10]==sum(bool(r[6]&64) for r in dl)
                        and x[12]==sum(r[4] for r in ul) and x[14]==sum(r[5] for r in ul),
                        'Five-second counters differ from USB witness')
            if h['L',n][4]:
                last_up=w
            if rows['L',n+5][4]:
                seen,returned=w,last_up
    # Preserve counter and raw interval comparisons without applying the lab
    # calibration to a different front-end drive.
    usb=(timing.diagnose(witness.read_text().splitlines(),carrier.FIXTURE)
         if p['timing_fixture'] else dict(decisions={'unmeasured':p['beats']},windows=[]))
    decisions={w['beat']:w for w in usb['windows']}
    changes=[]
    differences=[]
    reports={int(m.split()[2])//30-1:m.split()[-1] for _,m in doc['events'][1:] if m.startswith('D ')}
    for sample in result['rows']:
        b=sample['beat']
        if b not in reports:
            continue
        require(reports[b]==rows.get(('D',(b+1)*30+1)),'Radio bytes differ from USB witness')
        turns={j:rows['L',b*30+j] for j in range(1,30)}
        dl={j:r for j,r in turns.items() if not _up(j,p)}
        ul=[r for j,r in turns.items() if _up(j,p)]
        d=sample['downlink']
        u=sample['uplink']
        c=rows['C',b]
        require(sample['carrier']==('muted' if not c[9] else 'locked' if c[0] else 'holdover')
                and d['expected']==(14 if c[9] else 0)
                and d['crc']==sum(bool(r[6]&64) for r in dl.values())
                and d['valid']==sum(r[4] for r in dl.values())
                and sample['valid_map'] in (None,sum(r[4]<<j for j,r in dl.items()))
                and sample['receipt_sent_map'] in (None,sum(r[5]<<j for j,r in dl.items()))
                and u['sent']==sum(r[4] for r in ul)
                and u['receipts']==sum(r[5] for r in ul),'Link counters disagree with USB')
        heard=[j for j,r in turns.items() if r[4+_up(j,p)]]
        require((sample['last_rx'] or {}).get('position')==max(heard,default=None),
                'Wrong last receive position')
        t=sample['timing']
        for interval in t.get('receipt_intervals',[]):
            if interval['sender']=='T':
                turn=turns[interval['seq']%30]
                require(interval['tx_done_to_rx_done_ticks']==timing.ticks(turn[9],turn[8]),
                        'Receipt interval differs from USB witness')
        if not p['timing_fixture']:
            continue
        full=decisions[b]
        refs={n:(err,path) for n,err,path in full['samples']}
        for n,err,path in t['samples']:
            require(n in refs,'Missing reference timing pair')
            differences.append(abs(err-refs[n][0]))
        if t['status']!='unmeasured' and t['status']!=full['status']:
            changes.append(dict(beat=b,ota=t['status'],usb=full['status']))
    s=carrier.score(witness)
    return dict(session=result['session'],reports_matched=len(reports),expected=result['expected'],
                complete=s['complete'],counts=s['counts'],timing_pairs=len(differences),
                max_offset_difference_us=round(max(differences),6) if differences else None,
                full_screen=usb['decisions'],changed_decisions=changes,
                pps=s['pps'],unscored_pps=s['unscored_pps'],compare=s['compare'],
                unscored_commands=s['unscored_commands'],tower_exceptions=s['tower_5us_exceptions'])


def planning(doc,target,sites,clients=1,interval=900):
    """Price independent envelope scenarios against the exact captured calendar."""
    from loracell_interregion import parcel
    r=replay(doc,target)
    require(1<=clients<=1024 and 60<=interval<=86400,'Bad stream count or summary interval')
    p=doc['events'][0][1]
    free={b:5000000 for b in range(TRAIN,TRAIN+p['beats'])}
    for t,_,_,air,n,_ in carrier.calendar(p['beats'],p['order'],p.get('pattern','base')):
        if n//30 in free:
            free[n//30]-=air
    rows=r['rows']
    counts=Counter(w.get('status') for w in rows)
    complete=(r['tower']['logged']==r['tower']['planned'] and
              r['tower']['carrier_logs']==p['beats']+TRAIN and counts['observed']==len(rows))
    failures=sum(len(w.get('exceptions',[])) for w in rows)
    triggers=r['tower']['trigger_exceptions']
    checks=Counter(w.get('timing',{}).get('status','missing') for w in rows)
    prices=[]
    for sf in range(5,11):
        request=rf(sf,40)  # assumed 16-byte command plus 24-byte envelope
        single=rf(sf,40)
        full=rf(sf,74)
        turns=[request]+[single]*len(rows)
        prices.append(dict(sf=sf,request_us=request,link_us=single,extended_us=full,
                           link_session_rf_us=clients*sum(turns),
                           extended_session_rf_us=clients*(request+len(rows)*full),
                           link_guarded_us=clients*(sum(turns)+len(turns)*30000),
                           over_budget_beats=sum(clients*cost>headroom for cost,headroom in
                                                 zip(turns,free.values()))))
    # Distinct clients, one shared SF9 bottleneck, pack simultaneous reports only.
    def packed(objects,n):
        batch=192//n
        q,rem=divmod(objects,batch)
        return q*parcel(*([n]*batch))[1]+(parcel(*([n]*rem))[1] if rem else 0)
    # 40B access object inside 24B parcel. Four 48B site summaries per parcel.
    return dict(session=r['session'],origin=r['origin'],binding=target,observation=r['sha256'],
                matched_beats=counts['observed'],expected=len(rows),timing=dict(checks),
                exceptions=failures,trigger_exceptions=triggers,complete=complete,
                disposition=('collect missing evidence' if not complete else
                             'investigate link' if failures or triggers or checks['FAIL'] or checks['RECHECK'] else
                             'link only, timing unmeasured' if checks['unmeasured'] else
                             'hold plan, short bench sample only'),
                changes_authorized=False,rf_headroom_us=list(free.values()),
                concurrent_clients=clients,dedicated_access=prices,
                shared_sf9=dict(sites=sites,site_interval_s=interval,
                                staggered_site_rf_us_per_hour=round(3600*sites*parcel(48)[1]/interval),
                                simultaneous_site_batch_us=packed(sites,48),
                                link_streams_us_per_beat=packed(clients,40),
                                extended_streams_us_per_beat=packed(clients,74)))


def regional(path,source,clients,reports,interval):
    """What-if only. Keep the observation's original plan and origin intact."""
    from loracell_config import PRESETS,regional_links
    from loracell_interregion import parcel
    from loracell_tiers import next_hop
    from loracell_tower_reports import WIRE
    raw,plans=twin.read(path)
    label,nodes=next(iter(plans.items()))
    require(label in PRESETS and all(n.one('schedule')==label for n in nodes),
            'Scenario needs a validated regional twin')
    model,edges=regional_links(label)
    sink=PRESETS[label][0]  # Assume a viewer attached at the primary directory site.
    require(1<=source<=24,'Expected source site 1..24')
    scenarios=[]
    for broken in (False,True):
        routes=next_hop(model,broken)
        use=Counter()
        lost=[]
        selected=None
        for site in range(24):
            if site!=sink and (site,sink) not in routes:
                lost.append(site+1)
                continue
            current=site
            path_to_sink=[site+1]
            while current!=sink:
                hop=routes[current,sink]
                use[current,hop]+=1
                current=hop
                path_to_sink.append(hop+1)
            if site+1==source:
                selected=path_to_sink
        per_hour=3600*parcel(WIRE.size)[1]/interval
        def stream(size):
            # Independent nested objects. No waiting for batching or retries.
            if selected is None:
                return None
            per_hop=parcel(40)[1]+reports*parcel(size)[1]
            return (len(selected)-1)*clients*per_hop
        scenarios.append(dict(cut=[1,2] if broken else None,unreachable_sites=lost,
                              summaries_rf_us_per_hour=round(sum(use.values())*per_hour),
                              peak_link_rf_us_per_hour=round(max(use.values())*per_hour),
                              selected_route=selected,link_session_rf_us=stream(40),
                              extended_session_rf_us=stream(74)))
    return dict(plan=label,desired_sha256=digest(twin.desired(label,raw,nodes)),
                sites=24,radios=len(nodes),links=len(edges),collector_site=sink+1,
                source_site=source,report_count=reports,scenarios=scenarios)


def conditions(doc,target):
    """Two directions, same calendar. Do not infer range, margin or missing client RX."""
    r=replay(doc,target)
    p,h,received=events(doc,target)
    by_sf={}
    for n in range(TRAIN*30,(TRAIN+p['beats'])*30):
        if n%30==0:
            continue
        sf=layout(n,p['order'],p.get('pattern','base'))[1]
        direction='uplink' if _up(n,p) else 'downlink_receipt'
        counter=by_sf.setdefault(str(sf),{}).setdefault(direction,dict(planned=0,observed=0,valid=0))
        counter['planned']+=1
        row=h.get(('L',n))
        if row:
            counter['observed']+=1
            counter['valid']+=row[4 if _up(n,p) else 5]
    signals={}
    for receiver,key in [('client','last_rx'),('tower','tower_rx')]:
        samples=[rec[key] for rec in received.values() if rec[key]]
        for sf in sorted({s['sf'] for s in samples}):
            values=[s for s in samples if s['sf']==sf]
            signals[f'{receiver}_sf{sf}']=dict(n=len(values),
                median_dbm=median(s['rssi_dbm'] for s in values),
                median_snr_db=median(s['snr_db'] for s in values))
    return dict(session=p['id'],sha256=doc['sha256'],origin=doc['origin'],profile=r['transport'],
                **(dict(pattern=p['pattern'],last_visit=p.get('last_visit',False),
                        signal_samples=len(doc.get('radio',[]))) if 'pattern' in p else {}),
                **(dict(client_dbm=p['client_dbm']) if 'client_dbm' in p else {}),
                bytes=r['record_bytes'],reports=len(received),expected=r['expected'],
                by_sf=by_sf,signals=signals,tower=r['tower'],reported_turns=r['reported_turns'],
                client_totals={key:{name:sum(rec[key][name] for rec in received.values())
                                    for name in next(iter(received.values()))[key]}
                               for key in ('downlink','uplink')} if received else None,
                timing=dict(Counter(row.get('timing',{}).get('status','missing') for row in r['rows'])))


def compare(doc,reference,target):
    before=conditions(reference,target)
    current=conditions(doc,target)
    require(before['origin']==current['origin'] and before['profile']==current['profile'],
            'Use the same radio protocol and source')
    require(before['session']!=current['session'] or before['origin']=='virtual','Duplicate session')
    change={}
    for name,values in current['signals'].items():
        if name in before['signals']:
            change[name]=values['median_dbm']-before['signals'][name]['median_dbm']
    return dict(session=current['session'],reference=before,current=current,median_change_db=change,
                actions_enabled=False)


def display(result):
    if 'median_change_db' in result:
        for name in ('reference','current'):
            block=result[name]
            print(name,block['session'],f"{block['reports']}/{block['expected']} reports")
            if 'client_dbm' in block:
                print('  Requested client drive', block['client_dbm'], 'dBm')
            for radio,v in block['signals'].items():
                print(f"  {radio}   {v['median_dbm']} dBm   SNR {v['median_snr_db']} dB   n={v['n']}")
        print('SF   reference UL / DL receipts    current UL / DL receipts')
        for sf in range(5,11):
            def fmt(block):
                stats=block['by_sf'][str(sf)]
                return '  '.join(f"{stats[k]['valid']}/{stats[k]['planned']}" if k in stats else '—'
                                 for k in ('uplink','downlink_receipt'))
            print(f"{sf:2}   {fmt(result['reference']):<29}{fmt(result['current'])}")
        print('Missing tower rows are unconfirmed. See --json for observed counts.')
        return
    if 'dedicated_access' in result:
        print(result['disposition'])
        print('RF headroom per busy beat (µs)',*result['rf_headroom_us'])
        print('SF   Link session   Extended session   Over budget (link)')
        for row in result['dedicated_access']:
            print(f"{row['sf']:2}   {row['link_session_rf_us']/1000:9.2f} ms"
                  f"   {row['extended_session_rf_us']/1000:12.2f} ms"
                  f"   {row['over_budget_beats']}/{len(result['rf_headroom_us'])}")
        s=result['shared_sf9']
        print(f"Shared SF9 link, {s['sites']} sites, {s['staggered_site_rf_us_per_hour']/1e6:.3f} s/h"
              f" staggered summaries, {s['link_streams_us_per_beat']/1000:.2f} ms/beat for streams")
        for alt in result.get('regional',[]):
            for case in alt['scenarios']:
                print(alt['plan'],'cut 1–2' if case['cut'] else 'healthy',
                      'unreachable',len(case['unreachable_sites']),'route',case['selected_route'],
                      'summary RF s/h',case['summaries_rf_us_per_hour']/1e6,
                      'link session µs',case['link_session_rf_us'])
        return
    if result.get('age_s') is not None:
        print('Latest report age at host',result['age_s'],'s')
    if 'client_dbm' in result:
        print('Requested client drive',result['client_dbm'],'dBm, matching reports',result['received'])
    if 'phy_trial' in result:
        trial=result['phy_trial']
        print('PHY trial',trial['profile'].upper(),'range/mixed/short SF',*trial['range_mixed_short_sf'],
              'planned probe turns',trial['probe_turns'])
    t=result['tower']
    print(f"{result['received']}/{result['expected']} reports   "
          f"{t['downlink_confirmed']}/{t['downlink_planned']} DL receipts   "
          f"{t['uplink_received']}/{t['uplink_planned']} UL packets")
    if 'five_seconds' in result:
        five=result['five_seconds']
        print(f"5 s snapshots {five['snapshots']}/{five['planned']}   "
              f"next-window round trips {five['next_window']}/{five['echo_eligible']}   "
              f"distinct returns {five['round_trips']}   final window has no return")
    confirmed=result['reported_turns']
    print(f"Confirmed in complete reported intervals {confirmed['confirmed']}/{confirmed['planned']}"
          f"   outside those intervals {confirmed['outside_coverage']}")
    for n,lo,hi in t['trigger_exceptions']:
        print(f'RECHECK tower trigger at turn {n} bracket [{lo}, {hi}] µs')
    for w in result['rows']:
        if w['status']=='missing':
            print(f"Beat {w['beat']}   missing")
            continue
        sig=w['last_rx']
        rx=f"{sig['rssi_dbm']} dBm SF{sig['sf']}" if sig else 'unknown'
        t=w['timing']
        link=w['downlink']
        up=w['uplink']
        print(f"Beat {w['beat']}   {w['status']}   {w['carrier']}   client RX {rx}   "
              f"tower RX {w['tower_rx']['rssi_dbm']} dBm SF8   "
              f"DL {link['valid']}/{link['expected']}   UL receipts {up['receipts']}/{up['sent']}   "
              f"timing sample {t['status']}"
              f" {t.get('reason','')}   {len(w['exceptions'])} exceptions")


def collect_field(mode,target,folder,size,attach,visit,client_dbm=-9,pattern='base',reports=None,last=False,*,client_label=None):
    if attach:
        field.check_drive(client_dbm,visit[3])
    require(pattern in carrier.PATTERNS and (reports is None or
            (mode=='watch' and 1<=reports<=59)),'Watch permits 1 to 59 reports')
    beats=reports+1 if reports else {'snapshot':2,'watch':7}[mode]
    folder.mkdir(mode=0o700)
    origin='bench' if attach else 'virtual'
    path=folder/('radio.jsonl' if attach else 'witness.jsonl')
    write(folder/'request.json',dict(operation=mode,binding=target,origin=origin,field_bytes=size,client_dbm=client_dbm,
                                     pattern=pattern,reports=beats-1,last_visit=last))
    if attach:
        with redirect_stdout(sys.stderr), attach('H') as port:
            field.run(port,path,visit,beats,size,client_dbm,pattern,last)
    else:
        field.virtual(path,beats,size,client_dbm,pattern,last)
    body=capture(path,target,origin)
    if client_label is not None:
        # Operator-side association only. The radio frame is unchanged.
        horizon=None
        if attach and not last and replay(body,target)['received']:
            horizon=visit[2] if isinstance(visit,field.DurableVisit) else min(body['events'][0][1]['start']+1800,visit[2])
        body['local_client']=dict(label=client_label,listen_until_estimate=horizon)
        if isinstance(visit,field.DurableVisit):
            body['local_client']['durable']=True
        body['sha256']=digest({k:v for k,v in body.items() if k!='sha256'})
    write(folder/'tower.json',body)
    return body


def log_request(path,doc,target,image,client_label):
    local=doc.get('local_client')
    require(local is None or local['label']==client_label,'Local client assignment mismatch')
    attribution='virtual' if doc['origin']=='virtual' else ('prepared' if local else 'operator')
    return ledger.record(path,replay(doc,target),client_label,image['payload_sha256'],attribution,
                         local['listen_until_estimate'] if local else None,
                         durable=local.get('durable',False) if local else False)


def main(attach=None,field_port=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','compare','snapshot','watch','inspect','replay','trace','plan','verify','history','receipts'])
    parser.add_argument('folder',type=Path,help='Visit file for prepare, private DB for history, otherwise a run folder')
    parser.add_argument('--twin',required=True,type=Path)
    parser.add_argument('--node',required=True,help='Desired access hostname')
    parser.add_argument('--generation',default=1,type=int,help='Desired generation, default 1')
    parser.add_argument('--manifest',type=Path,help='Cross-check desired compiler manifest')
    parser.add_argument('--plan-version',type=int,default=1,help='Desired compiler schedule version')
    parser.add_argument('--reference',type=Path,help='Earlier capture folder for compare or receipts')
    parser.add_argument('--visit',type=Path,help='Private field visit file for OTA runs')
    parser.add_argument('--calendar',choices=carrier.PATTERNS,help='Bench calendar or five-second PHY trial (sr, lr, mr)')
    parser.add_argument('--reports',type=int,help='Authenticated watch length in 10 s reports, 1 to 59')
    parser.add_argument('--end-visit',action='store_true',help='Stop client listening after this run')
    parser.add_argument('--apart-from',type=Path,action='append',default=[],
                        help='Prepare on a different listening center than another local visit')
    parser.add_argument('--field-hours',type=int,choices=[1,2,4],help='Set visit length at local preparation')
    parser.add_argument('--durable',action='store_true',help='Store a fixed-duration visit on the client across reboots')
    parser.add_argument('--max-client-dbm',type=int,choices=field.ALL_DRIVES,
                        help='Local prepare. Lab ceiling (default -9) or exact positive drive on both boards')
    parser.add_argument('--client-dbm',type=int,choices=field.ALL_DRIVES,
                        help='Lab drive (default -9) or exact positive drive matching the prepared visit')
    parser.add_argument('--field',action='store_true',help='Authenticated OTA activation, summary by default')
    parser.add_argument('--extended',action='store_true',help='Include maps and five timing samples')
    parser.add_argument('--virtual',action='store_true',help='Use compiled virtual radios, no hardware')
    parser.add_argument('--scenario',action='append',type=Path,default=[],
                        help='Additional regional twin for plan, repeatable')
    parser.add_argument('--from-site',type=int,default=24,help='Source site in regional scenarios')
    parser.add_argument('--clients',type=int,default=1,help='Concurrent diagnostic clients for plan')
    parser.add_argument('--interval',type=int,default=900,help='Seconds per site summary for plan')
    parser.add_argument('--record-to',type=Path,help='Local request history for a field capture or replay')
    parser.add_argument('--client-label',help='Operator inventory name, never transmitted')
    parser.add_argument('--json',action='store_true')
    a=parser.parse_args()
    try:
        require(__debug__,'Enable Python assertions')
        if a.client_label is not None:
            ledger.label(a.client_label)
            require(a.action in ('prepare','history') or a.record_to,'Unexpected client label')
        if a.record_to:
            require(a.client_label and (a.action=='replay' or
                    (a.field and a.action in ('snapshot','watch'))),'Record a labeled field request or replay')
        require(not a.apart_from or a.action=='prepare','Separate centers require prepare')
        require(a.field_hours is None or a.action=='prepare','Time limit requires prepare')
        require(not a.durable or a.field_hours,'Durable preparation requires --field-hours')
        require(a.reports is None or (a.action=='watch' and a.field and 1<=a.reports<=59),
                'Need an authenticated watch with 1 to 59 reports')
        require(not (a.calendar or a.end_visit) or (a.field and a.action in ('snapshot','watch')),
                'Calendar and end-visit require field activation')
        require(a.max_client_dbm is None or a.action=='prepare','Drive ceiling requires local prepare')
        require(a.client_dbm is None or (a.field and a.action in ('snapshot','watch')),
                'Client drive requires a field snapshot or watch')
        require(a.action=='plan' or not a.scenario,'Scenarios require plan')
        require(a.action in ('compare','receipts') or a.reference is None,'Reference requires compare or receipts')
        target=binding(a.twin,a.node,a.generation,a.plan_version)
        image=desired_image(a.twin,target,a.manifest,a.plan_version)
        if a.action=='history':
            require(a.client_label and not (a.visit or a.field or a.extended),'History requires only a label and plan')
            out=ledger.history(a.folder,target,a.client_label,'virtual' if a.virtual else 'bench')
            print(json.dumps(out,sort_keys=True,indent=2))
            return
        if a.action=='prepare':
            require(field_port is not None and not (a.virtual or a.visit or a.extended),
                    'Requires local ownership of the T096 and a fresh private visit path')
            require(not a.folder.exists(),'Visit path already exists')
            occupied={field.load_visit(path,target)[1] for path in a.apart_from}
            require(len(occupied)<32,'No remaining rendezvous centers')
            with redirect_stdout(sys.stderr), field_port('T') as port:
                ceiling=-9 if a.max_client_dbm is None else a.max_client_dbm
                expiry=field.prepare(port,a.folder,target,ceiling,a.field_hours or 0,occupied,client_label=a.client_label,durable=a.durable)
            print(json.dumps(dict(listening=True,expires=expiry,max_client_dbm=ceiling)))
            return
        require(not a.extended or a.field,'Extended selection requires --field')
        require(not a.visit or (a.field and not a.virtual),'Visit keys are only for live field captures')
        if a.action in ('snapshot','watch'):
            if a.field:
                require(a.virtual or (field_port is not None and a.visit),'Need an authorized tower and visit')
                visit=None if a.virtual else field.load_visit(a.visit,target,client_label=a.client_label)
                if a.record_to:
                    ledger.initialize(a.record_to)
                doc=collect_field(a.action,target,a.folder,50 if a.extended else 16,
                                  None if a.virtual else field_port,visit,
                                  -9 if a.client_dbm is None else a.client_dbm,
                                  a.calendar or 'base',a.reports,a.end_visit,client_label=a.client_label)
                if a.visit and replay(doc,target)['received']:
                    field.note_visit(a.visit,doc)
            else:
                require(a.virtual or attach is not None,'Use --virtual or an authorized bench adapter')
                doc=collect(a.action,target,a.folder,None if a.virtual else attach)
            require(image==desired_image(a.twin,target,a.manifest,a.plan_version),
                    'Desired image changed during capture')
        else:
            require(not (a.virtual or a.field or a.visit),'Origin comes from the observation')
            doc=json.loads((a.folder/'tower.json').read_text())
        if a.record_to:
            log_request(a.record_to,doc,target,image,a.client_label)
        if a.action=='receipts':
            require(a.reference is not None,'Specify --reference PREVIOUS')
            previous=json.loads((a.reference/'tower.json').read_text())
            totals=closed_watch(previous,doc,target)
            if a.json:
                print(json.dumps(dict(totals,origin=doc['origin'],binding=target,
                                      sha256=previous['sha256'],witness_sha256=doc['sha256']),indent=2))
            else:
                print(f"{doc['origin']}  {totals['session']}  {totals['confirmed']}/{totals['planned']} "
                      f"confirmed  UL {totals['uplink_confirmed']}  DL {totals['downlink_confirmed']}  "
                      f"witness {totals['witness']}")
            return
        if a.action=='compare':
            require(a.reference is not None,'Specify --reference RUN')
            result=compare(doc,json.loads((a.reference/'tower.json').read_text()),target)
        elif a.action=='verify':
            require((a.folder/'witness.jsonl').exists(),'No client witness. Use replay for tower-only evidence.')
            result=verify(doc,target,a.folder/'witness.jsonl')
        elif a.action=='plan':
            result=planning(doc,target,image['sites'],a.clients,a.interval)
            result['regional']=[regional(path,a.from_site,a.clients,result['expected'],a.interval)
                                for path in a.scenario]
        else:
            result=replay(doc,target)
            if a.action=='inspect':
                result['rows']=result['rows'][-1:]
                stamp=result['rows'][0].get('host_rx_ns')
                result['age_s']=round((time.time_ns()-stamp)/1e9,1) if stamp else None
            if a.action=='trace':
                result['rows']=[dict(beat=w['beat'],status=w['status'],exceptions=w.get('exceptions'))
                                for w in result['rows']]
        result.update(desired_image=image,origin=doc['origin'],binding=target,sha256=doc['sha256'])
        if a.json or a.action in ('verify','trace'):
            print(json.dumps(result,sort_keys=True,indent=2))
        else:
            print(f"{doc['origin']}  {target['plan']}/{target['hostname']}  "
                  f"{target['home']} site {target['site']}  {result['session']}")
            if a.manifest:
                print('Desired config matches manifest. Installed config unknown.')
            display(result)
    except (ValueError,KeyError,IndexError,TypeError,AssertionError,OSError,struct.error,sqlite3.Error) as exc:
        parser.error(str(exc) or 'Unusable evidence')


if __name__=='__main__':
    main()
