#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated data CC BY 4.0.
"""Experiments outside frozen QK Cell v1. Six alternating posts, replying only on decode."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import random
from unittest.mock import patch

from qk_access_review import Observer,audit,b,conv,sb
from qk_cell_load import HOUR,START,END
from qk_simplify import WORK

BIAS = {'bias':.22,'fast':.22,'tilt':.4,'heavy':.56,'early':.4,'class':.4}
POLICIES = ('v1','uniform','adaptive','deadline','priority','balanced','soft',*BIAS)
WAVES = (0,1,2)
CHAT = ('standby','awake')
# The cells carry only independent, same-site private conversations.
RATES = {450:(30,15),600:(42,21),750:(54,27),900:(60,30),1200:(90,45),1350:(105,51),1500:(120,60),
         1650:(150,75),1800:(180,90),1950:(210,105),2100:(240,120),
         2250:(270,135),2400:(300,150),2700:(360,180),3000:(420,210)}


class Causal(Observer):
    def setup_dialogues(self,work,policy,burst=6,demand=None):
        self.policy_name = policy
        self.private_only = work in CHAT
        if self.private_only:
            for tick in self.traffic:
                self.traffic[tick] = []
            self.net.members.clear()
            self.net.events.clear()
        self.demand_override = demand
        self.rnd = random.Random(self.a.seed+804511)
        posts = []
        ctor = b.Post
        def record(*args,**kwargs):
            p = ctor(*args,**kwargs)
            posts.append(p)
            return p
        # Capture the v1 generator's consecutive groups and original partners.
        with patch.object(b,'Post',record):
            self.select('resident' if self.private_only else work,'packed',burst)
        self.population = len(self.enrolled)
        if self.private_only:
            assert not self.live and len(self.clients)==self.population
            if work=='awake':
                self.timer = -1
                self.always = self.clients.copy()
            # The sole v1 runtime use of enrolled is to generate sensor samples.
            # Leave the admitted clients, row assignments and all PHYs intact.
            self.enrolled = set()
        assert len(posts)%6==0
        self.groups = [posts[i:i+6] for i in range(0,len(posts),6)]
        self.replies = {}
        for group in self.groups:
            for p,nxt in zip(group,group[1:]):
                delay = (nxt.born-p.born)%(4*HOUR)
                assert 5*b.SECOND<=delay<=90*b.SECOND and next(iter(p.targets.values()))[0]==nxt.sender
                self.replies[p] = nxt,delay
        first = {group[0] for group in self.groups}
        for tick,batch in self.traffic.items():
            self.traffic[tick] = [p for p in batch if p.topic not in sb.PRIVATE or p in first]
        self.generated = set()
        self.window_tx = Counter()
        return self

    def load(self,rates,pattern,burst,participants=None):
        if self.private_only:
            mid,long = RATES[self.demand_override]
            rates = dict(SR=self.demand_override,MR=mid,LR=long)
            pattern = 'local'
        elif self.demand_override is not None:
            rates = dict(rates,SR=self.demand_override)
        return super().load(rates,pattern,burst,participants)

    def arrive(self,p):
        # Renumber in submission order so dormant replies never consume gap IDs.
        assert p not in self.generated
        self.generated.add(p)
        p.serial = len(self.generated)
        super().arrive(p)

    def receive_down(self,d,pri,t,*args):
        p = d.post
        before = bool(p.heard)
        super().receive_down(d,pri,t,*args)
        if before or not p.heard or t>=p.expires or p not in self.replies:
            return
        nxt,delay = self.replies[p]
        nxt.born = t+delay
        nxt.expires = nxt.born+HOUR
        tick = nxt.born//b.BEAT
        if tick>=self.stop:
            return
        if tick==self.tick:
            # A 5s response to the first wave can reach the third wave.
            # The frozen scheduler already guards each send by birth time.
            self.arrive(nxt)
            fifo = self.source[nxt.sender]
            if len(fifo)>1 and fifo[-1] is nxt and fifo[-2].born>nxt.born:
                fifo.insert(next(i for i,p in enumerate(fifo) if p.born>nxt.born),fifo.pop())
        else:
            assert tick>self.tick
            self.traffic[tick].append(nxt)

    def open_position(self,plan,u,assigned,index,open_slots):
        name = self.policy_name
        if name=='v1' or assigned:
            pos = super().open_position(plan,u,assigned,index,open_slots)
        else:
            if u not in self.defer:
                self.defer[u] = self.pick(u,index,name)
            if index<self.defer[u]:
                return None
            weak = self.radio.estimate[u]<6 or self.fail[u]>=2
            slots = open_slots
            if weak:
                slots = [j for j in open_slots if j<plan.edge]
            elif name in BIAS and self.rnd.random()<BIAS[name]:
                slots = [j for j in open_slots if j>=plan.edge]
            pos = self.contend.choice(slots)
        if pos is not None:
            self.window_tx[index] += 1
        return pos

    def pick(self,u,index,name):
        site = self.home[u]
        history = list(self.hist[site])[-self.depth[site]:]
        load = sum(history)/len(history)
        now = self.tick*b.BEAT
        times = self.frame['sr_wave_us']
        fifo = self.source[u]
        post = fifo[0] if fifo and fifo[0].born<=now+times[index] else None
        if name=='uniform':
            return self.rnd.randrange(index,3)
        if load<3 or name=='class':
            return self.rnd.randrange(3) if not index and self.fail[u] else index
        if name=='adaptive':
            return self.rnd.randrange(index,3 if load>=6 else min(3,index+2))
        # The first local DL after a wave can take nearly another second.
        # Eligibility here only changes which open slot the client tries.
        ontime = [j for j in WAVES if j>=index and post and
                  now+times[j]+900000<=post.born+b.BEAT]
        if name in ('deadline','bias','tilt','heavy'):
            return self.rnd.choice(ontime) if ontime else self.rnd.randrange(index,3)
        if name in ('balanced','fast','early'):
            if not ontime:
                return self.rnd.randrange(index,3)
            # New arrivals between waves already spread themselves.
            if index:
                return index
            return self.rnd.choice(ontime)
        if name=='soft':
            if not ontime:
                return self.rnd.randrange(index,3)
            if not index and len(ontime)>1 and self.rnd.random()<.33:
                return 1
            return index
        if name=='priority':
            if not ontime:
                return self.rnd.choice((max(1,index),2,2))
            return self.rnd.choice(ontime)
        raise ValueError(name)


def score(m):
    cohorts = defaultdict(Counter)
    for group in m.groups:
        opener = group[0]
        if not START<=opener.born<END:
            continue
        src = m.home[opener.sender]
        role = m.cells[src]['role']
        scope = role+' local' if opener.topic=='local' else 'intersite'
        limit = opener.born+HOUR
        c = Counter(dialogues=1,planned=6)
        previous = None
        for k,p in enumerate(group):
            if p not in m.generated or p.born>=limit:
                break
            if k:
                assert previous is not None and p.born==previous+m.replies[group[k-1]][1]
            c['sent'] += 1
            previous = m.done.get(p.serial)
            if previous is None or previous>=min(limit,p.expires):
                break
            delta = previous-p.born
            c['delivered'] += 1
            c['in10'] += delta<=b.BEAT
            c['in60'] += delta<=6*b.BEAT
            c['first10' if k==0 else 'reply10'] += delta<=b.BEAT
        c['all10'] += c['in10']==6
        c['all60'] += c['in60']==6
        c['complete'] += c['delivered']==6
        c['in300'] += c['complete'] and previous-opener.born<=300*b.SECOND
        for key in ('all',scope):
            cohorts[key].update(c)
    return dict(cohorts)


def trial(work,policy,seed,burst=6,demand=None):
    m = conv.scenario('dense','double',seed,simulation=Causal)
    m.setup_dialogues(work,policy,burst,demand)
    m.run().summary()
    ledger = audit(m)
    result = m.result()
    assert m.stats['samples']==80*len(m.enrolled)
    assert len(m.generated)==len(m.posts)
    assert len(m.done)==len(m.lat['local'])+len(m.lat['routed'])
    cols = ('samples','sensor_core','weak_fresh','on_time','sensor_overwritten','regional_wanted',
            'client_us','relay_chat_drop','relay_reading_drop','gap_tx')
    net = Counter({k:m.stats[k] for k in cols})
    net.update(m.radio.sensors)
    net.update(regional=len(m.lat['regional']),eligible_h=4*len(m.clients),rx_us=m.meter['rx'],
               enrolled_h=4*m.population)
    net.update({f'w{k}':m.window_tx[k] for k in WAVES})
    sites = {r:dict(row['counts'],sites=row['sites']) for r,row in result.items()}
    return dict(work=work,policy=policy,seed=seed,burst=burst,sr_rate=demand,
                cohorts=score(m),net=net,access=ledger['SR'],sites=sites,license=sb.idle.LICENSE)


def aggregate(trials):
    first = trials[0]
    def pooled(dicts):
        return sum((Counter(r) for r in dicts),Counter())
    net = pooled(r['net'] for r in trials)
    a = pooled(r['access'] for r in trials)
    sr = first['sr_rate']
    mid,long = RATES[sr] if first['work'] in CHAT else (None,None)
    row = dict(work=first['work'],policy=first['policy'],sr_override=sr,
               mr_override=mid,lr_override=long,
               burst=first['burst'],seeds=' '.join(str(r['seed']) for r in trials))
    pct = b.pct
    for name,key in [('region','all'),('local','SR local'),('cross','intersite'),
                     ('mr_local','MR local'),('lr_local','LR local')]:
        c = pooled(r['cohorts'].get(key,{}) for r in trials)
        for col in ('dialogues','planned','sent','delivered','in10','in60','all60','complete'):
            row[name+'_'+col] = c[col]
        for measure,den in [('in10','planned'),('in60','planned'),('delivered','planned'),('first10','dialogues'),
                            ('all10','dialogues'),('all60','dialogues'),('complete','dialogues'),
                            ('in300','dialogues')]:
            row[name+'_'+measure+'_pct'] = pct(c[measure],c[den])
        row[name+'_replies10_pct'] = pct(c['reply10'],5*c['dialogues'])
        row[name+'_submitted10_pct'] = pct(c['in10'],c['sent'])
    for role in ('SR','MR','LR'):
        c = pooled(r['sites'][role] for r in trials)
        hours = 2*c['sites']
        for k in ('offers','served','delivered','by10','by60','overflow','readings'):
            row[role+'_'+k] = c[k]
            row[role+'_'+k+'_h'] = round(c[k]/hours,3)
        for k in ('delivered','by10','by60'):
            row[role+'_'+k+'_pct'] = pct(c[k],c['offers'])
        row[role+'_weak_pct'] = pct(c['weak_delivered'],c['weak'])
        row[role+'_dl_pct'] = pct(c['down_tx'],hours*(2120 if role=='SR' else 1080))
        row[role+'_tx_s_h'] = round(c['air_us']/hours/b.SECOND,3)
    row['served_h'] = round(sum(row[r+'_served'] for r in ('SR','MR','LR'))/(2*len(trials)),2)
    row.update(collision_pct=pct(a['collisions'],a['shared']),shared=a['shared'],
               sensor_pct=pct(net['sensor_core'],net['samples']),
               timely_pct=pct(net['on_time'],net['samples']),
               weak_sensor_pct=pct(net['weak_core'],net['weak_samples']),
               weak_timely_pct=pct(net['weak_fresh'],net['weak_samples']),
               regional_pct=pct(net['regional'],net['regional_wanted']),
               rx_s_h=round(net['rx_us']/net['eligible_h']/b.SECOND,3),
               client_tx_s_h=round(net['client_us']/net['enrolled_h']/b.SECOND,3))
    for k in ('samples','sensor_core','weak_samples','weak_core','on_time','weak_fresh',
              'relay_reading_drop','relay_chat_drop','sensor_overwritten','regional_wanted','regional',
              'w0','w1','w2'):
        row[k] = net[k]
    row['license'] = sb.idle.LICENSE
    return row


def study():
    """The exploratory panel, the expanded comparisons and two power modes."""
    for work in ('resident','busy','visitors','few'):
        for policy in POLICIES:
            if work in ('resident','busy'):
                n = 8 if policy in ('v1','uniform','deadline','class','fast','bias','tilt','early') else 4
            elif policy in (('v1','tilt') if work=='visitors' else ('v1','tilt','fast','bias')):
                n = 4
            else:
                continue
            yield work,policy,12 if work=='visitors' else 6,0,sb.s.SEEDS[:n]
    for work in ('awake','standby'):
        for rate in RATES:
            for policy in ('v1','tilt','fast'):
                if (work=='standby' or policy=='fast') and rate in (600,750,1350,2250):
                    continue
                if rate!=2250:
                    yield work,policy,6,rate,sb.s.SEEDS[:8 if work=='awake' else 4]


def sample(job):
    work,policy,seed,burst,rate,read,save = job
    name = f'{work}-{policy}-{seed}-{burst}-{rate}.json'
    if read:
        r = json.loads((read/name).read_text())
        if (work,policy,seed,burst,rate or None)!=tuple(r[k] for k in
                ('work','policy','seed','burst','sr_rate')):
            raise ValueError('wrong input '+name)
    else:
        r = trial(work,policy,seed,burst,rate or None)
        if save:
            with (save/name).open('x') as f:
                json.dump(r,f,separators=(',',':'))
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work',choices=(*WORK,*CHAT),nargs='+',default=['resident','busy'])
    p.add_argument('--policies',choices=POLICIES,nargs='+',default=['v1','tilt'])
    p.add_argument('--seeds',type=int,nargs='+',default=sb.s.SEEDS)
    p.add_argument('--burst',type=int,choices=range(19),default=6)
    p.add_argument('--sr-rates',type=int,nargs='+',default=[0],help='nominal per SR site-hour, 0 uses fixture')
    p.add_argument('--per-seed',action='store_true',help='separate rows for paired comparisons')
    p.add_argument('--study',action='store_true',help='use all published cases instead of custom settings')
    p.add_argument('--workers',type=int,default=1)
    paths = p.add_mutually_exclusive_group()
    paths.add_argument('--save',type=Path)
    paths.add_argument('--read',type=Path)
    a = p.parse_args()
    if len(set(a.seeds))!=len(a.seeds) or len(set(a.sr_rates))!=len(a.sr_rates) or any(
            not 0<=n<=5000 for n in a.sr_rates):
        p.error('use distinct seeds and rates between 0 and 5000')
    if set(a.work).intersection(CHAT) and set(a.sr_rates).difference(RATES):
        p.error('for pure chat choose --sr-rates from '+str(list(RATES)))
    if a.save:
        a.save.mkdir(parents=True,exist_ok=True)
    cases = list(study()) if a.study else [
        (w,policy,a.burst,rate,a.seeds) for w in a.work for rate in a.sr_rates for policy in a.policies]
    jobs = [(w,policy,seed,burst,rate,a.read,a.save)
            for w,policy,burst,rate,seeds in cases for seed in seeds]
    if a.workers==1:
        results = list(map(sample,jobs))
    else:
        from multiprocessing import Pool
        with Pool(a.workers) as pool:
            results = pool.map(sample,jobs,chunksize=1)
    def rows():
        it = iter(results)
        for *_,seeds in cases:
            runs = [next(it) for seed in seeds]
            if a.per_seed:
                for r in runs:
                    yield aggregate([r])
            else:
                yield aggregate(runs)
    sb.idle.write(rows())


if __name__=='__main__':
    main()
