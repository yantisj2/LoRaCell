# Copyright (c) 2026 Jonathan Yantis. MIT. Generated results CC BY 4.0.
"""Paired two-radio C study. Overlap is usable old-gateway time after a crossing."""
import argparse
from multiprocessing import Pool
from pathlib import Path
from unittest.mock import patch

from loracell_atak_refresh import Refresh, Pipeline, Overlap, m, w, S, STEP
from loracell_atak_recovery import BASE_TRAVEL
from loracell_overlap_inputs import LEVELS, SCENES, PANEL


class Limited(Overlap):
    def holding(self,t,at):
        return self.gate(t,at)!=self.gate(t,at-self.cal.seconds*S)

    def feeder(self,i,at,sf,j,up):
        if self.holding(i//2,at):
            return super().feeder(i,at,sf,j,up)
        return BASE_TRAVEL.feeder(self,i,at,sf,j,up)


class Measured(Refresh):
    def run(self):
        row = super().run()
        timings = []
        for at,u in self.transfer:
            received = next(((a-at,b-at) for a,b in self.tracks[u,m.DESK] if b>=at), (None,None))
            timings.append((at-m.START,u,*received))
        points = []
        for event in self.events:
            if event.kind==w.POINT and m.START<=event.born<m.END:
                users = set(self.packs[m.pack(event.user)])-{event.user}
                arrivals = self.points[event.id]
                assert set(arrivals)<=users|{m.DESK}
                for dest in sorted(users|{m.DESK}):
                    lag = arrivals[dest]-event.born if dest in arrivals else None
                    points.append((event.id,dest,lag))
        assert len(points)==288 and len(timings)==36
        row.update(policy=self.cal.policy,seconds=self.cal.seconds,transfers=timings,point_events=points)
        return row


def run(job):
    root,policy,seconds,scene,seed,blind = job
    cal = Pipeline('C')
    cal.seconds,cal.policy = seconds,policy
    engine = Measured
    if policy!='control':
        from loracell_overlap_policy import Improved, Priority
        engine = Priority if policy=='priority' else Improved
    dest = root/f'{policy}-{seconds}'
    with patch.object(m,'Travel',Limited):
        m.run((dest,2,scene,seed,'direct',True,blind),calendar=cal,engine=engine)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--workers',type=int,default=8)
    cli.add_argument('--seeds',type=int,nargs='+',default=PANEL)
    cli.add_argument('--levels',type=int,nargs='+',choices=LEVELS,default=LEVELS)
    cli.add_argument('--policies',nargs='+',choices=['control','handover','points','both','priority'],default=['control','both'])
    cli.add_argument('--blind',action='store_true')
    a=cli.parse_args()
    if not __debug__:
        cli.error('Enable assertions')
    jobs=[(a.root,p,t,x,s,a.blind) for s in a.seeds for x in SCENES for t in a.levels for p in a.policies]
    for root,policy,t,*_ in jobs:
        (root/f'{policy}-{t}').mkdir(exist_ok=True)
    with Pool(a.workers) as pool:
        pool.map(run,jobs,chunksize=1)
