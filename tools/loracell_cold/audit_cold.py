# Copyright (c) 2026 Jonathan Yantis. MIT. Results CC BY 4.0.
"""Run the independent native witness and verify retry and listener identities."""
import json, sys, tempfile
from unittest.mock import patch
import cold
import test_loracell_e2e as oracle
from cold import n, m, B, S, CUT, END

class Witness(oracle.Witness):
    def hop(self,item,edge,start,cutoff,end):
        obj = item[-1]
        body = obj.body if isinstance(obj,m.op.r.Leg) else obj
        if hasattr(body,'sealed'):
            assert body.inquiry is body.sealed
            if body.sealed not in self.peers:
                assert self.region.urgent(body.sealed),body.sealed
                self.count['priority_replay_hops']+=1
                return super().hop(item,edge,start,cutoff,end)
            assert body.targets == body.sealed.targets and body.sender==body.sealed.sender
            self.count['replay_hops'] += 1
            item = (*item[:-1],body.sealed)
        return super().hop(item,edge,start,cutoff,end)

    def check(self,row):
        scores = super().check(row)
        a = self.region
        # Rebuild the pending population from birth events and proof decodes.
        for born,turns,_ in self.dialogues:
            close = born+m.H
            if close<=CUT*B:continue
            for p in turns:
                when = self.decoded.get(self.proof.get(p),close)
                if self.sent.get(p,close)<CUT*B<=when:
                    self.count['pending_n']+=1
                    self.count['pending_ok']+=when<close
        assert self.uploaded.keys()>=self.sunk.keys() and self.sunk == a.landed
        assert self.safe == a.alarm_done
        self.count['sensor_uplinks'] = len(self.uploaded)
        self.count['sink_decodes'] = len(self.sunk)
        self.count['alarm_decodes'] = len(self.safe)
        self.count['cut_landed'] = sum(CUT*B<=at<END*B for _,at in self.sunk)
        self.count['cut_alarm_ok'] = sum(CUT*B<=p.born<END*B and at<p.expires for p,at in self.safe.items())
        assert not self.first_conflict and not self.unticketed
        assert all(x.done<0 or (x.seq in a.join.s.committed and x.step==len(x.size))
                   for x in a.join.s.jobs)
        for k in ('pending_n','pending_ok','cut_region60','cut_heard','cut_listeners','cut_landed','cut_alarm_ok','cut_event_ok'):
            assert self.count[k]==row[k],(k,self.count[k],row[k])
        return scores

original = oracle.instrument
def instrument(w,reg,link):
    Base,Controller = original(w,reg,link)
    class Region(Base):
        def install(self):
            super().install()
            w.uploaded,w.sunk,w.safe = {},{},{}
            self.confirmed_listens = set()
            for p,users in self.resident_groups.items():
                if CUT*B<=p.born<END*B:
                    assert users == set().union(*p.targets.values())-{p.sender}
                    w.count['cut_listeners']+=len(users)

        def collected(self,reading,site,now):
            u,born = reading
            assert u not in self.offline and self.home[u]==site
            assert born<=now and reading in self.issued and reading not in w.uploaded
            w.uploaded[reading] = now
            return super().collected(reading,site,now)

        def route(self,p,i,targets,now):
            if hasattr(p,'inquiry'):
                assert p.sender not in self.offline and p.born<now<p.inquiry.expires
                if p.inquiry in w.peers:
                    inner=p.inquiry
                    assert w.peers[inner][0]==p.sender and inner.targets==p.targets
                    assert w.sent[inner]<=p.born
                    w.at.setdefault((inner,i),now)
                    w.count['proof_uploads' if inner in w.original else 'queries']+=1
            return super().route(p,i,targets,now)

        def receive_down(self,d,pri,now,center,sf,bad,outcomes):
            p=d.post
            group=(p in self.resident_groups or p in self.old_group) and CUT*B<=p.born<END*B
            if group:before=p.heard.copy()
            assert self.join.up(d.site) and not self.join.burst(d.site)
            super().receive_down(d,pri,now,center,sf,bad,outcomes)
            if group:
                for u in p.heard-before:
                    assert u in p.targets[d.site] and u not in self.offline
                    assert (p,u) not in self.confirmed_listens and outcomes[u] and not bad
                    self.confirmed_listens.add((p,u))
                    if p in self.old_group:
                        assert u!=p.sender
                        w.count['cut_event_ok']+=now-p.born<=60*S
                        continue
                    w.count['cut_heard']+=1
                    w.count['cut_region60']+=now-p.born<=60*S
    class Link(Controller):
        def forward(self,site,at,kind,expiry,targets,body):
            if kind==m.t.tr.SENSOR and site in targets and at<min(expiry,self.end):
                if isinstance(body,tuple):
                    assert body not in w.sunk and w.uploaded[body]<=at
                    assert site==m.t.PARENT[self.m.home[body[0]]]
                    w.sunk[body] = at
                elif body in self.m.alarms:
                    assert body not in w.safe and body.born<=at<body.expires
                    w.safe[body] = at
            return super().forward(site,at,kind,expiry,targets,body)
    return Region,Link

def audit(arm,policy,seed):
    with (tempfile.TemporaryDirectory() as td, patch.object(oracle,'Witness',Witness),
          patch.object(oracle,'instrument',instrument),
          patch.object(n.bench,'wrap',lambda _:cold.wrap(arm,policy)),
          patch.object(n.bench,'measure',cold.stats)):
        w,scores = oracle.trial(m,n.r2.build(td),seed,bench=n.bench,policy='lean')
        return dict(panel=arm,policy=policy,seed=seed,events=dict(w.count),scores=scores)

if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1],sys.argv[2],int(sys.argv[3])),sort_keys=True))
