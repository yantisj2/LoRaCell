# Copyright (c) 2026 Jonathan Yantis. MIT. Derived data CC BY 4.0.
"""Reconstruct DM outcomes independently in the onboarding experiments."""
import tempfile, json, sys
from unittest.mock import patch
import network as n
from test_loracell_e2e import trial

def audit(arm,seed):
    with tempfile.TemporaryDirectory() as td, patch.object(n.bench,'wrap',lambda _:n.wrapper(arm)),patch.object(n.bench,'measure',n.measure):
        w,counts=trial(n.m,n.r2.build(td),seed,bench=n.bench,policy='lean')
    assert not w.first_conflict and not w.unticketed
    s=w.region.join.s
    assert all(x.done<0 or (x.seq in s.committed and x.step==len(x.size)) for x in s.jobs)
    return dict(arm=arm,seed=seed,events=dict(w.count),scores=counts)

if __name__=='__main__':
    print(json.dumps(audit(sys.argv[1],int(sys.argv[2])),sort_keys=True))
