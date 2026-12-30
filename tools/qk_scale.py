#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Fully scheduled local inter-cell messaging. No target devices. Standard library."""
import argparse
from collections import Counter, deque
from dataclasses import dataclass
import json
import random

import qk_cell as q
import qk_bridge
import qk_dwell
import qk_delivery as dl
from qk_scenarios import budgets

SEATS = 64
LIFE = 10
# Nominal 50% comparison allowance for simulations. No regulatory inference.
REFERENCE_S = 1800
# All cases use the same endpoint queues. A complete 40 B sealed object plus
# one 24 B endpoint proof fits in 64 B under one 24 B link envelope.
MODES = {'five': (5, True), 'rows': (64, True), 'unpaired': (64, False),
         'dense': (80, True)}


@dataclass(eq=False)
class Message:
    born: int
    src: int
    dst: int
    need: bool
    due: int = 0
    sent: int = 0
    delivered: bool = False
    returning: bool = False
    proved: bool = False
    closed: bool = False
    arrived: int = -1


def shape(mode, towers, cell_s, reserve_ms, access_dl=5):
    n, _ = MODES[mode]
    # Six-bit local seat and two status bits per extra selector, with unused
    # entries marked idle. The larger page replaces the previous five selectors.
    size = 112 if n == 5 else (200 if mode == 'dense' else 176)
    reserve = round(reserve_ms*1000)
    page = q.rf(8, size)+reserve
    row_ms = 4*180+4*260+(4*180 if n == 64 else 0)
    if mode == 'dense':
        # Keep both UL lanes, all SF9 fallback slots and the same page size.
        # Unused private selectors are idle. Recover whole DL slots for RF hops.
        n = 16*access_dl
        row_ms = (8+access_dl)*140+2*260
    assert row_ms*min(3,towers) <= 7600
    assert q.rf(7,88)+90000 <= 140000 and q.rf(9,88)+90000 <= 260000
    return dict(slots=n, page_bytes=size, page_us=page, phase_ms=row_ms,
                reserve_us=reserve, cap_us=round(cell_s*1e6), mandatory_us=21*page)


def run(mode, cell_s, rate, a, seed, info=None, network=None):
    if info is None:
        info = regional_layout(mode,cell_s,a)
    if not info['dwell']['fits']:
        raise ValueError('400 ms dwell exceeded')
    if info['bridge'].get('turns') == 0:
        raise ValueError('trunk does not fit data row')
    bridge = qk_bridge.Bridge(a,info,seed,network) if info['bridge']['links'] else None
    if info['mandatory_us'] > info['cap_us']:
        raise ValueError('page shortfall')
    paired = MODES[mode][1]
    total = len(network.home) if network else SEATS*a.towers
    # Independent traffic, grants, page, uplink and downlink streams.
    demand, mgmt, page, up, down = [random.Random(seed+k*991) for k in range(5)]
    cells = info.get('cells',[info]*a.towers)
    ledger = [dl.CellWindow(info['cap_us']-cell['mandatory_us'],21,'rolling')
              for cell in cells]
    private = [[] for _ in ledger]
    sources, proofs, echo = [[deque() for _ in range(total)] for _ in range(3)]
    lanes = 2 if mode == 'dense' else 1
    schedule = network.schedule if network else list(range(total))*lanes
    in_flight = [None]*len(schedule)
    grants = [0]*a.towers
    stats, latency = Counter(), []
    # Keep all jobs in headline rates. Also count the cohort whose full
    # lifetime fits inside the run, with traffic continuing to the end.
    last_complete = a.hours*20-a.ttl
    for t in range(a.hours*20):
        # A receipt follows the reverse route, subject to current bindings.
        for site in range(a.towers):
            jobs = (network.offers(site,t,demand) if network else
                    uniform_offers(site,t,demand,a,rate))
            for m in jobs:
                src = m.src
                stats['offered'] += 1
                stats['requested'] += m.need
                stats[f'site_{site}_requested'] += m.need
                if t <= last_complete:
                    stats['mature_offered'] += 1
                    stats['mature_requested'] += m.need
                if len(sources[src]) < a.depth:
                    sources[src].append(m)
                else:
                    stats['source_overflow'] += 1
        if network:
            network.publish(t,sources)
        heard = [page.random() >= a.page_loss for _ in range(total)]
        costs = bridge.begin(t,ledger,private) if bridge else [0]*a.towers
        for site, bucket in enumerate(ledger):
            cell = cells[site]
            control_sf = cell.get('control_sf',8)
            grants[site] += dl.arrivals(a.grants, mgmt)
            k = min(5, grants[site])
            available = bucket.available()-costs[site]
            while k and q.rf(control_sf,48*k)+info['reserve_us'] > available:
                k -= 1
            grants[site] -= k
            cost = q.rf(control_sf,48*k)+info['reserve_us'] if k else 0
            stats['grants_sent'] += k
            stats['grant_backlog_epochs'] += grants[site]
            slots = cell['slots']
            if network:
                used,charge = network.broadcast(site,t,heard,available-cost)
                slots -= used
                cost += charge
            private[site] = queue = [m for m in private[site] if
                                     not m.closed and t-m.born < a.ttl and m.sent < 3]
            # Finish proofs first. Use earliest deadline within each class.
            ready = sorted((m for m in queue if t >= m.due), key=lambda m:(not m.returning, m.born))
            for m in ready:
                if not slots:
                    break
                rx = m.src if m.returning else m.dst
                tx = q.rf(cell.get('sf',7),48 if m.returning else 64)+info['reserve_us']
                if cost+tx > available:
                    stats['budget_deferrals'] += 1
                    continue
                cost += tx
                slots -= 1
                m.sent += 1
                m.due = t+a.retry
                stats['return_dl' if m.returning else 'message_dl'] += 1
                if not heard[rx] or down.random() < a.dl_loss:
                    continue
                if m.returning:
                    if not m.proved:
                        stats['proved'] += 1
                        stats[f'site_{site}_proved'] += 1
                        stats['mature_proved'] += m.born <= last_complete
                        latency.append(t-m.born)
                        m.proved = True
                        if network:
                            network.complete(m,t,'proved')
                        m.arrived = t
                    if m not in echo[rx]:
                        echo[rx].append(m)
                else:
                    if not m.delivered:
                        m.delivered = True
                        if network:
                            network.complete(m,t,'delivered')
                        m.arrived = t
                        stats['delivered'] += 1
                        stats['mature_delivered'] += m.born <= last_complete
                        if m.need:
                            proofs[rx].append(m)
                    if not m.need and m not in echo[rx]:
                        echo[rx].append(m)
            stats['full_epochs'] += int(slots == 0)
            costs[site] += cost
            stats['cell_us'] += cell['page_us']+cost
        if bridge:
            bridge.advance(t,ledger,costs,private)
        if network:
            network.inject(bridge,t)
        for site,bucket in enumerate(ledger):
            bucket.commit(costs[site])
            stats[f'site_{site}_tx_us'] += cells[site]['page_us']+costs[site]
        # UL work from the preceding epoch's downlinks, even if a local seat
        # could have answered sooner. One radio opportunity per endpoint.
        for slot,u in enumerate(schedule):
            if network and network.tracker and slot in network.tracker.suspended:
                continue
            if not heard[u]:
                continue
            def head(fifo):
                while fifo and (t-fifo[0].born >= a.ttl or fifo[0].closed):
                    fifo.popleft()
                return fifo[0] if fifo else None
            if in_flight[slot] is None:
                proof = head(proofs[u])
                data = head(sources[u]) if paired or proof is None else None
                terminal = head(echo[u])
                if proof and proof.arrived == t:
                    proof = None
                if terminal and terminal.arrived == t:
                    terminal = None
                if not (data or proof or terminal):
                    if network:
                        network.sensor_slot(u,t,up,stats,bridge)
                    continue
                for fifo, item in ((sources[u],data),(proofs[u],proof),(echo[u],terminal)):
                    if item:
                        fifo.popleft()
                second = None
                if a.pack_proofs and proof and not data:
                    candidate = head(proofs[u])
                    if candidate and candidate.arrived < t:
                        second = proofs[u].popleft()
            else:
                # Resolve an explicit negative before dropping expired components.
                data, proof, terminal, second = (m if m and t-m.born < a.ttl and not m.closed else None
                                                 for m in in_flight[slot])
                if not (data or proof or terminal or second):
                    in_flight[slot] = None
                    continue
            size = 24+40*bool(data)+24*(bool(proof)+bool(second))
            reading = None
            if network and network.tracker and a.flex and size<=64:
                reading = network.tracker.piggyback(u)
                if reading:
                    size += 24  # 16 B reading and 8 B sample identity
            assert size <= 88
            stats['packed_proof_tx'] += bool(proof and second)
            origin = network.home[u] if network else u//SEATS
            stats['up_us'] += q.rf(cells[origin].get('sf',7),size)
            stats['up_tx'] += 1
            stats['combined'] += bool(data and proof)
            if up.random() < a.ul_loss:
                in_flight[slot] = (data,proof,terminal,second)
                continue
            in_flight[slot] = None
            if reading:
                network.collect(u,reading[0],reading[1],t,bridge)
                reading[2] = True
                stats['piggybacked'] += 1
            if terminal:
                terminal.closed = True
            if data and network and data.dst == -1:
                network.accept(data,bridge,t)
            elif data:
                data.due = t+1
                destination = network.home[data.dst] if network else data.dst//SEATS
                if bridge:
                    bridge.enqueue(data,origin,destination,private,t)
                else:
                    private[destination].append(data)
                stats['custody'] += 1
            for receipt in (proof, second):
                if not receipt:
                    continue
                # Remove the old delivery job before staging the return leg.
                if receipt in private[origin]:
                    private[origin].remove(receipt)
                receipt.returning = True
                receipt.sent = 0
                receipt.due = t+1
                destination = network.home[receipt.src] if network else receipt.src//SEATS
                if bridge:
                    bridge.enqueue(receipt,origin,destination,private,t)
                else:
                    private[destination].append(receipt)
                stats['proof_custody'] += 1
        if network and network.tracker:
            network.tracker.end(t,bridge,private)
    if bridge:
        counts = bridge.finish()
        assert stats['custody']+stats['proof_custody'] == sum(counts[k] for k in
            ('message_arrivals','proof_arrivals','expired','overflow','open'))
        stats.update({'bridge_'+k:v for k,v in counts.items()})
    stats['grant_open'] = sum(grants)
    stats['peak_us'] = max(w.peak+cell['mandatory_us'] for w,cell in zip(ledger,cells))
    assert stats['peak_us'] <= info['cap_us']
    assert stats['proved'] <= stats['proof_custody'] <= stats['requested']
    assert stats['proved'] <= stats['delivered'] <= stats['custody'] <= stats['offered']
    return stats, latency


def uniform_offers(site,t,demand,a,rate):
    for _ in range(dl.arrivals(rate, demand)):
        dest = (site+demand.randrange(1,a.towers)) % a.towers
        if a.neighbour and demand.random() < a.neighbour:
            dest = site+1 if site==0 or (site<a.towers-1 and demand.random()<.5) else site-1
        src = SEATS*site+demand.randrange(SEATS)
        seat = demand.randrange(SEATS)
        dst = SEATS*dest+(0 if demand.random() < a.hot else seat)
        yield Message(t,src,dst,demand.random() < a.receipts)


def regional_layout(mode,cell_s,a):
    info = shape(mode,a.towers,cell_s,a.reserve_ms,a.access_dl)
    info['bridge'] = qk_bridge.layout(a,info)
    info['dwell'] = qk_dwell.envelope(info,a.trunk_sf)
    return info


def simulate(mode, cell_s, rate, a):
    info = regional_layout(mode,cell_s,a)
    base = dict(mode=mode,cell_s=cell_s,rate=rate,settings=vars(a),layout=info)
    if not info['dwell']['fits']:
        return dict(**base,status='dwell_exceeded')
    if info['mandatory_us'] > info['cap_us']:
        return dict(**base,status='page_shortfall')
    if info['bridge'].get('turns') == 0:
        return dict(**base,status='trunk_shortfall')
    counts, delays, peak = Counter(), [], 0
    for i in range(a.trials):
        st, times = run(mode,cell_s,rate,a,a.seed+i,info)
        peak = max(peak,st.pop('peak_us'))
        counts.update(st)
        delays.extend(times)
    n = a.trials*a.hours*a.towers
    def share(x, y):
        return round(100*counts[x]/counts[y],3) if counts[y] else None
    bridge_us = counts['bridge_trunk_us']+counts['bridge_control_us']
    site_tx = [counts[f'site_{i}_tx_us']/1e6/a.hours/a.trials for i in range(a.towers)]
    assert sum(counts[f'site_{i}_tx_us'] for i in range(a.towers)) == bridge_us+counts['cell_us']
    assert sum(counts[f'site_{i}_proved'] for i in range(a.towers)) == counts['proved']
    site_proof = [share(f'site_{i}_proved',f'site_{i}_requested') for i in range(a.towers)]
    return dict(**base,status='ok',counts=dict(counts),tower_hours=n,
                busiest_site_s_h=round(max(site_tx),4),
                site_pct=round(100*(bridge_us+counts['cell_us'])/n/info['cap_us'],3),
                worst_site_proof=min((v for v in site_proof if v is not None),default=None),
                peak_pct=round(100*peak/info['cap_us'],3),
                bridge_s_h=round(bridge_us/1e6/n,4),
                site_s_h=round((bridge_us+counts['cell_us'])/1e6/n,4),
                cell_mean_s=round(counts['cell_us']/1e6/n,4),peak_s=peak/1e6,
                slots_pct=round(100*(counts['message_dl']+counts['return_dl'])/(20*n*info['slots']),3),
                carrier_s_h=20*sum(q.QK)/1e6,
                up_s=round(counts['up_us']/1e6/n,4),
                delivered_h=round(counts['delivered']/n,3),proved_h=round(counts['proved']/n,3),
                delivery=share('delivered','offered'),proof=share('proved','requested'),
                mature_delivery=share('mature_delivered','mature_offered'),
                mature_proof=share('mature_proved','mature_requested'),
                proof_p95_min=3*q.quantile(delays,.95) if delays else None)


def arguments(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['all',*MODES],default='all')
    p.add_argument('--towers',type=int,default=3,help='2..64 sites in a corridor')
    p.add_argument('--backhaul',choices=['mixed','ble','ip'],default='mixed')
    p.add_argument('--ip-every',type=int,default=3,help='spacing of wired hubs, starting at site 0')
    p.add_argument('--ip-offset',type=int,default=0,help='first periodic hub for nearest routing')
    p.add_argument('--ip-sites',type=lambda s:[int(v) for v in s.split(',')],help='mixed mode, e.g. 0,4,7')
    p.add_argument('--access-dl',type=int,choices=range(1,6),default=5,
                   help='dense private downlinks per site per row, remainder to in-band backhaul')
    p.add_argument('--route',choices=['near','spine','nearest'],default='near')
    p.add_argument('--reuse',choices=['conservative','mapped'],default='conservative',
                   help='plan for all potential paths or only the explicit primary and repair links')
    p.add_argument('--routing',choices=['fixed','fast','stable'],default='stable')
    p.add_argument('--fault',action='store_true',help='two one-epoch fades and one 10-epoch primary outage/day')
    p.add_argument('--forward',choices=['pipeline','epoch'],default='pipeline')
    p.add_argument('--trunk-sf',type=int,choices=[7,8,9],default=7)
    p.add_argument('--trunk-loss',type=float,default=.05)
    p.add_argument('--ble-Bps',type=int,default=400,help='local net bytes/s per direction in a reserved 1 s window')
    p.add_argument('--ble-outage',type=float,default=0,help='probability a local BLE link is offline for an epoch')
    p.add_argument('--bridge-depth',type=int,default=128)
    p.add_argument('--ttl',type=int,default=LIFE,help='application lifetime in 180 s epochs')
    p.add_argument('--neighbour',type=float,default=0,help='share sent to immediate neighbours, rest uniform')
    p.add_argument('--cell-budget-s',type=budgets,default=[REFERENCE_S],
                   help='site cell + trunk TX seconds/rolling hour, default 1800 for offline comparison')
    p.add_argument('--rates',type=budgets,default=[40,400])
    p.add_argument('--hours',type=int,default=6)
    p.add_argument('--trials',type=int,default=2)
    p.add_argument('--depth',type=int,default=4)
    p.add_argument('--retry',type=int,choices=[2,3],default=3)
    p.add_argument('--pack-proofs',action='store_true',help='pack two endpoint receipts when no data is ready')
    p.add_argument('--seed',type=int,default=1710)
    p.add_argument('--grants',type=float,default=2)
    p.add_argument('--reserve-ms',type=float,default=0)
    p.add_argument('--hot',type=float,default=0,help='fraction destined for seat zero')
    p.add_argument('--receipts',type=float,default=.1)
    p.add_argument('--ul-loss',type=float,default=.10)
    p.add_argument('--dl-loss',type=float,default=.06)
    p.add_argument('--page-loss',type=float,default=.05)
    p.add_argument('--json',action='store_true')
    a=p.parse_args(argv)
    if min(a.trials,a.hours,a.depth)<1 or not 0<=a.reserve_ms<=1000 or not 0<=a.grants<=10000:
        p.error('invalid time, depth, grants or reserve')
    if not 2<=a.towers<=64 or min(a.ip_every,a.ttl,a.bridge_depth)<1 or a.ble_Bps<0:
        p.error('invalid region, TTL, buffer size or link rate')
    if a.access_dl!=5 and a.mode!='dense':
        p.error('adjusting the access split requires --mode dense')
    if a.ip_offset and (a.ip_sites or a.backhaul!='mixed' or a.route!='nearest' or
                        not 0<=a.ip_offset<min(a.ip_every,a.towers)):
        p.error('use an offset within the first hub interval with mixed nearest routing')
    if a.ip_sites and (a.backhaul!='mixed' or a.ip_sites != sorted(set(a.ip_sites)) or
                       a.ip_sites[0]<0 or a.ip_sites[-1]>=a.towers or
                       (a.route!='nearest' and a.ip_sites[0]!=0)):
        p.error('use increasing mixed IP sites in range, include site 0 unless using nearest')
    if any(not 0<=v<=1 for v in (a.hot,a.receipts,a.dl_loss,a.ul_loss,a.page_loss,
                                  a.trunk_loss,a.ble_outage,a.neighbour)):
        p.error('probabilities must be in [0,1]')
    return a


if __name__ == '__main__':
    a=arguments()
    if not a.json:
        print('mode  cap_s  offered/h  delivered/h  verified/h  delivery%  proof%  proofP95min  site_s/h  bridge_s/h  peak_s  used%  mature_proof%')
    for mode in MODES if a.mode=='all' else [a.mode]:
        for b in a.cell_budget_s:
            for rate in a.rates:
                r=simulate(mode,b,rate,a)
                if a.json:
                    print(json.dumps(r,separators=(',',':')))
                else:
                    print(mode,b,rate,*([r[k] for k in ('delivered_h','proved_h','delivery','proof',
                          'proof_p95_min','site_s_h','bridge_s_h','peak_s','site_pct',
                          'mature_proof')] if r['status']=='ok' else [r['status']]))
