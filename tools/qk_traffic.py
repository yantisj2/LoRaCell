# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Single changing 24-hour workload. Controller sees queues and prior UL activity."""
from collections import Counter

# Names and durations are also used for cohort reporting.
PHASES = {'normal':6,'chat':4,'venue':4,'storm':4,'overlap':2,'recovery':4}


def phase(t):
    h = (t//20)%24
    for name,duration in PHASES.items():
        if h<duration:
            return name
        h -= duration


class Day:
    def __init__(self,net,info):
        self.net = net
        self.a = net.a
        self.zone = next(z for z in info['zones'] if len(z)==3)
        self.venue = self.zone[-1]
        self.edge = self.zone[1:]
        self.storm_users = [u for i in self.edge for u in net.seats[i]]
        self.slots = [c['slots'] for c in net.cells]
        self.backlog = Counter()
        self.hold = 0
        self.observed = 0
        self.suspended = set()
        seen = set()
        self.secondary = {}
        for slot,u in enumerate(net.schedule):
            if u in seen and net.home[u] in self.zone[:2]:
                self.secondary[slot] = u
            seen.add(u)
        self.fixed = {'SR':32,'LR':32,'MR':48}

    def load(self,i,t,rate,local):
        if i==self.venue and phase(t) in ('venue','overlap'):
            return 1200,1.
        return rate,local

    def start(self,t):
        self.observed = 0
        if self.a.adaptive:
            active = self.hold>0
            self.net.boost = set(self.edge) if active else set()
            for i in self.zone:
                cell = self.net.cells[i]
                cell['slots'] = self.fixed[cell['role']] if active else self.slots[i]
            self.suspended.clear()
            if active and self.a.flex:
                # Omit one secondary UL in each MR and LR row (380 ms)
                # and restore three 110 ms venue downlinks. Keep all primaries.
                self.net.cells[self.venue]['slots'] = self.slots[self.venue]
                for slot,u in self.secondary.items():
                    width = self.net.cells[self.net.home[u]]['seats']//16
                    if (u+t)%width < (2 if self.a.venue_plan and width==4 else 1):
                        self.suspended.add(slot)
                assert len(self.suspended)==(48 if self.a.venue_plan else 32)
            self.net.counts['boost_epochs'] += active
        if phase(t) in ('chat','overlap'):
            return 120,36
        return self.a.regional,self.a.event

    def sample_users(self,users,t):
        if phase(t) in ('storm','overlap'):
            users = [u for u in users if self.net.home[u] not in self.edge]+self.storm_users
        for u in users:
            self.sample(u,t,t,'samples')
        return users

    def sample(self,u,born,t,field):
        scope = 'edge' if self.net.home[u] in self.edge else 'other'
        self.net.counts[f'day_{phase(born)}_{scope}_{field}'] += 1
        if field=='collected' and self.net.home[u] in self.edge:
            self.observed += 1

    def before_next(self,u,born,t):
        # Score freshness against the actual next generation, including
        # transitions into and out of a burst. Never used by the controller.
        if self.net.home[u] not in self.edge:
            return t-born<self.a.period
        return not any(k%self.a.period==u%self.a.period or phase(k) in ('storm','overlap')
                       for k in range(born+1,t+1))

    def may_send(self,u,t,buf):
        if all(sample[2] for sample in buf):
            return False
        if self.net.home[u] in self.net.boost and (t+u)%2 and (
                not self.a.flex or sum(not s[2] for s in buf)<2):
            self.net.counts['sensor_backoffs'] += 1
            return False
        return True

    def piggyback(self,u):
        return next((s for s in self.net.history.get(u,()) if not s[2]),None)

    def message(self,m,field,t):
        scope = 'venue' if self.net.home[m.src]==self.venue else 'outside'
        self.net.counts[f'day_{phase(m.born)}_{scope}_{field}'] += 1
        if field=='delivered' and scope=='venue' and t-m.born<=5:
            self.net.counts[f'day_{phase(m.born)}_venue_15m'] += 1

    def chat(self,p):
        prefix = f'day_{phase(p.born)}_'
        n = sum(map(len,p.members.values()))-1
        self.net.counts[prefix+'listeners'] += n
        self.net.counts[prefix+'heard'] += len(p.heard)

    def quota(self,site,t):
        if not self.a.adaptive:
            return self.a.group_slots
        slots = self.net.cells[site]['slots']
        return max(8,min(32 if self.a.venue_plan else 24,slots-self.backlog[site]))

    def end(self,t,bridge,private):
        if not self.a.adaptive:
            return
        # Enter a preannounced frame on the next page. Hold it for at least
        # three epochs after the last burst. Never read future traffic here.
        if self.observed>=.32*len(self.storm_users) or any(
                len(bridge.paths[i,bridge.parent[i]])>=.5*self.a.bridge_depth for i in self.edge):
            self.hold = 3
        else:
            self.hold = max(0,self.hold-1)
        for i,jobs in enumerate(private):
            self.backlog[i] = sum(m.due<=t+1 and not m.closed for m in jobs)
        self.net.counts['max_bridge_queue_sum'] = max(self.net.counts['max_bridge_queue_sum'],
                                                      sum(map(len,bridge.paths.values())))

    def reset(self):
        for cell,n in zip(self.net.cells,self.slots):
            cell['slots'] = n


def report(counts):
    out = {}
    for name in PHASES:
        prefix = f'day_{name}_'
        def pct(x,y):
            return (round(100*counts[prefix+x]/counts[prefix+y],3)
                    if counts[prefix+y] else None)
        out[name] = dict(regional=pct('heard','listeners'),venue=pct('venue_delivered','venue_offered'),
                         venue_15m=pct('venue_15m','venue_offered'),
                         outside=pct('outside_delivered','outside_offered'),
                         edge_core=pct('edge_core','edge_samples'),other_core=pct('other_core','other_samples'))
    return out
