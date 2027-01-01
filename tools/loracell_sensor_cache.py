#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation results CC BY 4.0.
"""Test short sensor records in the fixed municipal pilot. No change to slot ownership."""
import argparse
from collections import Counter
import csv
from functools import lru_cache
from itertools import product
from multiprocessing import Pool
from pathlib import Path
from random import Random
from struct import Struct
from unittest.mock import patch

import loracell_qos as q
from loracell_balanced import policy
from loracell_muni_tak import Swift
import loracell_pilot as pilot

w = q.w
S,B,START,END = w.S,w.B,w.START,w.END
rf = w.t.tr.rf
ROOT = Path(__file__).resolve().parents[1]/'docs/capacity'
TOKEN = Struct('>BBH')  # one tag bit, seven local seat bits, base age, sample epoch
ARMS = ('plain','last','first','split','pool','auto')
FAULTS = ('normal','cold','flap','loss')
SEEDS = (61305,61319,61330,61342)
SCENES = ('occupancy','temperature','climate','air','laundry','electric','meter','district','storm')
NAMES = SCENES[:7]


def label(seat,epoch,anchor):
    age = epoch-anchor
    if not 0<=seat<128 or not 0<age<=255:
        return None
    return TOKEN.pack(128+seat,age,epoch%65536)


def decode(data,now,seat,anchor):
    """Called only after frame authentication, replay and association checks."""
    if len(data)!=TOKEN.size or anchor is None:
        return None
    code,age,low = TOKEN.unpack(data)
    epoch = now-(now-low)%65536
    if code!=128+seat or age==0 or epoch-age!=anchor or now-epoch>18:
        return None
    return epoch


class Breaker:
    """Track missing acknowledgements, without consulting receiver state."""
    def __init__(self):
        self.last = None
        self.until = 0

    def missed(self,now):
        if now<self.until:
            return False
        if self.last is not None and now-self.last<=180*S:
            self.until = now+1800*S
            self.last = None
            return True
        self.last = now
        return False


class Entry:
    """One tower copy of the value, separate first RX and last confirmed TX anchors."""
    def __init__(self):
        self.value = self.first = self.last = self.newest = None

    def update(self,epoch,value):
        if self.newest is not None and epoch<self.newest:
            return False
        if value!=self.value:
            self.first = self.last = None
            self.value = value
        self.newest = epoch
        return True


@lru_cache(maxsize=1)
def traces():
    out = {}
    with (ROOT/'sensor-traces.csv').open() as f:
        for r in csv.DictReader(f):
            bits = format(int(r['mask_hex'],16),'0'+r['pairs']+'b')
            assert bits.count('1')==int(r['equal'])
            out[r['stream']] = int(r['minutes']),bits
    assert tuple(out)==NAMES
    return out


class Network:
    def __init__(self,m,scene,arm,capacity,fault,seed):
        self.m,self.scene,self.arm,self.fault = m,scene,arm,fault
        self.stats = Counter()
        self.seat,self.stream,self.state = {},{},{}
        self.first,self.last,self.client = {},{},{}
        self.ack = [{} for _ in m.cells]
        self.last_tx = {}
        self.values = {}  # simulated source of truth for verification, never a lookup on decode
        self.gaps = Random(seed+8500)
        rng = Random(seed+7997)
        slots = capacity//2 if arm=='split' else capacity
        for site,users in enumerate(m.users):
            for seat,u in enumerate(sorted(set(users)&m.enrolled)):
                self.seat[u] = seat
                profile = (rng.choice(NAMES) if scene=='district' else
                           'occupancy' if scene=='storm' else scene)
                mins,bits = traces()[profile]
                self.stream[u] = mins,bits
                self.state[u] = [rng.randrange(len(bits)),0]
                if seat>=slots:
                    continue
                if arm in ('first','split','pool','auto'):
                    self.first[u] = Entry()
                if arm in ('last','split','pool','auto') and site!=m.router.parent[site]:
                    self.last[u] = self.first[u] if arm in ('pool','auto') else Entry()
        self.stats['entries'] = len({id(e) for e in (*self.first.values(),*self.last.values())})

    def issue(self,beat):
        m = self.m
        if beat not in w.t.b.ROWS:
            return
        now = m.tick*B
        for site,users in enumerate(m.primaries):
            for u in (m.zero[site],*users):
                if (u,now) not in m.issued:
                    continue
                mins,bits = self.stream[u]
                burst = self.scene=='storm' and 2700*S<=now-START<3600*S
                count = 3 if burst else 3//mins if mins<=3 else int((m.tick//18+u)%5==0)
                queue = m.records[u]
                assert queue.pop()==now
                m.issued.remove((u,now))
                m.stats['samples'] += count-1
                for j in reversed(range(count)):
                    born=now-j*60*S
                    if len(queue)==4:
                        queue.popleft()
                        m.stats['sensor_overwritten'] += 1
                    queue.append(born)
                    key=(u,born)
                    m.issued.add(key)
                    k,value = self.state[u]
                    # A new canonical body ID on any changed field, including alarm state.
                    # Never collapse values across an intervening change, even an A/B/A.
                    changed = bits[k]=='0' or burst or (self.scene=='storm' and j==0 and
                                                      3600*S<=now-START<3780*S)
                    self.state[u] = [(k+1)%len(bits),value+changed]
                    self.values[key] = value+changed
                    if START<=born<END:
                        self.stats['offered'] += 1
                        self.stats['same'] += not changed
        m.expected_samples = len(m.issued)
        m.scored_samples = self.stats['offered']

    def grant(self,site,role,size):
        m = self.m
        pending = self.ack[site]
        if not pending or not m.tick%6:
            return size
        cap = 152 if role=='SR' else 111
        added = 0
        # One TLV header + one seat per acknowledged bundle. Only the previous frame.
        for u,(tick,epoch,value) in pending.items():
            if tick!=m.tick-1 or size+max(1,added)+1>cap:
                continue
            added = max(1,added)+1
            if self.gaps.random()>=.10:
                self.client[u] = epoch,value
        pending.clear()
        if added:
            sf = m.frame['grant_sf'][role]
            if START<=m.tick*B<END:
                self.stats['grant_extra_us'] += rf(sf,size+added)-rf(sf,size)
                self.stats['grant_bytes'] += added
                self.stats['ack_offers'] += added-1
        return size+added

    def uplink(self,u,sf,us,posts,samples,gaps):
        if not samples:
            return
        size = 24+40*len(posts)+16*len(samples)+8*gaps
        assert rf(sf,size)==us
        tags = {}
        base = self.client.get(u)
        for t in samples:
            value = self.values[u,t]
            if (base and value==base[1] and self.m.tick-t//B<=18
                    and 0<t//B-base[0]<=54):
                tags[t] = label(self.seat[u],t//B,base[0])
            else:
                self.client.pop(u,None)
                base = None
        self.last_tx[u] = tags
        saved = us-rf(sf,size-(16-TOKEN.size)*len(tags))
        self.m.stats['client_us'] -= saved
        if START<=self.m.tick*B<END:
            self.stats['access_us'] += us-saved
            self.stats['access_tags'] += len(tags)
            self.stats['ack_checks'] += u in self.first and len(tags)<len(samples)

    def downlink(self,*args):
        pass

    def receive(self,u,t,site):
        value = self.values[u,t]
        e = self.first.get(u)
        tag = self.last_tx[u].get(t)
        if tag:
            if not e or decode(tag,self.m.tick,self.seat[u],e.first)!=t//B:
                self.stats['access_miss']+=int(START<=t<END)
                return False
            assert e.value==value
            value=e.value
        repeated = e and e.value==value
        if e and e.update(t//B,value) and not tag:
            e.first = t//B
            self.ack[site].pop(u,None)
            if self.arm!='auto' or repeated:
                self.ack[site][u] = self.m.tick,t//B,value
        if u in self.last:
            self.last[u].update(t//B,value)
        return True


class Access(w.Service):
    def install(self):
        super().install()
        assert not self.airlog
        self.airlog = Network(self,*self.cache_job)
        for i,(origin,parent) in enumerate(self.router.edges):
            if origin not in w.t.HUBS:
                assert parent==self.router.parent[origin]
                self.router.up[i].custody = Sender(self.airlog,origin)

    def compact_size(self,site,role):
        return self.airlog.grant(site,role,super().compact_size(site,role))

    def prepare(self,beat):
        super().prepare(beat)
        self.airlog.issue(beat)

    def collected(self,reading,site,now):
        if self.airlog.receive(*reading,site):
            super().collected(reading,site,now)

def readings(packet):
    return tuple(item[-1] for item in packet.items if item[1]==w.t.tr.SENSOR
                 and isinstance(item[-1],tuple))


class Sender(Swift):
    """Original items stay in the existing eight-parcel custody window until ACK."""
    def __init__(self,network,origin):
        super().__init__()
        self.n,self.origin = network,origin
        self.breaker = Breaker()
        self.reset_at = START+3600*S
        self.sink = {}
        self.table = {network.seat[u]:u for u in network.last if network.m.home[u]==origin}

    def frame(self,p,now):
        if not p:
            return
        n = self.n
        keys = readings(p)
        if not keys:
            return
        assert self.pending[p.seq] is p
        if hasattr(p,'full_size'):
            # Any retry carries the entire original with the same custody ID.
            if p.tags:
                if START<=now<END:
                    n.stats['fallback'] += 1
                if self.breaker.missed(now) and START<=now<END:
                    n.stats['disabled'] += 1
            p.size,p.tags=p.full_size,{}
            return
        p.full_size,p.tags=p.size,{}
        # A cache miss must never hold up a receipt, DM, alert or group record.
        if len(keys)!=len(p.items) or now<self.breaker.until:
            return
        outstanding = {u for other in self.pending.values() if other is not p
                       for u,_ in readings(other)}
        for key in keys:
            u,t = key
            if u in outstanding:
                continue
            e = n.last.get(u)
            if (e and e.value==n.values[key] and e.last is not None and
                    0<t//B-e.last<=54 and now//B-t//B<18):
                p.tags[key]=label(n.seat[u],t//B,e.last)
        p.size -= (24-TOKEN.size)*len(p.tags)
        assert p.size>24 and p.full_size<=216

    def hear(self,p,ready):
        if p.received>=0:
            return super().hear(p,ready)
        n = self.n
        if n.fault in ('cold','flap') and ready>=self.reset_at:
            self.sink.clear()
            self.reset_at = ready+(40*S if n.fault=='flap' else 10*w.H)
        # Validate the entire parcel before a single delivery or ACK.
        for (u,t),tag in getattr(p,'tags',{}).items():
            # The receiving side knows only the authenticated lane, tag and local cache.
            sensor = self.table.get(tag[0]&127)
            anchor,value = self.sink.get(sensor,(None,None))
            epoch = decode(tag,ready//B,tag[0]&127,anchor)
            if epoch is None:
                if START<=ready<END:
                    n.stats['cache_miss']+=1
                return False
            assert (sensor,epoch*B)==(u,t) and value==n.values[u,t]
            if START<=t<END:
                n.stats['reconstructed']+=1
        for u,t in readings(p):
            if (u,t) not in p.tags and u in n.last and t//B>self.sink.get(u,(-1,None))[0]:
                self.sink[u]=t//B,n.values[u,t]
        return super().hear(p,ready)

    def confirm(self,seqs):
        for seq in seqs:
            p=self.pending[seq]
            assert p.received>=0
            for key in readings(p):
                u,t=key
                e=self.n.last.get(u)
                if (e and key not in p.tags and e.value==self.n.values[key] and
                        (e.last is None or t//B>e.last)):
                    e.last=t//B
            if getattr(p,'tags',None):
                self.breaker.last = None
            if getattr(p,'tagged_sent',False) and START<=p.born_tx<END:
                self.n.stats['confirmed'] += 1
        super().confirm(seqs)


class LastHop(w.Ledger):
    def __init__(self,m):
        super().__init__(m)
        self.fault_rng=Random(m.a.seed+8811)

    def deliver(self,item,up,i,t):
        if item[1]==w.t.tr.SENSOR and isinstance(item[-1],tuple):
            assert item[-1] not in self.m.landed
        return super().deliver(item,up,i,t)

    def send(self,i,radio,up,now,width,sf,ends=None):
        self.clock=now
        self.feeder=self.edges[i][0] not in w.t.HUBS
        super().send(i,radio,up,now,width,sf,ends)

    def parcel_reception(self,sf,batch,width):
        copies,lost = super().parcel_reception(sf,batch,width)
        n = self.m.airlog
        if self.feeder and n.fault=='loss' and START<=self.clock<END and self.fault_rng.random()<.20:
            lost=copies
        if batch and readings(batch):
            assert self.feeder
            if START<=self.clock<END:
                n.stats['feeder_us']+=rf(sf,batch.size)*copies
                n.stats['feeder_tags']+=len(batch.tags)*copies
                if batch.tags:
                    n.stats['tag_parcels']+=1
                    batch.tagged_sent=True
                    batch.born_tx=self.clock
        return copies,lost


METRICS = ('samples landed fresh all_verified all_planned alarm_n alarm180 regional_heard '
           'regional_wanted client_us tower_us peak_us slots q_peak').split()
COSTS = ('offered same entries access_us feeder_us grant_extra_us grant_bytes ack_offers ack_checks '
         'access_tags access_miss feeder_tags tag_parcels confirmed fallback cache_miss disabled pending overwrites samples_dropped reconstructed dl_peak dl_drop').split()


def trial(job):
    scene,arm,capacity,fault,seed = job
    assert pilot.profile(pilot.DEFAULT)['atak']=='off'
    base_metrics=w.metrics
    def measure(m):
        r=base_metrics(m)
        r['cache']=m.airlog.stats
        r['cache']['dl_peak']=r['qos']['dl_peak'] if 'qos' in r else m.qcounts['dl_peak']
        r['cache']['dl_drop']=m.qcounts['dl_drop']
        r['cache']['overwrites']=m.stats['sensor_overwritten']
        r['cache']['samples_dropped']=m.router.c['sample_drop']
        r['cache']['pending']=sum(getattr(p,'tagged_sent',False)
              for lane in m.router.up for p in lane.custody.pending.values())
        assert r['cache']['tag_parcels']==r['cache']['confirmed']+r['cache']['pending']
        return r
    with policy('idle'):
        normal=w.next_packet
        def packet(queue,now,cut,c):
            p=normal(queue,now,cut,c)
            if isinstance(queue.custody,Sender):
                queue.custody.frame(p,now)
            return p
        with (patch.object(w,'Service',Access),patch.object(w,'Ledger',LastHop),
              patch.object(Access,'cache_job',job,create=True),patch.object(w,'next_packet',packet),
              patch.object(w,'metrics',measure),patch.object(w.shared,'GroupCustody',Swift),
              q.service(),patch.dict(w.LOAD,{'spread':'plus'})):
            r=w.trial(('spread','5','ring',seed))
    c,a = r['counts'],r['cache']
    assert c['samples']==a['offered'] and c['slots']==23040
    assert c['peak_us']<=1800*S and c['q_peak']<=192
    assert a['tag_parcels']>=a['confirmed'] and not a['access_miss'],a
    return dict(scene=scene,arm=arm,capacity=capacity,fault=fault,seed=seed,
                **{k:r[k] for k in ('trace','samples_trace','priority_trace','groups_trace')},
                **{k:c[k] for k in METRICS},**{k:a[k] for k in COSTS})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',type=int,nargs='+',default=SEEDS)
    p.add_argument('--scenes',choices=SCENES,nargs='+',default=SCENES)
    p.add_argument('--arms',choices=ARMS,nargs='+',default=ARMS)
    p.add_argument('--capacity',type=int,nargs='+',default=[64],choices=[16,32,64,128])
    p.add_argument('--faults',choices=FAULTS,nargs='+',default=['normal'])
    a=p.parse_args()
    if not __debug__ or a.workers<1:
        p.error('Enable assertions and use positive worker count')
    jobs=list(product(a.scenes,a.arms,a.capacity,a.faults,a.seeds))
    assert len(jobs)==len(set(jobs))
    paired={}
    with a.out.open('x',newline='') as stream,Pool(a.workers) as pool:
        for j,r in enumerate(pool.imap(trial,jobs)):
            key=r['scene'],r['seed']
            hashes=tuple(r[k] for k in ('trace','samples_trace','priority_trace','groups_trace'))
            assert paired.setdefault(key,hashes)==hashes
            if not j:
                writer=csv.DictWriter(stream,fieldnames=r,lineterminator='\n')
                writer.writeheader()
            writer.writerow(r)
            stream.flush()
            print(j+1,*key,r['arm'],r['landed'],r['confirmed'],r['fallback'],flush=True)


if __name__=='__main__':
    main()
