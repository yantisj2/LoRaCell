# MIT. Original measurements CC BY 4.0. Pooled delays, per-run acceptance gates.
import json
from pathlib import Path
import sys
from collections import Counter

from loracell_rapid_report import score, signature, write, SEEDS, SCENES, S
from loracell_moving_report import percentile
from loracell_atak_holdout import SEEDS as EXTRA

MODES = ('base','feed','overlap','fallback','burst','edge-gap','edge','refresh-gap','refresh')


def stats(rows):
    x = score(rows)
    total = Counter()
    for r in rows:
        total.update(r['c'])
    for k in ('fast_attach','message_echo','recovery_echo','spare_copy','extra_fix'):
        x[k] = total[k]
    for cat in ('chat','check','status','help','cancel'):
        hist = Counter()
        for r in rows:
            hist.update({int(t):n for t,n in r['hist'].get(cat,{}).items()})
        if hist:
            assert sum(hist.values())==x[cat+'_ack']
            x[cat+'95'] = percentile(hist,x[cat+'_n'],95)
    return x


def analyze(root,secondary=False):
    trials,summary,seen = [],[],{}
    seeds = EXTRA if secondary else SEEDS
    modes = ('base','edge','refresh') if secondary else MODES
    cities = {s:json.loads((root/'city'/f'city-{s}.json').read_text()) for s in seeds}
    for v in 'BC':
        for scene in SCENES:
            goal = 15 if scene=='route' else 25
            baseline = {}
            for mode in modes:
                folder = root/(v if mode=='base' else mode+'-'+v)
                rows,paired = [],[]
                for s in seeds:
                    r = json.loads((folder/f'direct-{scene}-2-{s}.json').read_text())
                    assert (r['scene'],r['seed'],r['mode'],r['towers'],r['radios'])==(scene,s,'direct',3,2)
                    stamp = tuple(r[k] for k in ('trace','motion','city_trace','city_slots'))
                    assert seen.setdefault(s,stamp)==stamp
                    assert stamp[2:]==(cities[s]['trace'],signature(cities[s]['slots']))
                    c = Counter(r['c'])
                    assert (c['dm_n'],c['points'],c['point_n'],c['offers_fix'])==(816,36,288,25920)
                    assert (c['gateway_n'],c['packmove_n'],c['all_time'])==(36,24,624*7200*S)
                    assert c['dm_ack']==sum(r['hist']['receipt'].values())<=c['dm_got']<=816-c['dm_blocked']
                    assert c['site_budget_ok']==(c['site_hour_us']<=1800*S) and r['slack']>=0
                    assert c['supplement']==0 and c['total_tx']==sum(c[k] for k in ('user_tx','grant_tx','relay_tx','down_tx'))
                    assert (0 < c['extra_fix'] <= 36) if mode.startswith('refresh') else c['extra_fix']==0
                    x = stats([r])
                    if mode=='base':
                        baseline[s] = x
                    d = dict(variant=v,scene=scene,policy=mode,seed=s,trace=stamp[0],motion=stamp[1],
                             city=stamp[2],slots=stamp[3],slack_us=r['slack'],worst_pair=r['worst_pair'],**x)
                    for k in ('receipt95','packmove95','gateway95','total_tx_s_h'):
                        d[k+'_change'] = round(x[k]-baseline[s][k],2)
                    d['receipt_target'] = int(x['receipt95']<goal)
                    d['gateway_target'] = int(x['gateway95']<15) if scene=='route' else ''
                    d['joint_target'] = int(d['receipt_target'] and d['gateway_target']!=0 and x['both'])
                    rows.append(r)
                    trials.append(d)
                    paired.append(d)
                y = stats(rows)
                if mode=='base':
                    base = y
                summary.append(dict(variant=v,scene=scene,policy=mode,**y,
                    receipt_target_s=goal,receipt_pass=sum(d['receipt_target'] for d in paired),
                    gateway_pass=sum(d['gateway_target'] for d in paired) if scene=='route' else '',
                    joint_pass=sum(d['joint_target'] for d in paired),
                    receipt_fast=sum(d['receipt95_change']<0 for d in paired),
                    receipt_min=min(d['receipt95'] for d in paired),receipt_max=max(d['receipt95'] for d in paired),
                    gateway_max=max(d['gateway95'] for d in paired),
                    receipt_change_s=round(y['receipt95']-base['receipt95'],1),
                    gateway_change_s=round(y['gateway95']-base['gateway95'],1),
                    tx_change_pct=round(100*(y['total_tx_s_h']/base['total_tx_s_h']-1),2)))
    out = root/'results'
    out.mkdir(exist_ok=True)
    write(out/'trials.csv',trials)
    write(out/'profiles.csv',summary)
    print(len(trials),'paired trials checked')


def combined(root):
    """Descriptive pooling only. The validation panel stays separately available."""
    output = []
    for v in 'BC':
        for scene in SCENES:
            for mode in ('base','edge','refresh'):
                folder = v if mode=='base' else mode+'-'+v
                rows = [json.loads((root/group/folder/f'direct-{scene}-2-{s}.json').read_text())
                        for group,seeds in [('recovery',SEEDS),('holdout',EXTRA)] for s in seeds]
                y = stats(rows)
                if mode=='base':
                    base = y
                one = [stats([r]) for r in rows]
                output.append(dict(variant=v,scene=scene,policy=mode,**y,
                    receipt_pass=sum(r['receipt95']<(15 if scene=='route' else 25) for r in one),
                    gateway_pass=sum(r['gateway95']<15 for r in one) if scene=='route' else '',
                    tx_change_pct=round(100*(y['total_tx_s_h']/base['total_tx_s_h']-1),2)))
    write(root/'combined.csv',output)


def negative(root):
    rows = []
    for mode in ('edge','refresh'):
        for v in 'BC':
            for scene in SCENES:
                f = root/(mode+'-'+v)/f'direct-{scene}-2-61305.json'
                r = json.loads(f.read_text())
                c = Counter(r['c'])
                assert c['dm_n']==816 and c['dm_got']>0 and c['suppressed']>0 and c['dm_ack']==0
                rows.append(dict(policy=mode,variant=v,scene=scene,seed=r['seed'],planned=c['dm_n'],
                                 received=c['dm_got'],suppressed=c['suppressed'],confirmed=c['dm_ack']))
    write(root/'negative.csv',rows)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    if '--combined' in sys.argv[2:]:
        combined(Path(sys.argv[1]))
    elif '--negative' in sys.argv[2:]:
        negative(Path(sys.argv[1]))
    else:
        analyze(Path(sys.argv[1]),'--holdout' in sys.argv[2:])
