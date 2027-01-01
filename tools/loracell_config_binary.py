#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Generated measurements CC BY 4.0.
"""Compile and verify review images offline. Never sign with a production identity."""
import argparse
from base64 import b64encode, b64decode
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from loracell_config import BOOK, PRESETS, book, parse, preset_files, require, validate
from loracell_core_sync import save
import loracell_twin as twin
from loracell_interregion import parcel

HEADER = struct.Struct('>4sBBHHHHIIH')
SIGNATURE = 64
CAP = 4096-64
CHUNK = 216-24-16
assert HEADER.size == 24 and CHUNK == 176
# Frozen order for draft 1. Unsigned integers use network byte order.
# S is a bounded ASCII atom. D is region (B) and network (H).
OPS = (None,
       'hostname S','feature loracell','feature directory','feature tower-wifi',
       'feature collector','feature gateway','feature extender','feature peering',
       'identity key-ref device','clock source pps',
       'interface tower-wifi','  mode station','  mode access-point','  profile S',
       'interface lora0','  access cell B profile S channel-slot B',
       '  backhaul neighbor H channel-slot B pairs B','  schedule S board B',
       '  peering channel-slot B pairs B','  legacy S preset S channel S',
       'interface ethernet0','interface cellular0','  shutdown','  no shutdown',
       'router loracell','  directory single','  directory primary peer H via S',
       '  directory standby peer H via S','  directory server H backup H',
       '  client-limit H','  storage flash','  storage sd','  dial-plan home',
       '  enrollment S','  reauth days B','  parent H','  resident-limit B',
       '  alarm-idle B','  subscribe sensor H','  gateway S epoch I',
       '  contact H key-ref S permit H generation I','  group import S to H',
       '  peer-mode S','  trust-profile S','  policy-version I',
       '  peer-limit B','  preference H','  permit roaming','  permit dm-home receipt',
       '  block network D',
       # Optional extension. Keep every existing opcode unchanged.
       '  hotspot-limit B','  discovery private-gnss lanes B')
TYPES={'S','D','B','H','I'}


def pack(kind,val):
    if kind=='D':
        a,b=val.split('/')
        return pack('B',a)+pack('H',b)
    if kind=='S':
        require(re.fullmatch('[0-9a-z-]{1,32}',val),'Invalid atom')
        return bytes([len(val)])+val.encode('ascii')
    require(val.isdecimal() and str(int(val))==val and int(val)<1<<(8*struct.calcsize('>'+kind)),
            'Noncanonical or out-of-range number')
    return struct.pack('>'+kind,int(val))


def canonical(text):
    return [line.rstrip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith('!')]


def command(line):
    parts=line.split()
    for op,fmt in enumerate(OPS[1:],1):
        pattern=fmt.split()
        if len(pattern)!=len(parts) or fmt.startswith(' ')!=line.startswith(' '):
            continue
        if all(p in TYPES or p==v for p,v in zip(pattern,parts)):
            return bytes([op])+b''.join(pack(p,v) for p,v in zip(pattern,parts) if p in TYPES)
    raise ValueError('Unencodable command')


def unsigned(name,text,generation,plan_version):
    node=parse(name,text)
    require(0<generation<2**32 and 0<plan_version<2**32,'Invalid generation')
    body=bytearray()
    for line in canonical(text):
        if line.startswith(('version ','node-id ','site-id ')):
            continue
        body.extend(command('router loracell' if line.startswith('router loracell ') else line))
    require(HEADER.size+len(body)+SIGNATURE<=CAP,'Image too large')
    # Signer slot zero is strictly for development. Target context is signed.
    head=HEADER.pack(b'LCFG',1,node.home.region,node.home.network,node.node,node.site,
                     len(body),generation,plan_version,0)
    return head+body


def unpack_verified(payload):
    """Call after external signature verification. No key or transport in this decoder."""
    require(HEADER.size<=len(payload)<=CAP-SIGNATURE,'Size')
    magic,version,region,net,node,site,length,gen,plan,slot=HEADER.unpack_from(payload)
    require((magic,version,slot)==(b'LCFG',1,0) and length+HEADER.size==len(payload),'Header')
    offset=HEADER.size
    def take(kind):
        nonlocal offset
        if kind=='D':
            return take('B')+'/'+take('H')
        if kind=='S':
            n=int(take('B'))
            require(0<n<=32 and offset+n<=len(payload),'String length')
            offset+=n
            return payload[offset-n:offset].decode('ascii')
        w=struct.calcsize('>'+kind)
        require(offset+w<=len(payload),'Integer length')
        offset+=w
        return str(struct.unpack_from('>'+kind,payload,offset-w)[0])
    lines=['version 1']
    while offset<len(payload):
        op=int(take('B'))
        require(0<op<len(OPS),'Unknown opcode')
        fmt=OPS[op]
        if fmt=='identity key-ref device':
            lines.extend([f'node-id {node}',f'site-id {site}'])
        line=' '.join(take(t) if t in TYPES else t for t in fmt.split(' '))
        lines.append(line+f' {region}/{net}' if line=='router loracell' else line)
    text='\n'.join(lines)+'\n'
    require(len(lines)>1 and lines[1].startswith('hostname '),'Hostname')
    name=lines[1].split()[1]
    record=parse(name,text)
    require(unsigned(name,text,gen,plan)==payload,'Not canonical')
    return record,text,gen,plan


def candidate(payload, expected, floor, plan, *, verified):
    require(verified,'Missing authenticated envelope')
    record,text,generation,version=unpack_verified(payload)
    require((record.home,record.node,record.site)==expected,'Wrong target')
    require(generation>floor and version==plan,'Stale image or schedule mismatch')
    return text


def recover_config(active, staged, expected, floor, plan, *, verified, committed):
    """Model a torn inactive bank. Active was independently verified at floor."""
    if not committed or not verified:
        return active
    try:
        return candidate(staged, expected, floor, plan, verified=True)
    except ValueError:
        return active


def packets(size):
    require(0<size<=CAP,'Invalid size')
    return [parcel(*([48]*((min(CHUNK,size-off)+16+47)//48)))[1]
            for off in range(0,size,CHUNK)]


def exercise(payloads):
    # One ephemeral key for this export. The JS process owns and discards it.
    script=Path(__file__).with_name('loracell_config_sign.mjs')
    data=[b64encode(p).decode() for p in payloads]
    response=subprocess.run(['node',str(script)],input=json.dumps(data),text=True,capture_output=True,check=True)
    answer=json.loads(response.stdout)
    return answer['publicPem'],[b64decode(s,validate=True) for s in answer['signatures']]


def inventory(markdown):
    docs,plans=book(markdown)
    for label in PRESETS:
        raw=dict(preset_files(label))
        nodes=[parse(k,v) for k,v in raw.items()]
        validate(nodes)
        require(not docs.keys() & raw.keys(),'Duplicate file')
        docs.update(raw)
        plans[label]=nodes
    return docs,plans


def plan_file(path):
    keys=path.read_text().splitlines()
    require(keys and len(keys)==len(set(keys)) and all(re.fullmatch('[a-z0-9-]+[.]cfg',k) for k in keys),
            'Invalid plan list')
    raw={k[:-4]:(path.parent/k).read_text() for k in keys}
    nodes=[parse(k,v) for k,v in raw.items()]
    validate(nodes)
    return raw,{path.stem:nodes}


def export(directory, raw, plans, generation=1, plan_version=1):
    snapshots={}
    for label,nodes in plans.items():
        doc=twin.desired(label,raw,nodes)
        rendered,restored=twin.compile_plan(doc)
        require(nodes==restored[label],'Twin mismatch')
        snapshots[label]=doc
    payloads=[unsigned(name,text,generation,plan_version) for name,text in raw.items()]
    key,sigs=exercise(payloads)
    directory.mkdir()
    (directory/'twins').mkdir()
    for label,doc in snapshots.items():
        (directory/'twins'/(label+'.json')).write_text(json.dumps(doc,indent=2)+'\n')
    (directory/'review-public.pem').write_text(key)
    rows=[]
    contents={}
    for (name,text),payload,sig in zip(raw.items(),payloads,sigs,strict=True):
        require(len(sig)==SIGNATURE,'Invalid signature length')
        src=parse(name,text)
        target=(src.home,src.node,src.site)
        decoded=candidate(payload,target,generation-1,plan_version,verified=True)
        require(canonical(decoded)==canonical(text) and parse(name,decoded)==src,'Roundtrip mismatch')
        size=len(payload)+SIGNATURE
        frames=packets(size)
        binary=payload+sig
        (directory/(name+'.lcfg')).write_bytes(binary)
        rows.append(dict(name=name,source_bytes=len(text.encode()),active_text_bytes=len(decoded.encode()),
                         body_bytes=len(payload)-HEADER.size,signed_bytes=size,frames=len(frames),
                         forward_us=sum(frames)))
        contents[name]=dict(node=src.node,site=src.site,region=src.home.region,network=src.home.network,
                            bytes=size,payload_sha256=hashlib.sha256(payload).hexdigest(),
                            sha256=hashlib.sha256(binary).hexdigest())
    save(directory/'images.csv',rows)
    report=dict(schema=1,review_only=True,generation=generation,plan_version=plan_version,
                files=contents,plans={k:[n.name for n in v] for k,v in plans.items()})
    (directory/'manifest.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print(len(rows),'signed and round-tripped. Largest',max(r['signed_bytes'] for r in rows),'bytes')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    src=cli.add_mutually_exclusive_group()
    src.add_argument('--book',type=Path,default=BOOK)
    src.add_argument('--plan',type=Path)
    src.add_argument('--twin',type=Path)
    cli.add_argument('--generation',type=int,default=1)
    cli.add_argument('--plan-version',type=int,default=1)
    a=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    raw,plans=twin.read(a.twin) if a.twin else plan_file(a.plan) if a.plan else inventory(a.book)
    export(a.output,raw,plans,a.generation,a.plan_version)
