# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Join identical workload traces once for radio, latency and overload views."""
from collections import defaultdict
import csv
import hashlib
import io

PLANS={'range':24,'range4':28,'faster':36,'expanded':48,'us':24,'mediumfast':24,'longfast':24}
SEEDS=('61305','61319','61330','61342')
LOADS=('eighth','quarter','half','event','nine','ten','eleven','plus','fourteen','double','triple','quad')
SCOPE={'dynamic':LOADS,'steady':LOADS}
META=set('traffic policy plan graph load seeds hours clients radios tower_tx_s_h trace license'.split())


def check(ok,reason):
    if not ok:raise ValueError(reason)


def aggregate(raw):
    groups=defaultdict(dict)
    signatures={}
    for row in csv.DictReader(io.StringIO(raw.decode())):
        mix,policy,graph,load,plan,seed=(row[k] for k in ('traffic','policy','graph','load','plan','seeds'))
        key=mix,policy,graph,load,plan
        check(seed in SEEDS and seed not in groups[key],('duplicate or foreign trial',key,seed))
        check((row['clients'],row['radios'],row['hours'])==('416',str(PLANS[plan]),'2'),key)
        x={k:int(v) for k,v in row.items() if k not in META}
        check(min(x.values())>=0 and len(row['trace'])==64 and
              all(c in '0123456789abcdef' for c in row['trace']),'trace or counter')
        sig=(row['trace'],*[x[k] for k in ('all_planned','lag_local_n','lag_remote_n','calm','busy',
                                            'hot','rest','samples','alarm_n','urgent_n','regional_wanted')])
        check(sig==signatures.setdefault((mix,load,seed),sig),('unmatched traffic',key,seed))
        n=x['all_planned']
        check(n==6*x['dialogs']==x['calm']+x['busy']==x['hot']+x['rest']==x['lag_local_n']+x['lag_remote_n'],key)
        check(n>=x['submitted']>=x['all_delivered']>=x['all_verified']>=6*x['return6'],key)
        check(x['all_verified']==x['proof3600']==x['lag_local_proof']+x['lag_remote_proof']==x['busy_ok']+x['calm_ok']==x['hot_ok']+x['rest_ok'],key)
        check(x['dm3600']==x['all_delivered'] and x['passed']==int(100*x['all_verified']>=99*n),key)
        check(x['listeners60']==x['regional60'] and x['regional_wanted']==103*x['posts'],key)
        check(x['samples']==16640 and x['landed']<=x['samples'] and x['alarm_done']<=x['alarm_n'],key)
        for field,limit in (('dm',n),('proof',n),('listeners',x['regional_wanted']),
                            ('reach95',x['posts']),('reach99',x['posts']),('everyone',x['posts'])):
            seq=[x[field+str(k)] for k in (10,60,180,600,3600)]
            check(seq==sorted(seq) and seq[-1]<=limit,(key,field))
        for t in (10,60,180,600,3600):
            check(x[f'proof{t}']<=x[f'dm{t}'] and x[f'everyone{t}']<=x[f'reach99{t}']<=x[f'reach95{t}'],key)
        check(x['dm10']==x['lag_local_ten']+x['lag_remote_ten'] and x['proof60']==x['lag_all_proof60'],key)
        groups[key][seed]=x
    for load in LOADS:
        for seed in SEEDS:
            check(signatures.get(('dynamic',load,seed),[None])[0]!=signatures.get(('steady',load,seed),[None])[0],
                  ('unvaried traffic',load,seed))
    out=[]
    for mix,levels in SCOPE.items():
        for graph in ('star','line','ring'):
            for load in levels:
                for policy in (('service','control') if mix=='dynamic' and load in ('eighth','quarter','half','event','ten','plus','double') else ('service',)):
                    for plan,radios in PLANS.items():
                        if policy=='control' and plan not in ('range','range4','faster','expanded'):continue
                        key=mix,policy,graph,load,plan
                        group=groups.pop(key,{})
                        check(set(group)==set(SEEDS),('missing trial',key))
                        x={k:sum(t[k] for t in group.values()) for k in group[SEEDS[0]]}
                        low=min(100*t['all_verified']/t['all_planned'] for t in group.values())
                        out.append(dict(traffic=mix,policy=policy,graph=graph,load=load,plan=plan,
                                        radios=radios,hours=2*len(group),low=low,**x))
    check(not groups,'unexpected trials')
    return out


def sensitivity(raw,ledger):
    """Verify a distinct order test without pooling it with the main trials."""
    baseline={}
    for r in csv.DictReader(io.StringIO(ledger.decode())):
        if r['policy']!='service' or r['plan'] not in ('range','range4','faster','expanded'):continue
        if r['load']=='plus' or (r['traffic']=='steady' and r['plan']=='expanded' and r['load']=='triple'
            and (r['graph'],r['seeds']) in (('ring','61305'),('line','61319'),('ring','61342'))):
            baseline[r['traffic'],r['load'],r['plan'],r['graph'],r['seeds']]=r
    check(len(baseline)==99,'repair-order controls')
    observed=defaultdict(list)
    for r in csv.DictReader(io.StringIO(raw.decode())):
        key=r['traffic'],r['load'],r['plan'],r['graph'],r['seed']
        base=baseline.pop(key,None)
        check(base and base['trace']==r['trace'],('repair-order workload',key))
        for field,limit in [('all_planned','all_planned'),('all_verified','all_planned'),('dm10','all_planned'),
                            ('regional60','regional_wanted'),('landed','samples'),('alarm_done','alarm_n'),
                            ('passed','passed')]:
            check(base[field]==r[field],('repair-order baseline',key,field))
            cap=int(base[limit]) if field!='passed' else 1
            check(0<=int(r['ordered_'+field])<=cap,('repair-order bound',field))
        check(r['all_planned']==r['ordered_all_planned'] and int(r['ordered_passed'])==
              int(100*int(r['ordered_all_verified'])>=99*int(r['all_planned'])),('repair-order rate',key))
        if key[:2]==('dynamic','plus'):observed[r['plan']].append(r)
    check(not baseline,'incomplete repair-order test')
    return [dict(plan=k,n=len(group),planned=sum(int(r['all_planned']) for r in group),
                 verified=sum(int(r['ordered_all_verified']) for r in group),
                 passed=sum(int(r['ordered_passed']) for r in group)) for k,group in observed.items()]


def attach(root,payload,assets):
    def load(folder,file,name):
        raw=(root/'docs'/folder/file).read_bytes()
        assets[name]=raw
        payload['files'].append(dict(name=name,rows=len(raw.splitlines())-1,sha256=hashlib.sha256(raw).hexdigest()))
        return raw
    name='loracell-service-seeds.csv'
    raw=load('loracell-refresh',name,name)
    payload['service']=aggregate(raw)
    audit='loracell-repair-order.csv'
    payload['order']=sensitivity(load('loracell-refresh',audit,audit),raw)
    busy=[r for r in csv.DictReader(io.StringIO(raw.decode())) if r['load']=='plus' and r['policy']=='service']
    with (root/'docs/loracell-refresh/loracell-busy-seeds.csv').open() as source:
        check(list(csv.DictReader(source))==busy,'busy-load cohort does not match ledger')
    for filename in ('runs','summary','paired'):
        raw=load('loracell-stagger',filename+'.csv','loracell-restart-'+filename+'.csv')
        if filename=='runs':runs=list(csv.DictReader(io.StringIO(raw.decode())))
        if filename=='summary':summary=list(csv.DictReader(io.StringIO(raw.decode())))
    restart=[]
    for panel,n in (('safe_eight',24),('safe_pair',8)):
        for mode in ('baseline','first','roster','roster_first','roster_pair'):
            parts=[r for r in runs if r['panel']==panel and r['mode']==mode]
            check(len(parts)==len(set(r['seed'] for r in parts))==n,(panel,mode))
            ref,=[r for r in summary if (r['panel'],r['policy'],r['cohort'])==(panel,mode,'pooled')]
            keys='pending_n pending_180 pending_ok first_300 early_new early_new_10 cut_landed cut_samples cut_alarm_ok cut_alarms cut_region60 cut_listeners opened_proof opened_n'.split()
            row={k:sum(int(r[k]) for r in parts) for k in keys}
            check(row['pending_180']==int(ref['pending180_ok']) and row['pending_n']==int(ref['pending_n']),'restart totals')
            restart.append(dict(panel=panel,mode=mode,runs=n,**row))
    payload['restart']=restart
