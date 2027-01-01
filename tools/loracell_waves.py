#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation results CC BY 4.0.
"""Fixed same-beat schedules for the 24-site native multicast study."""
import argparse
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import loracell_groups as groups
from loracell_groups import shared,t,B,S,START,END

MODES=('current','split','dual','late','reverse')
BEAT_FIELDS=('source_beat','tower_beat','first_beat','listener_beat')
PATH_FIELDS=('path_wanted','path_beat','path_upload_beat','path10','path60')
ORIGINAL=shared.layout
MEASURE=groups.measure
F=t.tr.rf(7,216)+30000
C=t.tr.rf(9,216)+30000
END_US=9700000
# Relative to the end of control. Each row gives the four feeder windows
# (up, down, up, down) for outer sites and for the four busiest towns.
# The last tuple assigns the original three town exchanges across two passes.
WINDOWS={
 0:((981504,3827552,4350368,7318192),(810016,4093504,4616320,7605888),(1,1,2,2)),
 1:((981504,3973632,4496448,7464272),(1247456,3719968,4806224,7149088),(2,1,1,2)),
 6:((981504,3854352,4377168,7344992),(810016,3534848,4643120,7610944),(1,2,2,1)),
 9:((981504,3827552,4350368,7161136),(810016,4093504,4616320,7427088),(1,1,2,2)),
}


def order(graph,phase=0):
    """One inward/outward sweep on a star or A/B/A on a line or ring."""
    rounds=t.ROUNDS[graph]
    if graph=='star':
        return tuple(tuple((x,y,up) for x,y in pair) for up in (False,True) for pair in rounds)
    a,b=rounds
    if graph=='ring' and phase%2:
        a,b=b,a
    return tuple(tuple((x,y,up) for x,y in pair) for pair in (a,b,a) for up in (True,False))


def access(events):
    """Partition the original appointments by hub, outer site and busy town."""
    rows=[[],[],[]]
    for k,r,at,n,w in events:
        if k=='R' and r[0] in (7,9):
            continue
        lane=2 if k=='R' and r[0]=='town' else 0 if (r[1] if k=='R' else r)=='MR' else 1
        rows[lane].append((k,r,at,n,w))
    return rows


def place(rows,holes,start,old,pos):
    now=start
    for k,r,at,n,w in rows:
        for a,b in holes:
            if a<now+n*w and now<b:
                now=b
        assert now+n*w<=END_US,(k,r,now,n,w)
        if k in ('D','F'):
            for j in range(n):
                if (r,at+j*w) in old:
                    pos[r,now+j*w]=old[r,at+j*w]
        if k=='R' and r[0]=='local-d':
            pos[r[1],now]=r[2]
        yield k,r,now,n,w
        now+=n*w


def dual(m,mode):
    baseline,old=ORIGINAL(m)
    assert mode in MODES[1:]
    assert m.test.plan=='range4'
    assert tuple(m.router.edges[:20])==tuple((i,t.PARENT[i]) for i in range(4,24))
    roles=access(baseline)
    start=m.frame['start_us']
    beat=m.tick%18
    q,v,counts=WINDOWS[beat if beat in (0,9) else 6 if beat%6==0 else 1]
    quiet=[(start+x,start+x+2*F) for x in q]
    towns=[(start+x,start+x+n*F) for x,n in zip(v,counts)]
    occupied=sorted(quiet+towns)
    events=[]
    pos={}
    for row,holes in zip(roles,[occupied,quiet,towns]):
        if mode=='late' and row is roles[0]:
            assert row[-2][:2]==('F','MR') and row[-1][1]==('return','MR',5)
            events.extend(place(row[:-2],holes,start,old,pos))
            events.extend(place(row[-2:],holes,9420000,old,pos))
        else:
            events.extend(place(row,holes,start,old,pos))
    def positions(table):
        return sorted((role,index) for (role,_),index in table.items())
    assert positions(old)==positions(pos)

    def turn(at,sf,items):
        events.append(('R',(sf,tuple(items)),at,1,F if sf==7 else C))
    # Each hub has one town feeder and four outer sites. Split serves two
    # outer sites per pass on radio 0. Dual serves all four on radios 0 and 1.
    for j in range(4):
        up=(j%2==0) != (mode=='reverse')
        for k in range(2):
            entries=[]
            for board in range(2 if mode!='split' else 1):
                row=1+k+2*(board if mode!='split' else j//2)
                entries.extend((row*4+h,up,0,board,100+4*j+2*k+board) for h in t.HUBS)
            turn(quiet[j][0]+k*F,7,entries)
        for k in range(counts[j]):
            turn(towns[j][0]+k*F,7,((h,up,0,0,120+2*j+k) for h in t.HUBS))
    links=m.router.edges
    for j in (0,2):
        left=max(quiet[j][1],towns[j][1])
        right=min(quiet[j+1][0],towns[j+1][0])
        schedule=order(m.test.graph,j//2)
        assert right-left>=6*C+60000
        for k,row in enumerate(schedule):
            turn(left+30000+k*C,9,((links.index((x,y)),up,1,1,140+j*3+k) for x,y,up in row))
    # Carry traffic already queued before the first pass using the second
    # hub radio. No new control opportunity on the access board.
    for k,row in enumerate(order(m.test.graph,1)):
        at=275000+k*C
        assert at+C<=quiet[0][0]
        turn(at,9,((links.index((x,y)),up,1,1,160+k) for x,y,up in row))
    events.sort(key=lambda e:e[2])
    for before,after in zip(roles,access(events)):
        # Preserve every appointment, its length and its order on each radio.
        assert [e[:2]+e[3:] for e in before]==[e[:2]+e[3:] for e in after]
    shared.validate(m,events,start)
    return events,pos


def crosses(m,p,site):
    """Require both a source and a destination feeder and at least one core hop."""
    src=m.home[p.sender]
    return src not in t.HUBS and site not in t.HUBS and t.PARENT[src]!=t.PARENT[site]


class Observe(groups.Small):
    """Measure first receptions on the complete path without steering the scheduler."""
    def receive_down(self,job,pri,now,*args):
        post=job.post
        before=len(post.heard)
        super().receive_down(job,pri,now,*args)
        if (post.topic=='regional' and START<=post.born<END and
                crosses(self,post,job.site)):
            delta=len(post.heard)-before
            assert post.born<=self.ups[post]<=self.router.ready[post,job.site]<=now
            self.gc['path_beat']+=delta*(post.born//B==now//B)
            self.gc['path_upload_beat']+=delta*(self.ups[post]//B==now//B)
            self.gc['path10']+=delta*(now-post.born<=10*S)
            self.gc['path60']+=delta*(now-post.born<=60*S)


def measure(m):
    result=MEASURE(m)
    x=Counter()
    for p in m.group_offer:
        if p.topic!='regional' or not START<=p.born<END:
            continue
        end=(p.born//B+1)*B
        for i,us in p.targets.items():
            n=len(us)-(p.sender in us)
            if crosses(m,p,i):
                x['path_wanted']+=n
            x['source_beat']+=n*(m.ups.get(p,end)<end)
            x['tower_beat']+=n*(m.router.ready.get((p,i),end)<end)
            x['first_beat']+=n*(m.initial.get((p,i),end)<end)
        x['listener_beat']+=sum(p.born+dt<end for dt in m.arrivals[p])
    assert x['listener_beat']<=x['first_beat']<=x['tower_beat']<=x['source_beat']
    assert x['listener_beat']<=result['hear10']
    for name in PATH_FIELDS[1:]:
        x[name]=m.gc[name]
    assert 0<=x['path_beat']<=x['path10']<=x['path60']<=x['path_wanted']
    assert x['path_beat']<=x['path_upload_beat']<=x['path_wanted']
    result.update({name:x[name] for name in BEAT_FIELDS})
    result['relay_us']=m.stats['relay_us']
    result['down_us']=m.stats['down_us']
    result['feed_us']=m.router.stage['feeder']
    result['core_us']=m.router.stage['triangle']
    result['status_us']=m.router.status_us
    assert result['core_us']+result['feed_us']==result['relay_us']
    result.update({name:x[name] for name in PATH_FIELDS})
    return result


def trial(args):
    mode,g,load,members,policy,seed,placement=args
    def layout(m):
        return ORIGINAL(m) if mode=='current' else dual(m,mode)
    with patch.object(groups,"Small",Observe),patch.object(shared,'layout',layout),patch.object(groups,'measure',measure):
        row=groups.trial(('range4',g,load,members,policy,seed,placement))
    return dict(calendar=mode,**row)


def summarize(rows):
    """Pair by trace and score pooled counts. Calendar is a second policy dimension."""
    groups.check_pairs([dict(r,policy=(r['policy'],r['calendar'])) for r in rows])
    by_mode={}
    for r in rows:
        stages=[int(r[k]) for k in BEAT_FIELDS]
        if not (int(r['regional_wanted'])>=stages[0]>=stages[1]>=stages[2]>=stages[3]>=0
                and stages[3]<=int(r['hear10'])):
            raise ValueError('Invalid publication-beat counts')
        if int(r['feed_us'])+int(r['core_us'])!=int(r['relay_us']):
            raise ValueError('Inconsistent backhaul airtime')
        by_mode.setdefault(r['calendar'],[]).append(r)
    for mode,items in sorted(by_mode.items()):
        for summary in groups.summarize(items):
            same=[r for r in items if all(r[k]==summary[k] for k in
                       ('load','plan','members','placement','policy'))]
            def total(k):
                return sum(int(r[k]) for r in same)
            for field in BEAT_FIELDS:
                summary[field]=round(100*total(field)/summary['listeners'],4)
            for stage in ('feed','core','relay','down','status'):
                summary[stage+'_s_h']=round(total(stage+'_us')/(S*total('run_hours')),4)
            yield dict(calendar=mode,**summary)


def path_row(r):
    keys=('calendar','graph','load','members','placement','policy','seed','trace','group_trace')
    return {k:r[k] for k in keys+PATH_FIELDS+('license',)}


def main(argv=None):
    cli=argparse.ArgumentParser(prog='simulate.py waves',description=__doc__,
        epilog='current = one pass, split = divide outer sites between passes, dual = two passes, '
               'late = dual with a late hub downlink, reverse = dual with feeder directions reversed')
    cli.add_argument('output',type=Path,help='new per-run CSV')
    cli.add_argument('--summary',type=Path,help='new pooled rates CSV')
    cli.add_argument('--paths',type=Path,help='new CSV restricted to both feeders plus backbone')
    cli.add_argument('--modes',nargs='+',choices=MODES,default=['current','dual'])
    cli.add_argument('--loads',nargs='+',choices=('eighth','half','event','plus'),default=['eighth'])
    cli.add_argument('--members',type=int,nargs='+',choices=(24,25,104),default=[24,104])
    cli.add_argument('--graphs',nargs='+',choices=('star','line','ring'),default=['ring'])
    cli.add_argument('--seeds',nargs='+',type=int,default=[61305])
    cli.add_argument('--policies',nargs='+',choices=('spare','base'),default=['spare'])
    cli.add_argument('--placement',choices=('spread','pairs'),default='spread')
    cli.add_argument('--workers',type=int,default=4)
    a=cli.parse_args(argv)
    if not __debug__ or a.workers<1:
        cli.error('Positive worker count and assertions required')
    if a.placement=='pairs' and a.members!=[24]:
        cli.error('Use --members 24 for pairs')
    files=[p.resolve() for p in (a.output,a.summary,a.paths) if p]
    if len(set(files))!=len(files) or any(p.exists() or not p.parent.is_dir() for p in files):
        cli.error('Choose distinct new files in existing directories')
    jobs=[(mode,g,l,n,p,s,a.placement) for s in a.seeds for l in a.loads for p in a.policies
          for g in a.graphs for n in a.members for mode in a.modes]
    if len(set(jobs))!=len(jobs):
        cli.error('Select each option once')
    with Pool(min(len(jobs),a.workers),maxtasksperchild=8) as pool:
        rows=pool.map(trial,jobs,chunksize=1)
    summary=list(summarize(rows))
    groups.write_csv(a.output,[{k:v for k,v in r.items() if k not in PATH_FIELDS} for r in rows])
    if a.summary:
        groups.write_csv(a.summary,summary)
    if a.paths:
        groups.write_csv(a.paths,[path_row(r) for r in rows])
    print('Calendar Load     Members   Same beat   By 10s   By 60s   All 60s  DM proof  Critical 180s')
    for r in summary:
        print(f"{r['calendar']:<9}{r['load']:<9}{r['members']:>7}   " +
              ' '.join(f'{r[k]:>7.2f}%' for k in
                       ('listener_beat','reach10','reach60','all60','proof','critical')))
    print('Same beat ends at the next 10-second boundary. By 10s starts at publication.')


if __name__=='__main__':
    main()
