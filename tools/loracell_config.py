#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline reader for the example configuration subset. No command execution."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import re

import loracell_gateway as gw
import loracell_interregion as ir
import loracell_site as site
import loracell_shared as shared

BOOK = Path(__file__).resolve().parents[1]/'docs/loracell-core/configuration.md'
FLASH_LIMIT = 1024
FEATURES = {'loracell','directory','tower-wifi','collector','gateway','peering','extender'}
SECTIONS = {
    'global': ('version 1','hostname [a-z0-9-]+','feature [a-z-]+','node-id [0-9]+',
               'site-id [0-9]+','identity key-ref device','clock source pps'),
    'tower-wifi': ('mode (station|access-point)','profile site-[0-9]+','shutdown','no shutdown'),
    'lora0': ('schedule (star24|line24|ring24) board [12]',
              'access cell [0-9]+ profile (sr|mr|lr) channel-slot [1-8]',
              'backhaul neighbor [0-9]+ channel-slot [1-4] pairs [1-6]',
              'peering channel-slot [1-4] pairs 1',
              'legacy (meshcore preset us|meshtastic preset mediumfast) channel [a-z0-9-]+','shutdown','no shutdown'),
    'router': ('directory single','directory (standby|primary) peer [0-9]+ via (tower-wifi|backhaul)',
               'directory server [0-9]+ backup [0-9]+','client-limit [0-9]+','hotspot-limit [1-8]','storage (sd|flash)',
               'dial-plan home','discovery private-gnss lanes [1248]',
               'enrollment (invite|closed|open)','reauth days 30',
               'parent [0-9]+','resident-limit [34]','alarm-idle 30','subscribe sensor [0-9]+',
               'gateway [a-z0-9-]+ epoch [0-9]+',
               'contact [0-9]+ key-ref [a-z0-9-]+ permit [0-9]+ generation [0-9]+',
               'group import [a-z0-9-]+ to [0-9]+',
               'peer-mode (auto|open|closed)','trust-profile [a-z0-9-]+','policy-version [0-9]+',
               'peer-limit [1-8]','preference [0-9]+','permit (roaming|dm-home receipt)',
               'block network [0-9]+/[0-9]+'),
    'ethernet0': ('shutdown',), 'cellular0': ('shutdown',)
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def domain(s):
    return ir.Domain(*map(int,s.split('/')))


@dataclass
class Device:
    name: str
    node: int
    site: int
    home: ir.Domain
    features: set
    args: dict
    links: list
    services: set
    blocked: set

    def interface_up(self,interface):
        """Administrative intent only. Carrier, radio and IP state are observations."""
        state=self.args.get(interface+'.state')
        require(state in (['shutdown'],['no shutdown']),'Missing or invalid interface state')
        return state==['no shutdown']

    def one(self,k,default=None):
        return self.args[k][0] if k in self.args else default


def parse(name, text):
    section='global'
    features,sections,services,blocked=set(),set(),set(),set()
    args,links={},[]
    home=None
    require(len(text.encode())<=8192,'Config bank exceeded')
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith('!'):
            continue
        if line.startswith('interface '):
            section=line[10:]
            require(home is None and section in SECTIONS and section not in sections|{'global','router'},line)
            sections.add(section)
            continue
        if re.fullmatch('router loracell [0-9]+/[0-9]+',line):
            require(home is None,'Duplicate router')
            home=domain(line.split()[2])
            section='router'
            continue
        plain=line.strip()
        require(line==('' if section=='global' else '  ')+plain and
                any(re.fullmatch(p,plain) for p in SECTIONS[section]), f'{name} invalid line {line!r}')
        k,*v=plain.split()
        if k=='feature':
            require(v[0] in FEATURES-features,'Unknown or duplicate feature')
            features.add(v[0])
        elif k=='backhaul':
            links.append(tuple(int(x) for x in v[1::2]))
        elif k=='permit':
            require(v[0] not in services,'Duplicate policy')
            services.add(v[0])
        elif k=='block':
            require(domain(v[1]) not in blocked,'Duplicate blocked network')
            blocked.add(domain(v[1]))
        else:
            if k in ('no','shutdown'):
                v=[' '.join([k,*v])]
                k=section+'.state'
            require(k not in args,'Duplicate '+k)
            args[k]=v
    require(home is not None and 'loracell' in features and
            {'version','hostname','node-id','site-id','identity'}<=args.keys(),name)
    n=Device(name,int(args['node-id'][0]),int(args['site-id'][0]),home,features,args,links,services,blocked)
    require(n.one('hostname')==name and 1<=n.node<=65535 and 1<=n.site<=255,name)
    require(all(k+'.state' in args for k in sections),'Interface missing explicit state')
    require(('tower-wifi' in features)==('tower-wifi' in sections),'Missing Wi-Fi feature or interface')
    if 'tower-wifi' in features:
        require(n.one('mode') and n.one('profile')=='site-'+str(n.site),'Wrong tower LAN')
    require(('lora0' in sections)==('clock' in args),'RF needs PPS')
    require('lora0' in sections or n.one('mode')=='station','No usable interface')
    if 'access' in args:
        require(0<=int(args['access'][1])<256,'Invalid cell ID')
    require(len(links)<=8 and len({e[0] for e in links})==len(links),'Duplicate neighbor or fanout')
    if 'lora0' in sections:
        require(sum([bool(links or 'access' in args),'schedule' in args,'peering' in args,'legacy' in args])==1,'Radio conflict')
    for feature,commands in [('peering',{'peering','peer-mode','trust-profile','policy-version','peer-limit','preference'}),
                             ('gateway',{'gateway','legacy','contact','group'}),
                             ('extender',{'parent','resident-limit','alarm-idle'}),
                             ('collector',{'subscribe'})]:
        present=commands & args.keys()
        require(present==(commands if feature in features else set()),'Incomplete or unexpected '+feature)
    require(not (blocked or services) or 'peering' in features,'Policy outside border')
    if 'peering' in features:
        require(int(n.one('policy-version'))>0 and 'tower-wifi' in features,'Invalid border')
    if 'gateway' in features:
        require('tower-wifi' in features and n.args['group'][1]==n.args['legacy'][-1],
                'Gateway requires the tower LAN and configured channel')
        ir.dial(n.args['contact'][4],home)
    require('extender' not in features or ('access' in args and len(links)==1 and links[0][0]==int(n.one('parent'))
            and args['access'][3]=='sr' and 'peering' not in features),'Invalid extender')
    require('hotspot-limit' not in args or 'directory' in features,'Only a directory sets hotspot policy')
    if 'directory' in features:
        require(n.one('directory') in ('primary','standby','single') and 'storage' in args and
                'client-limit' in args,'Missing registry role or storage')
        count=int(n.one('client-limit'))
        require(1<=count<=32767 and (count<=FLASH_LIMIT or n.one('storage')=='sd'),'SD required above 1024')
    else:
        require(n.one('directory') in ('server',None) and not {'storage','client-limit','enrollment','reauth'}&args.keys(),
                'Unexpected directory configuration')
    return n


def channel_check(access,backhaul):
    # One-based user slots. Reserve both crossover choices and the previous
    # interval including tick zero wrap. Native positions only.
    require(len(access)==len(set(access)) and len(backhaul)==len(set(backhaul)), 'Slot collision')
    require(all(1<=a<=8 for a in access) and all(1<=b<=4 for b in backhaul),'Bad slot')
    for t in range(32):
        choices=[site.channel(a-1,t) for a in access]
        for tick in (t,t-1):
            choices.extend(site.channel(a-1,tick,True) for a in access)
            choices.extend(site.channel(b-1,tick,trunk=True) for b in backhaul)
        require(len(choices)==len(set(choices)),'Center collision')
    return len(choices)


def validate(nodes):
    by={n.node:n for n in nodes}
    require(len(by)==len(nodes),'Repeated node')
    if any('schedule' in n.args for n in nodes):
        # Regional presets bind to the exact existing graph and calendar.
        # They cannot be combined with manually assigned local channels.
        label=nodes[0].one('schedule')
        require(label in PRESETS and len(nodes)==28,'Incomplete schedule')
        # Shutdown suspends service without giving away a scheduled slot.
        # Preserve the signed topology, channel assignments and authorities.
        expected={n.node:n for n in preset_nodes(label)}
        for ident,node in by.items():
            if ident not in expected:
                continue
            for iface in ('lora0','tower-wifi'):
                k=iface+'.state'
                if k in expected[ident].args and k in node.args:
                    node.interface_up(iface)
                    expected[ident].args[k]=node.args[k]
        # The directory can independently opt in to client hotspots. No
        # change to the preset's radio assignments or authority membership.
        caps=set()
        for ident,node in by.items():
            if 'directory' in node.features:
                caps.add(node.one('hotspot-limit'))
                if ident in expected and 'hotspot-limit' in node.args:
                    expected[ident].args['hotspot-limit']=node.args['hotspot-limit']
        require(len(caps)==1,'Standby hotspot policy mismatch')
        require(by==expected,'Preset board or authority mismatch')
        return None
    homes=defaultdict(list)
    pairs=defaultdict(list)
    access,backhaul,cells=[],[],set()
    adjacency=defaultdict(set)
    for n in nodes:
        homes[n.home].append(n)
        if n.one('mode'):
            lan=[b for b in nodes if b.site==n.site and b.home==n.home and b.one('mode')]
            require(sum(b.one('mode')=='access-point' for b in lan)==1,'Need one local AP')
            adjacency[n.node].update(b.node for b in lan)
        if 'access' in n.args:
            cell=(n.home,int(n.args['access'][1]))
            require(cell not in cells,'Duplicate cell in network')
            cells.add(cell)
            access.append(int(n.args['access'][-1]))
        for peer,slot,count in n.links:
            other=by.get(peer)
            require(other and n.site!=other.site and n.home==other.home and
                    (n.node,slot,count) in other.links,'Mismatched backhaul')
            adjacency[n.node].add(peer)
            if n.node < peer:
                backhaul.append(slot)
        if 'peering' in n.features:
            pairs[int(n.args['peering'][1])].append(n)
    for slot,ends in pairs.items():
        require(len(ends)==2 and ends[0].home!=ends[1].home,'Unpaired border')
        backhaul.append(slot)
    for home,group in homes.items():
        # A private network must never have a public fallback on a spare
        # radio or after an interface is brought back into service.
        modes={tuple(n.args.get('discovery',())) for n in group}
        require(len(modes)==1,'Inconsistent network discovery profile')
        mode=next(iter(modes))
        if mode:
            # The manual planner treats these sites as mutually audible.
            # An administrative shutdown never yields a reserved sequence.
            count=int(mode[-1])
            sites={n.site for n in group if 'access' in n.args}
            require(len({(s-1)%count for s in sites})==len(sites),'Timing sequence collision')
        members={n.node for n in group}
        reached={group[0].node}
        while (new:=set().union(*(adjacency[i] for i in reached))-reached):
            reached.update(new)
        require(reached==members,'Unreachable directory')
        owners={n.one('directory'):n for n in group if 'directory' in n.features}
        require(len(owners)==sum('directory' in n.features for n in group),'Duplicate authority')
        if set(owners)=={'single'}:
            require(len(group)==1,'Standalone only')
            continue
        require(set(owners)=={'primary','standby'},'Missing directory holder')
        a,b=owners['primary'],owners['standby']
        require(a.one('hotspot-limit')==b.one('hotspot-limit'),'Standby hotspot policy mismatch')
        for x,y in ((a,b),(b,a)):
            require(int(x.args['directory'][2])==y.node and x.one('client-limit')==y.one('client-limit'),
                    'Standby mismatch')
            require(x.args['directory'][4]==('tower-wifi' if x.site==y.site else 'backhaul'),'Bad replication path')
        borders=[n for n in group if 'peering' in n.features]
        if borders:
            policies={(n.one('policy-version'),n.one('trust-profile'),frozenset(n.services),frozenset(n.blocked))
                      for n in borders}
            require(len(policies)==1,'Inconsistent border policy')
        for n in group:
            if n.one('directory')=='server':
                require(n.args['directory']==['server',str(a.node),'backup',str(b.node)],'Server mismatch')
    return channel_check(access,backhaul)


PRESETS={'ring24':(2,3),'line24':(1,2),'star24':(0,1)}


def regional_links(label):
    model=shared.Shared(label[:-2],'range4','ten')
    edges=shared.t.links(model)
    degree=Counter(x for edge in edges for x in edge)
    require(len(degree)==24 and max(degree.values())<=8,'Exceeds controller neighbors')
    require(sum(model.radios_at(i) for i in degree)==28,'Unexpected radio count')
    require(PRESETS[label] in edges or PRESETS[label][::-1] in edges,'Directory pair must be adjacent')
    return model,edges


def preset_files(label):
    model,_=regional_links(label)
    primary,backup=PRESETS[label]
    for i in range(24):
        for k in range(model.radios_at(i)):
            name=f'{label}-s{i+1:02d}-r{k+1}'
            lines=[f'! {label} schedule index {i}. Slot and neighbors come from the signed plan.',
                   'version 1','hostname '+name,'feature loracell']
            if i<4:
                lines+=['feature tower-wifi']
            holder=i in (primary,backup) and k==0
            if holder:
                lines+=['feature directory']
            lines+=['!',f'node-id {100*(i+1)+k+1}',f'site-id {i+1}','identity key-ref device','clock source pps']
            if i<4:
                lines+=['!','interface tower-wifi','  mode '+('station' if k else 'access-point'),
                        f'  profile site-{i+1}','  no shutdown']
            lines+=['!','interface lora0',f'  schedule {label} board {k+1}','  no shutdown',
                    '!','router loracell 5/34']
            if holder:
                role,peer=('primary',backup) if i==primary else ('standby',primary)
                lines += [f'  directory {role} peer {100*(peer+1)+1} via backhaul',
                          '  client-limit 1024','  storage flash']
            yield name,'\n'.join(lines)


def preset_nodes(label):
    return [parse(name,text) for name,text in preset_files(label)]


def book(path=BOOK):
    text=Path(path).read_text()
    raw=re.findall(r'^~~~text\n! ([a-z0-9-]+)\.cfg\n(.*?)\n~~~$',text,re.M|re.S)
    nodes={name:parse(name,body) for name,body in raw}
    require(len(raw)==len(nodes)>0,'Duplicate configuration')
    lists=re.findall(r'^~~~plans\n(.*?)\n~~~$',text,re.M|re.S)
    require(len(lists)==1,'Missing plan list')
    plans={}
    for line in lists[0].splitlines():
        label,*keys=line.split()
        require(label not in plans and all(k in nodes for k in keys),line)
        plans[label]=[nodes[k] for k in keys]
        validate(plans[label])
    require(set(nodes)=={n.name for p in plans.values() for n in p},'Unused example')
    return dict(raw),plans


def setup(group):
    require(all(n.interface_up(k) for n in group for k in ('lora0','tower-wifi')
                if k+'.state' in n.args),'Venue fixture requires enabled interfaces')
    cells=Counter(n.site for n in group if 'access' in n.args)
    edges=[(k,p) for n in group for other,k,p in n.links if other>n.node]
    require(all(n.args['access'][3]=='sr' for n in group if 'access' in n.args),
            'Venue packet fixture requires SR access')
    require(len(cells)==2 and len(set(cells.values()))==1 and len(set(p for _,p in edges))==1 and
            all(bool(n.links)!=('access' in n.args) for n in group),'Dedicated two-site fixture only')
    require(next(iter(cells.values())) in (1,2,4) and 1<=len(edges)<=4,'Unsupported venue size')
    a=site.Setup(next(iter(cells.values())),len(edges),edges[0][1])
    require(site.certify(a.cells,a.lanes,a.pairs)==validate(group),'Position mismatch')
    return a
