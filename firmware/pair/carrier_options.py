# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
"""Airtime and carrier availability only. No simulated data or receipt credit."""
from collections import Counter
import json
from carrier import TRAIN, LIMIT, audit, calendar, layout, rf


def repeat_budget():
    # Duplicate at +224 ms, 144 ms after each primary command. The copy
    # uses another center. Even SF8 4/7 leaves both neighboring guards.
    order=list(range(32))
    base=calendar(LIMIT,order)
    normal=audit(base)
    booked=Counter()
    for _,_,_,air,n,_ in base:
        booked[n//30]+=air
    short={}
    extra=0
    copies=[]
    for b in range(TRAIN+LIMIT):
        t,_,_,ch,_,air,_=layout(b*30,order)
        copies.append((t+144000,'H',(ch+8)%32,air,b*30,0))
        if b>=TRAIN:
            extra+=air
            excess=max(0,booked[b]+air-5000000)
            # One adjustable uplink (position 9) per active beat.
            _,sf,length,*_=layout(b*30+9,order)
            assert (sf,length)==(9,104)
            short[b]=max(sz for sz in range(16,length+1) if rf(sf,length)-rf(sf,sz)>=excess)
    adjusted=[]
    for t,r,ch,air,n,k in base:
        if n%30==9 and not k:
            air=rf(9,short[n//30])
        adjusted.append((t,r,ch,air,n,k))
    both=sorted(adjusted+copies)
    lean=audit(both)
    used=sum(booked[b] for b in short)
    cap=LIMIT*10_000_000
    data=sum(layout(n,order)[2] for _,_,_,_,n,k in base if not k and n%30)
    cut=sum(104-size for size in short.values())
    return dict(primary_pct=100*used/cap,additional_s=extra/1e6,
                repeat_pct=100*(used+extra)/cap,repeat_max_beat_us=max(
                    booked[b]+layout(b*30,order)[5] for b in short),
                reduced_pct=100*sum(v for _,_,_,v,n,_ in both if n>=TRAIN*30)/cap,
                adjusted_sizes=dict(Counter(short.values())),data_frame_bytes=data,
                removed_bytes=cut,removed_pct=100*cut/data,primary=normal,repeated=lean)


def availability(loss,conditional):
    """Long-run opportunity fraction, assuming a healthy clock and fixed slots.

    The client needs five consecutive received primaries for the next
    holdover. Primary erasures are independent between beats. 'conditional'
    is P(copy lost | primary lost) within a beat. No assumption of independent
    losses inside the beat. Excludes acquisition and rejoin outages.
    """
    ready=(1-loss)**5
    return dict(strict=1-loss,one_miss=1-loss*(1-ready),
                two_opportunities=1-loss*conditional,
                crossover_conditional_loss=1-ready)


def withhold(path):
    """For each eligible beat, predict all deadlines without that beat's carrier.

    Each query starts from the actual recorded history. No missing transmission
    is counted as real and no packet reception or receipt is inferred.
    """
    import subprocess
    import tempfile
    from pathlib import Path
    from carrier import score, summarize
    result=score(path)
    if not result['complete']:
        raise ValueError('Need a complete, reconciled trace')
    rows={}
    for line in path.read_text().splitlines():
        _,role,msg=json.loads(line)
        if role=='T' and msg[:2] in ('C ','P '):
            kind,token,num,*fields=msg.split()
            rows[kind,int(num)]=list(map(int,fields))
    data=[]
    for b in range(result['planned_pilots']):
        c=rows['C',b]
        data.append(' '.join(map(str,[b,c[0],c[1],*c[5:8]])))
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'probe'
        subprocess.run(['cc','-O2','-std=c11','-Wall','-Wextra','-Werror',
                        '-I../htv4/main','-I../../tools/loracell_r2',
                        'hold_probe.c','plan.c','-o',exe,'-lm'],cwd=here,check=True)
        out=subprocess.check_output([exe],text=True,input='\n'.join(data)+'\n')
    samples=[]
    by_beat={}
    for line in out.splitlines():
        b,*ticks=map(int,line.split())
        assert len(ticks)==29 and b not in by_beat
        errors=[]
        for n,tick in enumerate(ticks,start=30*b+1):
            t,_,_,_,_,duration,_=layout(n,range(32))
            due=t+(duration+30000 if n%2==0 else 0)
            sec,us=divmod(due,1000000)
            base=rows['P',sec][0]
            width=(rows['P',sec+1][0]-base)&0xffffffff
            if 15992000<=width<=16008000 and rows['P',sec+1][1]:
                errors.append(((tick-base)&0xffffffff)*1e9/width-us*1000)
        samples.extend(errors)
        by_beat[b]=summarize(errors)
    return dict(eligible=len(by_beat),total=result['seconds']//10,
                unscored=29*len(by_beat)-len(samples),target=summarize(samples),
                missed={b:by_beat.get(b) for b in result['missed_carriers']})


if __name__=='__main__':
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path,nargs='?')
    path=parser.parse_args().capture
    report=dict(budget=repeat_budget(),availability=[
        dict(loss=p,conditional=q,**availability(p,q))
        for p in (.01,.02,.05,.10) for q in (p,.25,.75)])
    if path:report['withheld']=withhold(path)
    print(json.dumps(report,indent=2))
