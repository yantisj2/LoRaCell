# Copyright (c) 2026 Jonathan Yantis. MIT. Original data CC BY 4.0.
"""Score first listener arrival and priority delivery across matched 5 s schedules."""
import json
from collections import Counter
from itertools import product
from pathlib import Path
import sys

from loracell_balanced import LOADS, GRAPHS, SEEDS, OPTIONS
from loracell_beat_report import KEYS, INCUMBENT, table, score, read, percentile, protected, comparison

EXTRA = {'regional':'regional_wanted','urgent':'urgent_n','alarm':'alarm_n'}


def evaluate(name,pairs):
    x = score(pairs)
    x.update(policy=name,atak=int(pairs[0][0]['mode'].startswith('spare')),
             beat_s=7200*16*len(pairs)/x['slots'])
    for kind,den in EXTRA.items():
        hist = Counter()
        for r,b in pairs:
            hist.update({int(a):n for a,n in r['hist'][kind].items()})
        for p in (50,95,99):
            x[f'{kind}{p}_s'] = percentile(hist,x[den],p)
        x[kind+'_in_minute'] = sum(v for k,v in hist.items() if k<=600)
    assert x['regional_in_minute']==x['regional60']
    for k in ('urgent_bypass','idle_echo','retry'):
        x[k] = sum(r['counts'][k] for r,b in pairs)
    return x


def load_row(root,name,load,graph,seed,mode='priority'):
    path = root/name/f'{load}-{mode}-{graph}-{seed}.json'
    r = json.loads(path.read_text())
    c = Counter(r['counts'])
    assert (r['load'],r['graph'],r['seed'],r['mode'],r['boards'])==(load,graph,seed,mode,28)
    assert c['slots']==23040 and c['alarm_n']==c['urgent_n']==384
    assert c['proof60']<=c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
    assert c['all_verified']==sum(r['hist']['proof'].values())
    for k,d in [('regional','regional_heard'),('urgent','urgent_verified')]:
        assert sum(r['hist'][k].values())==c[d]
    if mode.startswith('spare'):
        assert c['tak_n']==264 and c['fix_offers']==5760 and c['point_listeners']==72
        assert c['tak_60']<=c['tak_ack']<=c['tak_delivery']<=c['tak_sent']<=264-c['tak_blocked']
    return r


def analyze(base):
    root = base/'balance'
    out = root/'results'
    out.mkdir(exist_ok=True)
    trials,profiles = [],[]
    for load in (*LOADS,'pressure'):
        graphs = ('ring',) if load=='pressure' else GRAPHS
        cases = tuple(product(graphs,SEEDS))
        source = base/('pressure' if load=='pressure' else 'fixed')
        old = {(g,s):read(source,'five','priority',load,g,s) for g,s in cases}
        stock = {(g,s):read(source,'ten','stock',load,g,s) for g,s in cases}
        pilot = {}
        for name,mode in [(p,'priority') for p in OPTIONS]+[(p,'sparePlusAuto') for p in OPTIONS[1:]]:
            items,pairs = [],[]
            for g,s in cases:
                r = load_row(root,name,load,g,s,mode)
                ref = old[g,s]
                assert all(r[k]==ref[k] for k in KEYS if k!='crew_trace')
                if name=='pilot':
                    assert all(r['counts'][k]==ref['counts'][k] for k in INCUMBENT)
                    assert all(r['hist'][k]==v for k,v in ref['hist'].items())
                b = r
                if mode!='priority':
                    b = load_row(root,name,load,g,s)
                    auto = read(source,'five','sparePlusAuto',load,g,s)
                    assert r['crew_trace']==auto['crew_trace']
                    assert all(r['hist'][h]==b['hist'][h] for h in EXTRA)
                x = evaluate(name,[(r,b)])
                if name=='pilot':
                    pilot[g,s] = x
                incumbent = pilot[g,s]
                main = stock[g,s]['counts']
                delta = comparison(x,incumbent)
                for k in ('regional50_s','regional95_s','urgent95_s','alarm95_s'):
                    if x[k] is not None and incumbent[k] is not None:
                        delta[k+'_change'] = round(x[k]-incumbent[k],1)
                items.append(dict(load=load,graph=g,seed=s,**{k:r[k] for k in KEYS if k!='clients'},
                    **x,**delta,protects_pilot=int(protected(x,incumbent)),protects_stock=int(protected(x,main))))
                pairs.append((r,b))
            trials.extend(items)
            x = evaluate(name,pairs)
            if name=='pilot':
                reference = x
            profiles.append(dict(load=load,**x,**comparison(x,reference),
                protects_pilot=sum(i['protects_pilot'] for i in items),
                protects_stock=sum(i['protects_stock'] for i in items),
                extra_alarm_runs=sum(i['extra_missed_alarms']>0 for i in items),
                **{k+'_faster':sum(i.get(k+'_change',0)<0 for i in items)
                   for k in ('dm95_s','regional50_s','regional95_s','urgent95_s','alarm95_s')}))
    negative = []
    for name in OPTIONS[1:]:
        blind = load_row(root,name,'busy','ring',SEEDS[0],'sparePlusAutoblind')
        pair = load_row(root,name,'busy','ring',SEEDS[0],'sparePlusAuto')
        assert all(blind[k]==pair[k] for k in KEYS)
        c = Counter(blind['counts'])
        assert c['discarded'] and c['tak_delivery']>0 and c['tak_ack']==0
        negative.append(dict(policy=name,seed=SEEDS[0],planned=264,delivered=c['tak_delivery'],
                             discarded=c['discarded'],confirmed=c['tak_ack']))
    assert len(trials)==320 and len(profiles)==30
    table(out/'trials.csv',trials)
    table(out/'profiles.csv',profiles)
    table(out/'negative.csv',negative)
    print('320 paired queue observations, pilot replays and suppressed receipts checked')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    analyze(Path(sys.argv[1]))
