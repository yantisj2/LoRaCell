# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Static regional routing. Parent LoRa <-> child head <-> local BLE <-> child tower."""
from collections import Counter, deque
import heapq
import random

import qk_cell as q


def geometry(a):
    sites = list(range(a.towers))
    if a.backhaul == 'ip':
        return sites, []
    if a.backhaul == 'ble':
        return [0], sites[1:]
    hubs = list(range(a.ip_offset,a.towers,a.ip_every)) if not a.ip_sites else a.ip_sites
    return hubs, [i for i in sites if i not in hubs]


def routes(a, hubs, heads):
    """Provision a primary tree and one loop-free, preplanned repair."""
    primary = {i:i-(2 if a.route == 'spine' and i >= 2 and i%2==0 else 1)
                    for i in heads}
    if a.route == 'nearest':
        for i in heads:
            hub = min(hubs,key=lambda h:(abs(i-h),h))
            primary[i] = i+(1 if hub>i else -1)
    target = min(heads,key=lambda i:abs(i-a.towers//2),default=None)
    alternate = None
    if target is not None:
        node = target
        if node >= 2:
            alternate = node-(1 if primary[node]==node-2 else 2)
        if a.route == 'nearest':
            # Only switch to a prequalified independent route. Reject descendants.
            choices = []
            for alt in range(max(0,node-2),min(a.towers,node+3)):
                if alt in (node,primary[node]):
                    continue
                path = alt
                while path in primary and path != node:
                    path = primary[path]
                if path != node:
                    choices.append(alt)
            alternate = min(choices,key=lambda i:(i not in hubs,abs(i-node),i),
                                 default=None)
    return primary,target,alternate


def layout(a, info):
    hubs, heads = geometry(a)
    if not heads:
        return dict(hubs=hubs, heads=[], links=0)
    # Leave at least three sites between simultaneous link endpoints, including
    # a possible alternate. Nearest-hub links may run in either direction.
    separation = 7 if a.route == 'nearest' else 5
    remaining = 7600000-min(3,a.towers)*info['phase_ms']*1000
    slot = q.rf(a.trunk_sf,216)+90000
    if slot > remaining:
        return dict(hubs=hubs,heads=heads,links=len(heads),trunk_slot_us=slot,
                    row_slack_us=remaining,turns=0)
    rows = 1 if 2*slot <= remaining else 2
    primary,target,alternate = routes(a,hubs,heads)
    endpoints = {i:{i,p} for i,p in primary.items()}
    if alternate is not None:
        endpoints[target].add(alternate)
    colors = {}
    for i in heads:
        if a.reuse == 'mapped':
            # Permit spatial reuse only across the surveyed primary endpoints
            # and the one alternate admitted by this static plan.
            blocked = {colors[j] for j in colors if any(abs(x-y)<3
                       for x in endpoints[i] for y in endpoints[j])}
        else:
            blocked = {colors[j] for j in colors if i-j < separation}
        colors[i] = next(c for c in range(separation) if c not in blocked)
    phases = max(colors.values())+1
    # At most one exchange per head per data row. BLE has an independent
    # staging interval on either side. Never relay through a second color
    # in the same row, even when the RF windows would fit.
    pairs = min(phases, remaining*rows//(2*slot))
    # Beat 9 reserves a control exchange per color, including changes of parent.
    assert phases*2*(q.rf(a.trunk_sf,48)+90000) <= 2800000
    return dict(hubs=hubs,heads=heads,links=len(heads),trunk_slot_us=slot,
                row_slack_us=remaining,rows_per_pair=rows,colors=colors,phases=phases,
                pairs_per_block=pairs,turns=(16//rows)*pairs,
                record_bytes=min(192,max(0,a.ble_Bps-32)))


class Bridge:
    """Keep one stable parent per extension. Route changes rebuild the affected paths."""
    def __init__(self, a, info, seed, multicast=None):
        self.a = a
        self.multicast = multicast
        self.plan = info['bridge']
        self.hubs = set(self.plan['hubs'])
        self.heads = self.plan['heads']
        if 'parents' in self.plan:
            # A provisioned mixed-range tree has fixed parents for this study.
            self.primary = self.plan['parents']
            self.target = self.alternate = None
        else:
            self.primary, self.target, self.alternate = routes(a,self.hubs,self.heads)
        self.link_sf = self.plan.get('link_sf', {})
        self.parent = self.primary.copy()
        self.by_color = [[] for _ in range(self.plan['phases'])]
        for i,c in self.plan['colors'].items():
            self.by_color[c].append(i)
        self.rf = random.Random(seed+97111)
        self.ble = random.Random(seed+98111)
        self.stats = Counter()
        self.serial = self.bad = self.good = 0
        self.rebuild()

    def rebuild(self):
        # IP hubs are one logical vertex. Paths terminate as soon as the remote
        # tower is reachable via its own hub. Each RF hop still consumes a slot.
        self.paths = {}
        adj = {i:[] for i in range(self.a.towers)}
        for child,p in self.parent.items():
            adj[child].append(p)
            adj[p].append(child)
            self.paths[child,p] = []
            self.paths[p,child] = []
        self.next = {}
        for dst in adj:
            todo = deque([dst])
            visited = {dst}
            while todo:
                i = todo.popleft()
                if i in self.hubs:
                    for h in sorted(self.hubs-visited):
                        self.next[h,dst] = self.next.get((i,dst))
                        visited.add(h)
                        todo.append(h)
                for j in adj[i]:
                    if j not in visited:
                        self.next[j,dst] = (j,i)
                        visited.add(j)
                        todo.append(j)
            assert len(visited) == self.a.towers

    def enqueue(self, m, current, dest, private, t):
        if dest == -1:
            # A multicast record remains one parcel until the paths diverge.
            self.multicast.forward(self,m,current,t)
            return
        edge = self.next.get((current,dest))
        if not edge:
            m.due = t+1
            private[dest].append(m)
            self.stats['proof_arrivals' if m.returning else 'message_arrivals'] += 1
            return
        self.push(edge,dest,m)

    def push(self,edge,dest,m):
        fifo = self.paths[edge]
        group = dest == -1 and m.post.topic!='sensor'
        limit = self.a.bridge_depth-(0 if group else self.plan.get('group_reserve',0))
        if len(fifo) >= limit:
            if dest == -1:
                self.stats['group_overflow'] += len(m.targets)
            else:
                self.stats['overflow'] += 1
            return
        self.serial += 1
        priority = 0 if m.returning else (1 if group else 2)
        heapq.heappush(fifo,(priority,m.born,self.serial,dest,m))

    def begin(self,t,ledger,private):
        # Two short and one long interruption per simulated day, on one
        # primary RF path. The other path must have been surveyed beforehand.
        a = self.a
        phase = t%480
        fault = a.fault and (phase in (40,100) or 160 <= phase < 170)
        change = None
        node = self.target
        if self.alternate is not None and a.routing != 'fixed':
            self.bad = self.bad+1 if fault else 0
            self.good = self.good+1 if not fault else 0
            backup = self.parent[node] != self.primary[node]
            switch = (not backup and self.bad >= (2 if a.routing=='stable' else 1))
            switch |= backup and self.good >= (6 if a.routing=='stable' else 1)
            if switch:
                change = self.primary[node] if backup else self.alternate
        self.off = set()
        costs = [0]*a.towers
        for i in self.heads:
            binding = i == node and change is not None
            p = change if binding else self.parent[i]
            if fault and i == node and p == self.primary[i]:
                self.off.add(i)
            if self.ble.random() < a.ble_outage:
                self.stats['ble_down_link_epochs'] += 1
                self.off.add(i)
            # A cumulative reverse ACK/health packet per direction. A switch
            # substitutes a fresh, larger authenticated binding exchange.
            tx = q.rf(self.link_sf.get(i,a.trunk_sf),48 if binding else 24)+round(a.reserve_ms*1000)
            if any(costs[j]+tx > ledger[j].available() for j in (i,p)):
                self.stats['missed_control'] += 1
                self.off.add(i)
                continue
            for j in (i,p):
                costs[j] += tx
            self.stats['control_us'] += 2*tx
            if binding and i not in self.off:
                # Commit only after both ends can pay for the exchange and
                # the local bridge is live. Keep this link quiet for the epoch.
                self.off.add(i)
                self.stats['switches'] += 1
                stored = [(u,d,m) for (u,_),fifo in self.paths.items() for _,_,_,d,m in fifo]
                self.parent[node] = change
                self.rebuild()
                for u,d,m in stored:
                    self.enqueue(m,u,d,private,t)
        return costs

    def advance(self,t,ledger,costs,private):
        a, plan = self.a, self.plan
        staged = []
        for fifo in self.paths.values():
            if fifo:
                stale = [r for r in fifo if t-r[1] >= (r[4].ttl if r[3]==-1 else a.ttl)]
                if stale:
                    fifo[:] = [r for r in fifo if t-r[1] < (r[4].ttl if r[3]==-1 else a.ttl)]
                    heapq.heapify(fifo)
                    for _,_,_,d,m in stale:
                        if d == -1:
                            self.stats['group_expired'] += len(m.targets)
                        else:
                            self.stats['expired'] += 1
        ready = []
        calendar = plan.get('calendar')
        for turn in range(plan['turns']):
            color = (calendar[turn] if calendar else
                     (t*plan['turns']+turn)%plan['phases'])
            for i in self.by_color[color]:
                if i in self.off:
                    continue
                p = self.parent[i]
                sf = self.link_sf.get(i,a.trunk_sf)
                up_only = turn%plan['pairs_per_block'] in plan.get('extra_uplinks',())
                if up_only and getattr(a,'adaptive',False) and i not in self.multicast.boost:
                    continue
                for src,dst in (((i,p),) if up_only else ((p,i),(i,p))):
                    fifo = self.paths[src,dst]
                    if not fifo:
                        continue
                    credit = ledger[src].available()-costs[src]
                    parcel, used = [], 0
                    while fifo:
                        rec = fifo[0]
                        length = rec[-1].length if rec[3]==-1 else (32 if rec[-1].returning else 48)
                        if used+length > plan['record_bytes']:
                            if not parcel:
                                self.stats['ble_deferrals'] += 1
                            break
                        charge = q.rf(sf,24+used+length)+round(a.reserve_ms*1000)
                        if charge > credit:
                            self.stats['budget_deferrals'] += 1
                            break
                        parcel.append(heapq.heappop(fifo))
                        used += length
                    if not parcel:
                        continue
                    tx = q.rf(sf,24+used)+round(a.reserve_ms*1000)
                    costs[src] += tx
                    self.stats['trunk_us'] += tx
                    self.stats['trunk_tx'] += 1
                    self.stats['site_%d_trunk_us' % src] += tx
                    if calendar:
                        self.stats[f'sf{sf}_tx'] += 1
                    self.stats['ble_reserved_bytes'] += used+32
                    if self.rf.random() < a.trunk_loss:
                        self.stats['failed_parcels'] += 1
                        staged.extend((r[-1],src,r[-2]) for r in parcel)
                        continue
                    for _,_,_,dest,m in parcel:
                        self.stats['hop_records'] += 1
                        if dest == -1:
                            self.stats['group_hop_records'] += 1
                        if calendar:
                            self.stats[f'sf{sf}_records'] += 1
                        ready.append((m,dst,dest))
            # Only later rows may use received records. No same-row forwarding.
            if (turn+1)%plan['pairs_per_block']:
                continue
            if a.forward == 'pipeline':
                for args in ready:
                    self.enqueue(*args,private,t)
            else:
                staged.extend(ready)
            ready = []
        for args in staged:
            self.enqueue(*args,private,t)

    def finish(self):
        self.stats['open'] = 0
        for fifo in self.paths.values():
            for _,_,_,d,m in fifo:
                if d == -1:
                    self.stats['group_open'] += len(m.targets)
                else:
                    self.stats['open'] += 1
        return self.stats
