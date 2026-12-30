# Copyright (c) 2026 Jonathan Yantis. MIT. Derived CSV data CC BY 4.0.
"""Instrument the 24-site lean receipt study. Run through replay_join.py."""
import argparse,csv,tempfile,sys
from math import ceil
from collections import Counter
from random import Random
from multiprocessing import Pool
from unittest.mock import patch
import study,bench
from study import t,m,op,B,H,S,rf,r2
from admission import Scheduler,renewal,WIDTH
import qk_cell,restore
CUT=op.r.OUT//B
END=CUT+90
PANELS={
    'safe_rolling':(tuple(range(8)),500,'burst'),
    'safe_booked':((),500,'invited'),
    'safe_hub':((0,),0,'burst'),
    'safe_town':((4,),0,'burst'),
    'safe_pair':((0,4),500,'burst'),
    'safe_eight':(tuple(range(8)),500,'burst'),
    'safe_storm':((),500,'roster'),
    'safe_invite':((),500,'invited'),
    'recover':((0,),0,'burst'),
    'recover_town':((4,),0,'burst'),
    'recover_pair':((0,4),500,'burst'),
    'recover_eight':(tuple(range(8)),500,'burst'),
    'invited':((),500,'invited'),
    'base':((),0,'roster'),
    'daily':((),24,'roster'),
    'wave':((),0,'roster'),
    'storm50':((),50,'roster'),
    'storm200':((),200,'roster'),
    'storm500':((),500,'roster'),
    'rush':((),500,'random'),
    'town500':((),500,'roster'),
    'town':((4,),0,'short'),
    'black':((0,),0,'ideal'),
    'queue':((0,),0,'random'),
    'gate':((0,),0,'gate'),
    'roster':((0,),0,'roster'),
    'short':((0,),0,'short'),
    'combined':((0,4),500,'short'),
    'region':(tuple(range(8)),500,'short'),
}
origin=bench.measure
prev=bench.wrap
class Admission:
    def __init__(self,a,arm):
        self.a=a
        self.dark,n,self.mode=PANELS[arm]
        self.arm=arm
        self.safe=arm.startswith('safe')
        self.reopen=[CUT+3+(10*i if arm=='safe_rolling' else 0) for i in range(24)]
        self.s=Scheduler(self,self.mode,a.a.seed,rf)
        self.restore=restore.Restore(self)
        self.rng=Random(185002+a.a.seed)
        self.cache={}
        self.unblock=[]
        self.away=set()
        self.bootjobs=set()
        self.barred=set(self.dark)
        self.stream=Random(a.a.seed+337493)
        assert a.radio.steps and not a.schedule.joint and not a.sites.get('LR')
        assert a.guard==30000 and a.period==6
        if arm=='base':return
        for i,users in enumerate(a.talkers):
            # The restart sweep is a durable roster, alarm devices first.
            row=sorted(users,key=lambda u:(u not in a.authorized[i],u))
            for u in row:
                if i in self.dark and self.mode!='ideal':
                    self.s.add(i,u,'boot',self.reopen[i])
                    self.bootjobs.add(u)
                if arm=='wave':
                    self.s.add(i,u,'renew',CUT)
                else:
                    due=a.first+self.stream.randrange(renewal(self.stream))
                    if due<a.stop-36 and (i not in self.dark or due<CUT-36):
                        self.s.add(i,u,'renew',due)
        for j in range(n):
            i=j if arm=='daily' else 4 if arm=='town500' else 4+j%4
            at=self.stream.randrange(m.START//B,m.END//B) if arm=='daily' else CUT
            if i in self.dark:at=max(at,self.reopen[i])
            u=self.stream.choice(sorted(a.talkers[i]))
            self.s.add(i,u,'new',at)
    def burst(self,i):
        return self.mode=='burst' and i in self.dark and self.reopen[i]<=self.a.tick<self.reopen[i]+restore.LENGTH
    def up(self,i):
        return i not in self.dark or not self.reopen[i]-3<=self.a.tick<self.reopen[i]
    def partition(self,i,tick):
        return self.safe and i in self.barred and tick>=self.reopen[i]
    def allowed(self,i,tick,kind):
        if self.partition(i,tick):
            # Keep resident retries disjoint even when a weak client
            # wakes very late. One in four turns from minute six onward.
            age=tick-self.reopen[i]
            return (kind!='new')==(age<36 or age%4==0)
        if kind!='new' or i not in self.barred:return True
        # After a restart, returning residents have exclusive retry access
        # for three minutes then alternate beats through minute fifteen.
        age=tick-self.reopen[i]
        return age>=90 or (age>=18 and age%2==1)
    def margin(self,u):
        return self.a.radio.estimate[u]
    def charge(self,i,us):
        self.accounting=True
        try:self.a.tx(i,us,'mgmt')
        finally:self.accounting=False
    def path(self,x):
        # Independent enrollment receivers use the same current distribution
        # of slow path losses as residents at the access site. Read-only clone
        # of each shadow stream, never advance the application draw sequence.
        a=self.a
        r=a.radio
        u=x.u
        if u in self.cache:return self.cache[u]
        shadow=r.shadow[u]
        if r.last[u]!=a.tick:
            prev=max(r.last[u],a.first)
            draw=self.copy
            draw.setstate(r.steps[u].getstate())
            for _ in range(a.tick-prev):
                shadow=r.decay*shadow+draw.gauss(0,r.innovation)
        self.cache[u]=r.power[u]+shadow
        return self.cache[u]
    def decode(self,x,sf,up):
        loss=self.a.a.access_loss if up else self.a.a.dl_loss
        return self.rng.random()>=loss and self.pass_rf(x,sf,up)
    def pass_rf(self,x,sf,up):
        return (self.path(x)+self.rng.gauss(0,4)-12*(self.rng.randrange(32)==0)
                -3*up>=qk_cell.THRESH[sf])
    def page(self,x):
        if x.seq not in self.seen:
            a=self.a
            self.seen[x.seq]=(x.u not in a.forced and self.rng.random()>=a.a.control_loss
                and any(self.pass_rf(x,8 if (a.tick-d)%9==0 else 7,False)
                        for d in range(3)) and self.pass_rf(x,9,False))
        return self.seen[x.seq]
    def exchange(self,x,when,back):
        step=x.step+int(back)
        route=(x.site,t.PARENT[x.site])
        if back:route=route[::-1]
        for j in range(ceil(x.size[step]/48)):
            n=op.Notice('join',(x.seq,x.attempts,step,j),'home',x.site)
            self.a.router.control(when,n,route,ttl=70*S)
    def finish(self,x):
        if x.kind=='boot':self.unblock.append(x.u)
    def before(self):
        a=self.a
        for i in self.dark:
            if a.tick==self.reopen[i]-3:
                self.away.update(a.talkers[i])
                a.offline.update(a.talkers[i])
            if a.tick==self.reopen[i] and self.mode=='ideal':
                self.unblock.extend(a.talkers[i])
        pending=[]
        for u in self.unblock:
            if self.burst(a.home[u]):
                pending.append(u)
            else:
                self.away.remove(u)
                a.offline.remove(u)
        self.unblock=pending
    def after(self):
        a=self.a
        assert a.frame['grant_budget_us']['LR']>=WIDTH and a.frame['start_us']>=460000+270000+sum(a.frame['grant_budget_us'].values())
        self.cache.clear()
        self.seen={}
        if not hasattr(self,'copy'):self.copy=Random(0)
        self.s.begin(a.tick)
        # Even late alarm-map permission cannot supersede invalid admission.
        a.forced.update(self.away)

def wrapper(arm):
    def build(*args):
        Base,Router,repair=prev('lean')(*args)
        class Region(Base):
            def install(self):
                super().install()
                self.join=Admission(self,arm)
            def notice(self,n,site,now):
                if n.category=='join':
                    assert site==(n.origin if n.key[2]%2 else t.PARENT[n.origin])
                    return self.join.s.delivered(n.key,now)
                return super().notice(n,site,now)
            def prepare(self,beat):
                self.join.before()
                super().prepare(beat)
                self.join.after()
            def authorized_retry(self,u,i):
                return u not in self.offline and super().authorized_retry(u,i)
            def send_down(self,i,*args,**kw):
                if self.join.up(i) and not self.join.burst(i):
                    return super().send_down(i,*args,**kw)
            def down_ready(self,d,now):
                # Hold addressed packets until a valid proof is processed.
                if self.join.mode=='burst' and d.site in self.join.dark and now>=(self.join.reopen[d.site]-3)*B and d.post.topic in op.lc.sb.PRIVATE:
                    u=m.destination(d.post)
                    if self.join.safe:
                        if u in self.join.bootjobs and u not in self.join.s.offered:return False
                    elif u in self.join.bootjobs and not any(x.u==u and x.seq in self.join.s.committed for x in self.join.restore.roster[d.site]):
                        return False
                return super().down_ready(d,now)
            def ul_ok(self,u,sf):
                assert u not in self.offline
                return super().ul_ok(u,sf)
            def accept_posts(self,u,*args):
                assert u not in self.offline
                return super().accept_posts(u,*args)
            def listen_peer(self,p,i,*args):
                if i not in self.partner or self.join.up(self.partner[i]):
                    return super().listen_peer(p,i,*args)
            def tx(self,i,us,key):
                # Allow the parent to roll histories and counts. A silent
                # access site transmits no control, no grants and no data.
                if self.join.burst(i) and key=='mgmt' and not getattr(self.join,'accounting',False):
                    return
                if self.join.up(i):return super().tx(i,us,key)
                assert key not in ('relay','down')
                old=self.air[i]
                super().tx(i,us,key)
                cost=self.air[i]-old
                self.air[i]=old
                self.air_by_board[i,0]-=cost
                self.stats[key+'_us']-=cost
                if key=='grant':self.grant_cost[self.period]-=cost
                self.audit_access[self.cells[i]['role']][key]-=cost
        class Link(Router):
            def send(self,i,radio,up,now,width,sf,ends=None):
                if all(self.m.join.up(site) for site,b in ends):
                    return super().send(i,radio,up,now,width,sf,ends)
                self.c['unavailable_turns']+=1
        return Region,Link,repair
    return build

def measure(a,name,seed):
    row=origin(a,name,seed)
    j=a.join
    c=j.s.count
    for k in ('join_records','join_hops','join_us','unavailable_turns'):
        c[k]=a.router.c[k]
    assert a.offline==j.away and sum(a.air_by_board.values())==row['tower_us']
    for g in a.groups:
        if not CUT*B<=g[0].born<END*B:continue
        deadline=g[0].born+H
        sites={a.home[p.sender] for p in g}
        for tag,hit in [('hub',0 in sites),('town',4 in sites),('outside',sites.isdisjoint((0,4)))]:
            if not hit:continue
            for p in g:
                ack=a.receipts.get(p)
                when=a.done.get(ack.serial,deadline) if ack else deadline
                c[tag+'_n']+=1
                c[tag+'_ok']+=when<deadline
                c[tag+'_180']+=when<deadline and when-p.born<=180*S
    for u,at in a.issued:
        if CUT*B<=at<END*B:
            for tag,i in [('hub',0),('town',4)]:
                if a.home[u]==i:
                    c[tag+'_samples']+=1
                    c[tag+'_landed']+=(u,at) in a.landed
    for p,users in a.resident_groups.items():
        if CUT*B<=p.born<END*B:
            for tag,i in [('hub',0),('town',4)]:
                if a.home[p.sender]==i or i in p.targets:
                    subset={u for u in users if a.home[p.sender]==i or a.home[u]==i}
                    c[tag+'_listeners']+=len(subset)
                    c[tag+'_heard']+=len(subset & p.heard)
    for p in a.alarms:
        if CUT*B<=p.born<END*B:
            for tag,i in [('hub',0),('town',4)]:
                if a.home[p.sender]==i:
                    c[tag+'_alarms']+=1
                    c[tag+'_safe']+=a.alarm_done.get(p,p.expires)<p.expires
    for kind in ('boot','new','renew'):
        jobs=[x for x in j.s.jobs if x.kind==kind]
        delay=sorted((x.done-(x.start-3 if kind=='boot' else CUT if kind=='new' and j.arm!='daily' else x.start))*10
                     for x in jobs if x.done>=0)
        row[kind+'_n']=len(jobs)
        row[kind+'_done']=len(delay)
        row[kind+'_commit']=sum(x.seq in j.s.committed for x in jobs)
        row[kind+'_waits']=' '.join(map(str,delay))
        row[kind+'_unfinished']=len(jobs)-len(delay)
    cols='attempts ul_us colliders rf_miss reply_us signal_us window_us join_records join_hops join_us unavailable_turns dl_frames lost_reply timeouts max_gate table_peak reissued roster_peak'
    cols+=' '+' '.join(tag+'_'+k for tag in ('hub','town','outside') for k in 'n ok 180 samples landed listeners heard alarms safe'.split())
    row.update({k:c[k] for k in cols.split()})
    return row

def run(args):
    arm,seed,lib=args
    with patch.object(bench,'wrap',lambda _:wrapper(arm)),patch.object(bench,'measure',measure):
        row=bench.run(('lean',seed,100,lib))
    row['variant']=arm
    return row

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('arms',nargs='+',choices=PANELS)
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--stop',type=int,default=16)
    parser.add_argument('--jobs',type=int,default=10)
    args=parser.parse_args()
    assert __debug__ and args.jobs>0 and 0<=args.start<args.stop<=32
    seeds=list(r2.SEEDS)+[61441+13*j for j in range(16)]
    with tempfile.TemporaryDirectory() as temp:
        lib=r2.build(temp)
        jobs=[(name,seed,lib) for seed in seeds[args.start:args.stop] for name in args.arms]
        with Pool(args.jobs,maxtasksperchild=5) as pool:
            w=None
            for row in pool.imap(run,jobs):
                if w is None:
                    w=csv.DictWriter(sys.stdout,list(row),lineterminator='\n')
                    w.writeheader()
                w.writerow(row)
                sys.stdout.flush()
