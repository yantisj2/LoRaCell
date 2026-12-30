# Copyright (c) 2026 Jonathan Yantis. MIT. Data CC BY 4.0.
"""Paired proof delivery study. Always uses repair-only sharing and compiled R2."""
import sys,csv,tempfile,argparse,inspect,textwrap
from collections import Counter
from pathlib import Path
from multiprocessing import Pool
from unittest.mock import patch
import study,experiment
from study import m,r2,op,B,S,H,rf,t
here=Path(__file__).resolve().parent
saved={}
reference=r2.ROOT/'artifacts/local/airtime-routing/runs.csv'
if reference.exists():
    with reference.open() as f:
        saved={(int(r['share']),int(r['seed'])):r for r in csv.DictReader(f) if r['variant']=='guard'}
origin=study.observe
parent=experiment.setup
cut=op.r.OUT
end=cut+900*S
fields='''down_us grant_us client_us probes reopened rx_us
proof_frames proof_count proof_us compact_count bundled_frames bundled_count gross_saved_us
bonus_frames bonus_tx_us bonus_count bonus_new bonus_new_cut bonus_mixed slot_empty
hub_credit_us charged_us skipped_repeats trigger cap_peak
extra_pages expired_cache
sent_ack_dl sent_ul sent_down sent_ack_ul sent_path sent_ack_path sent_delivered
closed180_n closed180_ok
cut_event_n cut_event_ok cut_region60
cut_bad_hub cut_bad_town cut_bad_home cut_bad_weak cut_bad_zero cut_bad_one cut_bad_multi
bad_reopened bad_nogrant bad_estimate bad_turns late_receipts
priority_dm_n priority_dm_proof'''.split()

def measure(a,name,seed):
    v=origin(a,name,seed)
    c=a.instrument
    for k in ('down_us','grant_us','client_us'): c[k]=a.stats[k]
    c['probes']=a.opportunity['probes']
    c['reopened']=a.opportunity['reopened']
    c['rx_us']=a.meter['rx']
    for p in a.urgent_posts:
        if m.START<=p.born<m.END:
            ack=a.receipts.get(p)
            c['priority_dm_n']+=1
            c['priority_dm_proof']+=bool(ack and a.done.get(ack.serial,p.expires)<p.expires)
    for p in a.old_group:
        if cut<=p.born<end:
            c['cut_event_n']+=sum(len(us) for us in p.targets.values())
    for g in a.groups:
        born=g[0].born
        if not m.START<=born<m.END:continue
        close=born+H
        for p in g:
            if p not in a.generated or p.born>=close:continue
            ack=a.receipts.get(p)
            proof=a.done.get(ack.serial,close) if ack else close
            delivered=a.done.get(p.serial,close)
            if cut<=p.born<end:
                c['sent_delivered']+=delivered<close
                if p.born+180*S<=end:
                    c['closed180_n']+=1
                    c['closed180_ok']+=proof<close and proof-p.born<=180*S
                if proof>=close:
                    miss='ul' if a.ups.get(p,close)>=close else 'path' if getattr(p,'at_cell',close)>=close else 'down' if delivered>=close else 'ack_ul' if a.ups.get(ack,close)>=close else 'ack_path' if getattr(ack,'at_cell',close)>=close else 'ack_dl'
                    c['sent_'+miss]+=1
            if not cut<=born<end:continue
            if proof<close:
                c['late_receipts']+=proof-p.born>180*S
            elif ack and getattr(ack,'at_cell',close)<close:
                i=a.home[p.sender]
                c['cut_bad_hub' if i<4 else 'cut_bad_town' if i<8 else 'cut_bad_home']+=1
                c['cut_bad_weak']+=a.radio.tier[p.sender]=='weak'
                attempts=getattr(ack,'sent_proofs',0)
                c['bad_estimate']+=a.radio.estimate[p.sender]<6
                c['cut_bad_zero' if not attempts else 'cut_bad_one' if attempts==1 else 'cut_bad_multi']+=1
                c['bad_turns']+=attempts
                c['bad_reopened']+=getattr(ack,'asked_again',False)
                c['bad_nogrant']+=getattr(ack,'valid_listens',0)==0
    assert sum(c['sent_'+k] for k in ('ul','path','down','ack_ul','ack_path','ack_dl'))==v['sent_n']-v['sent_proof']
    assert c['cut_bad_hub']+c['cut_bad_town']+c['cut_bad_home']==v['fail_ack_dl']
    v.update({k:c[k] for k in ('group_tries','group_success')})
    return dict(v,**{k:c[k] for k in fields})

def group_retry():
    # Use the existing 64-byte weak-uplink turn and contention rules intact.
    # This is restricted to an original user post, never subscriber feedback.
    original=m.base.Trial.trunk
    src=textwrap.dedent(inspect.getsource(original))
    old='p.topic not in lc.sb.PRIVATE'
    assert src.count(old)==1
    src=src.replace(old,"(p.topic not in lc.sb.PRIVATE and p.topic not in ('regional','event'))")
    old="self.extra['tail_attempts']+=1"
    assert src.count(old)==1
    src=src.replace(old,old+"""
            if self.source[u][0].topic in ('regional','event'):
                self.instrument['group_tries']+=1""")
    old="self.extra['tail_success']+=1"
    assert src.count(old)==1
    src=src.replace(old,old+"""
                if self.source[u][0].topic in ('regional','event'):
                    self.instrument['group_success']+=1""")
    lines=src.splitlines()
    for j,line in enumerate(lines):
        if 'if self.source[u][0].topic' in line:
            indent=' '*(len(lines[j-1])-len(lines[j-1].lstrip()))
            lines[j]=indent+line.lstrip()
            lines[j+1]=indent+'    '+lines[j+1].lstrip()
    fn={}
    exec('\n'.join(lines),original.__globals__,fn)
    return fn['trunk']

def wrap(policy):
    def setup(*args):
        base,router,repair=parent(*args)
        class Monitor(base):
            def install(self):
                self.instrument=Counter()
                super().install()
            def receive_down(self,d,pri,now,center,sf,bad,outcomes):
                p=d.post
                watch=self.kind.get(self.originals.get(p))==m.NATIVE
                group=cut<=p.born<end and now-p.born<=60*S and (p in self.old_group or p in self.resident_groups)
                if group:before=len(p.heard)
                if watch:
                    p.sent_proofs=getattr(p,'sent_proofs',0)+1
                    if getattr(d,'reopened',False):p.asked_again=True
                    self.instrument['proof_count']+=1
                super().receive_down(d,pri,now,center,sf,bad,outcomes)
                if group:self.instrument['cut_event_ok' if p in self.old_group else 'cut_region60']+=len(p.heard)-before
                if watch and m.destination(p) in outcomes:p.valid_listens=getattr(p,'valid_listens',0)+1
        if policy=='guard':return Monitor,router,repair
        import access
        class Credit(router):
            def turn(self,role,now,width):
                if getattr(self,'period',-1)!=now//B:
                    for i in t.HUBS:
                        spill=max(0,getattr(self,'bank',Counter())[i]+getattr(self,'pending_credit',Counter())[i]-4*S)
                        self.m.grant_credit(i,spill)
                return super().turn(role,now,width)
        if policy=='protect':
            class Sharing(Monitor):
                group_rescue_turn=group_retry()
                def trunk(self,role,start,width):
                    if len(role)==4 and role[2]=='retry':
                        return self.group_rescue_turn(role,start,width)
                    return super().trunk(role,start,width)
            return access.variant(Sharing,'lean'),Credit,repair
        return access.variant(Monitor,policy),Credit,repair
    return setup
def run(job):
    policy,seed,share,lib=job
    with patch.object(experiment,'setup',wrap(policy)),patch.object(study,'observe',measure):
        row=study.run(('guard',seed,share,lib))
    row['variant']=policy
    ref=saved.get((share,seed))
    if ref:
        checks=ref if policy=='guard' else 'all_n region_n opened_n full_trace resident_trace samples alarms listeners event_n'.split()
        diffs=[(k,ref[k],row[k]) for k in checks if ref[k] and str(row[k])!=ref[k]]
        assert not diffs,diffs
    return row
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('names',nargs='+')
    cli.add_argument('--shares',type=int,nargs='+',default=[100])
    cli.add_argument('--start',type=int,default=0)
    cli.add_argument('--stop',type=int,default=16)
    cli.add_argument('--jobs',type=int,default=9)
    args=cli.parse_args()
    assert __debug__ and args.jobs>0 and 0<=args.start<args.stop
    with tempfile.TemporaryDirectory() as tmp:
        lib=r2.build(tmp)
        seeds=list(r2.SEEDS)+[61441+13*j for j in range(48)]
        jobs=[(name,seed,share,lib) for share in args.shares for seed in seeds[args.start:args.stop] for name in args.names]
        w=None
        with Pool(args.jobs,maxtasksperchild=5) as pool:
            for row in pool.imap(run,jobs):
                if w is None:
                    w=csv.DictWriter(sys.stdout,fieldnames=list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row);sys.stdout.flush()
