#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""LoRaCell 2G. Load-sensitive QK-TDMA service on the expanded client calendar."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from functools import partial
import json
import heapq
import random
from pathlib import Path
from unittest.mock import patch

import loracell_regional_baseline as lc
from loracell_regional_baseline import B, S, START, END, HOUR, b, sb

RATES = dict(lc.RATES, sparse=(36,3,1.5), quiet=(144,12,4.5), moderate=(288,24,9),
             surge=lc.RATES['busy'])


def phase(t):
    return 'before' if t<START+HOUR//2 else 'peak' if t<START+3*HOUR//2 else 'after'


def gate(window,capacity,on,elastic=False):
    # Ignore short spikes. Ordinary service always takes priority at dispatch.
    if len(window)<3:
        return False
    load=sum(window)/(len(window)*capacity)
    low,high=(.35,.50) if capacity==16 else (.55,.75)
    if elastic and capacity==16:
        low,high=.45,.62
    return load<high if on else load<=low


@dataclass(frozen=True)
class Trial:
    work:str='quiet'
    mode:str='base'
    loss:int=5
    awake:bool=False

    def case(self):
        return lc.Case(24,'weighted',self.work,self.loss,'expanded','district',self.awake)


@dataclass(frozen=True)
class Event(Trial):
    mode:str='elastic'
    service:str='fifo'
    episodes:int=8


def measure(m):
    c=lc.counters(m)
    for group in m.groups:
        if not START<=group[0].born<END:
            continue
        end=group[0].born+HOUR
        prefix=phase(group[0].born)
        for p in group:
            if m.case.work=='surge':
                c[prefix+'_planned']+=1
                if p in m.generated and m.done.get(p.serial,end)<end:
                    c[prefix+'_delivered']+=1
                    c[prefix+'_ten']+=m.done[p.serial]-p.born<=B
                    c[prefix+'_verified']+=m.done.get(m.receipts[p].serial,end)<end
            if p not in m.generated or p.born>=end:
                c['blocked']+=1
                continue
            c['offered']+=1
            if m.done.get(p.serial,end)>=end:
                origin=m.cells[m.home[p.sender]]['role']
                dest=m.cells[next(iter(p.targets))]['role']
                c['failed_to_'+dest]+=1
                c['failed_from_'+origin]+=1
                c['at_'+('origin' if m.ups.get(p,end)>=end else
                         'trunk' if getattr(p,'at_cell',end)>=end else 'receiver')]+=1
                continue
            a=m.receipts[p]
            if m.done.get(a.serial,end)>=end:
                c['ack_at_'+('origin' if m.ups.get(a,end)>=end else
                             'trunk' if getattr(a,'at_cell',end)>=end else 'receiver')]+=1
            for t in (30,120,300,600,900,1800):
                c['by'+str(t)]+=m.done[p.serial]-p.born<=t*S
                c['confirmed'+str(t)]+=m.done.get(a.serial,end+HOUR)-p.born<=t*S and m.done.get(a.serial,end)<end
    assert c['offered']+c['blocked']==c['all_planned']
    assert sum(c['at_'+k] for k in ('origin','trunk','receiver'))==c['offered']-c['all_delivered']
    c['monitor_checks']=m.meter['checks']
    c['monitor_wakes']=m.meter['page_wakes']
    c.update(getattr(m,'usage',{}))
    return c


def simulate(a,seed):
    with patch.dict(lc.RATES,RATES):
        if isinstance(a,Event):
            import loracell_priority
            return loracell_priority.simulate(a,seed,a.service,a.episodes)
        if a.mode=='base' and a.work!='surge':
            return measure(lc.run(a.case(),seed))
        return measure(adaptive(a,seed))


def job(args):
    a,seed,root=args
    if root:
        path=Path(root)/('-'.join(map(str,(*vars(a).values(),seed)))+'.json')
        if path.exists():
            row=json.loads(path.read_text())
            if row['trial']!=vars(a) or row['seed']!=seed:
                raise ValueError(path)
            return row
    row=dict(case=vars(a.case()),trial=vars(a),seed=seed,c=simulate(a,seed))
    if root:
        with path.open('x') as f:
            json.dump(row,f)
    return row


class Spare(lc.Region):
    """Extra downlinks are local to a tower and follow ordinary traffic."""
    def scenario(self,case):
        super().scenario(case)
        if case.work=='surge':
            rng=random.Random(self.a.seed+81524)
            skip={g[0] for g in self.groups if phase(g[0].born)!='peak' and rng.random()>=.08}
            self.groups=[g for g in self.groups if g[0] not in skip]
            for tick,posts in self.traffic.items():
                self.traffic[tick]=[p for p in posts if p not in skip]
        return self

    def setup_spare(self,a):
        self.experiment=a
        self.elastic=a.mode=='elastic'
        self.adaptive=self.elastic or a.mode=='adaptive'
        self.usage=Counter()
        self.books=[{} for _ in self.cells]
        self.usage_window=[deque(maxlen=12) for _ in self.cells]
        self.used=Counter()
        self.sent_extra=Counter()
        self.enabled=[False]*len(self.cells)
        self.limits=[16 if cell['role']=='SR' else 3 for cell in self.cells]
        return self

    def prepare(self,beat):
        for i,window in enumerate(self.usage_window):
            cap=self.limits[i]
            if self.tick>self.first:
                window.append(self.used[i])
            if self.adaptive:
                self.enabled[i]=gate(window,cap,self.enabled[i],self.elastic)
            elif self.experiment.mode=='base':
                self.enabled[i]=False
            elif window and (self.used[i]*4>=3*cap or sum(window)*2>=cap*len(window)):
                self.enabled[i]=False
            elif len(window)>=3 and sum(window)*3<=cap*len(window):
                self.enabled[i]=True
            self.usage['eligible']+=self.enabled[i]
            self.usage['eligible_'+self.cells[i]['role']]+=self.enabled[i]
            if START<=self.tick*B<END and cap==16:
                tag=phase(self.tick*B)
                self.usage[tag+'_sr_beats']+=1
                self.usage[tag+'_sr_enabled']+=self.enabled[i]
        self.used.clear()
        self.sent_extra.clear()
        super().prepare(beat)

    def route(self,p,site,targets,now):
        # A return object entering custody here is observable locally.
        # No access to terminal decode state when deciding to cancel a retry.
        if p in self.originals:
            self.books[site].pop(self.originals[p],None)
        super().route(p,site,targets,now)

    def enqueue_dl(self,d,due,priority):
        if priority==3 and not self.valid(d,due):
            self.books[d.site].pop(d.post,None)
            return
        super().enqueue_dl(d,due,priority)

    def valid(self,d,t):
        return (self.books[d.site].get(d.post) is d and (self.adaptive or self.enabled[d.site])
                and t<min(d.post.expires,d.until))

    def priority_copy(self,d):
        return False

    def pages(self):
        if self.adaptive:
            # Remove canceled/expired jobs before the pager sees them. Postpone
            # sleeping clients' pages while the tower has suspended spare work.
            now=self.tick*B
            for i in range(len(self.cells)):
                for queue,priority in ((self.dl[i],2),(self.scheduled[i],0)):
                    keep=[]
                    for item in queue:
                        d=item[-1]
                        if item[priority]!=3 and not getattr(d,'optional',False):
                            keep.append(item)
                        elif not self.valid(d,now):
                            self.books[i].pop(d.post,None)
                        elif self.priority_copy(d):
                            keep.append(item)
                        elif not self.enabled[i] and item[0 if priority==2 else 1]<=now:
                            if priority==2:
                                keep.append((now+B,item[1],3,d))
                            else:
                                self.enqueue_dl(d,now+B,3)
                        else:
                            keep.append(item)
                    if len(keep)!=len(queue) or keep!=queue:
                        queue[:]=keep
                        heapq.heapify(queue)
        super().pages()

    def send_down(self,site,now,width,center,robust=False):
        self.chosen=set()
        self.tuned=center
        super().send_down(site,now,width,center,robust)

    def down_ready(self,d,now):
        if getattr(d,'optional',False):
            i=d.site
            if not self.valid(d,now):
                return False
            if (not self.priority_copy(d) and (not self.enabled[i] or self.used[i]*4>=3*self.limits[i]
                    or self.sent_extra[i]>=self.limits[i]//2)):
                return False
        ready=super().down_ready(d,now)
        if self.adaptive and ready and d.channel!=self.tuned:
            if d.post in self.chosen:
                return False
            self.chosen.add(d.post)
        return ready

    def extra_copy(self,d):
        if getattr(d,'optional',False):
            # A clone never starts another repair loop.
            return True
        return super().extra_copy(d)

    def receive_down(self,d,pri,t,center,*args):
        i=d.site
        super().receive_down(d,pri,t,center,*args)
        if pri==3:
            self.sent_extra[i]+=1
            self.usage['repeat_ack' if d.post in self.originals else 'repeat_post']+=1
            self.usage['repeat_'+self.cells[i]['role']]+=1
            if START<=self.tick*B<END and self.limits[i]==16:
                self.usage[phase(self.tick*B)+'_sr_repeats']+=1
            self.reschedule(d,t)
            return
        self.used[i]+=1
        if (not (self.adaptive or self.enabled[i]) or d.post.topic not in sb.PRIVATE
                or d.copies!=1):
            return
        count=len(self.books[i])
        if self.priority_copy(d):
            if count>=72:
                self.usage['priority_full']+=1
                return
            offsets=(1,4,10,22,45,90,165) if d.post in self.originals else (1,3,7,14,26,48,85,140,210,290)
            self.keep(d,t,center,offsets)
            return
        if count>=(64 if self.elastic else 48 if self.adaptive else 32):
            self.usage['book_full']+=1
            return
        ack=d.post in self.originals
        mode=self.experiment.mode
        if self.elastic:
            marginal=self.radio.estimate[sb.target(d)]<6
            if ack and (count>=48 or not self.enabled[i]):
                return
            if ack:
                offsets=(0,4,12,25,48,85,135,200) if marginal and count<32 else (0,4)
            elif self.enabled[i] or count<32:
                offsets=(0,3,7,13,21,34,52,75,105,140,180,225,275,325)
            else:
                return
        elif self.adaptive:
            if not self.enabled[i] and (ack or self.limits[i]==16):
                return
            offsets=(0,3,7,15,31,63,127) if not ack else (0,4,12)
        elif mode=='echo':
            offsets=(0,)
        elif mode=='repair':
            offsets=(2,9,27,81,162) if not ack else (2,12)
        else:
            offsets=(0,2,9,27,81,162) if not ack else (0,9,27)
        self.keep(d,t,center,offsets)

    def keep(self,d,t,center,offsets):
        i=d.site
        clone=b.Delivery(d.post,i,channel=center)
        clone.optional=True
        clone.start=self.tick
        clone.until=(self.tick+(336 if self.elastic else 180))*B
        clone.offsets=deque(offsets)
        self.books[i][d.post]=clone
        self.usage['max_pending']=max(self.usage['max_pending'],len(self.books[i]))
        self.reschedule(clone,t)

    def reschedule(self,d,t):
        if not d.offsets:
            self.books[d.site].pop(d.post,None)
            return
        offset=d.offsets.popleft()
        # Same-beat echoes use a different existing position and center.
        # A scheduled follow-up can never jump ahead of ordinary jobs.
        due=t+1 if not offset else max((self.tick+1)*B,(d.start+offset)*B)
        d.copies=0
        self.enqueue_dl(d,due,3)


def adaptive(a,seed):
    m=lc.conv.scenario('dense','double',seed,simulation=Spare).scenario(a.case()).setup_spare(a)
    with patch.object(lc.frame.packed,'grant_size',partial(lc.grant_with_returns,extended=True)):
        m.run().summary()
    lc.audit(m)
    assert len(m.landed)==m.stats['sensor_core']
    assert m.stats['samples']==len(m.issued)==len(m.enrolled)*80
    return m


MODES=('base','echo','repair','both','adaptive','elastic')
WORKS=('sparse','quiet','moderate','light','resident','busy')
PHASES=('before','peak','after')


def study():
    for work in WORKS:
        for mode in MODES:
            yield Trial(work,mode),8 if mode in ('base','adaptive','elastic') else 3
    for mode in ('base','adaptive','elastic'):
        yield Trial('light',mode,15),4
    for mode in ('base','elastic'):
        yield Trial('surge',mode),4
    for work in ('quiet','light'):
        yield Trial(work,'elastic',awake=True),4
    for work in ('quiet','resident','busy'):
        for service in ('fifo','queue','protect','watch'):
            yield Event(work,service=service),8 if work=='busy' else 4
        if work!='busy':
            for service in ('full','placed-full'):
                yield Event(work,service=service),4
    for service in ('paired','placed-fifo','placed','strict','placed-strict','full','placed-full'):
        yield Event('busy',service=service),8
    for service in ('fifo','paired','placed','strict','placed-strict','full','placed-full'):
        yield Event('busy',service=service,loss=15),4
        yield Event('busy',service=service,episodes=30),4
    for service in ('economy','placed-economy'):
        yield Event('busy',service=service),8
        yield Event('busy',service=service,episodes=30),4


def aggregate(a,rows):
    assert rows and all(r['trial']==vars(a) for r in rows)
    with patch.dict(lc.RATES,RATES):
        result=lc.aggregate(a.case(),rows)
    c=Counter()
    for r in rows:
        c.update(r['c'])
    out=dict(mode=a.mode,service=getattr(a,'service','none'),episodes=getattr(a,'episodes',0))
    out.update(result)
    if a.work=='surge':
        out['target_h']=None
    hours=4*len(rows)
    n=c['all_planned']
    assert c['offered']==c['submitted']==n-c['blocked']
    assert c['all_verified']<=c['all_delivered']<=c['submitted']
    assert sum(c['ack_at_'+k] for k in ('origin','trunk','receiver'))==c['all_delivered']-c['all_verified']
    for k in ('all_delivered','all_verified'):
        out[k+'_submitted_pct']=b.pct(c[k],c['submitted'])
        for d in ('all_planned','submitted'):
            values=[b.pct(r['c'][k],r['c'][d]) for r in rows if r['c'][d]]
            out[k+'_'+d+'_low_pct']=min(values,default=None)
            out[k+'_'+d+'_high_pct']=max(values,default=None)
            out[k+'_'+d+'_999_seeds']=sum(1000*r['c'][k]>=999*r['c'][d] for r in rows if r['c'][d])
    for k in ('blocked','at_origin','at_trunk','at_receiver','ack_at_origin','ack_at_trunk',
              'ack_at_receiver','monitor_checks','monitor_wakes','repeat_ack','repeat_post',
              'book_full','priority_full','priority_attempts','priority_hits','priority_repeats','reassigned'):
        out[k]=c[k]
    out['max_pending']=max(r['c'].get('max_pending',0) for r in rows)
    for t in (30,120,300,600,900,1800):
        for key in ('by','confirmed'):
            k=key+str(t)
            out[k]=c[k]
            out[k+'_pct']=b.pct(c[k],n)
    for role,count in (('SR',6),('MR',12),('LR',6)):
        out[role+'_on_pct']=b.pct(c['eligible_'+role],hours*360*count)
        out[role+'_extras_h']=round(c['repeat_'+role]/hours,2)
    for period in PHASES:
        for metric in ('planned','ten','delivered','verified','sr_enabled','sr_beats','sr_repeats'):
            key=period+'_'+metric
            out[key]=c[key] if a.work=='surge' else None
        if a.work=='surge':
            assert c[period+'_verified']<=c[period+'_delivered']<=c[period+'_planned']
    events=c['alarm_n']+c['urgent_n']
    out['priority_share_pct']=b.pct(events,events+c['samples']+c['publications']+n)
    if isinstance(a,Event):
        assert c['alarm_n']==c['urgent_n']==a.episodes*24*2*len(rows)
        assert c['priority_hits']<=c['priority_attempts']
    for k in ('alarm','urgent','hot_alarm','hot_urgent','edge_alarm','edge_urgent',
              'local_urgent','routed_urgent'):
        total=c[k+'_n']
        out[k+'_n']=total
        assert c[k+'_10']<=c[k+'_30']<=c[k+'_60']<=c[k+'_180']<=c[k+'_done']<=c[k+'_up']<=total
        extras=() if k.endswith('alarm') else ('verified60','verified')
        for metric in ('up','10','30','60','180','done',*extras):
            name=k+'_'+metric
            out[name]=c[name]
            out[name+'_pct']=b.pct(c[name],total)
        if extras:
            assert c[k+'_verified60']<=c[k+'_verified']<=c[k+'_done']
    out['license']=out.pop('license')
    return out


def main():
    from multiprocessing import Pool
    from loracell_priority import MODES as services
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study',action='store_true',help='reproduce the full panel')
    parser.add_argument('--work',choices=RATES,default='quiet')
    parser.add_argument('--mode',choices=MODES,default='elastic')
    parser.add_argument('--service',choices=('none',*services),default='none')
    parser.add_argument('--episodes',type=int,default=8,help='synchronized regional events per hour')
    parser.add_argument('--loss',type=int,default=5,help='percent per trunk transmission')
    parser.add_argument('--awake',action='store_true')
    parser.add_argument('--cache',type=Path,help='fresh or matching trial directory')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--per-seed',action='store_true')
    parser.add_argument('--seeds',nargs='+',type=int,help='override panel seed lists')
    args=parser.parse_args()
    if args.workers<1 or not 0<=args.loss<=100 or not 1<=args.episodes<=60:
        parser.error('choose positive workers, loss in 0..100 and episodes in 1..60')
    if args.seeds and len(set(args.seeds))!=len(args.seeds):
        parser.error('duplicate seed')
    if args.cache:
        args.cache.mkdir(parents=True,exist_ok=True)
    if args.study:
        panel=list(study())
    elif args.service!='none':
        if args.mode!='elastic':
            parser.error('priority experiments use elastic service')
        panel=[(Event(args.work,args.mode,args.loss,args.awake,args.service,args.episodes),3)]
    else:
        panel=[(Trial(args.work,args.mode,args.loss,args.awake),3)]
    trials={a:args.seeds or lc.SEEDS[:n] for a,n in panel}
    assert len(panel)==len(trials)
    jobs=[(a,s,args.cache) for a,seeds in trials.items() for s in seeds]
    if args.workers==1:
        rows=map(job,jobs)
    else:
        with Pool(args.workers,maxtasksperchild=5) as pool:
            rows=iter(pool.map(job,jobs,chunksize=1))
    results=[]
    for a,seeds in trials.items():
        group=[next(rows) for _ in seeds]
        if args.per_seed:
            results.extend(aggregate(a,[r]) for r in group)
        else:
            results.append(aggregate(a,group))
    sb.idle.write(results)


if __name__=='__main__':
    main()
