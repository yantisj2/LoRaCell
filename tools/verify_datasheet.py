#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Check the planning tables and optionally rerun a sample against exact counters."""
import argparse
import csv
from multiprocessing import Pool
from pathlib import Path
from tempfile import mkdtemp

import loracell_mobile_sweep as drive
import loracell_pilot as pilot

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'docs/capacity'
SEED = 61305


def rows(name, **keys):
    with (DATA/(name+'.csv')).open(newline='') as stream:
        return [r for r in csv.DictReader(stream) if all(r[k]==str(v) for k,v in keys.items())]


def compare(name, row, reference, extra=()):
    expected = {k:str(v) if v is not None else '' for k,v in row.items()}
    assert set(expected)==set(reference)-set(extra), (name,set(expected)^set(reference))
    delta = {k:(reference[k],v) for k,v in expected.items() if reference[k]!=v}
    assert not delta,(name,delta)


def replay(job):
    name,filters,work = job
    import loracell_targets as targets
    import loracell_access_gate as gate
    import loracell_site_capacity as site
    import loracell_dedicated as dedicated
    import loracell_admission_capacity as admission
    import loracell_wake as wake
    reference = rows(name,seed=SEED,**filters)
    assert len(reference)==1,(name,filters,len(reference))
    r = reference[0]
    extra = ()
    if name=='targets':
        got = targets.trial((r['service'],r['policy'],r['level'],r['graph'],SEED))
        extra = ('panel',)
    elif name in ('sites','links'):
        params = site.Profile(*(int(r[k]) for k in ('cells','lanes','pairs','clients','rate')),
                              r['service'],r['path'],r['packing'],r['repair']=='True')
        got = site.trial((params,SEED))
        extra = ('suite',) if name=='sites' else ()
    elif name=='gates':
        got = gate.trial((r['service'],r['level'],r['graph'],SEED,int(r['interval']),
                          int(r['wait']),int(r['burst']),()))
    elif name in ('dm','sensors'):
        got = dedicated.fixed((name,r['level'],r['graph'],SEED,r['collector']))
    elif name=='wake':
        got, = [x for x in wake.trial((r['load'],r['graph'],SEED,r['mode']=='always'))
                if x['cohort']==r['cohort']]
    elif name=='atak':
        folder = work/('atak-'+r['graph'])
        folder.mkdir()
        dedicated.mobile_jobs(folder,[r['level']],[SEED])
        got = dedicated.mobile((folder,r['level'],r['graph'],SEED))
    elif name=='admission':
        got = admission.trial(r['role'],r['mode'],SEED,float(r['loss']),int(r['n']))
    else:
        assert name in ('highway','capacity-ads')
        got = (drive.h.run if name=='highway' else drive.ads.run)(drive.identify(r))
    compare(name,got,r,extra)
    return name,filters


def samples():
    for service in ('dm','mixed','group'):
        yield 'targets',dict(service=service,graph='ring',policy='default',
                             level='480' if service=='group' else 'half')
    for lanes,rate in ((2,3600),(4,4200)):
        yield 'sites',dict(suite='speed',lanes=lanes,rate=rate)
    yield 'sites',dict(suite='access',cells=4,rate=4800)
    yield 'sites',dict(suite='meters',cells=4,lanes=4,rate=1)
    yield 'links',dict(lanes=4,pairs=6,rate=48)
    yield 'gates',dict(service='cell',level=2400,interval=20,burst=6)
    yield 'gates',dict(service='mixed',level='ten',interval=20,graph='ring',focus='all')
    yield 'dm',dict(level='event',graph='ring')
    yield 'sensors',dict(level=2816,graph='ring',collector='default')
    yield 'wake',dict(load='event',mode='adaptive',cohort='standby',graph='ring')
    for mode in ('booked','invite','open','renew'):
        yield 'admission',dict(role='SR',mode=mode,n=500,loss=0.05)
    for graph in ('route','stress'):
        yield 'atak',dict(level=5,graph=graph)
    yield 'highway',dict(layout='infill',policy='cruise')
    yield 'capacity-ads',dict(mode='guard',policy='park',interval=10,traffic='mixed',cap=16)

def total(data, key):
    return sum(int(r[key]) for r in data)


def pct(data, num, den):
    return 100*total(data,num)/total(data,den)


def mobile_rows():
    yield '| Trip | ≤3 min | Final | Moves | ≥99% |'
    yield '|---|---:|---:|---:|---:|'
    for label,traffic in (('Mixed','mixed'),('120 km/h','express'),('Convoy','platoon')):
        data = [r for r in rows('capacity-ads',mode='guard',policy='park',interval=10,
                                cap=16,traffic=traffic) if int(r['seed']) in drive.HELD]
        assert len(data)==8 and total(data,'guest_planned')==4608
        passed = sum(int(r['guest_verified'])*100>=99*int(r['guest_planned']) for r in data)
        quick = pct(data,'guest_proof180','guest_planned')
        final = pct(data,'guest_verified','guest_planned')
        moves = pct(data,'switched','starts')
        yield f'| {label} | {quick:.2f}% | {final:.2f}% | {moves:.2f}% | {passed}/8 |'


def messaging_rows():
    for label,table,filters,n in [
        ('One cell','engineering/sites',dict(level='1+0',rate=900),8),
        ('On site','engineering/sites',dict(level='4+0',rate=3600),8),
        ('Peer 4+2','engineering/sites',dict(level='4+2',rate=3600),8),
        ('Peer 4+4','engineering/sites',dict(level='4+4',rate=3600),8),
        ('Region','engineering/regional',dict(service='dm',level='half'),24)]:
        data = rows(table,**filters)
        assert len(data)==n and len({(r['graph'],r['seed']) for r in data})==n
        if table=='engineering/regional':
            planned,ten,verified = 'all_planned','dm10','all_verified'
            hours = total(data,'hours')
        else:
            planned,ten,verified = 'planned','ten','verified'
            hours = sum(int(r['sites'])*int(r['hours']) for r in data)
        rate = int(total(data,planned)/hours+0.5)
        passed = sum(int(r[verified])*1000>=999*int(r[planned]) for r in data)
        yield (f'| {label} | {rate:,} | {pct(data,ten,planned):.2f}% | '
               f'{pct(data,verified,planned):.3f}% | {passed}/{n} |')


def check_engineering(sheet):
    from loracell_engineering import report
    assert report(DATA/'engineering')==(DATA/'engineering.csv').read_text()
    page = (ROOT/'sites/loracell/public/engineering.html').read_text()
    home = (ROOT/'sites/loracell/public/index.html').read_text()
    readme = (ROOT/'README.md').read_text()
    main = rows('engineering/municipal')
    controls = rows('engineering/controls')
    assert len(controls)==72 and len(main)==24
    for r in main:
        trio = [x for x in controls if (x['mix'],x['seed'])==(r['mix'],r['seed'])]
        assert len(trio)==3 and {x['arm'] for x in trio}=={'share','no_backup','fifo_backup'}
        for x in trio:
            for key in ('trace','peer_trace','alert_n','urgent_n','resident_n','sample_n','group_n','window_n'):
                assert x[key]==r[key]
            if x['arm']=='share':
                assert all(x[k]==v for k,v in r.items())
        assert int(r['direct_proof180'])+int(r['transit_proof180'])==int(r['alert_proof180'])
        assert int(r['alert_proof60'])<=int(r['alert_60'])<=int(r['alert_180'])
        assert int(r['window_180'])<=int(r['window_n'])
    operational = rows('engineering/backup')
    for r in main:
        group = [x for x in operational if (x['mix'],x['seed'])==(r['mix'],r['seed'])]
        assert len(group)==5 and {x['arm'] for x in group}=={'primary','priority','shared','small','compact'}
        for x in group:
            assert x['trace']==r['trace'] and int(x['queue_peak'])<=192
            assert 0<=int(x['detour_us'])<=int(x['tx_us'])
            if x['arm']=='shared':
                for k in ('alert_proof180','urgent_proof180','sample_180','resident_proof180','group_180'):
                    assert r[k]==x[k]
            else:
                assert int(x['routine_detour'])==0
            if x['arm']=='primary':
                assert int(x['detour_us'])==int(x['alternate_tx'])==0
    main = rows('engineering/backup',arm='priority')
    passed = sum(1000*int(r['alert_proof180'])>=999*int(r['alert_n']) for r in main)
    for text in (sheet,page,home):
        for v in (f"{total(main,'alert_proof180'):,} of {total(main,'alert_n'):,}",
                  f"{pct(main,'alert_proof180','alert_n'):.3f}%",f"{passed} of 24",
                  f"{total(main,'window_180'):,}"):
            assert v in text,v
    for label in ('fifo_backup','primary'):
        values = [x for x in controls+operational if x['arm']==label]
        rate = f"{pct(values,'alert_proof180','alert_n'):.2f}%"
        assert rate in sheet and rate in page
    for tag in ('alert','urgent','resident','sample','group'):
        success = tag+('_180' if tag in ('sample','group') else '_proof180')
        expected = f"{total(main,success):,} / {total(main,tag+'_n'):,}"
        assert expected in page
        for mix in ('balanced','sensors','chat'):
            values = rows('engineering/backup',arm='priority',mix=mix)
            rate = pct(values,success,tag+'_n')
            text = '100%' if rate==100 else f'{rate:.3f}%' if tag=='alert' else f'{rate:.2f}%'
            assert text in page and text in sheet,text
    qualified = []
    for level in range(7):
        data = rows('engineering/atak',level=level)
        assert len(data)==16 and not total(data,'native_reject')
        passed = sum(int(r['joint']) and 1000*int(r['dm_ack'])>=999*int(r['dm_n']) for r in data)
        rate = total(data,'dm_n')/total(data,'hours')
        if passed == len(data):
            qualified.append(rate)
        success = f"{total(data,'dm_ack'):,}/{total(data,'dm_n'):,}"
        assert f'| {rate:,.0f} | {success} | {passed}/16 |' in sheet.replace('**','')
    assert f"**{max(qualified):,.0f} messages/h**" in readme
    for n,pairs in ((1,2),(1,6),(2,6),(4,2),(4,4),(4,6)):
        data = rows('engineering/links',lanes=n,pairs=pairs,rate=48)
        assert len(data)==8
        received = (total(data,'forward')+total(data,'reverse'))/(2*total(data,'hours'))
        assert f'| {n} × {pairs} | {n*pairs*1440:,} | {int(received+0.5):,} |' in sheet
        if (n,pairs)==(4,6):
            assert f"**{int(received+0.5):,} records/h**" in readme
    for level,collector,label in ((2816,'default','Region'),('2816x4','default','Region'),
                                  ('2816x4','full','Packed'),('2816x4','access','Local')):
        data = rows('engineering/'+('sensors' if collector=='default' else 'collectors'),
                    level=level,collector=collector)
        assert len(data)==24
        values = [f"{total(data,key)/total(data,'hours'):,.0f}" for key in ('samples','landed','fresh')]
        assert '| '+' | '.join([label,*values])+' |' in sheet,values
        if level==2816:
            assert all(x in home for x in values)
            assert f"**{values[1]} received/h**" in readme
    for line in messaging_rows():
        _,label,rate,_,_,passes,_ = (s.strip() for s in line.split('|'))
        if label in ('One cell','On site','Peer 4+2'):
            assert passes=='8/8' and f'**{rate} DMs/h**' in readme, line
    groups = rows('engineering/regional',service='group',level='480')
    assert len(groups)==24 and all(int(r['group_pass']) for r in groups)
    assert f"{pct(groups,'regional_heard','regional_wanted'):.2f}%" in readme


def check_scope():
    from loracell_qos_baseline import FIELDS
    data = rows('qos-baseline')
    assert len(data)==120
    matched = {}
    for r in rows('gates',service='mixed'):
        pair = [x for x in data if all(x[k]==r[k] for k in (
            'level','graph','seed','interval','focus','hours','trace'))]
        assert len(pair)==2 and {x['scope'] for x in pair}=={'regional','local'}
        for k in FIELDS:
            assert total(pair,k)==int(r[k]),k
        for x in pair:
            key = x['graph'],x['seed'],x['scope']
            signature = x['trace'],x['planned']
            assert matched.setdefault(key,signature)==signature
    assert len(matched)==24


def check_native():
    import hashlib
    import json
    import loracell_r2 as r2
    results = json.loads((DATA/'firmware-replay-current.json').read_text())
    published = json.loads((DATA/'firmware-replay.json').read_text())
    # The first edition pins the original evidence. A portability fix changed
    # one source file. Every reported outcome must still match that edition.
    assert len(results)==len(published)==2
    def outcomes(row):
        return {k:v for k,v in row.items() if k!='native_sha256'}
    assert list(map(outcomes,results))==list(map(outcomes,published))
    assert {(r['graph'],r['load']) for r in results}=={('ring','municipal'),('star','light')}
    for r in results:
        assert r['config']==pilot.profile(pilot.DEFAULT)
        assert r['profile_sha256']==drive.h.settings()['profile_sha256']
        assert r['control_seconds']==10 and r['repair']==pilot.FIXED_POLICY
        assert r['scored_outer_turns']==46080 and r['boards']==28 and r['scored_hours']==2
        assert r['matching_qos'] and r['qos']['alert_wanted']==0
        assert r['matching_counts'] and r['matching_histograms'] and r['regional']==r['python']
        assert r['native_sha256']
        for source,digest in r['native_sha256'].items():
            assert hashlib.sha256((r2.SRC/source).read_bytes()).hexdigest()==digest,source
        ref, = rows('service',graph=r['graph'],load=r['load'],seed=r['seed'],calendar='five_seconds')
        assert r['clients']==int(ref['clients'])
        # These use different admission rules. Compare demand, preserving both outcomes.
        for k in ('all_planned','samples','alarm_n','regional_wanted','slots'):
            assert int(ref[k])==r['regional'][k],k
        q, c = r['qos'], r['regional']
        assert q['dl_peak']<=192 and c['q_peak']<=192
        assert q['local_verified']+q['remote_verified']==c['all_verified']
        assert q['local_ten']+q['remote_ten']==c['dm10']
        assert tuple(c[k] for k in ('all_delivered','proof60','all_verified','alarm180','q_peak'))=={
            'municipal':(16704,13260,16633,384,34),'light':(1230,1163,1229,384,11)}[r['load']]


def check():
    check_native()
    check_scope()
    import loracell_site_capacity as sites
    assert drive.h.settings()['service_s']==5
    for name in ('municipal','shared','mobile','mobile-three'):
        profile = pilot.profile(pilot.DEFAULT.with_name(name+'.json'))
        assert profile['window_seconds']==5
    for n in (2,4,6):
        turns = sites.opportunities(n)
        assert len(turns)==2*n and all(b-a==5000000 for a,b in zip(turns,turns[n:]))
    for table in ('highway','capacity-ads'):
        drive.verify(table,rows(table))
    service = rows('service')
    assert len(service)==128
    assert {r['calendar'] for r in service}=={'five_seconds','shared'}
    matched = {}
    for r in service:
        assert int(r['slots'])==23040 and int(r['hours'])==2
        key = r['load'],r['graph'],r['seed']
        sig = tuple(r[k] for k in ('all_planned','regional_wanted','samples','alarm_n'))
        assert matched.setdefault(key,sig)==sig
    assert len(matched)==64 and len({(r['calendar'],r['load'],r['graph'],r['seed']) for r in service})==128
    for table,count in [('sites',488),('links',72),('targets',516),('atak',80),('gates',308),
                        ('admission',368),('dm',96),('sensors',120),('wake',96),('cells',1152),('times',120)]:
        data = rows(table)
        assert len(data)==count and len({tuple(r.values()) for r in data})==count,table
    for r in rows('sites')+rows('links'):
        p = sites.Profile(*(int(r[k]) for k in ('cells','lanes','pairs','clients','rate')),
                          r['service'],r['path'],r['packing'],r['repair']=='True')
        sites.certify(p)
        assert int(r['sites'])==2 and int(r['hours'])==2
    for r in rows('targets'):
        assert int(r['proof60'])<=int(r['all_verified'])<=int(r['all_delivered'])<=int(r['all_planned'])
        for ok,n,k,minimum in (('all_verified','all_planned','dm_pass',999),
                               ('regional_heard','regional_wanted','group_pass',990)):
            assert r[k]==(str(int(int(r[ok])*1000>=int(r[n])*minimum)) if int(r[n]) else '')
    for r in rows('gates'):
        assert int(r['verified'])<=int(r['admitted'])==int(r['allowed'])*6
        assert int(r['planned'])==int(r['starts'])*6>=int(r['admitted'])
    sheet = (ROOT/'DATASHEET.md').read_text()
    for line in (*messaging_rows(),*mobile_rows()):
        assert line in sheet,line
    check_engineering(sheet)
    print('Pilot configs, service calendars, table sizes and selected datasheet rows verified')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay',action='store_true',help='Rerun one seed for selected planning points')
    parser.add_argument('--workers',type=int,default=1)
    args = parser.parse_args()
    if not __debug__ or args.workers<1:
        parser.error('Enable assertions and use a positive worker count')
    check()
    if args.replay:
        parent = ROOT/'artifacts/local'
        parent.mkdir(parents=True,exist_ok=True)
        work = Path(mkdtemp(prefix='datasheet-',dir=parent))
        jobs = [(n,f,work) for n,f in samples()]
        print(work)
        with Pool(args.workers) as pool:
            for result in pool.imap(replay,jobs):
                print('Matched',*result,flush=True)


if __name__=='__main__':
    main()
