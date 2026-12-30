# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Insert two hooks into a temporary copy of the existing access scheduler."""
from pathlib import Path
import sys
dst=Path('paired/qk_beats.py')
s=(Path(sys.argv[1])/'qk_beats.py').read_text()
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit('        while jobs and len(batch)<limit:', '''        custom=getattr(self,'proof_plan',False)
        while jobs and (len(batch)<limit or (custom and self.more_proofs(batch,jobs,limit))):''')
edit('        if not batch:\n            return\n        sf = self.frame', '''        if not batch and not custom:
            return
        sf = self.frame''')
edit('            self.stats[\'protected_down\'] += 1','            self.stats["protected_down"] += bool(batch)')
edit('        tx = q.rf(sf,108 if len(batch)==2 else 64)', '''        if custom:
            tx=self.pack_proofs(site,now,width,center,sf,batch,limit)
            if not batch:
                return
        else:
            tx = q.rf(sf,108 if len(batch)==2 else 64)''')
dst.write_text(s)
