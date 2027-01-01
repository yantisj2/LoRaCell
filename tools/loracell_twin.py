# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Desired network interchange for an offline builder. No device access."""
from copy import deepcopy
import json
import re
from pathlib import Path

from loracell_config import parse, validate, require


def describe(name, text):
    d = parse(name, text)
    interfaces, features, router = {}, [], []
    section = None
    for line in text.splitlines():
        if line.startswith('feature '):
            features.append(line.split()[1])
        elif line.startswith('interface '):
            section = interfaces[line.split()[1]] = []
        elif line.startswith('router '):
            section = router
        elif line.startswith('  ') and line.strip() and not line.strip().startswith('!'):
            section.append(line.strip())
    return dict(node=d.node, site=d.site, home=f'{d.home.region}/{d.home.network}',
                features=features, pps='clock' in d.args, interfaces=interfaces, router=router)


def render(name, spec):
    # Reconstruct only the supported grammar. No CLI or template evaluation.
    require(re.fullmatch('[a-z0-9-]{1,32}', name), 'Invalid hostname')
    require(type(spec['node']) is int and type(spec['site']) is int and type(spec['pps']) is bool,
            'Malformed node')
    out = ['version 1', 'hostname '+name] + ['feature '+f for f in spec['features']]
    out.extend([f"node-id {spec['node']}", f"site-id {spec['site']}", 'identity key-ref device'])
    if spec['pps']:
        out.append('clock source pps')
    for interface, commands in spec['interfaces'].items():
        out.append('interface '+interface)
        out.extend('  '+cmd for cmd in commands)
    out.append('router loracell '+spec['home'])
    out.extend('  '+cmd for cmd in spec['router'])
    require(all(len(s.splitlines()) == 1 and s == s.rstrip() for s in out), 'Multiline command')
    text = '\n'.join(out)+'\n'
    require(describe(name, text) == spec, 'Unexpected or ambiguous fields')
    return text


def desired(label, raw, nodes):
    return dict(schema=1, plan=label, nodes={n.name: describe(n.name, raw[n.name]) for n in nodes})


def compile_plan(doc):
    require(set(doc) == {'schema','plan','nodes'} and type(doc['schema']) is int and doc['schema']==1,
            'Invalid twin schema')
    require(re.fullmatch('[a-z0-9-]{1,32}', doc['plan']) and doc['nodes'], 'Empty or unnamed plan')
    raw = {k: render(k, v) for k, v in doc['nodes'].items()}
    nodes = [parse(k, v) for k, v in raw.items()]
    validate(nodes)
    return raw, {doc['plan']:nodes}


def interface_command(doc, name, interface, command):
    """Return a validated candidate. Reapplying a command leaves the plan identical."""
    require(interface in ('tower-wifi','lora0') and command in ('shutdown','no shutdown'),
            'Unsupported interface or state')
    require(name in doc['nodes'] and interface in doc['nodes'][name]['interfaces'],
            'Unconfigured target')
    result=deepcopy(doc)
    lines=result['nodes'][name]['interfaces'][interface]
    positions=[i for i,s in enumerate(lines) if s in ('shutdown','no shutdown')]
    require(len(positions)==1,'Missing or ambiguous interface state')
    lines[positions[0]]=command
    compile_plan(result)
    return result


def read(path):
    def unique(rows):
        require(len(dict(rows)) == len(rows), 'Repeated JSON field')
        return dict(rows)
    return compile_plan(json.loads(Path(path).read_text(), object_pairs_hook=unique))


def reconcile(node, payload_hash, generation, observed, *, authorized=False):
    """Classify only. Authorization comes from a separate authenticated inventory."""
    if observed is None:
        return 'unknown'
    if not authorized or observed.get('target') != (node.home,node.node,node.site):
        return 'blocked'
    if not observed.get('fresh'):
        return 'unknown'
    needs = {'lora0','pps'} if 'clock' in node.args else set()
    if node.one('storage')=='sd':
        needs.add('sd')
    if node.one('mode'):
        needs.add('tower-wifi')
    if not needs <= observed['capabilities'] or observed['schema'] != 1:
        return 'incompatible'
    if observed['generation']==0:
        return 'provision' if observed.get('claimed') else 'blocked'
    if generation<observed['generation']:
        return 'blocked'
    if generation==observed['generation']:
        return 'current' if observed['digest']==payload_hash else 'conflict'
    return 'stage'
