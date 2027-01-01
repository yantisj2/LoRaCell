# Copyright (c) 2026 Jonathan Yantis. MIT. CSV data CC BY 4.0.
"""Host-compiled mixed traffic replay. Use a fresh local output directory."""
import argparse
import csv
from multiprocessing import Pool
from pathlib import Path
from tempfile import TemporaryDirectory

from .base import SEEDS
from .native import build,simulate
from .rotation import Config

STEADY=Config(32767)
PROTECT=Config(32767,'sync','fenced')
SMALL=Config(20000)
BATCH=Config(32767,'sync')
SMALL_BATCH=Config(20000,'sync')
CLUSTER=Config(32767,'sync','four','district','hot')

def jobs(path,seeds,hold,historical=False):
    for seed in seeds:
        for load,members in [('plus',104),('plus',24),('half',104),('half',24)]:
            cases=[None,SMALL,STEADY,PROTECT]
            if members==104 and load=='plus':
                if historical:cases.append(CLUSTER)
                cases+=[SMALL_BATCH,BATCH,Config(20000,'sync','fenced')]
                for total in (24000,28000):
                    cases+=[Config(total),Config(total,'sync','fenced')]
            for cfg in cases:
                # The 4,257-meter site is an explicitly larger access-only role.
                yield seed,load,members,cfg,4608 if cfg==CLUSTER else 2048,hold,path

def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--jobs',type=int,default=4)
    p.add_argument('--seeds',type=int,choices=range(1,len(SEEDS)+1),default=1)
    p.add_argument('--hold-ms',type=int,choices=(0,500),default=500)
    p.add_argument('--historical',action='store_true',help='include the retired 4,608-slot cluster experiment')
    a=p.parse_args()
    if not __debug__ or a.jobs<1:p.error('Enable assertions and use at least one worker.')
    a.output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory() as folder:
        lib=build(folder)
        with Pool(a.jobs) as pool,(a.output/'runs.csv').open('x') as dest:
            rows=pool.imap_unordered(simulate,jobs(lib,SEEDS[:a.seeds],a.hold_ms*1000,a.historical))
            first=next(rows)
            # Controls have only native counters. Keep an explicit and stable schema.
            fields=('load members seed meter_total meter_mode meter_policy meter_placement meter_sink cap '
                    'hold_us trace group_trace boards scored_hours all_planned all_delivered all_verified '
                    'lag_all_proof60 regional_wanted hear10 hear60 hear3600 other_wanted other_done '
                    'samples landed fresh alarm_n alarm180 urgent_n urgent_verified scored_us peak_us '
                    'c_assigned c_largest c_lanes c_appointments c_accepted c_duplicates '
                    'queue_peak queue_admit queue_drop wifi_tries wifi_missed wifi_tx wifi_rx wifi_overflow '
                    'cohort offered received access8 no_seat clipped weak weak_received weak8 '
                    'ticket held first8 rescued8 grant_miss8 miss8 wake8 tx8 dupe8 meter_us '
                    'due15 due60 due120 due180 focus_n focus_done license').split()
            out=csv.DictWriter(dest,fields,extrasaction='ignore',lineterminator='\n')
            out.writeheader()
            out.writerow(first)
            dest.flush()
            for r in rows:
                out.writerow(r)
                dest.flush()
if __name__=='__main__':run()
