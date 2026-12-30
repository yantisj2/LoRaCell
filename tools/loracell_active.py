#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived simulation data CC BY 4.0.
"""LoraCell 1G. Extra tower-routed local opportunities in the Sync calendar."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import random
from unittest.mock import patch

import loracell_pipeline as pipe
from loracell_pipeline import b, t, lc, fb, tr, B, H, S, START, END


@dataclass(frozen=True)
class Run:
    mode:str='sync'
    load:str='event'
    plan:str='town'
    graph:str='ring'

    def sync(self):
        load='event' if self.load in RAMPS else self.load
        return pipe.Run('sync',load,self.plan,self.graph)

    @property
    def coverage(self):
        return self.load.split('-')[1] if self.load in RAMPS else 'SR'

    def case(self):
        return self.sync().case()


RAMPS={'swing-'+r:(.05,.35,1,.05) for r in b.ROLES}
RAMPS.update({'scaled-MR':(.05,.10,.20,.05),'scaled-LR':(.025,.05,.10,.025)})
LAYOUTS=('range','mixed','short')
ADAPTIVE=('busy2','busy3')
FLEX=LAYOUTS+ADAPTIVE
MODES=('sync','up','down','more','feedback','repeat','echo')+FLEX
EXTRA={'SR':2,'MR':3,'LR':2}
SPREAD={'SR':(8,7,5),'MR':(9,8,7),'LR':(10,9,8)}
MIN_MARGIN={'SR':(0,6,12),'MR':(0,4,8),'LR':(0,4,8)}
GUARD=30000
FRESH=tr.rf(7,72)+GUARD
WIDE=tr.rf(8,72)+GUARD
FEEDBACK=lc.frame.ACK_TURN


def phase(now):
    return ((now-START)//(H//2))%4


def population(role):
    net,bridge,traffic=t.population(None)
    for i in range(4,8):
        net.cells[i]=b.profiles.cell_shape(role,0)
    net.home,net.seats=[],[]
    for i,c in enumerate(net.cells):
        net.seats.append(range(len(net.home),len(net.home)+c['seats']))
        net.home.extend([i]*c['seats'])
    return net,bridge,traffic


class Controller:
    """Evaluate every five minutes. Require one hour between activations."""
    HOLD=H//B
    NOTICE=6

    def __init__(self,mode):
        self.mode=mode
        self.layout=mode if mode in LAYOUTS else 'range'
        self.pending=None
        self.last=self.last_notice=None
        self.reset()

    def reset(self):
        self.count=self.medium=self.fast=0
        self.occupied=[0,0]
        self.failed=0

    def observe(self,medium,fast):
        self.count+=1
        self.medium+=medium
        self.fast+=fast

    def window(self,tick,occupied,failed):
        # A busy position with no decode counts once, regardless of how
        # many contenders were in it. Never use the simulator's collision flag.
        self.occupied[int(tick%30>=15)]+=occupied
        self.failed+=failed

    def proposal(self):
        used=sum(self.occupied)
        if (min(self.occupied)<6 or self.failed<4 or 4*self.failed<used
                or self.count<12):
            return self.layout
        if self.mode=='busy3' and self.fast*3>=2*self.count:
            return 'short'
        if self.medium*3>=2*self.count:
            return 'mixed'
        if self.medium*2<self.count:
            return 'range'
        return self.layout

    def update(self,tick):
        assert tick%self.NOTICE==0
        if self.pending:
            assert tick==self.last_notice+self.NOTICE
            # If local traffic stopped while draining, stay put.
            commit=self.count>=3
            if commit:
                assert self.last is None or tick-self.last>=self.HOLD
                self.layout=self.pending
                self.last=tick
            self.pending=None
            return commit
        if tick%30:
            return False
        if self.mode in ADAPTIVE and (self.last_notice is None or tick-self.last_notice>=self.HOLD):
            want=self.proposal()
            if want!=self.layout:
                self.pending=want
                self.last_notice=tick
        self.reset()
        return False


@lru_cache(None)
def subdivision(role,layout,width):
    idx=LAYOUTS.index(layout)
    sf=SPREAD[role][idx]
    slot=tr.rf(sf,64)+GUARD
    return sf,slot,width//slot,MIN_MARGIN[role][idx]


def grant(role,history,winners,packed):
    """Two extra bytes cover return status and the extra open positions."""
    base,cap=(111,152) if role=='SR' else (103,111)
    for depth in range(4,-1,-1):
        names=winners+(sum(list(history)[-depth:]) if depth else 0)
        size=base+lc.frame.qk_policy.selector_bytes(role,names,packed)
        if size<=cap:
            return size,depth
    raise ValueError('active selector overflow')


def holes(events,role,at):
    for k,r,start,n,width in events:
        uses=r==role if k!='R' else r[0]==7 or r[1]==role or (
            role=='MR' and r[0]==9 and any(lo==hi==0 for _,_,lo,hi,_ in r[1]))
        if uses:
            assert at<=start
            if start>at:
                yield at,start
            at=start+n*width
    if at<9700000:
        yield at,9700000


def additions(a,events,start):
    """Use residual access-radio gaps after all other appointments are fixed."""
    out=[]
    for role in b.ROLES:
        if role=='LR' and a.coverage!='LR':
            continue
        gaps=list(holes(events,role,start))
        def put(tag,j,target,w,after=0,before=B):
            choices=[]
            for left,right in gaps:
                lo=max(left,after)
                hi=min(right,before)-w
                if lo<=hi:
                    at=max(lo,min(target,hi))
                    choices.append((abs(at-target),at,left,right))
            if not choices:
                return False
            _,at,lo,hi=min(choices)
            gaps.remove((lo,hi))
            gaps.extend([(lo,at),(at+w,hi)])
            out.append(('R',(tag,role,j),at,1,w))
            return True
        def reserve(*args):
            if not put(*args):
                raise ValueError(f'no {role} space for {args}')
        if a.mode!='up':
            if role=='MR':
                for j,target in enumerate((2750000,4820000,8100000)):
                    reserve('local-d',3+j,target,tr.rf(9,64)+GUARD)
                for j,target in enumerate((7900000,8740000,9460000)):
                    reserve('return',3+j,target,tr.rf(9,48)+GUARD)
            elif role=='LR':
                for j,target in enumerate((5690000,8720000)):
                    reserve('local-d',3+j,target,tr.rf(10,64)+GUARD)
                for j,target in enumerate((9140000,9480000)):
                    reserve('return',3+j,target,tr.rf(10,48)+GUARD)
            else:
                reserve('local-d',8,7130000,tr.rf(8,108)+GUARD)
                for j,target in enumerate((6480000,8700000)):
                    reserve('return',16+j,target,tr.rf(8,48)+GUARD)
        if a.mode=='down':
            continue
        if role=='MR':
            reserve('local-u',0,4650000,2*WIDE)
            reserve('local-u',1,7800000,2*WIDE)
            if a.mode in ('feedback','repeat'):
                for j,target in enumerate((2820000,5840000,7320000)):
                    reserve('report',j,target,FEEDBACK)
        elif role=='LR':
            reserve('local-u',0,4500000,300000)
            reserve('local-u',1,6540000,300000)
        else:
            # Prefer two SF7 contenders to one on an otherwise empty gap.
            for j,(low,high) in enumerate(((3950000,4720000),(6550000,7650000))):
                for w in (2*FRESH,WIDE,FRESH):
                    if put('local-u',j,low,w,low,high):
                        break
    combined=sorted(events+out,key=lambda e:e[2])
    t.check(a.case(),combined)
    for r in b.ROLES:
        list(holes(combined,r,start))
    return combined,out


class Trial(pipe.Trial):
    def start_experiment(self,a):
        self.begin(a.sync())
        self.test_run=a
        self.armed=set()
        self.ready_start=set()
        self.eligible=set()
        self.first_down={}
        self.air_extra=Counter()
        self.variants={}
        self.extra_rng_local=random.Random(self.a.seed+81031)
        self.enhanced=a.mode in ('feedback','repeat')
        self.flex=a.mode in FLEX
        self.controls=[Controller(a.mode) for _ in self.cells]
        self.posted=set()
        if a.load in RAMPS:
            rng=random.Random(self.a.seed+3807)
            skip={g[0] for g in self.groups
                  if any(4<=self.home[p.sender]<8 for p in g[:2])
                  and rng.random()>=RAMPS[a.load][phase(g[0].born)]}
            self.groups=[g for g in self.groups if g[0] not in skip]
            for tick,posts in self.traffic.items():
                self.traffic[tick]=[p for p in posts if p not in skip]
        return self

    def prepare(self,beat):
        if self.flex:
            # A normal attempt is still allowed after an early copy. As
            # elsewhere, model tower custody at the next grant boundary.
            for p in self.posted:
                fifo=self.source[p.sender]
                if p in fifo:
                    fifo.remove(p)
                    self.fail[p.sender]=0
                    self.retry[p.sender]=self.tick
            self.posted.clear()
            self.previewed=set()
            for i,ctl in enumerate(self.controls):
                previous=ctl.pending
                changed=not self.tick%6 and ctl.update(self.tick)
                if START<=self.tick*B<END:
                    self.air_extra['network_changes']+=changed
                    self.air_extra['network_drains']+=bool(ctl.pending and not previous)
                    self.air_extra['network_cancelled']+=bool(previous and not ctl.pending and not changed)
                    if changed:
                        self.air_extra['to_'+ctl.layout]+=1
                        self.air_extra[t.band(i)+'_changes']+=1
                if START<=self.tick*B<END and 4<=i<8:
                    self.air_extra['switches']+=changed
                    self.air_extra[ctl.layout+'_beats']+=1
                    self.air_extra['phase%d_%s'%(phase(self.tick*B),ctl.layout)]+=1
                    self.air_extra['draining']+=bool(ctl.pending)
        super().prepare(beat)
        self.awake=self.listen.copy()
        self.admitted=self.confirmed.keys()|self.always
        a=self.test_run
        if a.mode=='sync':
            return
        key=id(self.events)
        if key not in self.variants:
            self.variants[key]=additions(a,self.events,self.frame['start_us'])
        self.events,more=self.variants[key]
        for _,(tag,r,j),at,n,width in more:
            if tag=='local-d':
                self.dl_pos[r,at]=j
        self.reportable=defaultdict(dict)
        self.active_attempts=Counter()

    def return_limit(self,role):
        n=super().return_limit(role)
        return n if self.test_run.mode in ('sync','up') else n+EXTRA[role]

    def upload(self,u,*args,**kw):
        if not self.enhanced or kw.get('primary') or self.home[u]>=4:
            return super().upload(u,*args,**kw)
        before=self.stats['client_us']
        super().upload(u,*args,**kw)
        if self.stats['client_us']>before:
            i=self.home[u]
            self.reportable[i][u]=self.decoded
            self.active_attempts[u]+=1

    def extra_copy(self,d):
        if ((self.test_run.mode in ('repeat','echo') or self.flex) and d.copies==1
                and not d.cold and not getattr(d,'optional',False)
                and d.post.topic=='local' and d.post not in self.originals):
            self.enqueue_dl(d,d.last+1,1)
            return True
        return super().extra_copy(d)

    def report(self,r,j):
        for i in self.sites[r]:
            claims=self.reportable.pop(i,{})
            if not claims:
                continue
            self.tx(i,lc.frame.ACK,'mgmt')
            self.air_extra['extra_map_us']+=lc.frame.ACK
            self.air_extra['watch_us']+=len(claims)*lc.frame.ACK
            for u,ok in claims.items():
                if (not ok and self.active_attempts[u]<3 and u in self.awake
                        and self.extra_rng_local.random()>=self.a.control_loss
                        and self.radio.pass_rf(u,7,False)):
                    self.sent.discard(u)
                    self.retry[u]=self.tick
                    self.air_extra['negative']+=1

    def extra_up(self,r,j,start,width):
        if self.test_run.mode=='echo':
            return
        if self.flex:
            return self.preview(r,j,start,width)
        sf=7 if width in (FRESH,2*FRESH) else 8
        slot=FRESH if sf==7 else WIDE
        n=width//slot
        assert n*slot==width
        for i in self.sites[r]:
            claims=defaultdict(list)
            for u in sorted(self.pending[i]):
                if (u not in self.awake or u in self.primary or u in self.fallback or
                        u in self.tried or self.retry[u]>self.tick or not self.source[u]):
                    continue
                p=self.source[u][0]
                if (p.topic!='local' or p in self.originals or p.born>start or p.expires<=start
                        or (sf==7 and self.radio.estimate[u]<6)
                        or (r=='MR' and u in self.sent) or not self.hears(u)):
                    continue
                claims[self.extra_rng_local.randrange(n)].append(u)
            for pos,users in claims.items():
                for u in users:
                    before=self.stats['client_us']
                    self.upload(u,start+pos*slot,slot,express_sf=sf,collision=len(users)>1)
                    self.tried.add(u)
                    self.air_extra['new_ul']+=1
                    self.air_extra['new_ul_us']+=self.stats['client_us']-before
                    self.air_extra['new_ul_hit']+=self.decoded

    def route(self,p,site,targets,now):
        if p in self.posted:
            return
        if self.flex and p.topic=='local' and p not in self.originals:
            r=self.cells[site]['role']
            margin=self.radio.estimate[p.sender]
            self.controls[site].observe(margin>=MIN_MARGIN[r][1],margin>=MIN_MARGIN[r][2])
        super().route(p,site,targets,now)

    def preview(self,r,j,start,width):
        for i in self.sites[r]:
            ctl=self.controls[i]
            sf,slot,n,margin=subdivision(r,ctl.layout,width)
            if not n or ctl.pending:
                continue
            claims=defaultdict(list)
            for u in sorted(self.pending[i]):
                if (u in self.previewed or u not in self.awake or u in self.primary
                        or u in self.fallback or u in self.tried or u in self.sent
                        or self.retry[u]>self.tick or not self.source[u]
                        or (margin and self.radio.estimate[u]<margin)):
                    continue
                p=self.source[u][0]
                if (p.topic!='local' or p in self.originals or p.born>start
                        or p.expires<=start+width or not self.hears(u)):
                    continue
                claims[self.extra_rng_local.randrange(n)].append(p)
                self.previewed.add(u)
            decoded=0
            for pos,posts in claims.items():
                for p in posts:
                    u=p.sender
                    self.audit(u)
                    before=self.stats['client_us']
                    self.stats['client_us']+=slot-GUARD
                    collision=len(posts)>1
                    self.decoded=not collision and self.ul_ok(u,sf)
                    if self.decoded:
                        decoded+=1
                        self.route(p,i,tuple(p.targets),start+(pos+1)*slot)
                        self.posted.add(p)
                        self.winners[i]+=1
                    else:
                        self.stats['collision_attempts' if collision else 'uplink_loss']+=1
                    self.record(u,'shared',before,collision)
                    self.air_extra['new_ul']+=1
                    self.air_extra['new_ul_hit']+=self.decoded
                    self.air_extra['new_ul_us']+=slot-GUARD
                    self.air_extra['new_ul_collision']+=collision
            if claims:
                ctl.window(self.tick,len(claims),len(claims)-decoded)

    def trunk(self,role,start,width):
        if role[0]=='local-u':
            return self.extra_up(*role[1:],start,width)
        if role[0]=='report':
            return self.report(*role[1:])
        if role[0]=='local-d':
            _,r,j=role
            for i in self.sites[r]:
                self.air_extra['watch_us']+=width*sum(u in self.awake for u in self.talkers[i])
                if self.dl[i] or self.scheduled[i] or self.robust_dl[i]:
                    before=self.stats['down_us']
                    center=fb.centers(i,self.tick)[3] if r=='SR' else self.center(i,j)
                    self.send_down(i,start,width,center)
                    elapsed=self.stats['down_us']-before
                    self.air_extra['new_dl']+=elapsed>0
                    self.air_extra['new_dl_us']+=elapsed
            return
        return super().trunk(role,start,width)

    def arrive(self,p):
        if p.topic=='local' and p not in self.originals:
            v=next(iter(p.targets.values()))[0]
            if p.sender in self.awake and v in self.awake:
                self.armed.add(p)
            if v in self.admitted:
                self.ready_start.add(p)
            if p.sender in self.check:
                self.eligible.add(p)
        super().arrive(p)

    def receive_down(self,d,pri,now,*args):
        if d.post.topic=='local':
            self.first_down.setdefault(d.post,now)
        super().receive_down(d,pri,now,*args)


def score(m):
    c=pipe.score(m)
    c.update(m.air_extra)
    for group in m.groups:
        if not START<=group[0].born<END or group[0].topic!='local':
            continue
        close=group[0].born+H
        for j,p in enumerate(group):
            src=m.home[p.sender]
            v=next(iter(p.targets.values()))[0]
            assert src==m.home[v]
            submitted=p in m.generated and p.born<close
            end=m.done.get(p.serial,close) if submitted else close
            up=m.ups.get(p,close)
            dl=m.first_down.get(p,close)
            proof=m.receipts.get(p)
            ack=m.done.get(proof.serial,close) if proof else close
            if end<close:
                assert p.born<up==p.at_cell<dl<=end<ack
            keys=['all_local','opener' if not j else 'reply']
            if 4<=src<8:
                keys.append('venue')
                if j:
                    keys.extend(('venue_reply','phase%d'%phase(group[0].born)))
            if j:
                keys.append(m.cells[src]['role'].lower()+'_reply')
                if submitted and p in m.armed:
                    keys.append('awake')
                    if p in m.ready_start:
                        keys.append('known')
                weak=sum(m.radio.tier[u]=='weak' for u in (p.sender,v))
                keys.append('weak' if weak else 'other')
            for key in keys:
                k=key+'_'
                c[k+'turns']+=1
                if not submitted:
                    continue
                c[k+'born']+=1
                c[k+'eligible']+=p in m.eligible
                c[k+'ready']+=p in m.ready_start
                c[k+'access10']+=up<close and up-p.born<=B
                c[k+'sent10']+=dl<close and dl-p.born<=B
                c[k+'fast']+=end<close and end-p.born<=B
                c[k+'same_beat']+=end<close and end//B==p.born//B
                c[k+'within60']+=end<close and end-p.born<=6*B
                c[k+'done']+=end<close
                c[k+'confirmed']+=ack<close
                c[k+'ack60']+=ack<close and ack-p.born<=6*B
    assert c['all_local_turns']==c['lag_local_n']
    assert c['all_local_fast']==c['lag_local_ten']
    assert c['reply_fast']==c['lag_local_reply_ten']
    return c


def build(a,seed):
    with patch.object(b,'fixture',lambda cfg:population(a.coverage)):
        return lc.conv.scenario('dense','double',seed,simulation=Trial).region(a.case()).start_experiment(a)


def simulate(a,seed):
    if a.mode not in MODES:
        raise ValueError(a.mode)
    with t.model(a.case()),patch.object(lc,'timetable',lambda _,shapes,tick:pipe.schedule(a.sync(),shapes,tick)):
        m=build(a,seed)
        assert m.period==6 and m.radio.margin==m.radio.rx==0 and m.guard==30000
        with patch.object(lc.frame.packed,'grant_size',t.pr.priority_grant if a.mode=='sync' else grant):
            m.run().summary()
    lc.audit(m)
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    assert len(m.landed)==m.stats['sensor_core']
    return score(m)


def job(args):
    a,seed,cache=args
    if cache:
        path=Path(cache)/('-'.join(map(str,(*vars(a).values(),seed)))+'.json')
        if path.exists():
            r=json.loads(path.read_text())
            assert r['run']==vars(a) and r['seed']==seed
            return r
    r=dict(run=vars(a),case=vars(a.case()),seed=seed,c=simulate(a,seed))
    if cache:
        with path.open('x') as f:
            json.dump(r,f)
    return r


def study():
    for load,plan in [(x,'town') for x in RAMPS]+list(pipe.PANEL):
        for mode in ('sync',*FLEX):
            yield Run(mode,load,plan)
        if (load,plan) in (('event','town'),('busy','split')):
            yield Run('echo',load,plan)


def aggregate(a,rows):
    """Pool counts, with a separate denominator for each delivery population."""
    c=Counter()
    for r in rows:
        assert r['case']==vars(a.case()) and r['run']==vars(a)
        c.update(r['c'])
    hours=len(rows)*2
    assert hours and c['all_planned']==6*c['dialogs']
    assert c['all_verified']<=c['all_delivered']<=c['submitted']<=c['all_planned']
    assert c['alarm_n']==c['urgent_n']==(0 if a.load=='coastal' else 192*hours)
    assert c['fresh']<=c['landed']<=c['samples']==40*c['clients']
    assert c['network_changes']<=24*hours and c['switches']<=4*hours
    if a.mode in FLEX:
        assert sum(c[k+'_beats'] for k in LAYOUTS)==4*hours*360
    out=dict(**vars(a),town_role=a.coverage,seeds=' '.join(str(r['seed']) for r in rows),
             hours=hours,radios=a.case().boards,clients=c['clients']//len(rows))
    for name,items in (
        ('all_planned','all_delivered all_ten all_verified lag_all_proof60'),
        ('dialogs','return6'),('lag_remote_n','lag_remote_ten lag_remote_proof'),
        ('samples','fresh landed'),('town_sample','town_landed'),
        ('alarm_n','alarm_done'),('urgent_n','urgent_verified'),
        ('group_wanted','group_heard'),('regional_wanted','regional10 regional60 regional_heard')):
        out[name]=c[name]
        for key in items.split():
            assert 0<=c[key]<=c[name]
            out[key]=c[key]
            out[key+'_pct']=b.pct(c[key],c[name])
    for scope in ('all_local','reply','awake','opener','weak','other',
                  'venue_reply','phase0','phase1','phase2','phase3'):
        k=scope+'_'
        ramp=scope.startswith('phase') or scope=='venue_reply'
        n=c[k+'turns'] if not ramp or a.load in RAMPS else 0
        out[k+'n']=n if not ramp or a.load in RAMPS else None
        if n:
            assert c[k+'fast']<=c[k+'within60']<=c[k+'done']<=c[k+'born']<=n
            assert c[k+'confirmed']<=c[k+'done']
        out[k+'fast']=c[k+'fast'] if n else None
        for key in ('fast','within60','confirmed','access10','sent10'):
            out[k+key+'_pct']=b.pct(c[k+key],n)
    for scope in ('local','local_reply','remote'):
        out[scope+'_median_s']=pipe.quantile(c,'lag_'+scope+'_',50)
    for key in ('network_drains','network_changes','network_cancelled','quiet_changes',
                'high_changes','town_changes','to_range','to_mixed','to_short','switches'):
        out[key]=c[key]
    for key in (*LAYOUTS,'draining'):
        out['town_'+key+'_pct']=b.pct(c[key if key=='draining' else key+'_beats'],4*hours*360) if a.mode in FLEX else None
    # Airtime and attempted copies include warm-up and tail hours.
    for key in ('new_ul','new_ul_collision','new_ul_hit','new_dl'):
        out[key+'_h']=round(c[key]/(2*hours),3)
    for key in ('new_ul','new_dl','client','down','ctrl','feeder','triangle'):
        out[key+'_s_h']=round(c[key+'_us']/(2*hours*S),3)
    out['peak_site_tx_s']=round(max(r['c']['peak'] for r in rows)/S,3)
    out['license']='CC BY 4.0, Jonathan Yantis'
    return out


def summarize(cases,rows,seeds,per_seed):
    offered={}
    for a in cases:
        group=[next(rows) for _ in seeds]
        assert [r['seed'] for r in group]==list(seeds)
        for r in group:
            c=Counter(r['c'])
            key=a.graph,a.load,r['seed']
            metrics=['all_planned','lag_local_n','lag_remote_n','samples','clients',
                     'group_wanted','regional_wanted','alarm_n','urgent_n']
            if a.load in RAMPS:
                metrics.extend(['venue_reply_turns',*(f'phase{i}_turns' for i in range(4))])
            counts=tuple(c[k] for k in metrics)
            assert offered.setdefault(key,counts)==counts,(key,counts)
        if per_seed:
            for r in group:
                yield aggregate(a,[r])
        else:
            yield aggregate(a,group)


def main():
    from multiprocessing import Pool
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',action='store_true')
    p.add_argument('--mode',choices=MODES,default='busy2')
    p.add_argument('--load',choices=(*t.LOADS,*RAMPS),default='swing-SR')
    p.add_argument('--plan',choices=t.PLANS,default='town')
    p.add_argument('--graph',choices=t.ROUNDS,default='ring')
    p.add_argument('--seeds',nargs='+',type=int,default=lc.SEEDS)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--cache',type=Path,help='fresh directory or matching run version')
    p.add_argument('--per-seed',action='store_true')
    args=p.parse_args()
    if not __debug__ or args.workers<1 or len(args.seeds)!=len(set(args.seeds)):
        p.error('enable assertions and use a positive worker count and distinct seeds')
    if args.load in RAMPS and args.mode not in ('sync','echo',*FLEX):
        p.error('the initial access pilots only support the original SR town population')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    cases=list(study()) if args.study else [Run(args.mode,args.load,args.plan,args.graph)]
    jobs=[(a,s,args.cache) for a in cases for s in args.seeds]
    def report(rows):
        t.sp.sb.idle.write(summarize(cases,rows,args.seeds,args.per_seed))
    if args.workers==1:
        report(map(job,jobs))
    else:
        with Pool(args.workers,maxtasksperchild=8) as pool:
            report(pool.imap(job,jobs,chunksize=1))


if __name__=='__main__':
    main()
