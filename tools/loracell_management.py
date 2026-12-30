#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Passive accounting for the LoraCell active study. All four simulated hours."""
import argparse
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch
import loracell_active as a
from loracell_active import b, fb, lc, pipe, t, tr, S


class Meter(a.Trial):
    def start_experiment(self,run):
        super().start_experiment(run)
        self.ledger=[Counter() for _ in self.cells]
        self.in_return=False
        return self

    def prepare(self,beat):
        super().prepare(beat)
        if self.tick%6==0:
            for i,ctl in enumerate(self.controls):
                if ctl.last==self.tick:
                    self.ledger[i]['switches']+=1
                    self.ledger[i]['warmup']+=self.tick*a.B<a.START

    def preview(self,r,j,start,width):
        # Record network totals on one ledger per class, for all-site reporting only.
        before=self.air_extra.copy()
        super().preview(r,j,start,width)
        if self.sites[r]:
            c=self.ledger[self.sites[r][0]]
            for k in ('new_ul','new_ul_collision','new_ul_hit'):
                c[k+str(j)]+=self.air_extra[k]-before[k]

    def tx(self,i,us,key):
        before=self.air[i]
        if key=='grant':
            winners=self.winners[i]
        super().tx(i,us,key)
        charged=self.air[i]-before
        c=self.ledger[i]
        if key=='grant':
            key='compact' if self.tick%6 else 'full'
            if key=='compact':
                c['short_history']+=self.depth[i]<4
                c['no_history']+=not self.depth[i]
                sf=self.frame['grant_sf'][self.cells[i]['role']]
                c['compact_minus8']+=charged-tr.rf(sf,self.sizes[i]-8)
                if self.cells[i]['role']=='SR' and len(self.talkers[i])<=32:
                    # Trial only. Current identities and all four prior lists
                    # must fit within this very packet's actual byte count.
                    c['eligible']+=1
                    c['original_trim']+=self.depth[i]<4
                    need=111+(5*(winners+sum(self.hist[i]))+7)//8
                    for extra in (0,2):
                        c['dense_trim'+str(extra)]+=self.depth[i]<4 and need+extra>self.sizes[i]
                    assert need<=self.sizes[i] or self.depth[i]<4
        elif key=='mgmt':
            key='map' if charged==fb.MAP else 'mini_ack' if charged==lc.frame.ACK else 'other'
        if key!='relay':
            c[key]+=charged

    def trunk(self,role,start,width):
        if role[0]!='return':
            return super().trunk(role,start,width)
        for i in self.sites[role[1]]:
            self.ledger[i]['return_reserved']+=width
        self.in_return=True
        try:
            return super().trunk(role,start,width)
        finally:
            self.in_return=False

    def record(self,u,lane,before,collision):
        super().record(u,lane,before,collision)
        us=self.stats['client_us']-before
        c=self.ledger[self.home[u]]
        c['clients']+=us
        if self.in_return:
            c['return_used']+=us+30000
            c['return_rf']+=us

    def receive_down(self,d,pri,now,*args):
        c=self.ledger[d.site]
        c['down_objects']+=1
        c['receipt_objects']+=d.post in self.originals
        super().receive_down(d,pri,now,*args)


class Router(pipe.Router):
    def send(self,i,radio,up,now,width,sf,ends=None):
        src,board=ends[0]
        c=self.m.ledger[src]
        stage='core' if self.edges[i][0] in self.hubs else 'feeder'
        queue,rev=(self.up[i],self.down[i]) if up else (self.down[i],self.up[i])
        ready=rev.custody.report(now-40000 if board else now)
        category='ack' if ready else 'repeat' if queue.reports else 'heartbeat'
        key='up_us' if up else 'hub_us'
        before=self.c[key]
        retries=self.c['retry']
        super().send(i,radio,up,now,width,sf,ends)
        air=self.c[key]-before
        c['turns']+=1
        if not air:
            return
        c['used']+=1
        c[stage]+=air
        if air==tr.rf(sf,52):
            # A nonempty parcel is at least 76 bytes. Verify the PHY separates it.
            assert tr.rf(sf,76)>air
            c[category]+=air
            c[stage+'_status']+=air
            c['status_minus8']+=air-tr.rf(sf,44)
            c['status_minus20']+=air-tr.rf(sf,32)
            c['status_minus28']+=air-tr.rf(sf,24)
        else:
            batch=queue.observed
            assert batch and air==tr.rf(sf,batch.size)
            c['payload']+=air
            c['retransmit']+=air*(self.c['retry']-retries)
            c['payload_minus8']+=air-tr.rf(sf,batch.size-8)
            c['payload_minus20']+=air-tr.rf(sf,batch.size-20)
            c['payload_minus28']+=air-tr.rf(sf,batch.size-28)
            c['one_object']+=len(batch.items)==1
            c['batches']+=1
            c['objects']+=len(batch.items)
            c['object_bytes']+=batch.size-52
            c['receipt_items']+=sum(item[1]==tr.RECEIPT for item in batch.items)


def measure(args):
    run,seed,cache=args
    original=t.pr.Queue.next_packet
    def observe(q,*args):
        q.observed=original(q,*args)
        return q.observed
    with t.model(run.case()),patch.object(lc,'timetable',lambda _,shapes,tick:pipe.schedule(run.sync(),shapes,tick)), \
         patch.object(a,'Trial',Meter),patch.object(pipe,'Router',Router), \
         patch.object(t.pr.Queue,'next_packet',observe),patch.object(lc.frame.packed,'grant_size',a.grant):
        m=a.build(run,seed)
        m.run().summary()
    lc.audit(m)
    if cache:
        ref=a.job((run,seed,cache))
        result=dict(ref,c=a.score(m))
        assert a.aggregate(run,[ref])==a.aggregate(run,[result])
    c=sum(m.ledger,Counter())
    assert c['clients']==m.stats['client_us'] and c['down']==m.stats['down_us']
    assert c['compact']+c['full']==m.stats['grant_us'] and c['map']==m.diag['map_us']
    assert c['other']+c['map']+c['mini_ack']==m.stats['mgmt_us']
    assert c['page']==m.stats['page_us']
    assert c['ack']+c['repeat']+c['heartbeat']+c['payload']==m.stats['relay_us']==c['feeder']+c['core']
    assert c['used']==m.router.c['rf_tx']
    assert c['return_used']<=c['return_reserved']
    return m.ledger


PANEL=(('field','split'),('sensors','split'),('busy','split'),('event','town'),
       ('event','reserved'),('swing-LR','town'),('scaled-MR','town'),('scaled-LR','town'))


def cases():
    return [a.Run('busy2',w,p) for w,p in PANEL]


CONTROL='full compact page mini_ack map other'.split()
STATUS='ack repeat heartbeat'.split()
TIMES=CONTROL+STATUS+' payload clients down return_reserved return_used return_rf core feeder core_status feeder_status retransmit compact_minus8 payload_minus8 status_minus8 payload_minus20 status_minus20 payload_minus28 status_minus28'.split()


def summarize(run,ledgers,seeds):
    for label,sites in [('all',range(24)),('hubs',range(4)),('towns',range(4,8)),('quiet',range(8,24))]:
        c=Counter()
        for ledger in ledgers:
            for i in sites:
                c.update(ledger[i])
        hours=4*len(seeds)
        ctrl=sum(c[k] for k in CONTROL)
        status=sum(c[k] for k in STATUS)
        total=ctrl+c['down']+c['payload']+status
        assert c['core_status']+c['feeder_status']==status
        def rate(value):
            return round(value/(S*hours),4)
        out=dict(**vars(run),seeds=' '.join(map(str,seeds)),scope=label,sites=len(sites),hours=hours,
                 tower_s_h=rate(total),access_ctrl_s_h=rate(ctrl),status_s_h=rate(status),
                 management_pct_tower=b.pct(ctrl+status,total),
                 management_pct_network=b.pct(ctrl+status,total+c['clients']),
                 qk_separate_s_h=rate(sum(b.q.QK)*20*hours*len(sites)),
                 active_turn_pct=b.pct(c['used'],c['turns']),
                 return_used_pct=b.pct(c['return_used'],c['return_reserved']),
                 short_history_pct=b.pct(c['short_history'],len(sites)*hours*300),
                 candidate_grants=c['eligible'],candidate_trim=c['original_trim'],
                 residual_trim=c['dense_trim0'],residual_trim_plus2=c['dense_trim2'],
                 no_history_pct=b.pct(c['no_history'],len(sites)*hours*300),
                 one_object_pct=b.pct(c['one_object'],c['batches']),
                 object_fill_pct=b.pct(c['object_bytes'],164*c['batches']),
                 receipt_share_pct=b.pct(c['receipt_items'],c['objects']),
                 down_receipts_pct=b.pct(c['receipt_objects'],c['down_objects']))
        for k in TIMES:
            out[k+'_s_h']=rate(c[k])
        out.update(changes_4h_total=c['switches'],warmup_changes_total=c['warmup'])
        for j in ('0','1'):
            for k in ('new_ul','new_ul_collision','new_ul_hit'):
                out[k+j+'_h']=round(c[k+j]/hours,3) if label=='all' else None
        out['license']='CC BY 4.0, Jonathan Yantis'
        yield out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seeds',type=int,nargs='+',default=lc.SEEDS)
    p.add_argument('--check-cache',type=Path,help='verify against the same active study')
    args=p.parse_args()
    if not __debug__ or args.workers<1 or len(set(args.seeds))!=len(args.seeds):
        p.error('use assertions, distinct seeds and positive worker count')
    jobs=[(run,seed,args.check_cache) for run in cases() for seed in args.seeds]
    def rows(results):
        for run in cases():
            yield from summarize(run,[next(results) for _ in args.seeds],args.seeds)
    if args.workers==1:
        t.sp.sb.idle.write(rows(map(measure,jobs)))
    else:
        with Pool(args.workers,maxtasksperchild=8) as pool:
            t.sp.sb.idle.write(rows(pool.imap(measure,jobs,chunksize=1)))


if __name__=='__main__':
    main()
