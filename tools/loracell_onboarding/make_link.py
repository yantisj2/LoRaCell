# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Apply the matched echo and per-turn RF draws to a temporary copy only."""
from pathlib import Path
import sys
d=Path('paired')
d.mkdir(exist_ok=True)
f=Path(sys.argv[1])/'qk_star.py'
src=f.read_text()
a='        us=rf(sf,batch.size if batch else 52)'
assert src.count(a)==1
src=src.replace(a,'''        # A decoded reverse status can be echoed once on an already
        # scheduled standalone status. Both radios share the slot clock.
        # One charged octet, never creates an extra transmission.
        echo=None
        hint=getattr(pipe,'echo_hint',None)
        if echo_enabled and not batch and hint and hint[1]<=cut and 0<=t-hint[0]<=BEAT:
            echo=(hint[0]//100000)%256
            pipe.echo_hint=None
            c['echo_tx']+=1
            c['echo_cost_us']+=rf(sf,25)-rf(sf,52)
        us=rf(sf,batch.size if batch else (25 if echo is not None else 52))''')
a='        rev.custody.confirm(reports)'
assert src.count(a)==1
src=src.replace(a,'''        if echo_enabled:
            if not batch:
                rev.echo_hint=(t,ready)
            if (echo is not None and rev.reports and not pipe.custody.dirty
                    and 0<=t-rev.last<=BEAT and echo==(rev.last//100000)%256):
                assert rev.last==hint[0], 'ambiguous slot'
                # Audit only. The algorithm never uses pending entries
                # held by the remote peer as its suppression criterion.
                assert not pipe.custody.report(cut)
                c['echo_saved']+=rev.reports
                rev.reports=0
        rev.custody.confirm(reports)''')
(d/'qk_star.py').write_text(src+'\necho_enabled=True\n')
# Replace the sequential backhaul RF noise draw for both arms so that
# skipping a transmission cannot change the RF draw on the next turn.
from pathlib import Path
p=d/'qk_star.py'
code=p.read_text()
assert code.count('if self.noise.randrange(100)<self.a.loss:')==1
code=code.replace('if self.noise.randrange(100)<self.a.loss:', '''import hashlib
        ident=f'{self.m.a.seed}/{t}/{i}/{int(up)}'.encode()
        pick=int.from_bytes(hashlib.sha256(ident).digest()[:8],'little')*100//(1<<64)
        if pick<self.a.loss:''')
(d/'qk_star.py').write_text(code)
