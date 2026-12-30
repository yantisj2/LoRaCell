# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Matched R2 restart experiments. Use replay_stagger.py to stage the radio hooks."""
import argparse
from collections import Counter, defaultdict
import csv
from multiprocessing import Pool
import sys
import tempfile
from unittest.mock import patch

import cold
from cold import B, S, H, n, m, t, CUT, START, END, r2, Post, SEEDS

BASE = 'probe_slot_late_catch'
WRAP = cold.wrap
SCORE = cold.stats
LIMIT = START+180*S
# (delay in beats after a successful release, number of jitter buckets)
WAVES = {
    'baseline': (), 'spread': ((1,12),), 'first': ((0,3),),
    'two': ((0,3),(4,3)), 'rapid': ((0,2),(3,2),(6,2)),
    'push': ((0,3),(4,3)), 'echo': ((0,3),(4,3)),
    'roster': (), 'roster_first': ((0,3),), 'roster_pair': ((0,3),),
    'roster_return': ((0,3),), 'roster_wide': ((0,3),),
}
BREAKS = ('source','transit','down','proof_source','proof_transit','proof_down')
EXTRA = '''sent_10 sent_60 sent_180 opened_10 opened_60 sent_region_n sent_region_10
cut_weak_alarms cut_weak_alarm_ok cut_proof180
early_new early_new_10 early_new_180 early_new_ok early_new_proof
early_planned early_planned_180 early_planned_ok
early_alarm early_alarm_ok early_sensor early_sensor_ok
first_60 first_120 first_150 first_240 first_300 first_600
blocked_sender blocked_receiver blocked_any not_returned
returned returned180 weak_n_pre weak180 local_pre local180
replay_posts replay_ul replay_early_ul resent_acks
urgent_n urgent_ok recovered_data
hot_count hot_attempts hot_hits hot_us'''.split()
EXTRA += ['miss_'+x for x in BREAKS]
EXTRA += ['missing_'+x for x in ('client','accepted','proof')]
KEYS = cold.FIELDS+cold.EXTRA+[g+'_'+k for g in cold.TAGS for k in ('n','ok','180')]+EXTRA

def measure(a,name,seed):
    row = SCORE(a,name,seed)
    c = a.stagger_count
    def proof(p):
        ack = a.receipts.get(p)
        return a.done.get(ack.serial,10**15) if ack else 10**15
    for p,end in a.watch['pending'].items():
        u,v = p.sender,m.destination(p)
        when = proof(p)
        ok = when<end and when<=LIMIT
        before = p in a.watch['waiting_proof']
        cutoff = min(LIMIT,end-1)
        left = a.released.get(u,10**15 if u in a.join.bootjobs else START)
        right = a.released.get(v,10**15 if v in a.join.bootjobs else START)
        blocked = left>=cutoff or (not before and right>=cutoff)
        if blocked:assert not ok
        c['blocked_sender'] += left>=cutoff
        c['blocked_receiver'] += not before and right>=cutoff
        c['blocked_any'] += blocked
        if u in a.join.bootjobs:
            c['returned'] += 1
            c['not_returned'] += u not in a.released
            c['returned180'] += u in a.released and left<=when<end and when<=left+180*S
        if 'weak' in (a.radio.tier[u],a.radio.tier[v]):
            c['weak_n_pre'] += 1
            c['weak180'] += ok
        if a.home[u]==a.home[v]:
            c['local_pre'] += 1
            c['local180'] += ok
        for dt in (60,120,150,240,300,600):
            c['first_'+str(dt)] += when<end and when<=START+dt*S
        data = a.done.get(p.serial,10**15)
        c['recovered_data'] += data<=cutoff
        if ok:continue
        c['missing_'+('proof' if before else 'accepted' if p in a.watch['accepted'] else 'client')] += 1
        ack = a.receipts.get(p)
        obj = ack if data<=cutoff else p
        stage = 'source' if a.ups.get(obj,10**15)>cutoff else 'transit' if getattr(obj,'at_cell',10**15)>cutoff else 'down'
        c['miss_'+('proof_' if obj is ack else '')+stage] += 1
    assert sum(c['miss_'+k] for k in BREAKS)==row['pending_n']-row['pending_180']
    for g in a.groups:
        end = g[0].born+H
        for p in g:
            when = proof(p)
            if START<=g[0].born<LIMIT:
                c['early_planned'] += 1
                c['early_planned_180'] += when<end and when<=p.born+180*S
                c['early_planned_ok'] += when<end
            if p in a.generated and START<=p.born<min(LIMIT,end):
                when_data = a.done.get(p.serial,10**15)
                c['early_new'] += 1
                c['early_new_10'] += when_data<end and when_data<=p.born+B
                c['early_new_180'] += when<end and when<=p.born+180*S
                c['early_new_ok'] += when_data<end
                c['early_new_proof'] += when<end
    for u,at in a.issued:
        if START<=at<LIMIT:
            c['early_sensor'] += 1
            c['early_sensor_ok'] += (u,at) in a.landed
    for p in a.alarms:
        if START<=p.born<LIMIT:
            c['early_alarm'] += 1
            c['early_alarm_ok'] += a.alarm_done.get(p,p.expires)<p.expires
    for p in a.urgent_posts:
        if START<=p.born<END*B:
            c['urgent_n'] += 1
            c['urgent_ok'] += proof(p)<p.expires
    for key in EXTRA:
        if key not in row:row[key] = c[key]
    return row

class Poll(n.restore.Restore):
    """Spend only unused UL room following previously decoded grants."""
    def __init__(self,a,mode):
        super().__init__(a)
        self.mode = mode
        self.hints = {}
        self.order = Counter()
        self.shadow = n.Random(a.a.a.seed+108831)

    def step(self,i,tick):
        a = self.a.a
        row = self.roster[i]
        already = self.issued.copy()
        if row:
            lo,hi = n.restore.UP
            normal = self.s.width(24,9)
            assert normal==self.s.width(25,9)
            # Compute the end of the exact compulsory roster turns before
            # any readiness or RF outcomes in the current beat are known.
            count = min((hi-lo)//normal,sum(x.seq not in already for x in row))
            pos = lo+count*normal
            sf = 9 if self.mode=='roster_wide' else 10
            w = self.s.width(64,sf)
            cap = 2 if self.mode in ('roster_pair','roster_return') else 1
            choices = sorted((x for x in row if x.seq in self.granted and
                              self.order[x.seq]<min(cap,len(self.hints.get(x.seq,())))),
                             key=lambda x:(self.order[x.seq],x.seq))
            for x in choices:
                if pos+w>hi:break
                p = self.hints[x.seq][self.order[x.seq]]
                self.order[x.seq]+=1
                a.stagger_count['hot_count'] += 1
                # Missing grant consumes its allocated opportunity. A
                # handset acts only after actual fresh admission.
                if x.done>=0:
                    assert x.seq in self.s.committed and x.step==len(x.size)
                    prev = self.a.rng
                    self.a.rng = self.shadow
                    try:
                        if self.a.page(x):a.poll_one(x,p,tick*B+pos,w,sf)
                    finally:self.a.rng = prev
                pos+=w
            assert pos<=hi
        super().step(i,tick)
        for x in self.roster[i]:
            if x.seq in self.issued and x.seq not in already:
                q = [p for p in a.outbox[x.u] if p.born<x.start*B<p.expires]
                # Only a saturating 0/1/2 request count goes in the proof.
                # Payloads are selected and stored at the client.
                if self.mode=='roster_return':
                    q.extend(p for p in reversed(a.last_proof[x.u].values())
                             if x.start*B-10*B<=p.born<x.start*B<p.expires)
                self.hints[x.seq] = q[:2]


def wrap(arm,mode):
    def build(*args):
        Base,Router,repair = WRAP(arm,BASE)(*args)

        class Region(Base):
            def install(self):
                super().install()
                self.stagger_count = Counter()
                self.polled = set()
                if mode.startswith('roster'):
                    self.join.restore = Poll(self.join,mode)
                self.waves = defaultdict(list)
                self.released = {}
                self.retry_draw = n.Random(self.a.seed+70293)

            def poll_one(self,x,p,now,w,sf):
                u = x.u
                assert u in self.offline and p.sender==u and self.join.burst(x.site)
                if p.expires<=now+w:return
                if len(self.source[u])>=16 and p not in self.source[u]:return
                if p not in self.originals and p not in self.outbox[u]:return
                before = self.stats['client_us']
                self.stats['client_us'] += w-self.guard
                self.stagger_count['hot_attempts'] += 1
                self.stagger_count['hot_us'] += w-self.guard
                self.polled.add(p)
                # Open just this appointment on the verified boot context.
                self.offline.remove(u)
                try:
                    self.decoded = self.join.decode(x,sf,True)
                    if self.decoded:
                        self.stagger_count['hot_hits']+=1
                        if p in self.source[u]:
                            self.source[u].remove(p)
                            obj = p
                        else:
                            obj = Post(now,u,p.topic,p.targets,0,p.expires)
                            obj.inquiry = p
                            self.arrive(obj)
                            self.source[u].remove(obj)
                        self.accept_posts(u,[obj],False,now,w)
                    else:self.stats['uplink_loss']+=1
                    self.record(u,'scheduled',before,False)
                finally:self.offline.add(u)

            def prepare(self,beat):
                prior = self.join.away.copy()
                super().prepare(beat)
                at = self.tick*B
                for u in sorted(prior-self.join.away):
                    self.released[u] = at
                    assert u not in self.offline and self.join.up(self.home[u])
                    if not WAVES[mode]:continue
                    for p in self.outbox[u]:
                        if p.born>=at or p.expires<=at or p in self.polled:continue
                        for start,size in WAVES[mode]:
                            offset = (p.serial*7+u)%size if mode=='spread' else self.retry_draw.randrange(size)
                            due = self.tick+start+offset
                            self.waves[due].append((p,due+(12 if mode=='spread' else 2)))
                    if mode=='echo':
                        for ack in self.last_proof[u].values():
                            if at-14*B<=ack.born<at and ack.expires>at:
                                due = self.tick+self.retry_draw.randrange(4)
                                self.waves[due].append((ack,due+2))
                for p,stop in self.waves.pop(self.tick,()):
                    u = p.sender
                    echo = p in self.originals
                    if not echo and p not in self.outbox[u]:continue
                    if p.expires<=at or u in self.offline:continue
                    assert u in self.released
                    fifo = self.source[u]
                    if p in fifo or any(getattr(x,'inquiry',None) is p for x in fifo):continue
                    if fifo and (mode!='push' or len(fifo)>=12):
                        if self.tick<stop:self.waves[self.tick+1].append((p,stop))
                        continue
                    obj = Post(at,u,p.topic,p.targets,0,min(p.expires,at+6*B))
                    obj.inquiry = p
                    obj.staggered = True
                    self.arrive(obj)
                    self.stagger_count['replay_posts'] += 1
                    self.stagger_count['resent_acks'] += echo

            def route(self,p,site,targets,now):
                if getattr(p,'staggered',False) and not hasattr(p,'sealed'):
                    assert p.sender in self.released and self.released[p.sender]<=p.born<now
                    self.stagger_count['replay_ul'] += 1
                    self.stagger_count['replay_early_ul'] += now<=LIMIT
                return super().route(p,site,targets,now)
        return Region,Router,repair
    return build

def run(job):
    arm,mode,seed,lib = job
    with patch.object(n.bench,'wrap',lambda _:wrap(arm,mode)),patch.object(n.bench,'measure',measure):
        row = n.bench.run(('lean',seed,100,lib))
    return dict(panel=arm,mode=mode,seed=seed,**{k:row[k] for k in KEYS})

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('modes',nargs='+',choices=sorted(WAVES))
    cli.add_argument('--sites',choices=['eight','pair'],default='eight')
    cli.add_argument('--start',type=int,default=0)
    cli.add_argument('--stop',type=int,default=1)
    cli.add_argument('--jobs',type=int,default=8)
    args=cli.parse_args()
    assert __debug__ and 0<=args.start<args.stop<=len(SEEDS)
    with tempfile.TemporaryDirectory() as td:
        lib=r2.build(td)
        jobs=[('safe_'+args.sites,p,k,lib) for k in SEEDS[args.start:args.stop] for p in args.modes]
        with Pool(args.jobs,maxtasksperchild=6) as pool:
            w=None
            for row in pool.imap(run,jobs):
                if w is None:
                    w=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row)
                sys.stdout.flush()
