# Copyright (c) 2026 Jonathan Yantis. MIT. Original results CC BY 4.0.
"""Offline 24-site shared protection study with the compiled R2 controller."""
import argparse, csv, sys, tempfile
from pathlib import Path
from multiprocessing import Pool
from unittest.mock import patch
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent/'paired'))
import loracell_transition as m
from loracell_transition import op,r2,B,S,H,t
from loracell_idle import rf
assert Path(t.tr.__file__).resolve().parent==Path(__file__).resolve().parent/'paired'
controls={}
archive=r2.ROOT/'artifacts/local/mpls-review/paired.csv'
if archive.is_file():
    with archive.open() as f:
        controls={(r['variant'],int(r['seed']),int(r['share'])):r for r in csv.DictReader(f)}
original=m.measure
def observe(a,name,seed):
    v=original(a,name,seed)
    cut=op.r.OUT
    end=cut+a.scenario.duration*60*S
    assert a.scenario.broken(0,3,cut) and not a.scenario.broken(0,3,end)
    c=Counter()
    for g in a.groups:
        born=g[0].born
        if not m.START<=born<m.END:continue
        close=born+H
        for p in g:
            u,w=p.sender,m.destination(p)
            x,y=a.anchor[u],a.anchor[w]
            ack=a.receipts.get(p)
            proof=a.done.get(ack.serial,close) if ack else close
            delivered=a.done.get(p.serial,close) if p in a.generated and p.born<close else close
            fast=delivered<close and delivered-p.born<=B
            tags=['all']
            if a.home[u]!=a.home[w]:tags.append('remote')
            if x!=y:
                if not fast:
                    if p not in a.generated or p.born>=close:c['blocked10']+=1
                    elif a.ups.get(p,close)>p.born+B:c['late_ul']+=1
                    elif getattr(p,'at_cell',close)>p.born+B:c['late_path']+=1
                    else:c['late_dl']+=1
                tags.extend(['region','diag' if abs(x-y)==2 else 'adj'])
                if {x,y}=={0,3}:tags.append('span')
            if cut<=born<end:
                tags.append('opened')
                if x!=y:tags.append('out_region')
                if {x,y}=={0,3}:tags.append('out_span')
            if p in a.generated and cut<=p.born<end and p.born<close:
                tags.append('sent')
                if x!=y:tags.append('sent_region')
            for tag in tags:
                c[tag+'_n']+=1
                c[tag+'_10']+=fast
                c[tag+'_60']+=delivered<close and delivered-p.born<=60*S
                c[tag+'_proof']+=proof<close
                c[tag+'_live']+=proof<min(close,end)
                c[tag+'_180']+=proof<close and proof-p.born<=180*S
            if cut<=born<end and proof>=close:
                miss='blocked' if p not in a.generated or p.born>=close else 'ul' if a.ups.get(p,close)>=close else 'path' if getattr(p,'at_cell',close)>=close else 'down' if delivered>=close else 'ack_ul' if a.ups.get(ack,close)>=close else 'ack_path' if getattr(ack,'at_cell',close)>=close else 'ack_dl'
                c['fail_'+miss]+=1
    for u,at in a.issued:
        if cut<=at<end:
            c['cut_samples']+=1
            c['cut_landed']+=(u,at) in a.landed
    for p,users in a.resident_groups.items():
        if cut<=p.born<end:
            c['cut_listeners']+=len(users)
            c['cut_heard']+=len(p.heard & users)
    v.update({k:c[k] for k in 'cut_samples cut_landed cut_listeners cut_heard fail_blocked fail_ul fail_path fail_down fail_ack_ul fail_ack_path fail_ack_dl'.split()})
    v['site_peak_us']=a.peak
    assert sum(val for k,val in c.items() if k.startswith('fail_'))==c['opened_n']-c['opened_proof']
    assert c['all_n']==v['native_offered'] and c['all_10']==v['native_fast'], (c['all_n'],v['native_offered'],c['all_10'],v['native_fast'],v['resident_10'])
    assert c['opened_n']==v['cut_planned'] and c['opened_proof']==v['cut_verified']
    v.update({tag+'_'+k:c[tag+'_'+k] for tag in 'all remote region diag adj span opened out_region out_span sent sent_region'.split() for k in 'n 10 60 proof live 180'.split()})
    v.update({k:c[k] for k in 'blocked10 late_ul late_path late_dl'.split()})
    v['event_ok']=v['old_heard']+v['native_heard']
    v['event_n']=v['old_listeners']+v['native_listeners']
    v['peak_board_4h_us']=max(a.air_by_board.values())
    for k in 'echo_cost_us echo_saved echo_tx'.split(): v[k]=a.router.c[k]
    assert v['echo_cost_us']==0
    return v

class Ledger(m.Controller):
    def send(self,i,radio,up,now,width,sf,ends=None):
        before=self.c['rf_tx']
        super().send(i,radio,up,now,width,sf,ends)
        if before==self.c['rf_tx']:return
        b=(self.up if up else self.down)[i].packet
        k='ring' if sf==9 else 'hub' if ends[0][0] in t.HUBS else 'spoke'
        log[k+'_us']+=rf(sf,b.size if b else 24)
        if not b:log[k+'_ctrl']+=rf(sf,24)

def run(job):
    global log
    name,seed,share,path=job
    log=Counter()
    t.tr.echo_enabled=name!='base'
    ctx=m.Region
    router=Ledger
    repair=op.base_repair
    if name not in ('base','echo'):
        import experiment
        ctx,router,repair=experiment.setup(name,Ledger,log)
    with patch.object(m,'Region',ctx),patch.object(m,'Controller',router),patch.object(m,'measure',observe),patch.object(op,'base_repair',repair):
        v=m.run((seed,'plus',share,'shared' if share==100 else 'phased',path))
    ref=controls.get((name,seed,share))
    if ref:
        diff=[(k,str(v[k]),ref[k]) for k in v.keys()&ref.keys() if str(v[k])!=ref[k]]
        assert not diff,diff
    assert sum(log[k+'_us'] for k in ('ring','hub','spoke'))==v['backhaul_us'],(log,v['backhaul_us'])
    keys='ring_us ring_ctrl hub_us hub_ctrl spoke_us spoke_ctrl opportunities changed added_tx add_us earned_us reserve_us add_out_us add_retry add_data add_receipt add_other'.split()
    return dict(variant=name,**v,**{k:log[k] for k in keys})
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--shares',type=int,nargs='+',default=[100,75,50])
    cli.add_argument('--start',type=int,default=0)
    cli.add_argument('--stop',type=int,default=8)
    cli.add_argument('--jobs',type=int,default=9)
    args=cli.parse_args()
    assert __debug__ and args.jobs>0 and 0<=args.start<args.stop<=len(r2.SEEDS)
    assert set(args.shares)<={50,75,100}
    with tempfile.TemporaryDirectory() as tmp:
        lib=r2.build(tmp)
        jobs=[(name,seed,share,lib) for share in args.shares for seed in r2.SEEDS[args.start:args.stop] for name in args.names]
        w=None
        with Pool(args.jobs,maxtasksperchild=5) as pool:
            for row in pool.imap(run,jobs):
                if w is None:
                    w=csv.DictWriter(sys.stdout,fieldnames=list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row);sys.stdout.flush()
