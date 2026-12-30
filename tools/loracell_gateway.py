#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline application gateway. Adapters supply authenticated events, never raw RF."""
from dataclasses import dataclass
import re

from loracell_interregion import Client, Domain, dial

# A service belongs to one registry, pinned gateway key and fixed protocol.
# A new policy or key starts a new epoch. Retire pending work at that boundary.
@dataclass(frozen=True)
class Service:
    name: str
    mode: str
    home: Domain
    epoch: int
    group: tuple = ()  # (legacy channel binding, LC group binding)
    imports: bool = False
    exports: frozenset = frozenset()  # LC users consenting to public attribution

    def __post_init__(self):
        if (self.mode not in ('us','mediumfast') or not re.fullmatch('[a-z0-9-]{1,16}',self.name)
                or not 0 < self.epoch < 2**32):
            raise ValueError("Unknown service, preset or epoch")
        if self.group and (len(self.group)!=2 or not all(self.group)):
            raise ValueError("Bind exactly one legacy channel to one native group")
        if (self.imports or self.exports) and not self.group:
            raise ValueError("Group service is disabled")


@dataclass(frozen=True)
class Contact:
    key: bytes                # exact legacy adapter identity, never the display name
    slot: int                 # stable, service-local directory row
    targets: frozenset        # (native Client, current enrollment generation)

    def __post_init__(self):
        if not isinstance(self.key,bytes) or len(self.key)!=32 or not 0<self.slot<=65535:
            raise ValueError("Supply the pinned public key and a local directory number")


def extension(user, home):
    if user.home==home:
        return '@'+str(user.number)
    if user.home.region==home.region:
        return f'@{user.home.network}/{user.number}'
    return '@'+str(user)


def message(text):
    # One short text in the selected native test profile. No silent truncation.
    if not text.strip() or not text.isprintable() or len(text.encode())>16:
        raise ValueError("Use 1 to 16 printable UTF-8 bytes")
    return text


def parse(text, home):
    m=re.fullmatch(r'@([0-9/]{1,15})(?:!([0-9]{2}))? (.+)',text)
    if not m:
        raise ValueError("Use @1207 hello or @1207!42 hello")
    return dial(m[1],home),m[2],message(m[3])


@dataclass(frozen=True)
class Transfer:
    ref: tuple
    side: str                # destination interface
    target: object
    source: str              # trusted service attribution, outside user text
    text: str
    kind: str                # dm, group, notice


class Gateway:
    """One active owner for a channel in a single loop-free operator topology.

    Native identifiers here are (Client, generation). The LC adapter binds
    source and target to authenticated metadata and the selected registry.
    Legacy contacts come from a verified direct-message session. Never promote
    claimed legacy group names or node numbers into these identities.
    """
    def __init__(self, service, contacts=(), history_limit=384):
        self.history_limit=history_limit
        self.service=service
        self.keys={}
        self.slots={}
        self.live={}
        for c in contacts:
            if c.slot in self.slots or c.key in self.keys:
                raise ValueError("Ambiguous contact")
            self.keys[c.key]=self.slots[c.slot]=c
            for u,g in c.targets:
                if g<=0 or self.live.setdefault(u,g)!=g:
                    raise ValueError("Ambiguous enrollment")
        self.seen={}
        self.pending={}
        self.seq=0

    def label(self,c):
        kind='mc' if self.service.mode=='us' else 'mt'
        return f'{kind}/{self.service.name}/{c.slot}'

    def admit(self,now,key,notice=None):
        # Seconds on a monotonic clock. An adapter-normalized source event ID
        # survives application retries. Do not deduplicate identical text.
        self.seen={k:v for k,v in self.seen.items() if now<v}
        self.pending={k:v for k,v in self.pending.items() if now<v[0]}
        if key in self.seen:
            return None
        if len(self.seen)>=self.history_limit or self.seq>=0xffffffff:
            raise BufferError("History full or session exhausted")
        if notice:
            if len(self.pending)>=64:
                raise BufferError("Notice queue full")
            if any(v[1:3]==notice[:2] for v in self.pending.values()):
                raise ValueError("Outstanding ticket for this sender")
        self.seq+=1
        ref=(self.service.name,self.service.mode,self.service.epoch,self.seq)
        self.seen[key]=now+300
        if notice:
            self.pending[ref]=(now+180,*notice)
        return ref

    def from_legacy(self,now,key,event,text):
        c=self.keys.get(key)
        if not c:
            raise PermissionError("Unknown legacy identity")
        u,tag,body=parse(text,self.service.home)
        target=(u,self.live.get(u))
        if target not in c.targets:
            raise PermissionError("Direct route disabled")
        request=(key,tag,target) if tag else None
        ref=self.admit(now,('legacy',key,event),request)
        return Transfer(ref,'lc',target,self.label(c),body,'dm') if ref else None

    def from_lc(self,now,source,event,contact,text,report=False):
        c=self.slots.get(contact)
        if not c or source not in c.targets:
            raise PermissionError("Direct route disabled")
        alias=extension(source[0],self.service.home)
        body=message(text)
        request=(source,event,c.key) if report else None
        ref=self.admit(now,('lc',source,event),request)
        return Transfer(ref,'legacy',c.key,alias,alias+' '+body,'dm') if ref else None

    def notice(self,now,ref,endpoint,evidence):
        # Trusted adapter callback. Never infer a proof from text or an echo.
        v=self.pending.get(ref)
        if not v or now>=v[0] or endpoint!=v[3]:
            return None
        _,sender,tag,_=v
        if isinstance(sender,bytes) and evidence=='lc_endpoint':
            alias=extension(endpoint[0],self.service.home)
            out=Transfer(ref,'legacy',sender,self.service.name,f'LC {tag} {alias} received','notice')
        elif not isinstance(sender,bytes) and evidence=='legacy_ack':
            # Native status references the originating event as metadata.
            out=Transfer(ref,'lc',(sender,tag),self.service.name,'Legacy ACK','notice')
        else:
            return None
        del self.pending[ref]
        return out

    def group(self,now,side,channel,source,event,text,*,relayed=False):
        s=self.service
        if relayed or not s.group or side not in ('lc','legacy'):
            return None
        if side=='legacy':
            if not s.imports or channel!=s.group[0] or reflected(text):
                return None
            dst,target,origin='lc',s.group[1],self.service.name+' (unverified group)'
            body=message(text)
        else:
            if channel!=s.group[1] or source not in s.exports:
                return None
            dst,target,origin='legacy',s.group[0],extension(source[0],s.home)
            body=f'[LC {origin}] '+message(text)
        # Legacy group event identity is channel-wide (including the original
        # packet's source), independent of the label on a repeated copy.
        ref=self.admit(now,('group',side,channel,source if side=='lc' else None,event))
        return Transfer(ref,dst,target,origin,body,'group') if ref else None


def reflected(text):
    """Second line of defense after the adapter rejects its own echoes."""
    return text.startswith(('[LC ', '[MC] ', '[MT] '))


class Pair:
    """Optional direct IP between two separate gateway radios at a site.

    A private route pins both public keys. The group mapping is independent
    of the LC import/export policy. No implicit relay to a third service.
    """
    def __init__(self,mc,mt,allowed=(),channels=()):
        if mc.service.mode!='us' or mt.service.mode!='mediumfast':
            raise ValueError("Expected one MeshCore and one Meshtastic adapter")
        self.nodes={'mc':mc,'mt':mt}
        self.allowed=frozenset(allowed)
        if any(a not in mc.keys or b not in mt.keys for a,b in self.allowed):
            raise ValueError("Peer route requires both contacts")
        if channels and (len(channels)!=2 or not all(channels)):
            raise ValueError("One mapped pair of legacy channels required")
        self.channels=dict(zip(('mc','mt'),channels))

    def other(self,side):
        return {'mc':'mt','mt':'mc'}[side]

    def dm(self,now,side,key,event,text):
        dest=self.other(side)
        source=self.nodes[side]
        src=source.keys.get(key)
        m=re.fullmatch('@'+dest+r'([1-9][0-9]{0,4})(?:!([0-9]{2}))? (.+)',text)
        if not m or not src:
            raise PermissionError("No peer route")
        c=self.nodes[dest].slots.get(int(m[1]))
        if not c or ((key,c.key) if side=='mc' else (c.key,key)) not in self.allowed:
            raise PermissionError("No peer route")
        body=message(m[3])
        req=(key,m[2],(dest,c.key)) if m[2] else None
        ref=source.admit(now,('legacy',key,event),req)
        alias=f'@{side}{src.slot}'
        return Transfer(ref,dest,c.key,alias,alias+' '+body,'dm') if ref else None

    def notice(self,now,side,key,ref):
        dest=self.other(side)
        src=self.nodes[dest]
        pending=src.pending.get(ref)
        if not pending or now>=pending[0] or pending[3]!=(side,key):
            return None
        _,sender,tag,_=src.pending.pop(ref)
        return Transfer(ref,dest,sender,src.service.name,f'{side.upper()} {tag} legacy ACK','notice')

    def group(self,now,side,channel,event,text,*,relayed=False):
        if relayed or side not in self.channels or self.channels[side]!=channel or reflected(text):
            return None
        dest=self.other(side)
        body=f'[{side.upper()}] '+message(text)
        ref=self.nodes[side].admit(now,('peer-group',side,channel,event))
        origin=side+' (unverified group)'
        return Transfer(ref,dest,self.channels[dest],origin,body,'group') if ref else None
