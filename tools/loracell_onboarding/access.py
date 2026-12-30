# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Bounded proof retransmission at the original sender's tower, no ACK of ACK."""
from collections import Counter
import random
from study import m,op,B,S,rf,t
from qk_cell_load import Load
from qk_beats import Delivery

def variant(Monitor,policy):
    assert policy in ('compact','bonus','joint','spaced','lean','wide','once','plain','page','local','inplace')
    compress=policy not in ('bonus','plain')
    lean=policy in ('lean','wide','once','plain')
    unit=28 if policy=='wide' else 22 if compress else 44
    rescue=policy!='compact'
    cap=32
    class Proof(Monitor):
        proof_plan=True
        def install(self):
            super().install()
            self.previous_channel={}
            self.proof_retry=[{} for i in self.cells]
            self.cash_us=Counter()
            self.limit_credit=Counter()
            self.draw_bonus=random.Random(self.a.seed+810511)
            self.draw_fade=random.Random(self.a.seed+814077)
        def grant_credit(self,i,us):
            # Only surplus airtime beyond the ring's intact four-second reserve.
            if not rescue or policy in ('local','inplace'):return
            self.limit_credit[i]=min(500000,self.limit_credit[i]+27777)
            amount=min(self.limit_credit[i],us,max(0,S-self.cash_us[i]))
            self.cash_us[i]+=amount
            self.limit_credit[i]-=amount
            self.instrument['hub_credit_us']+=amount
        def pages(self):
            super().pages()
            if policy!='page':return
            # Existing page field, only when nobody else needs one. Do
            # not wake an idle extender or create an extra grant.
            busy={self.home[u] for u in self.paged}
            for i,items in enumerate(self.proof_retry):
                if not items or i in busy or i>=8 or self.cash_us[i]<rf(9,42):continue
                for p,(at,last,tail,until) in items.items():
                    u=m.destination(p)
                    if (at<=self.tick and (self.tick+1)*B<until and not self.ready(u)
                            and self.phase[u]==self.tick%3 and u in self.poll[self.tick%3]):
                        self.paged.add(u)
                        self.instrument['extra_pages']+=1
                        break
        def is_native_proof(self,p):
            return self.kind.get(self.originals.get(p))==m.NATIVE
        def more_proofs(self,batch,jobs,limit):
            # Keep original data positions, group priority and feedback.
            # Extend only a contiguous receipt-only batch at the head.
            return (compress and policy!='inplace' and len(batch)<44*limit//unit and self.is_native_proof(jobs[0][-1].post)
                    and all(self.is_native_proof(d.post) and d.post!=jobs[0][-1].post for _,d in batch))
        def pack_proofs(self,i,now,width,center,sf,batch,limit):
            c=self.instrument
            items=len(batch)
            compact_n=sum(self.is_native_proof(d.post) for _,d in batch)
            ordinary=44*items-(44-unit)*compact_n
            assert ordinary<=44*limit
            before=rf(sf,20+ordinary) if items else 0
            # Credit only the reduction on this actual downlink. When
            # expanding a batch, cap the comparison at the old slot size.
            if policy=='inplace' and items:
                before=rf(sf,20+44*items)
            saving=rf(sf,20+44*min(limit,items))-before if items else 0
            assert saving>=0
            c['gross_saved_us']+=saving
            self.cash_us[i]=min(S,self.cash_us[i]+saving)
            added=0
            tx=before
            if not items:c['slot_empty']+=1
            cache=self.proof_retry[i]
            room=44*(items if policy=='inplace' else limit)
            if (rescue and cache and ordinary+unit<=room and compact_n==items):
                seen={d.post for _,d in batch}
                for p,(at,last,left,until) in list(cache.items()):
                    if now>=until or (lean and self.proof_cache[i].get(self.originals[p]) is not p):
                        del cache[p]
                        c['expired_cache']+=1
                        continue
                    if p in seen or self.tick<at or last==center or now+width>=p.expires:continue
                    if self.previous_channel.get(p)==center:continue
                    u=m.destination(p)
                    if not (self.ready(u) or u in self.paged):continue
                    if not items and self.radio.estimate[u]<6 and i<4 and sf<10:continue
                    nxt=rf(sf,20+ordinary+(added+1)*unit)
                    if policy=='inplace':
                        assert nxt<=before and items
                        nxt=before
                    cost=nxt-tx+(30000 if tx==0 else 0)
                    if self.cash_us[i]<cost:break
                    self.cash_us[i]-=cost
                    c['charged_us']+=cost
                    d=Delivery(p,i,channel=last)
                    d.bonus=True
                    batch.append((3,d))
                    del cache[p]
                    if left:
                        cache[p]=(self.tick+left[0],center,left[1:],until)
                    added+=1
                    tx=nxt
                    if ordinary+(added+1)*unit>room:break
            if added:
                c['bonus_frames']+=1
                c['bonus_tx_us']+=tx-before
                c['bonus_mixed']+=bool(items)
                c['bonus_count']+=added
            count=compact_n+added
            if count:
                c['proof_frames']+=1
                c['proof_us']+=tx
                c['compact_count']+=count*compress
                if count>=2:
                    c['bundled_frames']+=1
                    c['bundled_count']+=count
            assert not tx or (tx+self.guard<=width and tx<=400000 and self.cash_us[i]>=0)
            return tx
        def extra_copy(self,d):
            return getattr(d,'bonus',False) or super().extra_copy(d)
        def receive_down(self,d,pri,now,center,sf,bad,outcomes):
            p=d.post
            i=d.site
            c=self.instrument
            if getattr(d,'bonus',False):
                assert self.previous_channel.get(p)!=center
                self.previous_channel[p]=center
                # A redundant copy carries the same real receipt. No new
                # grant selector or NACK loop. Existing duty/PHY gates apply.
                assert self.is_native_proof(p) and p.at_cell<=now<p.expires
                u=m.destination(p)
                assert self.home[u]==i and self.originals[p].sender==u
                first=not p.heard
                old=self.down,self.radio.noise
                self.down,self.radio.noise=self.draw_bonus,self.draw_fade
                try:
                    Load.receive_down(self,d,pri,now,center,sf,bad,outcomes)
                finally:
                    self.down,self.radio.noise=old
                self.private[i]-=1
                if p.heard:
                    self.local_pending[u].discard(self.originals[p])
                    if first:
                        c['bonus_new']+=1
                        c['bonus_new_cut']+=op.r.OUT<=self.originals[p].born<op.r.OUT+900*S
                return
            super().receive_down(d,pri,now,center,sf,bad,outcomes)
            if self.is_native_proof(p):self.previous_channel[p]=center
            if not rescue or not self.is_native_proof(p):return
            cache=self.proof_retry[i]
            query=getattr(d,'reopened',False) or pri==2
            weak=self.radio.estimate[m.destination(p)]<6
            if lean:
                # A recent normal second transmission already supplied the
                # repetition. No local decode state enters these decisions.
                if not query and (d.copies>1 or getattr(d,'optional',False)):
                    if p in cache and policy!='once' and not weak:
                        del cache[p]
                    return
                if self.proof_cache[i].get(self.originals[p]) is not p:return
                if p not in cache and len(cache)>=cap:
                    c['skipped_repeats']+=1
                    return
                delay=1 if policy=='once' or query else 2
                tail=(3,) if policy!='once' and (query or weak) else ()
                cache[p]=(self.tick+delay,center,tail,min((self.tick+9)*B,p.expires))
                c['cap_peak']=max(c['cap_peak'],len(cache))
                c['trigger']+=1
                return
            if p in cache:
                at,_,tail,until=cache[p]
                cache[p]=(max(self.tick+1,at),center,tail,until)
                return
            if d.copies!=1 or getattr(d,'optional',False):return
            if len(cache)>=cap:
                c['skipped_repeats']+=1
                return
            if policy=='bonus' and not (weak or query):return
            delay=2 if policy=='spaced' else 1
            tail=(3,5) if query or weak else ()
            cache[p]=(self.tick+delay,center,tail,min((self.tick+15)*B,p.expires))
            c['cap_peak']=max(c['cap_peak'],len(cache))
            c['trigger']+=1
    return Proof
