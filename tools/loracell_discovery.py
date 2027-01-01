#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Small-site commissioning experiment. Host only, no radio or secret handling."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field
import json
from pathlib import Path
from random import Random
import re

import loracell_config_binary as binary
import loracell_twin as twin
from loracell_config import require
from loracell_core_sync import percentile, save
from loracell_compat import hop_order, reserved
from qk_cell import rf

ROOT = Path(__file__).resolve().parents[1]/'docs/loracell-discovery'
MAX_LINKS = 4
MAX_NEIGHBORS = 3
BEAT = 10
QUANTUM = 400000
GUARD = 30000
PLAN = 1
PROFILE = {'building':'sr','tower':'mr'}
OFFER, REQUEST, FORWARDED, READY, ACTIVATE = 112,48,96,72,112
# The physical proposal has one full-size appointment per quantum. Only the
# three mutually exclusive request positions share a single quantum.
assert 3*(rf(9,REQUEST)+GUARD) <= QUANTUM
assert rf(9,216)+GUARD <= QUANTUM


def read(path):
    def unique(rows):
        require(len(dict(rows))==len(rows),'Duplicate field')
        return dict(rows)
    return json.loads(Path(path).read_text(),object_pairs_hook=unique)


def check_claims(base, claims):
    _,plans=twin.compile_plan(base)
    devices=plans[base['plan']]
    enrolled={n.node for n in devices}
    require(isinstance(claims,dict) and claims,'Missing approvals')
    for name,c in claims.items():
        require(re.fullmatch('[a-z0-9-]{1,32}',name) and name not in base['nodes'] and
                set(c)=={'id','role'} and c['role'] in PROFILE and type(c['id']) is int and
                1<=c['id']<=65535 and c['id'] not in enrolled,'Invalid, repeated or already claimed identity')
        enrolled.add(c['id'])
    roots=[n for n in devices if n.one('directory')=='primary']
    require(len(roots)==1 and 'access' in roots[0].args and
            all(n.home==roots[0].home and n.site==roots[0].site and not n.links
                and 'peering' not in n.features for n in devices) and
            sum('access' in n.args for n in devices)==1 and
            sum('gateway' in n.features for n in devices)<=1 and
            all(n.args['legacy'][0:3]==['meshcore','preset','us']
                for n in devices if 'gateway' in n.features),'Expected one local authority and optional US gateway')
    require(roots[0].args['access'][-1]=='1','Starter access must use position 1')
    return roots[0].name


@dataclass(frozen=True)
class Proof:
    # State provided by a hypothetical independent admission layer. No defaults
    # give admission based on reception, a display name or shared key.
    node: int
    sponsor: str
    home: str
    epoch: int
    beat: int
    verified: bool
    pps: bool


@dataclass
class Network:
    desired: dict
    claims: dict
    parent: dict = field(default_factory=dict)
    epoch: int = 1

    def __post_init__(self):
        self.root=check_claims(self.desired,self.claims)
        self.home=self.desired['nodes'][self.root]['home']

    def sponsors(self):
        degree=Counter(self.parent.values())
        names=[self.root]+[n for n,p in self.parent.items()
                          if p==self.root and self.claims[n]['role']=='tower']
        return [n for n in names if degree[n]+int(n!=self.root)<MAX_NEIGHBORS]

    def accept(self, name, sponsor, proof, now):
        return (name in self.claims and name not in self.desired['nodes'] and
                len(self.parent)<MAX_LINKS and sponsor in self.sponsors() and
                proof.verified and proof.pps and proof.node==self.claims[name]['id'] and
                proof.home==self.home and proof.sponsor==sponsor and proof.epoch==self.epoch and proof.beat==now)

    def propose(self, name, sponsor, proof, now):
        require(self.accept(name,sponsor,proof,now),'No fresh authorized offer')
        doc=deepcopy(self.desired)
        doc['plan']='expansion'
        nodes=doc['nodes']
        parent=nodes[sponsor]
        claim=self.claims[name]
        link=len(self.parent)+1
        def unused(taken):
            return next(i for i in range(1,256) if i not in taken)
        site=unused({d['site'] for d in nodes.values()})
        cell=unused({int(cmd.split()[2]) for d in nodes.values()
                     for cmd in d['interfaces'].get('lora0',[]) if cmd.startswith('access cell ')})
        def feeder(peer):
            return f'backhaul neighbor {peer} channel-slot {link} pairs 1'
        profile=PROFILE[claim['role']]
        parent['interfaces']['lora0'].insert(-1,feeder(claim['id']))
        nodes[name]=dict(node=claim['id'],site=site,home=parent['home'],features=['loracell'],pps=True,
            interfaces={'lora0':[f'access cell {cell} profile {profile} channel-slot {link+1}',
                                 feeder(parent['node']),'no shutdown']},router=[])
        raw,_=twin.compile_plan(doc)
        changed={k for k,d in nodes.items() if self.desired['nodes'].get(k)!=d}
        require(changed=={name,sponsor},'Unauthorized changes')
        sizes={k:len(binary.unsigned(k,raw[k],self.epoch+1,PLAN))+binary.SIGNATURE for k in changed}
        require(max(sizes.values())<=binary.CHUNK,'Use managed transfer for fragmented image')
        return Pending(self.epoch,name,sponsor,doc,sizes,now)

    def finish(self,p):
        require(self.epoch==p.base and p.parent_ready and p.child_ready and p.committing and p.confirmed,
                'Activation incomplete or superseded')
        self.desired=p.doc
        self.parent[p.name]=p.sponsor
        self.epoch+=1


@dataclass
class Pending:
    base: int
    name: str
    sponsor: str
    doc: dict
    sizes: dict
    start: int
    parent_ready: bool=False
    child_ready: bool=False
    committing: bool=False
    confirmed: bool=False
    commit_beat: int | None=None


def audit_channels():
    # Small-area plan provisioned BEFORE the first expansion. Preserve all
    # legacy exclusions. Hold one other position for commissioning in each
    # 400 ms interval, separate even from carryover of the previous interval.
    mask=reserved('us')
    order=hop_order(61305,mask)
    require(len(order)==31 and not set(order)&set(mask),'Unrecognized coordination profile')
    for tick in range(len(order)):
        offsets=list(range(5))  # short, non-crossing access appointments
        for start,count in ((6,5),(16,4)):
            for lane in range(count):
                offsets.extend([start+2*lane-1,start+2*lane])
        offsets.append(23)  # commissioning never spans a boundary
        centers={order[(tick+j)%len(order)] for j in offsets}
        require(len(centers)==len(offsets),'Carrier overlap')
    return len(centers)


def check_paths(root, claims, paths):
    require(set(paths)==set(claims),'Missing RF scenario')
    for name,neighbors in paths.items():
        for peer,loss in neighbors.items():
            require(peer!=name and (peer==root or peer in claims) and len(loss)==2 and
                    all(type(p) is int and 0<=p<=100 for p in loss),'Invalid direction or loss')


class Air:
    """Scheduled SF9 exchanges with directional loss and paired draws by role."""
    def __init__(self,seed,paths,extra):
        self.seed=seed
        self.paths=paths
        self.extra=extra
        self.stats=Counter()
        self.usage=Counter()
        self.draws={}

    def draw(self,*tag):
        # Separate deterministic streams prevent one extra request from
        # changing unrelated path losses or a different station's backoff.
        if tag not in self.draws:
            self.draws[tag]=Random(str((self.seed,*tag)))
        return self.draws[tag].random()

    def received(self,listener,parent,up,kind):
        loss=self.paths[listener].get(parent,(100,100))[int(up)]
        return 100*self.draw(listener,parent,up,kind)>=loss+self.extra

    def tx(self,src,size):
        cost=rf(9,size)
        assert size<=216 and cost+GUARD<=QUANTUM
        self.stats['frames']+=1
        self.stats['air_us']+=cost
        self.usage[src]+=cost

    def send(self,child,parent,up,kind,size):
        self.tx(child if up else parent,size)
        return self.received(child,parent,up,kind)


def route(air,net,p,up,kind,size,*,sponsor_only=False):
    edges=[]
    if p.sponsor!=net.root:
        edges.append((p.sponsor,net.root))
    if not sponsor_only:
        edges.append((p.name,p.sponsor))
    return all(air.send(child,parent,up,kind,size)
               for child,parent in (reversed(edges) if up else edges))


def exchange(air,net,p,*,lose_report=False):
    # One transaction at a time. A parent at the root is staged locally.
    # A relay receives its own signed image and returns READY first.
    # At most six 400 ms intervals per staging beat, four per commit.
    if not p.committing:
        for parent in (True,False):
            if (p.parent_ready if parent else p.child_ready):
                continue
            target=p.sponsor if parent else p.name
            size=24+16+p.sizes[target]
            if not route(air,net,p,False,'image',size,sponsor_only=parent):
                return
            if not route(air,net,p,True,'ready',READY,sponsor_only=parent):
                return
            if parent:
                p.parent_ready=True
            else:
                p.child_ready=True
        p.committing=True
        return
    if route(air,net,p,False,'activate',ACTIVATE):
        p.confirmed=route(air,net,p,True,'installed',READY) and not lose_report


class Trial:
    def __init__(self,base,claims,paths,seed,*,slots=3,extra=0,lose_report=None,separate=True):
        self.net=Network(base,claims)
        check_paths(self.net.root,claims,paths)
        require(slots in (1,3),'Use one or three request positions')
        self.air=Air(seed,paths,extra)
        self.slots=slots
        self.lose_report=lose_report
        self.cursor=0
        self.pending=None
        self.hold=None
        self.events=[]
        self.separate=separate
        self.due=Counter()
        self.blocked=Counter()
        self.revisions=[]

    def discover(self,now,waiting):
        net=self.net
        sponsors=net.sponsors()
        if not sponsors or len(net.parent)>=MAX_LINKS:
            return
        # Local offers rotate. Locations and path probabilities are hidden
        # from the allocator. An unclaimed board listens before transmitting.
        sponsor=sponsors[self.cursor%len(sponsors)]
        self.cursor+=1
        air=self.air
        air.tx(sponsor,OFFER)
        air.stats['offers']+=1
        contenders=defaultdict(list)
        for name in sorted(waiting):
            if self.due[name]>now or self.blocked[name,sponsor]>now:
                continue
            if not air.received(name,sponsor,False,'offer'):
                continue
            air.tx(name,REQUEST)
            pos=int(air.draw(name,'slot')*self.slots)
            contenders[pos].append(name)
            self.due[name]=now+1+int(air.draw(name,'backoff')*3)
        heard=[]
        for pos,requests in sorted(contenders.items()):
            if len(requests)>1:
                air.stats['collided_requests']+=len(requests)
            elif air.received(requests[0],sponsor,True,'proof'):
                heard.extend(requests)
        if not heard:
            return
        name=heard[0]
        if sponsor!=net.root and not air.send(sponsor,net.root,True,'forward',FORWARDED):
            return
        # Fixture assumes a valid fresh challenge response and PPS.
        # No verification result is inferred from a received packet in production.
        proof=Proof(net.claims[name]['id'],sponsor,net.home,net.epoch,now,True,True)
        self.pending=net.propose(name,sponsor,proof,now)
        self.events.append(dict(beat=now,event='reserve',child=name,parent=sponsor))

    def window(self,names,start=0,beats=60):
        require(beats>0 and not self.hold,'Operator intervention required')
        before=self.air.stats.copy()
        usage=self.air.usage.copy()
        names=set(names)
        require(names and names<=self.net.claims.keys() and not names&self.net.parent.keys(),
                'Expected new approvals only')
        waiting=names.copy()
        confirmed=[]
        elapsed=0
        for now in range(start,start+beats):
            if not waiting:
                break
            if len(self.net.parent)>=MAX_LINKS or not self.net.sponsors():
                break
            elapsed+=1
            p=self.pending
            if not p:
                # One offer, a request window and possibly one relay forward.
                self.air.stats['reserved_us']+=(2+int(any(n!=self.net.root for n in self.net.sponsors())))*QUANTUM
                self.discover(now,waiting)
                continue
            # Before COMMIT both inactive images can expire without side effects.
            self.air.stats['reserved_us']+=(2 if p.sponsor==self.net.root else
                                               4 if p.committing else 6)*QUANTUM
            exchange(self.air,self.net,p,lose_report=p.name==self.lose_report)
            if p.committing and p.commit_beat is None:
                p.commit_beat=now
            reference=p.commit_beat if p.committing and self.separate else p.start
            if p.confirmed:
                self.net.finish(p)
                waiting.remove(p.name)
                confirmed.append(p.name)
                self.revisions.append(self.net.desired)
                self.events.append(dict(beat=now,event='confirmed',child=p.name,parent=p.sponsor,
                                        epoch=self.net.epoch,child_bytes=p.sizes[p.name],
                                        parent_bytes=p.sizes[p.sponsor]))
                self.pending=None
            elif now-reference>=12 or now==start+beats-1:
                if p.committing:
                    # Even if both are only staged, an ambiguous commit must
                    # block reuse until authenticated reconciliation.
                    self.hold=p.name
                    self.events.append(dict(beat=now,event='hold',child=p.name,parent=p.sponsor))
                    break
                self.events.append(dict(beat=now,event='expired',child=p.name,parent=p.sponsor))
                self.blocked[p.name,p.sponsor]=now+6
                self.pending=None
        if self.pending and not self.hold:  # last beat may itself be a request
            assert not self.pending.committing
            self.events.append(dict(beat=start+beats,event='expired',child=self.pending.name,
                                    parent=self.pending.sponsor))
            self.pending=None
        stats=self.air.stats-before
        peak=max((self.air.usage-usage).values(),default=0)
        reason=('complete' if not waiting else 'reconcile' if self.hold else 'capacity'
                if len(self.net.parent)>=MAX_LINKS or not self.net.sponsors() else 'timeout')
        return dict(requested=len(names),confirmed=len(confirmed),pending=len(waiting),reason=reason,
                    elapsed_s=BEAT*elapsed,offers=stats['offers'],collided_requests=stats['collided_requests'],
                    tx_frames=stats['frames'],air_s=round(stats['air_us']/1e6,6),
                    peak_board_s=round(peak/1e6,6),reserved_s=stats['reserved_us']/1e6)


def simulate(base,claims,paths,seed,case):
    first={'office','hall'}
    if case=='one-way':
        paths=deepcopy(paths)
        paths['park']['east'][1]=100
    if case=='fifth':
        claims=claims|{'west':dict(id=601,role='building')}
        paths=paths|{'west':{'east':[3,3]}}
    trial=Trial(base,claims,paths,seed,slots=1 if case=='one-slot' else 3,
                extra=15 if case in ('fade','short-fade') else 0,
                separate=case!='short-fade',lose_report='park' if case=='no-report' else None)
    windows=[set(claims)]
    if case in ('staged','fifth'):
        windows=[first,{'east','park'}]
        if case=='fifth':
            windows.append({'west'})
    rows=[]
    for j,names in enumerate(windows):
        if trial.hold:
            row=dict(requested=len(names),confirmed=0,pending=len(names),reason='blocked',
                     elapsed_s=0,offers=0,collided_requests=0,tx_frames=0,air_s=0,peak_board_s=0,reserved_s=0)
        else:
            row=trial.window(names,start=j*60)
        rows.append(dict(case=case,seed=seed,wave=j+1,**row))
    return trial,rows


def summary(rows):
    panels=defaultdict(list)
    for row in rows:
        panels[row['case'],row['wave']].append(row)
    for (case,wave),arms in panels.items():
        done=[r['elapsed_s'] for r in arms if r['reason']=='complete']
        def mean(k):
            return round(sum(r[k] for r in arms)/len(arms),3)
        yield dict(case=case,wave=wave,trials=len(arms),complete=len(done),
                   requested=sum(r['requested'] for r in arms),confirmed=sum(r['confirmed'] for r in arms),
                   at_capacity=sum(r['reason']=='capacity' for r in arms),
                   hold=sum(r['reason'] in ('blocked','reconcile') for r in arms),
                   median_ok_s=percentile(done,50) if done else '',
                   p95_ok_s=percentile(done,95) if done else '',
                   within180=sum(t<=180 for t in done),mean_collided=mean('collided_requests'),
                   mean_air_s=mean('air_s'),mean_reserved_s=mean('reserved_s'),
                   max_board_s=max(r['peak_board_s'] for r in arms))


def gateway_check(net):
    """Replay a selected ingress event at the actual gateway policy boundary."""
    import loracell_gateway as gw
    _,plans=twin.compile_plan(net.desired)
    routers=[n for n in plans[net.desired['plan']] if 'gateway' in n.features]
    if not routers:
        return None
    g=routers[0]
    alias,_,epoch=g.args['gateway']
    _,channel,_,group=g.args['group']
    # Group-only check. Absolutely no new contact, DM or outbound rights.
    adapter=gw.Gateway(gw.Service(alias,g.args['legacy'][2],g.home,int(epoch),
                                  (channel,int(group)),True),[])
    event=(0,'legacy',channel,'original',1729,'Weather update')
    post=adapter.group(*event)
    require(post and post.target==int(group),'Missing import')
    require(not adapter.group(*event) and not adapter.group(*event,relayed=True),'Repeated import')
    require(not adapter.group(2,'lc',int(group),None,1730,'echo'),'Group leaked')
    return dict(gateway=alias,channel=channel,import_group=post.target,
                duplicate_suppressed=True,export_enabled=False)


def export(trial,output):
    output.mkdir()
    net=trial.net
    raw,plans=twin.compile_plan(net.desired)
    for name,text in raw.items():
        (output/(name+'.cfg')).write_text(text)
    (output/(net.desired['plan']+'.plan')).write_text(''.join(f'{k}.cfg\n' for k in raw))
    for generation,doc in enumerate(trial.revisions,2):
        (output/f'revision-{generation}.json').write_text(json.dumps(doc,indent=2)+'\n')
    if trial.hold:
        # Keep both competing views. Never present an unconfirmed change as applied.
        (output/'quarantine.json').write_text(json.dumps(trial.pending.doc,indent=2)+'\n')
    view=dict(review_only=True,approved_base=1,revision=net.epoch,parents=net.parent,
              hold=trial.hold,unconfirmed=sorted(net.claims.keys()-net.parent.keys()),
              events=trial.events,gateway=gateway_check(net))
    (output/'observed.json').write_text(json.dumps(view,indent=2)+'\n')
    # Review export is a full desired snapshot. Never dispatch it automatically.
    binary.export(output/'review',raw,plans,generation=net.epoch,plan_version=PLAN)


CASES=('one-slot','three','staged','short-fade','fade','one-way','fifth','no-report')


def sweep(job):
    base,claims,paths,seed=job
    return [row for case in CASES for row in simulate(base,claims,paths,seed,case)[1]]


def main():
    from multiprocessing import Pool
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    cli.add_argument('--base',type=Path,default=ROOT/'ridge.json')
    cli.add_argument('--claims',type=Path,default=ROOT/'expansion.json')
    cli.add_argument('--paths',type=Path,default=ROOT/'paths.json')
    cli.add_argument('--seed',type=int,default=61305)
    cli.add_argument('--case',choices=CASES,default='three')
    cli.add_argument('--study',type=int,metavar='SEEDS')
    a=cli.parse_args()
    if not __debug__ or a.study is not None and a.study<1:
        cli.error('Enable assertions and use a positive number of seeds')
    audit_channels()
    data=tuple(read(path) for path in (a.base,a.claims,a.paths))
    if a.study or a.case not in ('one-slot','three','short-fade','fade'):
        require(set(data[1])=={'office','hall','east','park'},'Scenario requires reference claims')
    if a.study:
        a.output.mkdir()
        with Pool(4) as pool:
            jobs=[(*data,i) for i in range(a.seed,a.seed+a.study)]
            rows=[row for result in pool.imap(sweep,jobs,chunksize=4) for row in result]
        save(a.output/'trials.csv',rows)
        save(a.output/'summary.csv',summary(rows))
    else:
        trial,rows=simulate(*data,a.seed,a.case)
        export(trial,a.output)
        save(a.output/'windows.csv',rows)
        print('Confirmed links',trial.net.parent,'Hold',trial.hold)


if __name__=='__main__':
    main()
