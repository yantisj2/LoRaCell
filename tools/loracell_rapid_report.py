# Copyright (c) 2026 Jonathan Yantis. MIT. Tables CC BY 4.0.
"""Reject incomplete or unpaired trials. Pool counts and histograms, score gates per run."""
from collections import Counter
import csv
import json
from pathlib import Path
import sys

from loracell_moving_report import pool, write, pct, signature
from loracell_rapid import RADIOS, SEEDS, S, w

SCENES = ('route','stress')
ROOT = Path(__file__).resolve().parents[1]


def score(rows):
    x = pool(rows)
    c = Counter()
    for r in rows:
        c.update(r['c'])
    x.update(fresh=pct(c['all_fresh'], c['all_time']),
             live=pct(c['all_live'],c['all_time']),
             desk=pct(c['desk_fresh'],c['desk_time']),
             missed=c['dm_n']-c['dm_ack'], late=c['dm_n']-c['dm_60'],
             both=sum(all(w.passes(Counter(r['c']))) and r['c']['site_budget_ok'] for r in rows))
    return x


def analyze(root):
    ref = ROOT/'docs/five-second/data/mobile/trials.csv'
    with ref.open() as f:
        saved = {(r['scene'],int(r['seed'])): r for r in csv.DictReader(f)
                 if r['stage']=='runs' and r['mode']=='direct' and r['radios']=='2'}
    runs, paired, trials = {}, {}, []
    for s in SEEDS:
        city = json.loads((root/'city'/f'city-{s}.json').read_text())
        for scene in SCENES:
            for v,radios in RADIOS.items():
                row = json.loads((root/v/f'direct-{scene}-{radios}-{s}.json').read_text())
                assert (row['seed'],row['scene'],row['radios'],row['mode']) == (s,scene,radios,'direct')
                stamp = (row['trace'],row['motion'],row['city_trace'],row['city_slots'])
                assert stamp == paired.setdefault(s,stamp)
                assert stamp[2:] == (city['trace'],signature(city['slots']))
                c = Counter(row['c'])
                assert (c['dm_n'],c['point_n'],c['offers_fix'],c['gateway_n'],c['packmove_n']) == (816,288,25920,36,24)
                assert c['dm_ack'] == sum(row['hist']['receipt'].values())
                assert c['dm_ack'] <= c['dm_got'] <= c['dm_n'] - c['dm_blocked']
                assert c['all_time']==624*7200*S and c['supplement']==0
                assert c['site_budget_ok'] == (c['site_hour_us']<=1800*S)
                assert row['slack'] >= 0
                runs[v,scene,s] = row
                x = score([row])
                if v=='A':
                    old = saved[scene,s]
                    assert stamp == tuple(old[k] for k in ('trace','motion','city_trace','slot_trace'))
                    for k in x.keys() & old.keys():
                        assert float(old[k])==x[k],(s,scene,k,old[k],x[k])
                trials.append(dict(variant=v,scene=scene,radios=radios,seed=s,trace=stamp[0],
                    motion=stamp[1],city_trace=stamp[2],slot_trace=stamp[3],worst_pair=row['worst_pair'],
                    slack_us=row['slack'],**x))
    index = {(x['variant'],x['scene'],x['seed']): x for x in trials}
    summary = []
    for scene in SCENES:
        for v,radios in RADIOS.items():
            x = score([runs[v,scene,s] for s in SEEDS])
            a = score([runs['A',scene,s] for s in SEEDS])
            d = [round(index[v,scene,s]['receipt95']-index['A',scene,s]['receipt95'],1) for s in SEEDS]
            summary.append(dict(variant=v,scene=scene,radios=radios,**x,
                delta95_s=round(x['receipt95']-a['receipt95'],1),
                min_seed_delta_s=min(d),max_seed_delta_s=max(d),faster_seeds=sum(t<0 for t in d),
                delta_tx_pct=round(100*(x['total_tx_s_h']/a['total_tx_s_h']-1),2),
                delta_fresh_pp=round(x['fresh']-a['fresh'],4)))
    out=root/'results'
    out.mkdir(exist_ok=True)
    write(out/'trials.csv',trials)
    write(out/'profiles.csv',summary)
    print(len(trials),'complete matched trials, baseline checked against all 16 saved runs')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    analyze(Path(sys.argv[1]))
