# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Paired protected restarts on the 24-site R2 workload. Use replay_cold.py."""
import argparse
import csv
import sys
import tempfile
from collections import Counter, OrderedDict, defaultdict
from multiprocessing import Pool
from unittest.mock import patch

import network as n
from network import B, H, S, t, m, op, r2, CUT, END
from qk_beats import Delivery, Post

START = CUT*B
PRIVATE = op.lc.sb.PRIVATE
FIELDS = '''full_trace resident_trace all_n all_proof opened_n opened_proof
sent_n sent_proof sent_live cut_weak_planned cut_weak_verified sent_delivered
cut_samples cut_landed cut_alarms cut_alarm_ok cut_listeners cut_region60 cut_heard
cut_event_n cut_event_ok listeners heard region60 event_n event_ok samples landed
alarms alarms_done site_peak_us peak_queue tower_us backhaul_us client_us
boot_done boot_n boot_waits new_done new_n attempts colliders grant_us'''.split()
EXTRA = '''drop_access drop_links drop_custody drop_proof_cache
logged restored restored_proof log_peak log_evict
forwarded_probe returned_proof echo_ul early_group early_us catch_us catch_attempt catch_collision catch_values
group_ul60 group_air60 group_live60 first_n first_ok cross_n cross_ok cross_final
pre_samples pre_landed pre_alarms pre_safe'''.split()
TAGS = 'pending accepted waiting_proof waiting_data exposed'.split()
SEEDS = list(r2.SEEDS[:12])+[61441+13*j for j in range(12)]

POLICIES = {
    'warm', 'cold', 'log', 'probe', 'probe_fast_tail', 'probe_slot',
    'probe_slot_fast', 'probe_slot_steady', 'probe_slot_late', 'probe_slot_resume',
    'probe_slot_resume_late', 'probe_slot_late_catch', 'probe_slot_resume_late_catch',
    'probe_slot_late_catch_steady', 'probe_slot_resume_late_catch_steady',
}


def stats(a, name, seed):
    raw = n.measure(a, name, seed)
    row = {k:raw[k] for k in FIELDS}
    c = a.cold
    def confirmed(p, end):
        ack = a.receipts.get(p)
        return a.done.get(ack.serial, end) if ack else end
    for tag, ps in a.watch.items():
        for p, end in ps.items():
            when = confirmed(p, end)
            assert when >= START
            c[tag+'_n'] += 1
            c[tag+'_ok'] += when < end
            c[tag+'_180'] += when < end and when-START <= 180*S
    for p, members in a.resident_groups.items():
        if START <= p.born < END*B:
            if a.ups.get(p,p.expires) <= p.born+60*S:
                c['group_ul60'] += len(members)
            for u in members:
                if a.home[u] in a.early_air.get(p,()):
                    c['group_air60'] += 1
                if a.home[u] in a.possible.get(p,()):
                    c['group_live60'] += 1
        if p in a.inflight:
            c['cross_final'] += len(a.inflight[p] & p.heard)
    for u, at in a.issued:
        if START-180*S <= at < START:
            c['pre_samples'] += 1
            c['pre_landed'] += (u,at) in a.landed
    for p in a.alarms:
        if START-180*S <= p.born < START:
            c['pre_alarms'] += 1
            c['pre_safe'] += a.alarm_done.get(p,p.expires) < p.expires
    for k in EXTRA+[tag+'_'+s for tag in TAGS for s in ('n','ok','180')]:
        row[k] = c[k]
    assert 0 <= row['cut_region60'] <= row['group_air60'] <= row['cut_listeners']
    assert row['pending_n'] == row['waiting_data_n'] + row['waiting_proof_n']
    assert row['exposed_n'] <= row['accepted_n'] <= row['pending_n']
    for p in a.old_group:
        if START<=p.born<END*B:
            assert sum(len(us) for us in p.targets.values())==22
            assert p.sender in p.targets[a.home[p.sender]]
    return {**raw, **row}

def fault(a, cold):
    """Observe identical vulnerable work before the first tick of darkness."""
    for g in a.groups:
        end = g[0].born+H
        if end <= START:continue
        for p in g:
            if p not in a.generated or p.born >= START:continue
            ack = a.receipts.get(p)
            if ack and a.done.get(ack.serial,START)<START:continue
            a.watch['pending'][p] = end
            if p in a.ups:a.watch['accepted'][p] = end
            a.watch['waiting_proof' if p.heard else 'waiting_data'][p] = end
    for p, users in a.resident_groups.items():
        if START-60*S <= p.born < START:
            a.inflight[p] = users - p.heard
            a.cold['cross_n'] += len(a.inflight[p])
        if START <= p.born < START+90*S:a.cold['first_n'] += len(users)
    def count(p):
        orig = a.originals.get(p,p)
        if orig in a.watch['accepted']:
            a.watch['exposed'][orig] = a.watch['accepted'][orig]
    c, r = a.cold, a.router
    for i in a.join.dark:
        for queue in (a.dl[i],a.scheduled[i],a.robust_dl[i]):
            c['drop_access'] += len(queue)
            for *_,d in queue:count(d.post)
            if cold:queue.clear()
        c['drop_proof_cache'] += len(a.proof_cache[i])
        if not cold:continue
        for book in (a.feedback,a.request,a.books,a.proof_cache,a.proof_retry,
                     a.outstanding,a.dests):
            book[i].clear()
        # Fence all previous client return appointments for the dark beat.
        a.reserved[i].update(range(a.limits[i]))
        for u in a.talkers[i]:
            a.confirmed.pop(u,None)
        a.hist[i].clear()
        a.hist[i].extend([0]*4)
        for credit in (a.private,a.cash_us,a.limit_credit,r.bank,r.pending_credit):
            credit.pop(i,None)
        r.lan.pop(i,None)
        if i in t.HUBS:r.seen[i].clear()
    for (i,j),q in r.routes.items():
        if i not in a.join.dark:continue
        records = [x for x in q.refs if x is not None]
        assert len(records)==q.n==q.pool.used
        c['drop_links'] += len(records)
        held = [x for parcel in q.custody.pending.values() for x in parcel.items]
        c['drop_custody'] += len(held)
        for *_,p in records+held:count(getattr(p,'body',p))
        if not cold:continue
        # Preserve the measurement high water only. Each transmitter loses
        # its R2 pool, batch, retry and unconfirmed custody parcels.
        q.lib.lc_init(q.pool)
        q.pool.peak = q.peak
        q.batch = r2.Batch()
        q.refs = [None]*r2.CAP
        q.packet = q.echo_hint = None
        q.n = q.ghost = q.reports = 0
        q.custody = type(q.custody)()
        assert not q.pool.used and not q.custody.pending and not any(q.refs)
    if cold:
        for when, jobs in a.timers.items():
            a.timers[when] = [x for x in jobs if x[0] not in a.join.dark]

def wrap(arm,policy):
    def setup(*args):
        Base,Router,repair = n.wrapper(arm)(*args)
        # Fixed changeover tick preserves identical outstanding work across
        # arms. Steady runs exercise the same rules from the first beat.
        enabled = 0 if 'steady' in policy else CUT
        class Region(Base):
            def install(self):
                super().install()
                self.cold = Counter()
                self.catch_draw = n.Random(self.a.seed+482034)
                self.last_proof = defaultdict(OrderedDict)
                self.outbox = defaultdict(OrderedDict)
                self.deferred = defaultdict(list)
                self.watch = {tag:{} for tag in TAGS}
                self.inflight, self.early_air, self.possible = {}, {}, {}
                self.logbooks = [OrderedDict() for _ in self.cells]

            def prepare(self,beat):
                if self.tick == CUT:fault(self,policy!='warm')
                if self.tick == CUT+3 and 'log' in policy:
                    for i in self.join.dark:
                        for p,at in self.logbooks[i].items():
                            if START-at>180*S or p.expires<=(CUT+8)*B:continue
                            self.cold['restored'] += 1
                            self.cold['restored_proof'] += p in self.originals
                            self.enqueue_dl(Delivery(p,i),self.tick*B,0)
                self.admission_use = set(self.join.s.live) | {x.site for x in self.join.s.arrivals.get(self.tick,())}
                returning = set(self.join.away) if 'resume' in policy else set()
                super().prepare(beat)
                for u in sorted(returning-self.join.away):
                    # One extra request after a successful return, paced per
                    # client and older message. No global fault notification.
                    for p in self.outbox[u]:
                        when = self.tick+1+(p.serial*7+u)%12
                        if p.born<self.tick*B:
                            self.deferred[when].append((p,when+12))
                for p,stop in self.deferred.pop(self.tick,()):
                    u = p.sender
                    at = self.tick*B
                    if p not in self.outbox[u] or at>=p.expires:continue
                    if self.source[u] or u in self.offline:
                        if self.tick<stop:
                            self.deferred[self.tick+1].append((p,stop))
                        continue
                    obj = Post(at,u,p.topic,p.targets,0,min(p.expires,at+6*B))
                    obj.inquiry = p
                    self.arrive(obj)
                if self.tick>=enabled and 'slot' in policy:
                    self.group_slot()

            def group_slot(self):
                # The LR grant position is idle only if neither admission
                # nor burst recovery needs it. The fixed schedule allows
                # one contended client UL on a different hop each beat.
                width = n.rf(10,64)+self.guard
                assert width<=n.WIDTH and self.frame['start_us']>=n.WIDTH
                now = self.tick*B + self.frame['start_us']-n.WIDTH
                for i,users in enumerate(self.pending):
                    if (i in self.admission_use or i in self.silent or
                            not self.join.up(i) or self.join.burst(i)):continue
                    contenders = []
                    for u in sorted(users):
                        fifo = self.source[u]
                        if (not fifo or u in self.sent or u in self.primary or u in self.fallback
                                or u in self.held_alerts or u in self.offline):continue
                        p = fifo[0]
                        if (p.topic in ('regional','event') and p.born<=self.tick*B
                                and now+width<p.expires and self.hears(u)):
                            contenders.append(u)
                    for u in contenders:
                        self.audit(u)
                        before = self.stats['client_us']
                        self.sent.add(u)
                        self.stats['client_us'] += width-self.guard
                        self.cold['early_us'] += width-self.guard
                        self.decoded = False
                        if len(contenders)>1:
                            self.stats['collision_attempts'] += 1
                        elif self.ul_ok(u,10):
                            self.winners[i] += 1
                            self.accept_posts(u,[self.source[u].popleft()],False,now,width)
                        else:self.stats['uplink_loss'] += 1
                        self.record(u,'shared',before,len(contenders)>1)

                    if 'catch' in policy:
                        self.catch_up(i,now+width,n.WIDTH-width)

            def catch_up(self,i,at,remaining):
                # Two queued readings fit the residual 92.880 ms, including
                # guard. Use only ordinary awake clients with no competing UL.
                us = n.rf(8,56)
                assert us+self.guard<=remaining and us<=400000
                claims = []
                for u in self.talkers[i]:
                    if (len(self.records[u])<2 or u not in self.check or u in self.sent or
                            u in self.primary or u in self.fallback or u in self.held_alerts or
                            u in self.offline or u in self.pending[i] or self.source[u]):continue
                    if self.catch_draw.randrange(4)==0 and self.hears(u):claims.append(u)
                for u in claims:
                    self.audit(u)
                    before = self.stats['client_us']
                    self.stats['client_us'] += us
                    self.cold['catch_us'] += us
                    self.cold['catch_attempt'] += 1
                    self.sent.add(u)
                    self.decoded = False
                    if len(claims)>1:
                        self.stats['collision_attempts'] += 1
                        self.cold['catch_collision'] += 1
                    elif self.ul_ok(u,8):
                        self.winners[i] += 1
                        for _ in range(2):
                            born = self.records[u].popleft()
                            self.collected((u,born),i,at+us+self.guard)
                            self.stats['collected'] += 1
                            self.cold['catch_values'] += 1
                    else:self.stats['uplink_loss'] += 1
                    self.record(u,'shared',before,len(claims)>1)

            def enqueue_dl(self,d,due,priority):
                p = d.post
                if hasattr(p,'sealed'):
                    assert not priority and not d.copies and due>=p.born
                    inner = p.sealed
                    assert inner.sender == p.sender and inner.targets == p.targets
                    # Keep transport arrival state distinct for the original
                    # and replay. A slow original may still be in custody.
                    inner.at_cell = min(getattr(inner,'at_cell',due),due)
                    inner.first_stage = inner.at_cell
                    d.post = p = inner
                    d.replayed = True
                if hasattr(p,'first_stage'):
                    p.at_cell = min(p.at_cell,p.first_stage)
                if ('fast' in policy and self.tick>=enabled and
                        p.topic in ('regional','event') and priority==1):
                    # Advance just the planned repeats, keeping the existing count.
                    self.cold['early_group'] += 1
                    delayed = self.delayed
                    self.delayed = False
                    try:return super().enqueue_dl(d,(self.tick+1)*B,priority)
                    finally:self.delayed = delayed
                if ('log' in policy and not priority and not d.copies and
                    p.topic in PRIVATE and not hasattr(p,'inquiry')):
                    table = self.logbooks[d.site]
                    if p not in table:
                        table[p] = due
                        self.cold['logged'] += 1
                        if len(table)>64:
                            _,at = table.popitem(last=False)
                            self.cold['log_evict'] += due-at<180*S
                        self.cold['log_peak'] = max(len(table),self.cold['log_peak'])
                return super().enqueue_dl(d,due,priority)

            def arrive(self,p):
                if (p.topic in PRIVATE and p not in self.originals and
                        not hasattr(p,'inquiry') and ('resume' in policy or 'late' in policy)):
                    q = self.outbox[p.sender]
                    q[p] = True
                    if len(q)>32:q.popitem(last=False)
                    if 'late' in policy:
                        for beats in (150,240):
                            at = p.born//B+beats
                            if at>=enabled:self.deferred[at].append((p,at+12))
                if p in self.originals:
                    table = self.last_proof[p.sender]
                    table[self.originals[p]] = p
                    if len(table)>32:table.popitem(last=False)
                super().arrive(p)

            def route(self,p,site,targets,now):
                if ('probe' in policy and self.tick>=enabled and hasattr(p,'inquiry')):
                    if hasattr(p,"sealed"):return
                    inner = p.inquiry
                    echo = inner in self.originals
                    if not echo:
                        ack = self.proof_cache[site].get(inner)
                        if ack and ack.at_cell<=now<ack.expires:
                            return super().route(p,site,targets,now)
                    if now>=inner.expires:return
                    assert inner.sender==p.sender and self.home[p.sender]==site
                    # A fresh transport envelope carries the very same logical record.
                    p.sealed = inner
                    p.expires = inner.expires
                    self.ups.setdefault(inner,now)
                    self.cold['echo_ul' if echo else 'forwarded_probe'] += 1
                    k = t.tr.RECEIPT if echo else t.tr.DATA
                    return self.router.forward(site,now,k,p.expires,targets,p)

                if p in self.originals:self.logbooks[site].pop(self.originals[p],None)
                return super().route(p,site,targets,now)

            def trunk(self,role,start,width):
                if ('tail' in policy and self.tick>=enabled and len(role)==4 and role[2]=='retry'):
                    return self.retry_group(role,start,width)
                return super().trunk(role,start,width)

            def receive_down(self,d,pri,now,center,sf,bad,outcomes):
                p = d.post
                # A repeat decoded at the original endpoint may retrieve its
                # previously generated proof. It cannot create a second DM.
                if (getattr(d,'replayed',False) and p not in self.originals and
                        not getattr(d,"answered",False) and not bad):
                    u = m.destination(p)
                    ack = self.last_proof[u].get(p)
                    if ack and now-ack.born>=2*B and self.receives(u):
                        if u not in outcomes:
                            outcomes[u] = (self.down.random()>=self.a.dl_loss and
                                           self.radio.pass_rf(u,sf,False))
                        if outcomes[u]:
                            d.answered = True
                            assert p.heard=={u} and ack.sender==u
                            if ack not in self.source[u] and now+30000<ack.expires:
                                copy = Post(now+30000,u,ack.topic,ack.targets,0,ack.expires)
                                copy.inquiry = ack
                                self.cold['returned_proof'] += 1
                                self.arrive(copy)
                group = p in self.resident_groups and now-p.born<=60*S
                if getattr(d,'replayed',False) and not p.heard:
                    d.answered = True
                if group:before = len(p.heard)
                super().receive_down(d,pri,now,center,sf,bad,outcomes)
                if p in self.originals and p.heard:
                    self.outbox[m.destination(p)].pop(self.originals[p],None)
                if group:
                    self.early_air.setdefault(p,set()).add(d.site)
                    if not bad:self.possible.setdefault(p,set()).add(d.site)
                    if START<=p.born<START+90*S:self.cold['first_ok']+=len(p.heard)-before
                    if p in self.inflight:self.cold['cross_ok']+=len(p.heard)-before
        if 'tail' in policy:
            Region.retry_group = n.bench.group_retry()
        return Region,Router,repair
    return setup

def run(job):
    arm,policy,seed,lib = job
    with patch.object(n.bench,'wrap',lambda _:wrap(arm,policy)),patch.object(n.bench,'measure',stats):
        row = n.bench.run(('lean',seed,100,lib))
    keys = FIELDS+EXTRA+[tag+"_"+s for tag in TAGS for s in ("n","ok","180")]
    return dict(panel=arm,policy=policy,seed=seed,**{k:row[k] for k in keys})

if __name__=='__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('policies',nargs='+',choices=sorted(POLICIES))
    cli.add_argument('--sites',nargs='+',choices=['eight','pair','hub','town'],default=['eight'])
    cli.add_argument('--start',type=int,default=0)
    cli.add_argument('--stop',type=int,default=1)
    cli.add_argument('--jobs',type=int,default=8)
    args = cli.parse_args()
    assert __debug__ and 0<=args.start<args.stop<=len(SEEDS)
    with tempfile.TemporaryDirectory() as td:
        lib = r2.build(td)
        jobs = [('safe_'+s,p,k,lib) for k in SEEDS[args.start:args.stop] for s in args.sites for p in args.policies]
        with Pool(args.jobs,maxtasksperchild=6) as pool:
            w = None
            for row in pool.imap(run,jobs):
                if w is None:
                    w = csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row)
                sys.stdout.flush()
