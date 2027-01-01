#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation records CC BY 4.0.
"""Independent five-second engineering trials. Keep every seed and score limits per run."""
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import argparse

import loracell_dedicated as d
import loracell_qos as q
import loracell_site_capacity as site
import loracell_targets as t

SEEDS=(*d.SEEDS,61343,61353,61356,61359)
RATES={(1,0):(600,750,900,1050,1200),(4,0):(3600,4200,4800,5400),
       (4,2):(3000,3600,4200,4800),(4,4):(3600,4200,4500,4800)}
LEVELS={'dm':('eighth','half','three_quarters'),'mixed':('eighth','half','three_quarters'),
        'group':('240','480','600','960')}


def paired():
    for (cells,lanes),rates in RATES.items():
        for rate in rates:
            yield site.Profile(cells,lanes,6 if lanes else 2,24*cells,rate,'dm','peer' if lanes else 'site')
    for cells,lanes in ((1,0),(4,0),(4,2),(4,4)):
        for batch in (1,2,4):
            yield site.Profile(cells,lanes,4 if lanes else 2,cells*128,batch,'sensors',
                               'peer' if lanes else 'site','full' if lanes else 'standard')


def regional(job):
    service,level,graph,seed=job
    meta={}
    old=q.summary
    def measure(m):
        c=old(m)
        meta.update({k:c.get(k,0) for k in ('alert_all','alert_sources','alert_wanted','alert_received',
                         'dl_peak','dl_drop','shed_repeat')})
        return c
    with patch.object(q,'summary',measure),q.service(q.Policy(tuple(q.w.t.HUBS))):
        r=t.trial((service,'default',level,graph,seed))
    assert meta and meta['dl_peak']<=192 and r['peak_us']<=1800*d.w.S
    assert meta['alert_sources']==r['alarm_n']
    return dict(**r,**meta)


def sensor(job):
    with q.service():
        return d.fixed(job)


def controls(job):
    """Replay identical sources, slot erasures and cuts, varying one peer policy at a time."""
    import loracell_qos_peering as peer
    mix, seed, shed = job
    data = peer.native(*job)
    for label, config in [('fifo_backup', (0, True, True)), ('no_backup', (56, True, False)),
                          ('share', peer.ARMS['share'])]:
        with patch.dict(peer.ARMS, share=config):
            row, = peer.replay(mix, seed, data, shed)
        yield dict(row, arm=label)


def control_rows(job):
    return list(controls(job))


def extra_sensor_jobs():
    return product(['sensors'], ['2816x4'], d.GRAPHS, SEEDS, ['full','access'])


def summarize(folder):
    """One row per metric and load. Pass/fail uses unrounded counts per trial."""
    import csv
    from collections import defaultdict
    for panel, dimensions, n in [
            ('municipal', ['mix'], 3),
            ('controls', ['arm','mix'], 9),
            ('backup', ['arm','mix'], 15),
            ('collectors', ['collector','level'], 2),
            ('sites', ['service', 'level', 'rate'], 29),
            ('links', ['lanes', 'pairs'], 9),
            ('regional', ['service', 'level'], 10),
            ('sensors', ['level'], 4),
            ('atak', ['level'], 7)]:
        groups = defaultdict(list)
        with (folder/(panel+'.csv')).open(newline='') as f:
            for r in csv.DictReader(f):
                groups[tuple(r[k] for k in dimensions)].append(r)
        assert len(groups) == n, panel
        for key, rows in groups.items():
            graphs = (d.GRAPHS if panel in ('regional','sensors','collectors') else
                      ('route','stress') if panel == 'atak' else ('',))
            actual = [(r['graph'] if len(graphs)>1 else '', int(r['seed'])) for r in rows]
            expected = list(product(graphs, SEEDS))
            assert sorted(actual) == sorted(expected), (panel,key,actual)
            assert all(int(r['hours']) == 2 for r in rows)
            hours = len(rows)*2*(2 if panel in ('links','sites') else 1)

            def measure(metric, done, denominator, minimum=0):
                pairs = [(sum(int(r[k]) for k in done.split()), int(r[denominator])) for r in rows]
                if panel=='links':
                    pairs = [(v,2*cap) for v,cap in pairs]
                assert all(0 <= v <= m and m>0 for v,m in pairs)
                hits, total = map(sum,zip(*pairs))
                passed = sum(1000*v >= minimum*m for v,m in pairs) if minimum else ''
                return dict(panel=panel, profile='/'.join(key), metric=metric,
                            successful=hits, denominator=total, hours=hours,
                            rate_per_hour=round(hits/hours,3), offered_per_hour=round(total/hours,3),
                            percent=round(hits*100/total,5),
                            worst_percent=round(min(100*v/m for v,m in pairs),5),
                            target_per_thousand=minimum or '', passed=passed, trials=len(rows))

            if panel in ('municipal','controls','backup'):
                if panel=='municipal':
                    assert all(r['arm']=='share' for r in rows)
                assert all((panel=='backup' or r['shed_repeats']=='1') and int(r['queue_peak'])<=192
                           and int(r['alert_n'])==768 and int(r['window_n'])==96
                           and int(r['alert_proof180'])<=int(r['alert_180']) for r in rows)
                if panel=='backup':
                    for key_us in ('tx_us','detour_us'):
                        # Seconds of TX per scored hour summed over all peer radios.
                        secs = sum(int(r[key_us]) for r in rows)/1_000_000
                        yield dict(panel=panel, profile='/'.join(key),metric=key_us[:-3]+'_seconds',
                                   successful=secs, denominator='', hours=hours,
                                   rate_per_hour=round(secs/hours,3), offered_per_hour='',
                                   percent='', worst_percent='',target_per_thousand='',passed='',trials=len(rows))
                for tag in ('alert','direct','transit','window','urgent','resident','group','sample'):
                    yield measure(tag+'_180',tag+'_180',tag+'_n',999 if tag=='alert' else 0)
                    if tag not in ('window','group','sample'):
                        yield measure(tag+'_proof180',tag+'_proof180',tag+'_n',999 if tag=='alert' else 0)
                for tag in ('alert_60','alert_proof60'):
                    yield measure(tag,tag,'alert_n')
            elif panel=='links':
                yield measure('received_vs_ceiling','forward reverse','ceiling')
            elif panel=='atak':
                receipt = measure('receipt_180','dm_ack','dm_n',999)
                yield receipt
                # Native joint includes an older DM test. Apply the stricter receipt goal too.
                ok = sum(int(r['joint']) and 1000*int(r['dm_ack'])>=999*int(r['dm_n']) for r in rows)
                yield dict(panel=panel, profile=key[0], metric='joint_runs',successful=ok,
                           denominator=len(rows),hours='', rate_per_hour='',offered_per_hour='',
                           percent=round(ok*100/len(rows),5), worst_percent='',
                           target_per_thousand=1000, passed=ok, trials=len(rows))
                yield measure('team_point_60','point60','point_n')
            else:
                if key[0] in ('dm','mixed'):
                    a,b,c,e = (('planned','ten','proof60','verified') if panel=='sites' else
                               ('all_planned','dm10','proof60','all_verified'))
                    yield measure('delivery_10',b,a)
                    yield measure('receipt_60',c,a)
                    yield measure('receipt_final',e,a,999)
                if key[0] in ('group','mixed'):
                    yield measure('listener_60','regional60','regional_wanted')
                    yield measure('listener_final','regional_heard','regional_wanted',990)
                if panel in ('sensors','collectors') or key[0] in ('sensors','mixed'):
                    yield measure('collected','landed','samples')
                    yield measure('fresh','fresh','samples')
                if key[0]=='mixed':
                    yield measure('alert_received','alert_received','alert_wanted',999)


def report(folder):
    import csv
    import io
    rows = list(summarize(folder))
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--workers',type=int,default=4)
    cli.add_argument('--panels',nargs='+',choices=('sites','links','regional','sensors','atak','controls','collectors','backup'),
                     default=['sites','links','regional','sensors','atak','controls','collectors','backup'])
    cli.add_argument('--summarize', action='store_true', help='Print combined CSV for existing panels')
    a=cli.parse_args()
    if not __debug__ or a.workers<1:
        cli.error('Use positive worker count and enable assertions')
    if a.summarize:
        print(report(a.folder), end='')
        return
    a.folder.mkdir(parents=True)
    if 'backup' in a.panels:
        import loracell_qos_peering as peer
        peer.main([str(a.folder/'backup.csv'), '--compare-backup', '--workers',str(a.workers),
                   '--seeds',*map(str,SEEDS)])
        a.panels.remove('backup')
    with Pool(a.workers) as pool:
        for panel in a.panels:
            if panel=='controls':
                jobs = product(('balanced','sensors','chat'),SEEDS,(True,))
                import csv
                result = [row for batch in pool.imap(control_rows,jobs) for row in batch]
                d.save(a.folder/'controls.csv',(dict(service='peer',level=r['arm'],graph=r['mix'],**r)
                                               for r in result))
                with (a.folder/'municipal.csv').open('x', newline='') as f:
                    writer = csv.DictWriter(f,fieldnames=result[0],lineterminator='\n')
                    writer.writeheader()
                    writer.writerows(r for r in result if r['arm']=='share')
                continue
            if panel=='collectors':
                work,jobs=sensor,extra_sensor_jobs()
            elif panel=='sites':
                work,jobs=site.trial,product(paired(),SEEDS)
            elif panel=='links':
                work,jobs=site.trial,product((site.Profile(4,n,k,96,48,'link','peer')
                              for n in (1,2,4) for k in (2,4,6)),SEEDS)
            elif panel=='regional':
                work=regional
                jobs=((s,l,g,i) for s in LEVELS for l in LEVELS[s] for g in d.GRAPHS for i in SEEDS)
            elif panel=='sensors':
                work,jobs=sensor,product(['sensors'],('416','1248','2816','2816x4'),d.GRAPHS,SEEDS,['default'])
            else:
                work,jobs=d.mobile,d.mobile_jobs(a.folder,list('0123456'),SEEDS)
            jobs=list(jobs)
            print(panel,len(jobs),flush=True)
            d.save(a.folder/(panel+'.csv'),pool.imap(work,jobs))


if __name__=='__main__':
    main()
