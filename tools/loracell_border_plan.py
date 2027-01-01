#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Drive direct, authenticated peering and gateway rules from the review configs."""
import loracell_private as private
import argparse
from collections import defaultdict
from pathlib import Path
import json

from loracell_config import book, validate, require, gw, ir, PRESETS, preset_files, preset_nodes, regional_links
from loracell_core_sync import Mirror, SEEDS, S, PERIOD, ACK, save

CUT, HEAL = 4500*S, 5400*S
HOLD = 60*S


def eligible(a,b,*,verified=True,current=True,used=0):
    # Configured trust profiles are necessary. 'verified' includes the
    # prefix delegation and node role, never a display name or a beacon.
    return (verified and current and a.home!=b.home and
            'peering' in a.features and 'peering' in b.features and
            a.one('trust-profile')==b.one('trust-profile') and
            a.home not in b.blocked and b.home not in a.blocked and
            a.args['peering']==b.args['peering'] and
            {a.one('peer-mode'),b.one('peer-mode')} in ({'auto'},{'auto','open'}) and
            used < min(int(a.one('peer-limit')),int(b.one('peer-limit'))))


def grants(a,b,**conditions):
    shared = a.services & b.services if eligible(a,b,**conditions) else set()
    # Home-DM permission includes its receipt. No roaming on a private edge.
    if private.PRIVATE_REGION in (a.home.region,b.home.region):
        return shared & {'dm-home'}
    return shared


def handshake(stream, start, stop):
    # Intent, challenge, proof, acceptance. Budget cached trust context.
    # On loss repeat the whole exchange with a new challenge, at most
    # four rounds per campaign. A new campaign starts after five minutes.
    now = start
    rounds = 0
    while now<stop:
        rounds+=1
        for j in range(4):
            link=stream.edges[0][j%2]
            if link.at(now+40000)+ACK+40000>stop:
                return None
            ok,now=stream.path(now,ACK,reverse=bool(j%2))
            if not ok:
                now+=(300 if rounds%4==0 else 30)*S
                break
        else:
            return now
    return None


def pairings(plan):
    by=defaultdict(list)
    for n in plan:
        if 'peering' in n.features:
            by[int(n.args['peering'][1])].append(n)
    return sorted(by.values(),key=lambda ends:int(ends[0].one('preference')))


def trial(t,plan,mode):
    pairs=pairings(plan)
    require(len(pairs)==2 and all(grants(*pair)=={'roaming','dm-home'} for pair in pairs),
            'Need two approved return paths')
    a=Mirror(t,'03')
    b=Mirror(t,'23')
    first=handshake(a,0,CUT)
    other=handshake(b,0,CUT) if mode!='single' else None
    # A real link outage suppresses all data on that path immediately.
    # Failure detection delays use of the preauthorized alternate.
    restored=handshake(a,HEAL,PERIOD)
    ready=False
    offered=available=cut_ok=secondary=0
    for now in range(0,PERIOD,10*S):
        primary=(first is not None and first<=now<CUT or
                 restored is not None and restored<=now)
        alternate=(other is not None and now>=max(other,CUT+HOLD) and
                   mode!='stale-backup')
        ready=primary or alternate
        offered+=1
        available+=int(ready)
        secondary+=int(not primary and alternate)
        if CUT<=now<HEAL:
            cut_ok+=int(ready)
    def delay(d,origin=0):
        return round((d-origin)/S,3) if d is not None else ''
    return dict(seed=t['seed'],mode=mode,first_s=delay(first),other_s=delay(other),
                restored_s=delay(restored,HEAL),opportunities=offered,available=available,
                cut_offered=90,cut_available=cut_ok,used_alternate=secondary,
                control_frames=a.stats['frames']+b.stats['frames'],
                control_air_s=round((a.stats['radio_us']+b.stats['radio_us'])/S,4))


def gateway(n):
    preset=n.args['legacy'][2]
    alias,_,epoch=n.args['gateway']
    number,_,_,_,user,_,generation=n.args['contact']
    _,channel,_,group=n.args['group']
    require(channel==n.args['legacy'][-1],'Unbound channel')
    target=(ir.dial(user,n.home),int(generation))
    # Public dummy adapter handle only. No key material or authentication.
    handle=bytes([n.node%256])*32
    contact=gw.Contact(handle,int(number),frozenset({target}))
    g=gw.Gateway(gw.Service(alias,preset,n.home,int(epoch),(channel,int(group)),True),[contact])
    text='@'+user+'!42 test'
    tx=g.from_legacy(0,handle,1,text)
    require(tx.target==target and not g.from_legacy(1,handle,1,text),'Gateway deduplication')
    require(not g.notice(1,tx.ref,target,'legacy_ack'),'Wrong proof accepted')
    require(g.notice(2,tx.ref,target,'lc_endpoint'),'Missing delivery notice')
    require(g.from_lc(3,target,2,int(number),'reply').target==handle,'Bad reply')
    require(g.group(4,'legacy',channel,handle,3,'weather'),'Expected approved import')
    require(not g.group(5,'lc',int(group),target,4,'echo'),'Unexpected export')
    require(not g.group(6,'legacy',channel,handle,5,'echo',relayed=True),'Loop')
    try:
        g.from_legacy(7,handle,6,'@1000 test')
    except PermissionError:
        return alias
    raise AssertionError('Off-list destination')


def verify(p):
    a,b=pairings(p['peered'])[0]
    from dataclasses import replace
    cases={'auto-open':grants(a,b),'reversed':grants(b,a),
           'closed':grants(a,replace(b,args=b.args|{'peer-mode':['closed']})),
           'both-passive':grants(b,replace(a,args=a.args|{'peer-mode':['open']})),
           'untrusted':grants(a,b,verified=False),'stale':grants(a,b,current=False),
           'full':grants(a,b,used=8),'blocked':grants(a,replace(b,home=ir.Domain(5,99))),
           'roam-only':grants(a,replace(b,services={'roaming'}))}
    for name,value in cases.items():
        want={'roaming','dm-home'} if name in ('auto-open','reversed') else {'roaming'} if name=='roam-only' else set()
        require(value==want,name)
    for n in p['gateways']:
        if 'gateway' in n.features:
            gateway(n)
    home=a.home
    for text,size in (('1207',2),('17/1207',3),('8/17/1207',4)):
        who=ir.dial(text,home)
        kind,raw=ir.encode(who,home)
        require(len(raw)==size and ir.decode(kind,raw,home)==who,'Address roundtrip')
    return cases


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--traces',type=Path)
    cli.add_argument('--output',type=Path)
    cli.add_argument('--extract',type=Path)
    cli.add_argument('--book',type=Path)
    args=cli.parse_args()
    if not __debug__ or bool(args.traces)!=bool(args.output):
        cli.error('Enable assertions and supply both --traces and --output for a replay')
    raw,p=book(args.book) if args.book else book()
    cases=verify(p)
    for label in PRESETS:
        validate(preset_nodes(label))
    print('Verified three 24-site radio inventories, 28 boards each')
    print(f'{len(raw)} configs, {len(p)} layouts, {len(cases)} peer cases, two gateways and three dial scopes')
    if args.extract:
        args.extract.mkdir()
        for name,body in raw.items():
            (args.extract/(name+'.cfg')).write_text(body+'\n')
        for label,devices in p.items():
            (args.extract/(label+'.plan')).write_text(''.join(n.name+'.cfg\n' for n in devices))
        for label in PRESETS:
            folder=args.extract/label
            folder.mkdir()
            for name,body in preset_files(label):
                (folder/(name+'.cfg')).write_text(body+'\n')
            (folder/(label+'.plan')).write_text(''.join(n.name+'.cfg\n' for n in preset_nodes(label)))
            save(folder/'links.csv',(dict(left=x+1,right=y+1,profile='SF9' if x<4 else 'SF7')
                                    for x,y in regional_links(label)[1]))
    if args.output:
        args.output.mkdir()
        traces=[json.loads((args.traces/f'{i}.json').read_text()) for i in SEEDS]
        assert [t['seed'] for t in traces]==list(SEEDS)
        save(args.output/'borders.csv',(trial(t,p['peered'],m) for t in traces
                                      for m in ('single','dual','stale-backup')))
        save(args.output/'plans.csv',(dict(plan=k,nodes=len(v),networks=len({n.home for n in v}),
              access=sum('access' in n.args for n in v),links=sum(len(n.links) for n in v)//2,
              positions=validate(v)) for k,v in p.items()))
        save(args.output/'policies.csv',(dict(scenario=k,roaming=int('roaming' in v),
             dm_home_with_receipt=int('dm-home' in v),transit=0,sensors=0,groups=0) for k,v in cases.items()))


if __name__=='__main__':
    main()
