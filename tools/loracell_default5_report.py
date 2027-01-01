#!/usr/bin/env python3
# MIT. Copyright (c) 2026 Jonathan Yantis. Generated data CC BY 4.0.
"""Pair offered traffic and count delivery and coexistence per trial before pooling."""
import csv,json,sys
from collections import Counter,defaultdict
from pathlib import Path
from loracell_windows_report import combine
from loracell_windows_run import SEEDS,KEYS
from loracell_residual import admit
from loracell_windows import END,START

LOADS=('light','event','busy','sensors','municipal')
EXTRA=(61343,61353,61356,61359)
BATCHES=('control','civic','residual','qualified','reduced','auto','verification','extra','force')
PILOTS=('admitted','spare','sparePlus','sparePlusLeads','sparePlusAuto','sparePlusAutoblind','sparePlusAutoAll')
PRIMARY=('stock','ten','five','priority','admitted','spare','sparePlus','sparePlusAuto')
INCUMBENT='all_planned all_delivered all_verified proof60 dm10 fresh landed samples alarm180 alarm_n regional60 regional_wanted urgent_n urgent_verified'.split()

def source(folder,partial):
    trials={}
    stamps={}
    for name in BATCHES:
        for f in sorted((folder/name).glob('*.json')):
            r=json.loads(f.read_text())
            arm,load,g,s=r['mode'],r['load'],r['graph'],r['seed']
            key=load,g,s
            assert (key,arm) not in trials
            assert r['boards']==28 and r['hours']==2
            c=Counter(r['counts'])
            assert c['slots']==(23040 if arm not in ('stock','ten') else 11520)
            assert 0<c['proof60']<=c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
            assert c['alarm_n']==384 and c['samples']==40*r['clients']
            stamp=tuple(r[k] for k in KEYS if k!='crew_trace')
            assert stamps.setdefault(key,stamp)==stamp,(key,arm)
            if arm in PILOTS:
                assert c['tak_n']==264 and c['points']==12 and c['point_listeners']==72
                assert 0<=c['tak_60']<=c['tak_ack']<=c['tak_delivery']<=c['tak_sent']<=c['tak_n']-c['tak_blocked']
                assert c['fix_offers']==5760
                assert stamps.setdefault(('crew',s),r['crew_trace'])==r['crew_trace']
                if 'Auto' in arm:
                    level='full' if arm=='sparePlusAutoAll' else admit([c['learn_up8'],c['learn_up12']],[c['learn_down8'],c['learn_down12']])
                    assert c['full']==(level=='full') and c['active']==(level!='closed')
                    assert c['viewer_us']==(END-START)*(84 if c['full'] else 74)
                    assert c['fix_n']==(5760 if c['full'] else 960)
                if arm.endswith('blind'):assert c['tak_ack']==0 and c['discarded']>0
            trials[key,arm]=r
    if not partial:
        expected={((l,g,s),p) for g in ('ring','line','star') for s in SEEDS for l in LOADS for p in PRIMARY}
        expected|={((l,g,s),p) for p in ('sparePlusLeads','sparePlusAutoAll') for g in ('ring','line','star') for s in SEEDS for l in ('sensors','municipal')}
        expected|={((l,'ring',s),p) for s in EXTRA for l in LOADS for p in ('priority','sparePlusAuto')}
        expected.add((('busy','ring',61305),'sparePlusAutoblind'))
        assert set(trials)==expected,expected-set(trials)
    return trials

def gates(c,b):
    address=c['tak_60']*100>=95*c['tak_n'] and c['tak_ack']*100>=99*c['tak_n']
    position=100*c['worst60_gap']<=5*(END-START) and 100*c['fresh120_us']>=99*c['viewer_us']
    points=100*c['point60']>=95*c['point_listeners'] and 100*c['point_all']>=90*c['points']
    coexist=c['alarm180']>=b['alarm180'] and all(
        100*(b[n]-c[n])<=c[d] and b[d]==c[d] for n,d in
        (('proof60','all_planned'),('fresh','samples'),('regional60','regional_wanted')))
    return (address,position,points,coexist)

def score(pairs):
    rows=[r for r,b in pairs]
    arm=rows[0]['mode']
    x=combine(rows)
    for k in ('tak_desk','tak_desk_pct','tak60','tak60_pct','workload','profile','outer_decoded'):
        x.pop(k,None)
    x['peak_s']=round(max(r['counts']['peak_us'] for r in rows)/1e6,3)
    x['missed_alarms']=x['alarm_n']-x['alarm180']
    x['missed_proofs']=x['all_planned']-x['all_verified']
    if arm not in PILOTS:return x
    checks=Counter()
    total=Counter()
    worst=0
    delta=Counter()
    for r,b in pairs:
        c=Counter(r['counts'])
        ref=Counter(b['counts'])
        total.update(c)
        flags=gates(c,ref)
        checks.update(dict(zip(('address_runs','tracking_runs','points_runs','coexist_runs'),map(int,flags))))
        checks['all_runs']+=all(flags)
        checks['joint_runs']+=all(flags) and 100*c['all_verified']>=99*c['all_planned']
        checks['unchanged_runs']+=all(c[k]==ref[k] for k in INCUMBENT)
        if arm.startswith('spare'):
            assert all(c[k]==ref[k] for k in INCUMBENT),r['load']
            assert all(r['hist'][h]==b['hist'][h] for h in ('proof','dm','sample','outer'))
        checks['full_runs']+=c['fix_n']==5760
        checks['leaders_runs']+=c['fix_n']==960 and c.get('active',1)
        if c['worst60_gap']>=worst:
            worst=c['worst60_gap']
            x['worst_track']=f"{r['graph']}/{r['seed']}/{c['worst_src']}-{c['worst_dst']}"
        for k in ('proof60','alarm180','fresh','regional60','all_verified','tower_us','client_us'):
            delta[k]+=c[k]-ref[k]
    x.update(checks)
    for k in 'tak_blocked tak_sent tak_delivery tak_60 checkin_n checkin_60 checkin_ack help_n help_60 help_ack cancel_n cancel_60 cancel_ack dialog_n dialog_ack probe_n probe_ack points point_all point60 point_listeners fix_offers fix_deferred mail_turns side_refused xml_verified discarded free_up free_down used_up used_down'.split():
        x[k]=total[k]
    for name,n,d in [('tak60_pct','tak_60','tak_n'),('point60_pct','point60','point_listeners'),
                     ('point_all_pct','point_all','points')]:
        x[name]=round(100*total[n]/total[d],5)
    x['worst_track_pct']=round(100*(1-worst/(END-START)),5)
    x['side_peak']=max(r['counts'].get('side_peak',0) for r in rows)
    x['min_est_db']=min(r['counts']['min_db100'] for r in rows)/100
    x['extra_alarms_missed']=-delta['alarm180']
    for key,den in [('proof60','all_planned'),('all_verified','all_planned'),('fresh','samples'),('regional60','regional_wanted')]:
        x[key+'_delta_pp']=round(100*delta[key]/total[den],5)
    x['tx_delta_s_h']=round((delta['tower_us']+delta['client_us'])/len(rows)/4e6,3)
    if 'Auto' in arm:
        for side in ['up','down']:
            mins=[min(r['counts'][f'learn_{side}8'],r['counts'][f'learn_{side}12'])/30 for r in rows]
            x[side+'_min']=round(min(mins),3)
            x[side+'_max']=round(max(mins),3)
    return x

def table(path,rows):
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)

def previous_service(path, data):
    # The published rows expose the DM fingerprint. For other traffic we
    # can verify counts only. Keep the saved schedule and local control separate.
    saved=Path(__file__).resolve().parents[1]/'docs/loracell-refresh/loracell-service-seeds.csv'
    terms=('traffic','policy','plan','load')
    keep=('dynamic','service','range4','plus')
    rows=[]
    with saved.open(newline='') as stream:
        for old in csv.DictReader(stream):
            if tuple(old[k] for k in terms)!=keep:continue
            g,s=old['graph'],int(old['seeds'])
            row=dict(graph=g,seed=s,trace=old['trace'],planned=int(old['all_planned']))
            for name in ('proof60','all_verified','regional60'):
                row['published_'+name]=int(old['lag_all_proof60' if name=='proof60' else name])
            for label,arm in [('rerun','stock'),('proposed','sparePlusAuto')]:
                run=data[('busy',g,s),arm]
                assert run['trace']==old['trace']
                for name in ('all_planned','samples','alarm_n','urgent_n','regional_wanted'):
                    assert run['counts'][name]==int(old[name])
                for name in ('proof60','all_verified','regional60'):
                    row[label+'_'+name]=run['counts'][name]
            rows.append(row)
    assert len(rows)==len({(r['graph'],r['seed']) for r in rows})==12
    table(path/'saved-busy.csv',rows)

def write(folder,partial=False):
    data=source(folder,partial)
    groups=defaultdict(list)
    individual=[]
    for (key,mode),r in sorted(data.items()):
        load,g,s=key
        stage='additional' if s in EXTRA else 'no-receipts' if mode.endswith('blind') else 'primary'
        ref=data.get((key,'priority')) if mode in PILOTS else r
        if ref is None:
            assert partial
            continue
        pairs=groups[stage,load,mode]
        pairs.append((r,ref))
        individual.append(dict(stage=stage,load=load,mode=mode,graph=g,seed=s,
                               **{k:r[k] for k in KEYS if k!='clients'},**score([(r,ref)])))
    out=[]
    for (stage,load,mode),pairs in sorted(groups.items()):
        row=dict(stage=stage,load=load,mode=mode,**score(pairs))
        out.append(row)
        print(*(row.get(k,'-') for k in 'stage load mode trials proof60_pct all_verified_pct missed_alarms fresh_pct address_runs tracking_runs points_runs coexist_runs all_runs full_runs worst_track_pct tak_ack95_s'.split()))
    path=folder/('preview' if partial else 'results')
    path.mkdir(exist_ok=True)
    table(path/'trials.csv',individual)
    table(path/'comparison.csv',out)
    if not partial:
        previous_service(path,data)
        candidate=[row for row in individual if row['mode']=='sparePlusAuto']
        for name in ('all_runs','dm99_runs','joint_runs'):
            print(name,sum(r[name] for r in candidate),'of',len(candidate))
    print(len(individual),'paired observations')
if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions')
    write(Path(sys.argv[1]),'--partial' in sys.argv)
