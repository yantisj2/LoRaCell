# Copyright (c) 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
"""Regional best-effort gateway egress and a constrained five-second feeder replay."""
import argparse
from collections import Counter, deque
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import loracell_gateway_sim as sim
from loracell_gateway import Service
from loracell_compat import GUARD, QUEUE, TTL, rf
from loracell_windows import B, S, F, UP

HEADER, RECORD, MAX_BYTES = 24, 48, 216
LIMIT = 16
BE = 'regional-best-effort'


@dataclass(frozen=True)
class Rule:
    """Local operator map. The service pins protocol, channel mapping and epoch.

    Direction is the destination interface. An optional contact restricts
    the row to that pinned DM slot. Group direction follows the service ACL.
    """
    service: Service
    direction: str = 'lc'
    kind: str = 'any'
    contact: int = 0
    weight: int = 1
    refill_us: int = F - GUARD       # per 5 s turn
    burst_us: int = F - GUARD
    expires_us: int = 2**63 - 1

    def __post_init__(self):
        fields = self.contact, self.weight, self.refill_us, self.burst_us, self.expires_us
        if (any(type(x) is not int for x in fields) or self.direction not in ('lc','legacy')
                or self.kind not in ('any','dm','group') or not 0 <= self.contact <= 65535
                or (self.contact and self.kind != 'dm') or not 1 <= self.weight <= 8
                or not 0 < self.refill_us <= self.burst_us <= F - GUARD or self.expires_us <= 0):
            raise ValueError('Invalid best-effort map')

    def matches(self, service, direction, kind, contact):
        return (self.service == service and self.direction == direction
                and self.kind in ('any',kind) and self.contact in (0,contact))


class GatewayLink:
    """One scheduled SF7 egress. Call once per existing opportunity, after native packing."""
    service_class = BE

    def __init__(self, gateways, rules=None):
        gateways = tuple(gateways)
        self.adapters = {g.service:g for g in gateways}
        if len({(g.service.name,g.service.mode) for g in gateways}) != len(gateways):
            raise ValueError('Duplicate adapter or overlapping epochs')
        # Explicit maps are closed allowlists. Omitted maps allow spare capacity
        # for both directions, still subject to the gateway permissions.
        self.rules = (tuple(Rule(g.service, side) for g in gateways for side in ('lc','legacy'))
                      if rules is None else tuple(rules))
        if not 1 <= len(self.rules) <= LIMIT or not 1 <= len(gateways) <= LIMIT:
            raise ValueError('Bound the number of service rows')
        for i,r in enumerate(self.rules):
            g = self.adapters.get(r.service)
            if not g or (r.contact and r.contact not in g.slots):
                raise ValueError('Unbound service or contact')
            for other in self.rules[:i]:
                if (r.service == other.service and r.direction == other.direction
                        and ('any' in (r.kind,other.kind) or r.kind == other.kind)
                        and (not r.contact or not other.contact or r.contact == other.contact)):
                    raise ValueError('Overlapping service map')
        self.order = tuple(i for i,r in enumerate(self.rules) for _ in range(r.weight))
        self.cursor = 0
        self.queues = [deque() for _ in self.rules]
        self.credit = [r.burst_us for r in self.rules]
        self.last = None
        self.clock = 0
        self.count = Counter()

    def _expire(self, q, now):
        while q and q[0][0] <= now:
            _,g,t = q.popleft()
            g.pending.pop(t.ref,None)
            self.count[g.service.mode,'expired'] += 1

    def _advance(self, now):
        if type(now) is not int or now < self.clock:
            raise ValueError('Time must advance in integer microseconds')
        self.clock = now
        for q in self.queues:
            self._expire(q,now)

    def submit(self, now, gateway, kind, *args, relayed=False, priority=None):
        """Trusted adapter supplies the origin and relay flag. Ignore legacy priority.

        Arguments after kind follow Gateway.from_legacy, from_lc or group.
        A true result means queued only. Keep no extra copy on a refusal.
        """
        self._advance(now)
        if self.adapters.get(gateway.service) is not gateway:
            raise PermissionError('Unknown adapter')
        if relayed:
            self.count[gateway.service.mode,'loop'] += 1
            return False
        # ACL, generation, expiry, event dedup and echo checks precede mapping.
        if kind == 'from_legacy':
            t = gateway.from_legacy(now/S,*args)
            contact = gateway.keys[args[0]].slot
        elif kind == 'from_lc':
            t = gateway.from_lc(now/S,*args)
            contact = args[2]
        elif kind == 'group':
            t = gateway.group(now/S,*args)
            contact = 0
        else:
            raise ValueError('Unsupported gateway event')
        if t is None:
            return False
        reason = 'unmapped'
        for r,q in zip(self.rules,self.queues):
            if not r.matches(gateway.service,t.side,t.kind,contact):
                continue
            if r.expires_us <= now:
                reason = 'stale'
            elif len(q) >= QUEUE // len(self.rules):
                reason = 'overflow'
            else:
                q.append((min(now+TTL,r.expires_us),gateway,t))
                self.count[gateway.service.mode,'queued'] += 1
                return True
            break
        gateway.pending.pop(t.ref,None)
        self.count[gateway.service.mode,reason] += 1
        return False

    def pack(self, now, native_bytes, spare_us, *, locked):
        """Return transfers and incremental TX us. Never mutate the native parcel.

        now is the scheduling cutoff. native_bytes includes framing, zero means
        silent. The owner locks alert, retry and control turns and supplies
        remaining radio budget after native airtime and future reservations.
        """
        if ((self.last is not None and now < self.last+B//2)
                or type(native_bytes) is not int or type(spare_us) is not int or spare_us < 0
                or (native_bytes != 0 and not HEADER <= native_bytes <= MAX_BYTES)
                or type(locked) is not bool):
            raise ValueError('Invalid feeder opportunity')
        self._advance(now)
        self.last = now
        for i,r in enumerate(self.rules):
            self.credit[i] = min(r.burst_us,self.credit[i]+r.refill_us)
        if locked:
            return (),0
        size = native_bytes
        air = rf(7,size) if size else 0
        used = 0
        batch = []
        while max(HEADER,size)+RECORD <= MAX_BYTES:
            new_size = max(HEADER,size)+RECORD
            cost = rf(7,new_size)-air
            if cost+used > spare_us:
                break
            for _ in self.order:
                i = self.order[self.cursor]
                self.cursor = (self.cursor+1) % len(self.order)
                q = self.queues[i]
                self._expire(q,now+40000+F)
                if q and self.credit[i] >= cost:
                    _,g,t = q.popleft()
                    self.credit[i] -= cost
                    self.count[g.service.mode,'packed'] += 1
                    self.count[g.service.mode,'air_us'] += cost
                    batch.append(t)
                    size,air,used = new_size,air+cost,used+cost
                    break
            else:
                break
        assert air+GUARD <= F and used <= spare_us
        return tuple(batch),used

class Ingress(sim.Edge):
    """Run the original competing legacy radio through RX and the local LAN.

    Record decoded adapter inputs once for every replay. A modem ACK never
    implies successful storage, forwarding, native delivery or a receipt.
    """
    def __init__(self, mode, seed):
        super().__init__(mode,seed,'plain')
        self.inputs = []

    def received(self,y,j,kind,x):
        if kind != 'into':
            return super().received(y,j,kind,x)
        self.at(self.now+(200000 if self.mode=='us' else 30000),self.ack,y,x,j,kind)
        if (j.idx,kind) in self.sent:
            return
        self.sent.add((j.idx,kind))
        self.wifi_to(j,0,self.record)

    def group_in(self,g,j):
        self.wifi_to(j,0,self.record)

    def record(self,j):
        if j.kind == 'into':
            op = ('from_legacy',self.aliases[j.user],j.idx,self.wire[j.idx])
        else:
            op = ('group','legacy',sim.CHANNEL[0],None,j.idx,self.text(j))
        self.inputs.append((self.now,self.mode,j.idx,op))


def trace(seed,load):
    inputs = []
    total = Counter()
    cohort = {}
    digest = sha256()
    for rank,mode in enumerate(sim.MODES):
        edge = Ingress(mode,seed+rank)
        jobs = [j for j in sim.workload(seed+rank,load,{}) if j.kind not in ('out','group_out')]
        # Keep the model's legacy-only conversations, chatter, adverts and background RF.
        edge.simulate(jobs)
        cohort[mode] = {j.idx for j in jobs if j.rated and j.kind in ('into','group_in')}
        total[mode] = len(cohort[mode])
        inputs.extend(edge.inputs)
        digest.update(repr(jobs).encode())
    inputs.sort()
    digest.update(repr(inputs).encode())
    return digest.hexdigest(),total,inputs,cohort


def reservation(turn,scenario):
    """Fixed native occupancy, independent of the offers from either adapter."""
    if turn % 30 < 3:
        return 'alert',HEADER+RECORD
    if turn % 10 == 9:
        return 'retry',HEADER+RECORD*2
    if scenario == 'full' or turn % 4 == 0:
        return 'native',MAX_BYTES
    return 'native',HEADER+RECORD*3


def replay(seed,load,scenario,policy,work):
    if scenario not in ('busy','full'):
        raise ValueError(scenario)
    digest,total,inputs,cohort = work
    adapters = {m:Ingress(m,seed).gw for m in sim.MODES}
    rules = None
    if policy == 'managed':
        rules = [Rule(g.service,side,weight=2 if m=='us' else 1,
                      refill_us=16000,burst_us=64000)
                 for m,g in adapters.items() for side in ('lc','legacy')]
    elif policy not in ('off','default'):
        raise ValueError(policy)
    link = GatewayLink(adapters.values(),rules)
    c = Counter()
    i = 0
    rated = set()
    sent = set()
    peak = 0
    for turn,tx in enumerate(range(sim.FIRST+UP,sim.STOP,B//2)):
        at = tx-40000
        while i < len(inputs) and inputs[i][0] <= at:
            now,mode,event,op = inputs[i]
            i += 1
            # Retain client start time in the scoring cohort, including RF misses.
            if event in cohort[mode]:
                c[mode+'_decoded'] += 1
            if policy == 'off':
                continue
            g = adapters[mode]
            try:
                ok = link.submit(now,g,*op,priority='alert')
            except BufferError:
                if event in cohort[mode]:
                    c[mode+'_history'] += 1
                continue
            if not ok and event in cohort[mode]:
                c[mode+'_overflow'] += 1
            if ok and event in cohort[mode]:
                rated.add((mode,g.seq))
                c[mode+'_queued'] += 1
        peak = max(peak,sum(map(len,link.queues)))
        kind,size = reservation(turn,scenario)
        native_air = rf(7,size)
        batch,extra = link.pack(at,size,F-GUARD-native_air,locked=kind!='native')
        assert size+RECORD*len(batch) <= MAX_BYTES and (kind=='native' or not batch)
        assert native_air+extra == rf(7,size+RECORD*len(batch))
        if sim.START <= tx < sim.END:
            c['turns'] += 1
            c[kind] += 1
            c['reserved_us'] += native_air
            c['extra_us'] += extra
            c['spare'] += (MAX_BYTES-size)//RECORD if kind=='native' else 0
            c['packed'] += len(batch)
        for t in batch:
            _,mode,_,serial = t.ref
            key = (mode,serial)
            assert key not in sent
            sent.add(key)
            if key in rated:
                c[mode+'_packed'] += 1
                c[mode+'_'+t.kind] += 1
    assert peak <= QUEUE and c['turns']==1440 and c['packed'] <= c['spare']
    row = dict(seed=seed,load=load,scenario=scenario,policy=policy,trace=digest,
               **{k:c[k] for k in 'turns alert retry native reserved_us extra_us spare packed'.split()},
               queue_peak=peak)
    for mode in sim.MODES:
        row[mode+'_offered'] = total[mode]
        assert link.count[mode,'unmapped'] == link.count[mode,'stale'] == 0
        if policy != 'off':
            assert c[mode+'_history']+c[mode+'_overflow']+c[mode+'_queued']==c[mode+'_decoded']
        for k in ('decoded','history','overflow','queued','packed','dm','group'):
            row[mode+'_'+k] = c[mode+'_'+k]
        assert c[mode+'_dm']+c[mode+'_group']==c[mode+'_packed']
        assert c[mode+'_packed']<=c[mode+'_queued']<=c[mode+'_decoded']<=total[mode]
    return dict(**row,license='CC BY 4.0, Jonathan Yantis')


def sweep(seeds):
    for seed in seeds:
        for load in (240,2400):
            work = trace(seed,load)
            for scenario in ('busy','full'):
                reference = None
                for policy in ('off','default','managed'):
                    row = replay(seed,load,scenario,policy,work)
                    check = tuple(row[k] for k in ('trace','turns','alert','retry','native',
                                                 'reserved_us','spare','us_decoded','mediumfast_decoded'))
                    if reference is None:
                        reference = check
                    assert check == reference
                    yield row


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seeds',type=int,nargs='+',default=sim.SEEDS)
    args = parser.parse_args()
    if not __debug__ or len(set(args.seeds))!=len(args.seeds):
        parser.error('Enable assertions and use distinct seeds')
    rows = list(sweep(args.seeds))
    with args.output.open('x',newline='') as target:
        sim.write(target,rows)
