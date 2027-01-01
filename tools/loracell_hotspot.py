#!/usr/bin/env python3
# Copyright (c) 2027 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Two BLE hotspots on one LoRaCell cell. Compiled scheduling, simulated RF and trust."""
import argparse
from collections import Counter, deque
from functools import lru_cache
import csv
import ctypes as ct
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import random
import struct
import subprocess
import tempfile

import qk_star as radio
from loracell_onboarding.admission import FULL

ROOT=Path(__file__).resolve().parent
JOIN,DATA,SAMPLE,RECEIPT=range(1,5)
PERIOD,GUARD,ENVELOPE,HEADER=5,30_000,24,5
START,STOP,LIFE=60,3660,180
END=STOP+LIFE
assert FULL==(48,48) and radio.COST==(48,48,48,24)


def build(folder):
    """Compile the same files that the optional NimBLE component uses."""
    out=Path(folder)/'hotspot.so'
    subprocess.run(['cc','-std=c11','-Os','-Wall','-Wextra','-Werror','-fPIC','-shared',
                    *(str(ROOT/'loracell_r2'/name) for name in ('virtual.c','hotspot.c')),
                    '-o',str(out)],check=True)
    lib=ct.CDLL(str(out))
    p,u,h=ct.c_void_p,ct.c_uint,ct.c_uint16
    for name,kind,args in [('bytes',u,()),('init',None,(p,)),('gate_bytes',u,()),
            ('unpack',ct.c_int,(p,u,p)),('gate_policy',ct.c_int,(p,u,u,u,u)),('gate_drop',None,(p,u,u,u)),
            ('gate_check',ct.c_int,(p,u,u,u,u,u,u,u,u,ct.c_int)),('stop',None,(p,)),
            ('permit',ct.c_int,(p,u,u,u,u,u)),('tick',ct.c_int,(p,u)),('close',None,(p,h)),
            ('status',u,(p,u,h)),
            ('write',u,(p,u,h,ct.c_int,p,u)),('pack',u,(p,u,p,u,u)),
            ('finish',ct.c_int,(p,u,u,u,u,u,u)),('route',ct.c_int,(p,u,u,u,u,u))]:
        fn=getattr(lib,'hs_'+name)
        fn.argtypes,fn.restype=args,kind
    return lib


@dataclass(frozen=True)
class Record:
    kind:int
    slot:int
    token:int
    body:bytes

    @property
    def msg(self):
        return int.from_bytes(self.body[:4],'big')


def decode(raw):
    pos=0
    while pos<len(raw):
        if len(raw)-pos<HEADER:
            raise ValueError('truncated hotspot record')
        flags,token=struct.unpack_from('!BI',raw,pos)
        slot,kind=flags&15,flags>>4
        pos+=HEADER
        n=24 if kind==SAMPLE else 48
        if not (1<=slot<=8 and JOIN<=kind<=RECEIPT and pos+n<=len(raw)
                and token>>16 and ((token&65535)==0)==(kind==JOIN)):
            raise ValueError('invalid alias, session, kind or length')
        yield Record(kind,slot,token,raw[pos:pos+n])
        pos+=n


class Item(ct.Structure):
    _fields_=[('token',ct.c_uint32),('slot',ct.c_uint8),('kind',ct.c_uint8),
              ('offset',ct.c_uint8),('length',ct.c_uint8)]


class Gateway:
    def __init__(self,lib):
        self.lib=lib
        self.ptr=(ct.c_uint64*((lib.hs_bytes()+7)//8))()
        lib.hs_init(self.ptr)

    def write(self,now,conn,kind,serial,secure=True):
        # Synthetic sealed contents. The radio authority below checks the
        # authenticated connection binding, never a sender chosen by a guest.
        n=24 if kind==SAMPLE else 48
        wire=struct.pack('!BI',kind,serial)+bytes(n-4)
        return self.lib.hs_write(self.ptr,now,conn,int(secure),wire,len(wire))

    def pack(self,now,capacity,limit):
        if not ENVELOPE<=capacity<=216 or not 1<=limit<=8:
            raise ValueError('invalid frame or record limit')
        payload=ct.create_string_buffer(216)
        n=self.lib.hs_pack(self.ptr,now,payload,capacity-ENVELOPE,limit)
        items=(Item*8)()
        count=self.lib.hs_unpack(payload,n,items)
        raw=payload.raw[:n]
        if count<0:
            raise ValueError('Tower rejected a gateway parcel')
        records=[Record(x.kind,x.slot,x.token,raw[x.offset:x.offset+x.length]) for x in items[:count]]
        assert records==list(decode(raw))
        return n,records


@dataclass(frozen=True)
class Policy:
    allowed:bool=False
    cap:int=4
    sf:int=8
    slot_ms:int=300
    loss:int=4
    ble_loss:int=1
    outage:int=0
    site:int=1
    region:int=5
    network:int=34

    def __post_init__(self):
        if (type(self.allowed)!=bool or any(type(k)!=int for k in
            (self.cap,self.sf,self.slot_ms,self.loss,self.ble_loss,self.outage,self.site,self.region,self.network)) or
            not 1<=self.site<=255 or not 0<=self.region<=255 or not 0<=self.network<=511 or
            not 1<=self.cap<=8 or not 5<=self.sf<=10 or not 31<=self.slot_ms<=400 or
            not 0<=self.loss<=100 or not 0<=self.ble_loss<=100 or not 0<=self.outage<=1800):
            raise ValueError('invalid hotspot policy or scenario')

    @lru_cache(maxsize=64)
    def capacity(self):
        sizes=[n for n in range(ENVELOPE,217) if radio.rf(self.sf,n)+GUARD<=1000*self.slot_ms]
        return max(sizes,default=0)


def plan(n,rate,samples,seed):
    rng=random.Random(seed+5309)
    jobs=[]
    for user in range(1,n+1):
        for kind,count in ((DATA,rate),(SAMPLE,samples)):
            for _ in range(count):
                jobs.append((rng.randrange(START,STOP),user,kind))
    return sorted(jobs)


def trial(lib,policy,n,rate,samples,seed,mode):
    """One hour of offered work. Both gateways and their DLs use one half-duplex tower."""
    if (mode not in ('single','batch') or type(n)!=int or not 1<=n<=8 or
            any(type(x)!=int or not 0<=x<=3600 for x in (rate,samples))):
        raise ValueError('expected 1..8 guests per side and 0..3600 events per guest per hour')
    capacity=policy.capacity()
    enabled=policy.allowed and capacity>=ENVELOPE+HEADER+48
    limit=1 if mode=='single' else 8
    peers=[Gateway(lib),Gateway(lib)]
    gates=[(ct.c_uint32*(lib.hs_gate_bytes()//4))() for _ in peers]
    c=Counter()
    # Gateways have already joined as ordinary radios. Their permits use
    # different local generations. One shared, bounded queue at the tower.
    permitted=min(n,policy.cap) if enabled else 0
    if enabled:
        for a,g in enumerate(peers):
            if not (lib.hs_gate_policy(gates[a],a+1,policy.site,policy.cap,END+1) and
                    lib.hs_permit(g.ptr,0,a+1,policy.site,policy.cap,END+1)):
                raise RuntimeError('permit refused')
    jobs=plan(n,rate,samples,seed)
    c.update(offered_dm=n*rate,offered_samples=n*samples,eligible_dm=permitted*rate,
             eligible_samples=permitted*samples,planned_guests=2*n,denied=2*(n-permitted))
    # Clients wait for a tower-verified grant. Each connection uses its own
    # pre-enrolled proof and destination, never the gateway's identity.
    waiting=[{i:deque() for i in range(1,n+1)} for _ in peers]
    joining=[{},{}]
    slots=[{},{}]
    bound=[{},{}]
    inflight=[{},{}]
    feedback=[set(),set()]
    down={}
    received,proof,sensed={},{},set()
    joins=[]
    pos=0
    rng=random.Random(seed+51000)
    def address(a,u):
        return (policy.region<<24)|(policy.network<<15)|(a*8+u)
    def attempt(a,now,nbytes,ok):
        airtime=radio.rf(policy.sf,nbytes)
        assert nbytes<=capacity and airtime+GUARD<=policy.slot_ms*1000 and airtime<=400000
        c['tx_us']+=airtime
        c['tx']+=1
        c['turn_us']+=airtime+GUARD
        c['tower_us' if a==2 else 'client_us']+=airtime
        c['max_bytes']=max(c['max_bytes'],nbytes)
        if not ok or START+1800<=now<START+1800+policy.outage:
            c['lost']+=1
            return False
        return True

    for now in range(0,END,PERIOD):
        # Draw against the calendar even on idle turns, preserving common
        # channel failures across every seat sharing one physical RF packet.
        rf=[rng.randrange(100)>=policy.loss for _ in range(4)]
        ble=[[rng.randrange(100)>=policy.ble_loss for _ in range(n+1)] for _ in range(4)]
        for key in [k for k in down if jobs[k[1]][0]+LIFE<=now]:
            del down[key]
        while pos<len(jobs) and jobs[pos][0]<=now:
            born,u,kind=jobs[pos]
            if u<=permitted:
                q=waiting[0][u]
                if len(q)<4:
                    q.append((kind,pos))
                else:
                    c['phone_full']+=1
            pos+=1
        acks=[[],[]]
        for a,g in enumerate(peers):
            active=lib.hs_tick(g.ptr,now)
            assert bool(active)==enabled
            for u in range(1,permitted+1):
                if u not in slots[a]:
                    if now>=joining[a].get(u,0) and ble[a][u]:
                        slot=g.write(now,u,JOIN,address(a,u))
                        if slot:
                            joining[a][u]=now+60
                            bound[a][slot]=u
                    continue
                q=waiting[a][u]
                while q and jobs[q[0][1]][0]+LIFE<=now:
                    q.popleft()
                if u in inflight[a] and now>=inflight[a][u]:
                    del inflight[a][u]
                if q and u not in inflight[a] and ble[a][u]:
                    kind,msg=q[0]
                    if g.write(now,u,kind,msg):
                        inflight[a][u]=now+LIFE
                        q.popleft()

            size,records=g.pack(now,capacity,limit) if enabled else (0,[])
            if not records and not feedback[a]:
                continue
            # One rolling bitmap inside the envelope confirms the preceding
            # downlink. Lost feedback leaves the same downlink pending.
            ok=attempt(a,now,ENVELOPE+size,rf[a])
            prior,feedback[a]=feedback[a],set()
            if not ok:
                continue
            for key in prior:
                down.pop(key,None)
            for r in records:
                u=bound[a][r.slot]
                # The home proof check is simulated. The compiled tower
                # gate separately checks the permit, alias and watermark.
                if r.kind==JOIN and (r.msg!=address(a,u) or u>permitted):
                    continue
                args=(gates[a],now,a+1,policy.site,r.slot,r.token,r.kind,address(a,u),END+1)
                status=lib.hs_gate_check(*args,0)
                if not status:
                    continue
                if r.kind==JOIN:
                    if lib.hs_gate_check(*args,1):
                        acks[a].append((r,u))
                    continue
                assert slots[a][u]==(r.slot,r.token>>16)
                if status==1:
                    born,source,kind=jobs[r.msg]
                    assert source==u and (kind==r.kind if not a else r.kind==RECEIPT and r.msg in received)
                    if now<born+LIFE:
                        if r.kind==SAMPLE:
                            sensed.add(r.msg)
                        elif u not in slots[1-a] or len(down)>=192:
                            continue  # no custody, retry in the same mailbox
                        else:
                            down[1-a,r.msg]=u
                            c['queue_peak']=max(c['queue_peak'],len(down))
                    if lib.hs_gate_check(*args,1)!=1:
                        raise RuntimeError('custody commit mismatch')
                else:
                    c['duplicates']+=1
                acks[a].append((r,u))
        for a,g in enumerate(peers):
            grant=next(((r,u) for r,u in acks[a] if r.kind==JOIN),None)
            used=ENVELOPE+(HEADER+48 if grant else 0)
            selected=[]
            for key,u in down.items():
                if key[0]!=a: continue
                if used+HEADER+48>capacity or len(selected)+int(bool(grant))>=limit: break
                selected.append((key,u))
                used+=HEADER+48
            if not acks[a] and not selected: continue
            if not attempt(2,now,used,rf[a+2]): continue
            for r,u in acks[a]:
                if r.kind==JOIN and not ble[a+2][u]: continue
                if not lib.hs_finish(g.ptr,now,a+1,r.slot,r.token,address(a,u),END+1):
                    raise RuntimeError('stale radio response')
                if r.kind==JOIN:
                    slots[a][u]=(r.slot,r.token>>16)
                    joins.append(now+2)
                else:
                    del inflight[a][u]
            for key,u in selected:
                _,msg=key
                slot,session=slots[a][u]
                assert lib.hs_route(g.ptr,now,a+1,slot,session,address(a,u))==u
                if not ble[a+2][u]: continue
                born,_,_=jobs[msg]
                at=now+2  # four guarded turns plus a local BLE exchange
                if at>=born+LIFE: continue
                if a==1 and msg not in received:
                    if len(waiting[a][u])>=4: continue
                    received[msg]=at
                    waiting[a][u].append((RECEIPT,msg))
                elif a==0:
                    assert received[msg]<at
                    proof.setdefault(msg,at)
                feedback[a].add(key)
    c.update(joined=len(joins),join_last_s=max(joins,default=0),delivered=len(received),
             confirmed=len(proof),dm10=sum(at-jobs[m][0]<=10 for m,at in received.items()),
             samples=len(sensed))
    assert len(proof)<=len(received)<=c['eligible_dm'] and len(sensed)<=c['eligible_samples']
    assert c['queue_peak']<=192 and c['turn_us']<=END*1_000_000*4*policy.slot_ms//5000
    return dict(seed=seed,mode=mode,region=policy.region,network=policy.network,site=policy.site,
                clients_per_gateway=n,sf=policy.sf,slot_ms=policy.slot_ms,
                dm_per_client=rate,samples_per_client=samples,
                allowed=int(policy.allowed),cap=policy.cap,capacity=capacity,ram_bytes=lib.hs_bytes(),gate_bytes=lib.hs_gate_bytes(),
                loss_pct=policy.loss,ble_loss_pct=policy.ble_loss,outage_s=policy.outage,
                **{k:c[k] for k in ('planned_guests denied joined join_last_s offered_dm eligible_dm '
                    'delivered dm10 confirmed offered_samples eligible_samples samples phone_full '
                    'queue_peak duplicates max_bytes tx lost tx_us turn_us client_us tower_us').split()})


def tower_policy(nodes,access):
    """One explicitly selected cell in an already validated twin."""
    node=next((d for d in nodes if d.name==access),None)
    if node is None or not ('access' in node.args or 'schedule' in node.args):
        raise ValueError('Choose an access radio')
    if 'schedule' in node.args and node.args['schedule'][-1]!='1':
        raise ValueError('Use the access board of a regional preset')
    owners=[d for d in nodes if d.home==node.home and 'directory' in d.features]
    if not owners or len({d.one('hotspot-limit') for d in owners})!=1:
        raise ValueError('Missing or inconsistent hotspot authority')
    limit=int(owners[0].one('hotspot-limit',0))
    # This experiment assumes two enrolled radios and no unrelated residents.
    # Do not invent credentials beyond the directory's configured capacity.
    room=max(0,(int(owners[0].one('client-limit'))-2)//2)
    cap=min(limit,room) if node.interface_up('lora0') else 0
    return cap,node.site,node.home.region,node.home.network


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    permission=p.add_mutually_exclusive_group()
    permission.add_argument('--allow',action='store_true',help='Model a network permitting these two hotspots')
    permission.add_argument('--twin',type=Path,help='Use the network policy in a validated digital twin')
    p.add_argument('--access',help='Access board name in the twin')
    p.add_argument('--cap',type=int,default=4,help='Admitted guests per hotspot')
    p.add_argument('--clients',type=int,nargs='+',default=[1,4,8])
    p.add_argument('--sf',type=int,nargs='+',default=[7,9,10])
    p.add_argument('--slot-ms',type=int,default=300)
    p.add_argument('--loss',type=int,default=4)
    p.add_argument('--ble-loss',type=int,default=1)
    p.add_argument('--outage',type=int,default=0)
    p.add_argument('--dm',type=int,default=60,help='DMs per source per hour')
    p.add_argument('--samples',type=int,default=24,help='Reports per source per hour')
    p.add_argument('--seeds',type=int,nargs='+',default=[61305,61319,61330,61342])
    a=p.parse_args(argv)
    if not __debug__:p.error('enable assertions')
    if bool(a.twin)!=bool(a.access): p.error('Supply --twin and --access together')
    if not 1<=a.cap<=8: p.error('Guest limit must be 1..8')
    site,region,network=1,5,34
    if a.twin:
        import loracell_twin
        try:
            _,plans=loracell_twin.read(a.twin)
            limit,site,region,network=tower_policy(next(iter(plans.values())),a.access)
        except (ValueError,KeyError,TypeError,AttributeError,OSError) as e:
            p.error(str(e))
        a.allow=limit>0
        if a.allow: a.cap=min(a.cap,limit)
    jobs=list(product(a.clients,a.sf,a.seeds,('single','batch')))
    if len(jobs)!=len(set(jobs)): p.error('use distinct clients, SFs and seeds')
    with tempfile.TemporaryDirectory() as temp:
        lib=build(temp)
        try:
            rows=[trial(lib,Policy(a.allow,a.cap,sf,a.slot_ms,a.loss,a.ble_loss,a.outage,site,region,network),
                        n,a.dm,a.samples,seed,mode) for n,sf,seed,mode in jobs]
        except ValueError as e:
            p.error(str(e))
    with a.out.open('x',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(f'{len(rows)} hotspot trials saved to {a.out}')


if __name__=='__main__':
    main()
