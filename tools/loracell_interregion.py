#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Offline address and forwarding experiment. No wire, firmware or v1 changes."""
from dataclasses import dataclass
from enum import Enum
import re

import loracell_memory as memory
from loracell_peering import address, identify
from qk_cell import rf

REGIONS = 256
DOMAIN_COUNT = REGIONS * memory.PREFIXES
USER_COUNT = DOMAIN_COUNT * memory.HOME_IDS
ROUTE, POLICY, CONTEXT = 16, 64, 32  # proposed bytes, including one backup per route
CAPACITY = 128
HANDLE = 1 << 15
LAYOUTS = ((8,9,15), (8,9,13), (8,9,12), (8,9,7), (8,5,11), (6,7,11))


def layout(region, network, client):
    """Fixed binary fields, with home-client number zero reserved."""
    return (sum((region,network,client))+7)//8, 1<<region, 1<<network, (1<<client)-1


def parcel(*objects):
    """Hypothetical serialized lengths including all required metadata."""
    if not objects or any(n <= 0 for n in objects):
        raise ValueError("Expected positive object lengths")
    size = 24+sum(objects)
    return (size,rf(9,size)) if size<=216 else None


@dataclass(frozen=True)
class Domain:
    region: int
    network: int

    def __post_init__(self):
        if not (0 <= self.region < REGIONS and 0 <= self.network < memory.PREFIXES):
            raise ValueError("Invalid home domain")


@dataclass(frozen=True)
class Client:
    home: Domain
    number: int

    def __post_init__(self):
        address(self.home.network, self.number)

    def __str__(self):
        return f"{self.home.region}/{self.home.network}/{self.number}"


def dial(text, home):
    """Resolve once against the authenticated sender's home, even when away."""
    if not re.fullmatch(r"[0-9]{1,5}(?:/[0-9]{1,5}){0,2}", text):
        raise ValueError("Use client, network/client or region/network/client")
    parts = list(map(int, text.split("/")))
    if len(parts) == 1:
        return Client(home, parts[0])
    if len(parts) == 2:
        return Client(Domain(home.region, parts[0]), parts[1])
    return Client(Domain(*parts[:2]), parts[2])


class Kind(Enum):
    LOCAL = 2
    REGIONAL = 3
    GLOBAL = 4


def encode(target, home):
    """Proposed setup name only. The enclosing authenticated record conveys kind."""
    if target.home == home:
        return Kind.LOCAL, address(None, target.number)
    regional = address(target.home.network, target.number)
    if target.home.region == home.region:
        return Kind.REGIONAL, regional
    return Kind.GLOBAL, bytes([target.home.region]) + regional


def decode(kind, raw, home):
    if not isinstance(kind, Kind) or len(raw) != kind.value:
        raise ValueError("Wrong setup scope or length")
    region = home.region
    if kind == Kind.GLOBAL:
        region, raw = raw[0], raw[1:]
    net, user = identify(raw, home.network)
    return Client(Domain(region, net), user)


def lookup(site, destination, *, border, defaults, networks, regions, live, allowed):
    """Choose an authorized immediate neighbor for a resolved destination domain.

    Local service, binding resolution and transit policy are caller responsibilities.
    'allowed' contains only next hops permitted for this request and its return.
    A border never sends an unknown aggregate back to its upstream default.
    """
    if site == destination:
        raise ValueError("Resolve this operator's clients in its own directory")
    if destination.region == site.region:
        choices = networks.get(destination.network, ())
    elif border:
        choices = regions.get(destination.region, ())
    else:
        choices = defaults
    return next((hop for hop in choices if hop in live and hop in allowed), None)


@dataclass(frozen=True)
class Context:
    """A test association. Authenticated link, direction and handle key the table."""
    target: Client
    generation: int
    policy_epoch: int
    expiry: int


class Handles:
    """One bounded table for a link direction and authenticated session."""
    def __init__(self, scope, limit=CAPACITY):
        self.scope = scope
        self.limit = limit
        self.rows = {}
        self.next_id = 1

    def install(self, row, now):
        self.rows = {k:v for k,v in self.rows.items() if now < v.expiry}
        if row.expiry <= now or len(self.rows) >= self.limit or self.next_id>=HANDLE:
            return None
        # Never recycle a value in this scope, even after expiry.
        key = (HANDLE | self.next_id).to_bytes(2,'big')
        self.next_id += 1
        self.rows[key] = row
        return key

    def resolve(self, scope, key, now, *, generation, policy_epoch, authorized):
        row = self.rows.get(key)
        if (scope != self.scope or row is None or not authorized or now >= row.expiry
                or row.generation != generation or row.policy_epoch != policy_epoch):
            return None
        return row.target


def overhead(border=False, contexts=CAPACITY):
    """Incremental PSRAM above the existing local and regional core budget."""
    if contexts < 0:
        raise ValueError("Negative context count")
    return (REGIONS-1)*(ROUTE+POLICY) + CONTEXT*contexts if border else ROUTE + CONTEXT*contexts


def main():
    sender = Domain(5, 34)
    for digits in ("1207", "17/1207", "8/17/1207"):
        target = dial(digits, sender)
        kind, raw = encode(target, sender)
        print(digits, "=>", decode(kind, raw, sender), kind.name, len(raw), "bytes")
    print("Networks and home identities", DOMAIN_COUNT, USER_COUNT)
    for bits in LAYOUTS:
        print(bits, "bytes, regions, networks/region, clients/network", layout(*bits))
    for name, size in (("flat forwarding", ROUTE), ("flat with policies", ROUTE+POLICY)):
        print(name, (DOMAIN_COUNT-1)*size, "bytes")
    for border in (False,True):
        base = memory.Core(networks=512).report("all_prefixes")["psram_bytes"]
        print("border" if border else "core", "incremental bytes", overhead(border),
              "total KiB", round((base+overhead(border))/memory.K,2))
    for sf in (8,9,10):
        print("SF", sf, "48/49/50 bytes in us", [rf(sf,n) for n in (48,49,50)])
    for n in (47,48,49,50):
        count = (216-24)//n
        print(n, "bytes per item,", count, "items per parcel, bytes and us",
              parcel(*([n]*count)))


if __name__ == "__main__":
    main()
