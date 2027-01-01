# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Congestion policy for the five-second radio model. No per-user fair queues."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
import heapq
from unittest.mock import patch

import loracell_windows as w

S,B = w.S,w.B
OPEN,GUARD,PROTECT,LIMIT = range(4)


@dataclass(frozen=True)
class Policy:
    # Network-local collectors only. Permission to export is never implied.
    hubs: tuple = ()
    share: int = 20
    enabled: bool = True
    early: bool = False
    shed_repeats: bool = True
    def __post_init__(self):
        if (self.share not in (0,10,20,30,40) or len(set(self.hubs))!=len(self.hubs)
                or any(type(i)!=int or i not in w.t.HUBS for i in self.hubs)):
            raise ValueError('Invalid regional share or hub ACL')


DEFAULT = Policy()


@dataclass
class Pressure:
    state: int = OPEN
    busy: int = 0
    clear: int = 0
    phase: int = 0
    local_credit: int = 12
    remote_credit: int = 0
    congested: bool = False
    critical: bool = False

    def step(self,used,capacity,oldest,local,full=False):
        # Ages in authorization frames. No RF oracle or network-wide feedback.
        self.busy = min(2,self.busy+1) if used*100>=85*capacity and oldest else 0
        self.clear = self.clear+1 if used*100<70*capacity and not oldest and not full else 0
        if full or self.busy==2:
            if self.state>=PROTECT and local>=3:
                self.state = LIMIT
            elif full or oldest>=2:
                self.state = max(PROTECT,self.state)
            else:
                self.state = max(GUARD,self.state)
        elif self.clear>=6:
            self.state = max(OPEN,self.state-1)
            self.clear = 0
        self.local_credit = min(12,self.local_credit+1)
        return self.state

    def regional(self,share):
        # 20 percent selects indices 2 and 7. Spare turns are always lent.
        return (self.phase*share+50)%100+share>=100

    def allow(self,guest,local,outside,share):
        if self.state>=GUARD and guest:
            return False
        if self.state>=PROTECT and not local:
            if outside:
                return False
            # Retain a paced flow of new regional starts under pressure.
            self.remote_credit += share
            if self.remote_credit<100:
                return False
            self.remote_credit -= 100
        if self.state==LIMIT and local:
            if self.local_credit<2:
                return False
            self.local_credit -= 2
        return True


@dataclass(frozen=True)
class Report:
    post: object
    topic = 'alarm'


class AuthorizedForwarding:
    """Fork only after real home collection. Copies share hops and the original expiry."""
    def forward(self,site,t,kind,expiry,targets,body):
        m = self.m
        if isinstance(body,Report):
            assert expiry==body.post.expires and kind==w.t.tr.DATA
            if t>=min(expiry,self.end):
                return
            if site in targets:
                assert site in m.qos.hubs
                m.regional_done.setdefault((body.post,site),t)
                targets = tuple(h for h in targets if h!=site)
            if targets:
                super().forward(site,t,kind,expiry,targets,body)
            return
        super().forward(site,t,kind,expiry,targets,body)
        if (m.qos.hubs and body in m.alarms and site in targets and
                t<min(expiry,self.end) and m.alarm_done.get(body)==t):
            # Authorization is from the native alarm roster, never a priority mark.
            assert body.sender in m.authorized[m.home[body.sender]]
            others = tuple(h for h in m.qos.hubs if h!=site)
            if others:
                super().forward(site,t,w.t.tr.DATA,expiry,others,Report(body))


class Order(int):
    """Temporary heap key. Restore original priority before any protocol decision."""
    def __new__(cls,rank,original):
        value = super().__new__(cls,rank)
        value.original = original
        return value


def original(priority):
    return priority.original if isinstance(priority,Order) else priority


class Managed:
    qos = DEFAULT

    def install(self):
        super().install()
        self.pressure = [Pressure() for _ in self.cells]
        self.qcounts = Counter()
        self.regional_done = {}
        self.openers_qos = {g[0] for g in self.groups}
        self.openers_qos.update(g[0] for g in getattr(self,'pairings',()))
        self.contested = set()
        self.q_sent = False

    def urgent(self,p):
        return isinstance(p,Report) or super().urgent(p)

    def local_post(self,p,i):
        # Source binding at this tower and no outgoing branch.
        return p.sender>=0 and self.home[p.sender]==i and len(p.targets)==1 and i in p.targets

    def prepare(self,beat):
        if self.qos.enabled:
            now = self.tick*B
            for i,ctl in enumerate(self.pressure):
                old = local = waiting = 0
                if ctl.state or self.used[i]*100>=85*self.limits[i]:
                    for pri,due,_,d in self.scheduled[i]:
                        if (due<now<d.post.expires and not getattr(d,'optional',False)
                                and (self.qos.early or (pri==0 and not d.copies))):
                            age = (now-due+B-1)//B
                            waiting += 1
                            old = max(old,age)
                            if self.local_post(d.post,i):
                                local = max(local,age)
                    for due,_,pri,d in self.dl[i]:
                        if (due<now<d.post.expires and not getattr(d,'optional',False)
                                and (self.qos.early or (pri==0 and not d.copies))):
                            age = (now-due+B-1)//B
                            waiting += 1
                            old = max(old,age)
                            if self.local_post(d.post,i):
                                local = max(local,age)
                full = len(self.dl[i])+len(self.scheduled[i])>=184
                ctl.congested = full or self.qos.early or waiting>=max(6,self.limits[i])
                ctl.critical = self.qos.early or waiting>=144
                state = ctl.step(self.used[i],self.limits[i],old,local,full)
                if w.START<=now<w.END:
                    self.qcounts['state_'+str(state)] += 1
        super().prepare(beat)

    def route(self,p,site,targets,now):
        if self.qos.enabled and getattr(getattr(p,'inquiry',None),'qos_refused',False):
            return
        if self.qos.enabled and p in self.openers_qos and p not in self.ups and not self.urgent(p):
            if getattr(p,'qos_refused',False):
                return
            guests = getattr(self,'guests',())
            guest = p.sender in guests
            outside = guest or any(u in guests for ids in p.targets.values() for u in ids)
            local = self.local_post(p,site)
            ctl = self.pressure[site]
            restrict = ctl.critical if local and not guest else ctl.congested
            if restrict and not ctl.allow(guest,local,outside,self.qos.share):
                p.qos_refused = True
                # Stop only tower work. An unaware terminal can still seek its receipt.
                if w.START<=p.born<w.END:
                    self.qcounts['busy_'+('visitor' if guest else 'local' if local else 'remote')] += 1
                return
        return super().route(p,site,targets,now)

    def issue(self,m,step,now):
        if (self.qos.enabled and step=='check' and m.state=='request' and
                self.pressure[m.new].state>=GUARD and self.pressure[m.new].congested and m.u not in self.offline
                and not getattr(m,"failed",0)):
            # A decoded request costs airtime. An established handoff keeps progressing.
            self.qcounts['visitor_defer'] += 1
            return
        return super().issue(m,step,now)

    def enqueue_dl(self,d,due,priority):
        i = d.site
        depth = len(self.dl[i])+len(self.scheduled[i])
        if depth>=184:
            emergency = self.urgent(d.post) and not getattr(d,'optional',False)
            fresh = not d.copies and not getattr(d,'optional',False)
            if self.qos.enabled and self.qos.shed_repeats and fresh and (not emergency or depth>=192):
                # A delayed extra copy has no independent custody commitment.
                for queue in (self.scheduled[i],self.dl[i]):
                    for j,(_,_,_,retry) in enumerate(queue):
                        if (getattr(retry,'optional',False) or retry.copies) and not self.urgent(retry.post):
                            if self.books[i].get(retry.post) is retry:
                                self.books[i].pop(retry.post)
                            queue[j]=queue[-1]
                            queue.pop()
                            heapq.heapify(queue)
                            depth-=1
                            if w.START<=self.tick*B<w.END:
                                self.qcounts['shed_repeat']+=1
                            break
                    else:
                        continue
                    break
            if depth>=192 or depth>=184 and not emergency:
                if getattr(d,'optional',False) and self.books[i].get(d.post) is d:
                    self.books[i].pop(d.post)
                if w.START<=self.tick*B<w.END:
                    self.qcounts['dl_urgent_drop' if emergency else 'dl_drop'] += 1
                return
        result = super().enqueue_dl(d,due,original(priority))
        self.qcounts['dl_peak'] = max(self.qcounts['dl_peak'],len(self.dl[i])+len(self.scheduled[i]))
        return result

    def receive_down(self,d,pri,now,*args):
        if d.site in self.contested and not self.q_sent and not self.urgent(d.post):
            self.q_sent = True
            ctl = self.pressure[d.site]
            ctl.phase = (ctl.phase+1)%10
            if w.START<=now<w.END:
                self.qcounts['local_win' if self.local_post(d.post,d.site) else 'remote_win'] += 1
        return super().receive_down(d,original(pri),now,*args)

    def send_down(self,i,now,width,center,robust=False):
        ctl = self.pressure[i]
        if not self.qos.enabled or ctl.state<PROTECT or not ctl.congested or robust or 'down_sf' not in self.frame:
            return super().send_down(i,now,width,center,robust)
        jobs = self.scheduled[i]
        while self.dl[i] and self.dl[i][0][0]<=now:
            due,num,pri,d = heapq.heappop(self.dl[i])
            heapq.heappush(jobs,(pri,due,num,d))
        if len(jobs)<2:
            return super().send_down(i,now,width,center,robust)
        local = regional = False
        want_remote = ctl.regional(self.qos.share)
        for j,(pri,due,num,d) in enumerate(jobs):
            p = d.post
            if self.urgent(p):
                rank = -2 if pri==-2 else -1
            elif getattr(d,'optional',False):
                rank = 30
            else:
                here = self.local_post(p,i)
                if p.expires>now and d.channel!=center:
                    local |= here
                    regional |= not here
                # Use the existing queue order within each tier and scope.
                rank = (pri*4 if pri>=0 else pri)+int(here==want_remote)
                if p in self.originals and not getattr(d,'optional',False):
                    rank = min(rank,1)
            jobs[j] = (Order(rank,pri),due,num,d)
        heapq.heapify(jobs)
        self.q_sent = False
        if local and regional:
            self.contested.add(i)
        try:
            return super().send_down(i,now,width,center,robust)
        finally:
            self.contested.discard(i)
            jobs[:] = [(original(pri),due,num,d) for pri,due,num,d in jobs]
            heapq.heapify(jobs)


def bounded(queue,item,c,put):
    if (queue.n>=192 or (not queue.urgent(item[-1]) and queue.n-len(queue.fast)>=184)):
        c[w.t.tr.NAMES[item[1]]+'_drop'] += 1
        return
    return put(queue,item,c)


@contextmanager
def service(settings=DEFAULT):
    # Install after any shared ATAK or host-controller specialization.
    trial,base_put = w.trial,w.Queue.put
    def put(q,item,c):
        return bounded(q,item,c,base_put)
    def run(job):
        if job[1]!='5':
            raise ValueError('QoS requires five-second service')
        normal = w.metrics
        class Scheduled(Managed,w.Service):
            qos = settings
        class Router(AuthorizedForwarding,w.Ledger):
            pass
        def measure(m):
            result = normal(m)
            result['qos'] = summary(m)
            return result
        with (patch.object(w,'Service',Scheduled),patch.object(w,'Ledger',Router),
              patch.object(w,'metrics',measure),patch.object(w.Queue,'put',put)):
            return trial(job)
    with patch.object(w,'trial',run):
        yield


def summary(m):
    c = m.qcounts.copy()
    for p in m.alarms:
        if not w.START<=p.born<w.END:
            continue
        dest = [h for h in m.qos.hubs if h!=m.router.parent[m.home[p.sender]]]
        arrived = [m.regional_done.get((p,h),p.expires) for h in dest]
        c['alert_wanted'] += len(dest)
        c['alert_60'] += sum(t-p.born<=60*S for t in arrived)
        c['alert_received'] += sum(t<p.expires for t in arrived)
        c['alert_all'] += bool(dest) and max(arrived)<p.expires
        c['alert_sources'] += bool(dest)
    for g in m.groups:
        if not w.START<=g[0].born<w.END:
            continue
        stop = g[0].born+w.H
        tag = 'local' if m.local_post(g[0],m.home[g[0].sender]) else 'remote'
        for p in g:
            got = m.done.get(p.serial,stop) if p in m.generated else stop
            ack = m.receipts.get(p)
            proof = m.done.get(ack.serial,stop) if ack else stop
            c[tag+'_n'] += 1
            c[tag+'_ten'] += got<stop and got-p.born<=10*S
            c[tag+'_verified'] += proof<stop
    assert c['dl_peak']<=192
    return dict(c)
