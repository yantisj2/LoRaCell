# MIT. Generated tables CC BY 4.0.
"""Check pairings, planned denominators and mobile handover measurements."""
import csv,json,math,sys
from collections import Counter,defaultdict
from pathlib import Path
from loracell_moving import signature,SEEDS,H,S,w,START,END,room
from loracell_windows_report import percentile
def pct(n,d):
    return round(100*n/d,4) if d else None

def write(p,rows):
    with p.open('w',newline='') as f:
        table=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        table.writeheader()
        table.writerows(rows)

def pool(rows):
    totals=Counter()
    counts=Counter()
    hist=defaultdict(Counter)
    for r in rows:
        c=Counter(r['c'])
        for k,v in r['hist'].items():hist[k].update({int(a):n for a,n in v.items()})
        checks=w.passes(c)
        counts.update(dict(zip(('message_pass','track_pass','point_pass'),map(int,checks))))
        counts['pass_all']+=all(checks)
        counts['leader_floor_pass']+=c['essential_min']>=.95*2*H
        counts['budget_pass']+=c['site_budget_ok']
        totals.update(c)
    c=totals
    x=dict(trials=len(rows),**counts)
    for k in ('dm','check','help','cancel','status','chat'):
        for suf in ('n','60','ack','got','blocked'):x[k+'_'+suf]=c[k+'_'+suf]
    for k in 'point_n point60 points point180 gateway_n gateway_60 packmove_n packmove_60 offers_fix desk_fix xml overflow overflow_side evictions shed'.split():x[k]=c[k]
    x.update(early=pct(c['dm_60'],c['dm_n']),confirmed=pct(c['dm_ack'],c['dm_n']),
        leader=pct(c['leader_fresh'],12*H*len(rows)),member=pct(c['member_fresh'],84*H*len(rows)),
        worst=pct(min(r['c']['worst_us'] for r in rows),2*H),
        worst_essential=pct(min(r['c']['essential_min'] for r in rows),2*H),
        local=pct(c['local_fresh'],c['local_time']),remote=pct(c['remote_fresh'],c['remote_time']),
        point_rate=pct(c['point60'],c['point_n']),peak=round(max(r['c']['site_hour_us'] for r in rows)/S,2))
    for k in ['total_tx','supplement','down_tx','grant_tx','user_tx','relay_tx']:
        x[k+'_s_h']=round(c[k]/S*3600/(8400*len(rows)),2)
    for k,den in [('receipt','dm_n'),('gateway','gateway_n'),('packmove','packmove_n')]:
        for q in [50,95]:x[k+str(q)]=percentile(hist[k],c[den],q) if c[den] else None
    return x

def analyze(base):
    cities={s:json.loads((base/'city'/f'city-{s}.json').read_text()) for s in SEEDS}
    output=base/'results'
    output.mkdir(exist_ok=True)
    seen={}
    groups=defaultdict(list)
    trials=[]
    for stage in ('runs','fallback','guarded','noack','stable'):
        for p in sorted((base/stage).glob('*.json')):
            row=json.loads(p.read_text())
            s,r,m,x=[row[k] for k in ('seed','radios','mode','scene')]
            stamp=row['trace'],row['motion'],row['city_trace'],row['city_slots']
            key=(s,stage=='stable')
            assert seen.setdefault(key,stamp)==stamp
            assert row['city_trace']==cities[s]['trace'] and row['city_slots']==signature(cities[s]['slots'])
            c=Counter(row['c'])
            assert c['offers_fix']==25920 and c['dm_n']==816 and c['point_n']==288 and c['gateway_n']==36
            assert c['packmove_n']==(0 if stage=='stable' else 24)
            assert c['dm_ack']==sum(row['hist'].get('receipt',{}).values())
            if stage=='noack':assert c['dm_ack']==0 and c['suppressed']>0
            if stage in ('fallback','guarded'):stage_name='runs'
            else:stage_name=stage
            groups[stage_name,x,m,r].append(row)
            trials.append(dict(stage=stage_name,scene=x,mode=m,radios=r,seed=s,trace=row['trace'],motion=row['motion'],
                city_trace=row['city_trace'],slot_trace=row['city_slots'],worst_pair=row['worst_pair'],**pool([row])))
    summary=[]
    intervals=[]
    for (stage,scene,m,r),runs in sorted(groups.items()):
        if stage=='runs':
            assert sorted(a['seed'] for a in runs)==list(SEEDS)
        summary.append(dict(stage=stage,scene=scene,mode=m,radios=r,**pool(runs)))
        if stage!='runs':continue
        for minute in range(0,120,5):
            z=Counter()
            for a in runs:
                for j in range(minute,minute+5):z.update(a['stats'].get(str(j),{}))
            intervals.append(dict(mode=m,scene=scene,radios=r,minute=minute,
                leader=pct(z['leader'],len(runs)*300*S*6),member=pct(z['member'],len(runs)*300*S*42),
                plans=z['plans'],early=z['early'],free_uplink=z['free1']/len(runs)/5,used_uplink=z['used1']/len(runs)/5,
                **{k:z[k] for k in ['tier10','tier15','tier30','restricted']}))
    assert len([a for a in summary if a['stage']=='runs'])==20
    assert len(trials)==180 and len(summary)==28
    assert len({(r['stage'],r['scene'],r['mode'],r['radios'],r['seed']) for r in trials})==180
    write(output/'profiles.csv',summary)
    write(output/'trials.csv',trials)
    write(output/'intervals.csv',intervals)
    cityrows=[]
    for folder in ['city','replay-2-0','replay-3-0','replay-2-1','replay-3-1']:
        for p in sorted((base/folder).glob('*.json')):
            a=json.loads(p.read_text())
            s=a['seed']
            c,b=a['counts'],cities[s]['counts']
            assert a['trace']==cities[s]['trace'] and c['samples']==33280
            tests=[c['alarm180']>=b['alarm180']]
            d={}
            for k,n in [('proof60','all_planned'),('regional60','regional_wanted'),('fresh','samples')]:
                assert c[n]==b[n]
                d[k+'_pp']=round((c[k]-b[k])*100/c[n],5)
                tests.append(100*(b[k]-c[k])<=c[n])
            cityrows.append(dict(arm=folder,seed=s,trace=a['trace'],protected=int(all(tests)),**d,**{k:c[k] for k in
                'all_planned all_verified submitted proof60 samples fresh regional60 regional_wanted alarm180 alarm_n urgent_n urgent_verified'.split()},
                **a.get('check',{}),plans_halfhours=a['plans_30'],samples_halfhours=a['samples_30']))
    assert len(cityrows)==24
    write(output/'municipal.csv',cityrows)
    print(len(trials),'mobile runs and',len(cityrows),'municipal runs')
    for a in summary:
        print(*[a[k] for k in 'stage scene mode radios pass_all early confirmed receipt95 leader member worst_essential point_rate gateway95 packmove95 total_tx_s_h peak'.split()])

if __name__=='__main__':
    if not __debug__:raise SystemExit('Assertions required')
    analyze(Path(sys.argv[1]))
