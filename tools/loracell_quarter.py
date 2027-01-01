# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Four outer service turns per ten-second grant. Offline 24-site experiment."""
from functools import lru_cache
import loracell_windows as w
from loracell_residual import SHORT, FAN

S, F, C = w.S, w.F, w.C
STEP = 2500000
UP, DOWN = 1550000, 1900000
TOWN = (3350000, 6150000)
HOLES = [(v+j*STEP,v+j*STEP+2*F) for j in range(4) for v in (UP,DOWN)]


@lru_cache(None)
def bins(sizes,capacity):
    if not sizes:
        return ()
    for j,space in enumerate(capacity):
        if space>=sizes[0] and space not in capacity[:j]:
            rest = bins(sizes[1:],capacity[:j]+(space-sizes[0],)+capacity[j+1:])
            if rest is not None:
                return (j,)+rest
    return None


def outer(rows,old,pos):
    # Preserve all W, D, repair returns, map, paging and collection slots.
    # One staggered transmission on each side instead of three per side.
    keep = [e for e in rows if not (e[0]=='R' and e[1][0] in ('rescue','guest') and e[1][2]>0)]
    assert len(keep)==len(rows)-4
    waves = [e for e in keep if e[0]=='W']
    down = [e for e in keep if e[0]=='D']
    returns = [e for e in keep if e[0]=='R' and e[1][0]=='return']
    starts = [DOWN+2*F+j*STEP for j in range(3)]
    assert len(waves)==3 and len(down)==4
    groups = [[waves[j],down[j]] for j in range(3)]
    groups[-1].append(down[-1])
    size = lambda e:e[3]*e[4]
    space = tuple(UP+(j+1)*STEP-at-sum(map(size,groups[j])) for j,at in enumerate(starts))
    others = sorted([e for e in keep if e not in waves+down+returns[:4]],key=size,reverse=True)
    fit = bins(tuple(map(size,others)),space)
    assert fit is not None, (space,sum(map(size,others)))
    for event,slot in zip(others,fit):
        groups[slot].append(event)
    for j,e in enumerate(returns[:4]):
        assert UP+2*F+size(e)<=DOWN
        starts.append(UP+2*F+j*STEP)
        groups.append([e])
    for at,group in zip(starts,groups):
        yield from w.waves.place(group,[],at,old,pos)


def calendar(m):
    base,old = w.BASE(m)
    hub,field,town = w.waves.access(base)
    start = m.frame['start_us']
    gaps = [(v,v+3*F) for v in TOWN]
    pos = {}
    events = list(outer(field,old,pos))
    events.extend(w.waves.place(hub,sorted(HOLES+gaps),start,old,pos))
    events.extend(w.waves.place(town,gaps,start,old,pos))
    assert sorted(old.values())==sorted(pos.values())
    def turn(at,sf,entries):
        events.append(('R',(sf,tuple(entries)),at,1,F if sf==7 else C))
    for k,v in enumerate(TOWN):
        for j in range(3):
            turn(v+j*F,7,[(h,k==0,0,0,30+3*k+j) for h in w.t.HUBS])
    for j in range(4):
        for direction,v in enumerate((UP,DOWN)):
            for lane in (0,1):
                turn(v+j*STEP+lane*F,7,[(4*(1+lane+2*b)+h,direction==0,0,b,10+4*j+2*direction+lane)
                    for b in (0,1) for h in w.t.HUBS])
    times = [275000+k*C for k in range(3)]
    times.extend(DOWN+2*F+j*STEP+k*C for j in range(3) for k in range(5))
    core = w.waves.order(m.test.graph)*2+w.waves.order(m.test.graph,1)
    for j,(at,links) in enumerate(zip(times,core,strict=True)):
        turn(at,9,[(m.router.edges.index((a,b)),up,1,1,120+j) for a,b,up in links])
    events.sort(key=lambda e:e[2])
    w.shared.validate(m,events,start)
    return events,pos


def schedule(m,i):
    # Use only the opposite lane. Position production stays at 15 s per person.
    occupied = [(a,a+n*d) for k,r,a,n,d in m.events if r=='SR' or (k=='R' and
        (r[1]=='SR' or (r[0] in (7,9) and any(i in m.router.edges[e] for e,*_ in r[1]))))]
    out = []
    def add(at,d,kind,j):
        assert m.frame['start_us']<=at and at+d<=9700000
        assert all(at>=b or at+d<=a for a,b in occupied)
        occupied.append((at,at+d))
        out.append(('R',('residual',i,kind,j),at,1,d))
    for j in range(4):
        shift = j*STEP+(F if i==8 else 0)
        for p in range(2):
            add(UP+shift+p*SHORT,SHORT,'mail' if j%2 else 'fix',j+p)
        add(DOWN+shift,FAN,'fan',j)
    return out
