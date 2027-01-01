# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Compare completed two-board QK5 captures to their schedule and locate missed exchanges."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from carrier import SECOND, TRAIN, layout, score
from score import distribution
from timing_check import FIXTURE, RESERVE_US, diagnose, verify_recording, ticks


def check_retries(outcomes):
    """Offline only. Replace the next beat's matching turn with one retry.

    Determine the replacement from the failure of the preceding turn alone.
    The new packet that would have used that turn is displaced. Never borrow
    across a capture boundary or award the same turn to two messages.
    """
    count=Counter(originals=0,first_confirmed=0,retries=0,recovered=0,no_fit=0)
    pending={}
    for n,profile,ok in outcomes:
        earlier=pending.pop(n,None)
        if earlier is not None:
            if earlier==profile:
                count.update(retries=1,recovered=int(ok))
                continue
            count['no_fit']+=1
        count.update(originals=1,first_confirmed=int(ok))
        if not ok:
            pending[n+30]=profile
    count['no_fit']+=len(pending)
    count['eventual']=count['first_confirmed']+count['recovered']
    assert count['originals']==count['first_confirmed']+count['retries']+count['no_fit']
    return count


def study(paths):
    if not paths or not __debug__:
        raise ValueError('supply captures with assertions enabled')
    totals=Counter()
    replay=Counter()
    windows=Counter()
    labels=set()
    links=defaultdict(Counter)
    excess=defaultdict(list)
    failed=[]
    blocks=[]
    witness=[]
    missing_witness=0
    active=scheduled=sent=0
    for path in paths:
        r=score(path)
        if not r['complete']:
            raise ValueError('incomplete capture, inspect with carrier.py')
        lines=path.read_text().splitlines()
        events={}
        blind=[]
        for line in lines:
            _,role,msg=json.loads(line)
            if role=='plan':
                plan=msg
            elif msg.startswith(('P ','C ','L ')):
                kind,_,n,*fields=msg.split()
                events[role,kind,int(n)]=list(map(int,fields))
            if role=='plan' or msg=='ARMED' or msg.startswith(('L ','END ')) or (
                    role=='H' and msg.startswith('C ')):
                blind.append(json.dumps([0,role,msg]))
        if plan['id'] in labels:
            raise ValueError('repeated run ID')
        labels.add(plan['id'])
        diagnostic=diagnose(blind,FIXTURE)
        sidecar=path.with_suffix('.timing.json')
        recorded=None
        if sidecar.exists():
            recorded=json.loads(sidecar.read_text())
            verify_recording(diagnostic,recorded)
        windows.update(diagnostic['decisions'])
        estimates={n:e for w in diagnostic['windows'] for n,e,_ in w['samples']}
        totals.update(r['counts'])
        active+=r['seconds']
        scheduled+=round(r['scheduled_rf_s']*SECOND)
        sent+=round(r['sent_model_rf_s']*SECOND)
        blocks.append(dict(block=len(blocks)+1,mode=r['client_mode'],counts=r['counts'],
                           timing=diagnostic['decisions'],recorded=recorded is not None,
                           recorded_reserve_us=recorded.get('reserve_us',1) if recorded else None,
                           recorded_windows=recorded['decisions'] if recorded else None,
                           model_pct=r['model_pct'],missed_carriers=r['missed_carriers'],
                           injected=r['injected'],holdover=r['holdover']['beats'],
                           muted=r['muted_beats'],trigger=r['compare'],pps=r['pps'],
                           unscored_commands=r['unscored_commands'],unscored_pps=r['unscored_pps'],
                           tower_exceptions=r['tower_5us_exceptions'],
                           minimum_gap_us=r['minimum_return_gap_us']))
        outcomes=[]
        for n in range(30*TRAIN,30*(TRAIN+plan['beats'])):
            beat,i=divmod(n,30)
            if not i:
                continue
            at,sf,size,a,b,air,ack=layout(n,plan['order'])
            origin,peer=('T','H') if i%2 else ('H','T')
            rows={key:events[key,'L',n] for key in 'HT'}
            start=at+(air+30000 if peer=='T' else 0)
            sec,us=divmod(start,SECOND)
            p=events['T','P',sec][0]
            width=ticks(events['T','P',sec+1][0],p)
            rate={'H':events['H','C',beat][4]}
            t=rows['T']
            offset=None
            if 15992000<=width<=16008000 and 1 in t[6:8]:
                rate['T']=width
                offset=ticks(t[11],p)*SECOND/width-us
            if n in estimates:
                if offset is None:
                    missing_witness+=1
                else:
                    witness.append(abs(estimates[n]-offset))
            success=False
            for leg,(src,dst,ch,duration) in enumerate(((origin,peer,a,air),(peer,origin,b,ack))):
                tx,rx=rows[src],rows[dst]
                if not (tx[4+leg] and tx[6+leg]==1):
                    break
                irq=rx[6+leg]
                ok=bool(rx[4+leg] and irq==2)
                name='receipt' if leg else 'data'
                for key in (src+'>'+dst,src+'>'+dst+' '+name,'SF'+str(sf),'channel '+str(ch)):
                    links[key].update(sent=1,missed=int(not ok))
                # Command to TxDone includes device and ramp delay. This is
                # a timing proxy and cannot measure radiated signal duration.
                delta=None
                if src in rate:
                    stamp=tx[10 if src=='H' else 11]
                    delta=ticks(tx[8+leg],stamp)*SECOND/rate[src]-duration
                    excess[src].append(delta)
                if not ok:
                    reason={66:'CRC',512:'timeout',0:'no IRQ',2:'payload mismatch'}.get(irq,'other')
                    failed.append(dict(block=len(blocks),seq=n,leg=name,src=src,dst=dst,sf=sf,
                                       bytes=16 if leg else size,channel=ch,khz=902600+800*ch,
                                       irq=irq,reason=reason,tx_done_minus_model_us=delta,
                                       trigger_us=offset if src=='T' else tx[12:14],
                                       muted=beat in r['muted_beats']))
                    break
                success=bool(leg)
            outcomes.append((n,(origin,sf,size),success))
        assert len(outcomes)==r['counts']['planned']
        assert sum(x[-1] for x in outcomes)==r['counts']['confirmed']
        replay.update(check_retries(outcomes))
    assert totals['planned']==replay['originals']+replay['retries']
    assert totals['confirmed']==replay['eventual']
    assert totals['data_tx']+totals['receipt_tx']==sum(links[d]['sent'] for d in ('H>T','T>H'))
    return dict(blocks=blocks,active_s=active,counts=totals,
                first_pct=100*totals['confirmed']/totals['planned'],
                above_999=totals['confirmed']*1000>999*totals['planned'],
                scheduled_model_pct=scheduled/(active*10000),sent_model_pct=sent/(active*10000),
                tx_done_minus_model_us={k:distribution(v) for k,v in excess.items()},
                reserve_us=RESERVE_US,diagnostic_windows=windows,diagnostic_abs_error_us=distribution(witness),
                estimates_without_witness=missing_witness,links=links,rx_failures=failed,
                offline_replacement=replay)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('captures',nargs='+',type=Path)
    result=study(cli.parse_args().captures)
    print(json.dumps(result,indent=2))
