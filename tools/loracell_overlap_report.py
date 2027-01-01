# Copyright (c) 2026 Jonathan Yantis. MIT. Results CC BY 4.0.
"""Require paired routes and offers, keeping every scheduled transfer and listener."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

from loracell_atak_report import stats,signature,write,percentile,S
from loracell_overlap_inputs import PANEL,SCENES,LEVELS
from loracell_moving import DESK


def check(r):
    c = Counter(r['c'])
    assert (r['mode'],r['towers'],r['radios'])==('direct',3,2)
    assert (c['dm_n'],c['points'],c['point_n'],c['offers_fix'],c['extra_fix'])==(816,36,288,25920,12)
    assert (c['gateway_n'],c['packmove_n'],c['all_time'])==(36,24,624*7200*S)
    assert c['dm_ack']==sum(r['hist']['receipt'].values())<=c['dm_got']<=816-c['dm_blocked']
    assert c['site_budget_ok']==(c['site_hour_us']<=1800*S) and r['slack']>=0
    assert not c['supplement'] and c['total_tx']==sum(c[k] for k in ('user_tx','grant_tx','relay_tx','down_tx'))
    assert len(set((t,u) for t,u,a,b in r['transfers']))==36
    bins = Counter((a+99999)//100000 for t,u,a,b in r['transfers'] if a is not None)
    assert bins==Counter({int(k):v for k,v in r['hist']['gateway'].items()})
    hits = defaultdict(dict)
    for i,u,a in r['point_events']:
        assert u not in hits[i] and (a is None or 0<=a<180*S)
        hits[i][u] = a
    assert len(hits)==36 and all(len(v)==8 and DESK in v for v in hits.values())
    assert sum(None not in v.values() for v in hits.values())==c['point180']
    assert sum(a is not None and a<=60*S for i,u,a in r['point_events'])==c['point60']


def summarize(rows):
    out = stats(rows)
    changes,delays,points = [],[],[]
    for r in rows:
        times = defaultdict(list)
        for t,u,a,b in r['transfers']:
            times[t].append(a)
            delays.append(a)
        assert len(times)==18 and all(len(v)==2 for v in times.values())
        changes.extend(max(v) if None not in v else None for v in times.values())
        points.extend(r['point_events'])
    def quant(values,q):
        hist = Counter((x+99999)//100000 for x in values if x is not None)
        return percentile(hist,len(values),q)
    one = [stats([r]) for r in rows]
    goal = 15 if rows[0]['scene']=='route' else 25
    out.update(gateway99=quant(delays,99),gateway_max=quant(delays,100),
               switches=len(changes),switch95=quant(changes,95),
               switch_lt15=sum(x is not None and x<15*S for x in changes),
               switch_lt30=sum(x is not None and x<30*S for x in changes),
               gateway_lt15_runs=sum(r['gateway95']<15 for r in one),
               gateway_worst_run=max(r['gateway95'] for r in one),
               receipt_pass=sum(r['receipt95']<goal for r in one),
               point95=quant([a for i,u,a in points],95),
               desk_miss=sum(a is None and u==DESK for i,u,a in points),
               field_miss=sum(a is None and u!=DESK for i,u,a in points))
    for k in ('cross_copy','cross_grant','leader_first','leader_retry','point_reoffer','source_repeat'):
        out[k] = sum(r['c'].get(k,0) for r in rows)
    return out


def analyze(path):
    root = path/'overlap'
    out = root/'results'
    out.mkdir(exist_ok=True)
    trials,summary,misses,negative = [],[],[],[]
    cities = {s:json.loads((root/'city'/f'city-{s}.json').read_text()) for s in PANEL}
    stamps = {}
    for scene in SCENES:
        for level in LEVELS:
            policies = ['control','both','priority']
            if level in (0,30):
                policies.extend(['handover','points'])
            for policy in policies:
                base = dict(scene=scene,seconds=level,policy=policy)
                rows = []
                for seed in PANEL:
                    name = f'{policy}-{level}/direct-{scene}-2-{seed}.json'
                    r = json.loads((root/name).read_text())
                    assert all(r[k]==v for k,v in base.items()) and r['seed']==seed
                    check(r)
                    stamp = tuple(r[k] for k in ('trace','motion','city_trace','city_slots'))
                    assert stamp[2:]==(cities[seed]['trace'],signature(cities[seed]['slots']))
                    plan = (stamp,[(a,u) for a,u,_,_ in r['transfers']],[(i,u) for i,u,_ in r['point_events']])
                    assert stamps.setdefault(seed,plan)==plan
                    rows.append(r)
                    trials.append(dict(**base,seed=seed,trace=stamp[0],motion=stamp[1],
                        city=stamp[2],slots=stamp[3],slack_us=r['slack'],**summarize([r])))
                    for i,u,a in r['point_events']:
                        if a is None or a>60*S:
                            misses.append(dict(**base,seed=seed,event=i,recipient=u,lag_us=a))
                    if policy in ('both','priority') and level in (0,30) and seed==PANEL[0]:
                        blind = json.loads((path/'negative'/name).read_text())
                        assert stamp==tuple(blind[k] for k in ('trace','motion','city_trace','city_slots'))
                        c = Counter(blind['c'])
                        assert c['dm_n']==816 and c['dm_got']>0 and c['suppressed'] and not c['dm_ack']
                        negative.append(dict(**base,seed=seed,planned=816,delivered=c['dm_got'],
                            suppressed=c['suppressed'],confirmed=c['dm_ack']))
                x = summarize(rows)
                if policy=='control':
                    ref = x
                summary.append(dict(**base,**x,tx_change_pct=round(100*(x['total_tx_s_h']/ref['total_tx_s_h']-1),3)))
    for file,records in [('profiles',summary),('trials',trials),('misses',misses),('negative',negative)]:
        write(out/(file+'.csv'),records)
    print(len(trials),'mobile runs paired and',len(negative),'suppression tests passed')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    analyze(Path(sys.argv[1]))
