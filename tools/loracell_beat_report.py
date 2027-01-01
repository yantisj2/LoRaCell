# Copyright (c) 2026 Jonathan Yantis. MIT. Generated measurements CC BY 4.0.
"""Fail closed on mismatched schedules, denominators or offered loads."""
from collections import Counter
from itertools import product
import csv
import json
from pathlib import Path
import sys

from loracell_default5_report import score, table, KEYS, admit, START, END, INCUMBENT
from loracell_windows_report import percentile
from loracell_beat_stress import LOADS, MODES, SEEDS, GRAPHS, ARMS
from loracell_beat_pressure import ALL, BLIND
from loracell_beat_guarded import GUARDED, LOADS as SHORT

COUNTERS = ('retries','transmissions','timer_reopened','timer_probes','timer_cached_receipts')
SCHEDULES = ALL + tuple(product(GUARDED,MODES))


def key(arm,mode):
    return mode if arm=='ten' else arm


def read(root,arm,mode,load,g,s):
    path = root/arm
    if arm in ARMS:
        path /= 'runs'
    r = json.loads((path/f'{load}-{mode}-{g}-{s}.json').read_text())
    assert (r['load'],r['mode'],r['graph'],r['seed'],r['boards'],r['hours'])==(load,mode,g,s,28,2)
    c = Counter(r['counts'])
    beat = 10 if arm=='ten' else 2.5 if arm in ('guard25','fast25','quarter') else 5
    # The legacy runner selects its 5 s code path before the calendar override.
    # Verify actual turns independently of that internal selection.
    assert c['slots']==16*7200/beat and c['clients']==r['clients']
    assert c['clients']==(1248 if load in ('municipal','sensors') else 416)
    assert c['alarm_n']==384 and c['samples']==40*r['clients']
    assert c['proof60']<=c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
    for hist,count in [('dm','all_delivered'),('proof','all_verified'),('sample','landed')]:
        assert sum(r['hist'][hist].values())==c[count]
    if 'regional' in r['hist']:
        groups = r['hist']['regional']
        assert sum(groups.values())==c['regional_heard']
        assert sum(n for t,n in groups.items() if int(t)<=600)==c['regional60']
    if mode.startswith('spare'):
        assert (c['tak_n'],c['fix_offers'],c['points'],c['point_listeners'])==(264,5760,12,72)
        assert c['tak_60']<=c['tak_ack']<=c['tak_delivery']<=c['tak_sent']<=264-c['tak_blocked']
        assert sum(r['hist'].get('tak_ack',{}).values())==c['tak_ack']
        level = admit([c['learn_up8'],c['learn_up12']],[c['learn_down8'],c['learn_down12']])
        assert c['full']==(level=='full') and c['active']==(level!='closed')
        assert c['viewer_us']==(END-START)*(84 if c['full'] else 74)
        assert c['fix_n']==(5760 if c['full'] else 960)
    return r


def summarize(arm,mode,pairs):
    x = score(pairs)
    rows = [r for r,b in pairs]
    x.update(policy=key(arm,mode),atak=int(mode.startswith('spare')),beat_s=7200*16*len(rows)/x['slots'])
    if 'regional' in rows[0]['hist']:
        hist = Counter()
        for row in rows:
            hist.update({int(k):v for k,v in row['hist']['regional'].items()})
        for q in (50,95):
            x[f'group{q}_s'] = percentile(hist,x['regional_wanted'],q)
        for k in COUNTERS:
            x[k] = sum(row['counts'][k] for row in rows)
    if x['atak']:
        for k in ('access_attempts','access_us','broadcast_us','tak_relay_us'):
            x[k] = sum(r['counts'].get(k,0) for r in rows)
        for k in ('checkin','dialog','help','cancel','probe'):
            hist = Counter()
            for r in rows:
                hist.update({int(t):n for t,n in r['hist'].get(k+'_ack',{}).items()})
            assert sum(hist.values())==x[k+'_ack']
            x[k+'_ack95_s'] = percentile(hist,x[k+'_n'],95)
    return x


def comparison(x,b):
    d = dict(tx_change_pct=round(100*(x['total_s_h']/b['total_s_h']-1),3),
             extra_missed_alarms=b['alarm180']-x['alarm180'])
    for k in ('dm50_s','outer50_s','dm95_s','proof95_s','sample95_s','tak_ack95_s'):
        if x.get(k) is not None and b.get(k) is not None:
            d[k+'_change'] = round(x[k]-b[k],1)
    for k in ('all_verified','proof60','fresh','regional60'):
        d[k+'_change_pp'] = round(x[k+'_pct']-b[k+'_pct'],5)
    return d


def protected(x,b):
    return x['alarm180']>=b['alarm180'] and all(
        100*(b[k]-x[k])<=x[n] for k,n in
        [('proof60','all_planned'),('fresh','samples'),('regional60','regional_wanted')])


def analyze(root):
    out = root/'results'
    out.mkdir(exist_ok=True)
    with Path('docs/five-second/data/service/trials.csv').open() as f:
        archived = {(r['load'],r['graph'],int(r['seed']),r['mode']):r for r in csv.DictReader(f)
                    if r['stage']=='primary' and r['mode'] in ('stock','ten',*MODES)}
    assert len(archived)==240
    stamps,crew,reference = {},{},{}
    trials,summary,deltas,blind = [],[],[],[]
    for panel,loads,graphs,arms in [('fixed',LOADS,GRAPHS,ALL),('pressure',SHORT,('ring',),SCHEDULES)]:
        for load in loads:
            by_policy = {}
            for arm,mode in arms:
                pairs,items = [],[]
                for g,s in product(graphs,SEEDS):
                    other = panel=='pressure' and load!='pressure' and arm not in GUARDED and mode==MODES[1]
                    if other:
                        continue
                    r = read(root/panel,arm,mode,load,g,s)
                    c = r['counts']
                    stamp = tuple(r[k] for k in KEYS if k!='crew_trace')
                    assert stamps.setdefault((load,g,s),stamp)==stamp
                    if mode==MODES[1]:
                        assert crew.setdefault(s,r['crew_trace'])==r['crew_trace']
                        b = by_policy[arm,MODES[0]][g,s][0]
                    else:
                        b = r
                    x = summarize(arm,mode,[(r,b)])
                    if panel=='fixed' and arm in ('ten','five'):
                        old = archived.pop((load,g,s,mode))
                        assert stamp[:-1]==tuple(old[k] for k in KEYS if k not in ('clients','crew_trace'))
                        for k in (*INCUMBENT,'total_s_h','outer50_s','dm95_s','proof95_s','tak_ack','tak_n'):
                            assert float(old[k])==x[k],(load,g,s,mode,k,old[k],x[k])
                    token = (load,g,s,arm,mode)
                    if token in reference:
                        prev = reference[token]
                        assert all(prev[k]==x[k] for k in (*INCUMBENT,'total_s_h','dm95_s','proof95_s'))
                    reference[token] = x
                    by_policy.setdefault((arm,mode),{})[g,s] = (r,x)
                    pairs.append((r,b))
                    main = by_policy['ten','stock'][g,s][1]
                    items.append(dict(panel=panel,load=load,graph=g,seed=s,
                        **{k:r[k] for k in KEYS if k!='clients'},**x,**comparison(x,main),
                        protects_stock=int(protected(x,main))))
                if not pairs:
                    continue
                trials.extend(items)
                x = summarize(arm,mode,pairs)
                if arm=='ten' and mode=='stock':
                    stock = x
                summary.append(dict(panel=panel,load=load,**x,**comparison(x,stock),
                    protects_stock=sum(i['protects_stock'] for i in items),
                    extra_alarm_runs=sum(i['extra_missed_alarms']>0 for i in items),
                    faster_outer=sum(i['outer50_s_change']<0 for i in items),
                    faster_tail=sum(i.get('dm95_s_change',0)<0 for i in items)))
            for (arm,mode),values in by_policy.items():
                for base,variant in [('ten','stock'),('five',mode),('quarter',mode)]:
                    if (base,variant) not in by_policy or (base,variant)==(arm,mode):
                        continue
                    for (g,s),(_,x) in values.items():
                        b = by_policy[base,variant][g,s][1]
                        deltas.append(dict(panel=panel,load=load,graph=g,seed=s,policy=x['policy'],
                            atak=x['atak'],baseline=b['policy'],**comparison(x,b)))
    assert not archived
    for arm in ('five',*ARMS,*GUARDED):
        r = read(root/'pressure',arm,BLIND,'busy','ring',SEEDS[0])
        c = Counter(r['counts'])
        assert stamps['busy','ring',SEEDS[0]]==tuple(r[k] for k in KEYS if k!='crew_trace')
        assert crew[SEEDS[0]]==r['crew_trace'] and c['tak_delivery']>0 and c['discarded'] and not c['tak_ack']
        blind.append(dict(policy=arm,planned=c['tak_n'],delivered=c['tak_delivery'],
                          discarded=c['discarded'],confirmed=c['tak_ack']))
    assert len(trials)==736 and len(blind)==6
    for file,records in [('profiles',summary),('trials',trials),('paired',deltas),('negative',blind)]:
        table(out/(file+'.csv'),records)
    print(len(trials),'matched runs, 240 archived checks,',len(blind),'no-receipt controls')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    analyze(Path(sys.argv[1]))
