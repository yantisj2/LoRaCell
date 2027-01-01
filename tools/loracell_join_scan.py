# Copyright (c) 2026 Jonathan Yantis. MIT. Original tables CC BY 4.0.
"""Matched cost of checking first contacts. No control or registration success assumed."""
from dataclasses import replace
import loracell_beacon_visits as visits
import loracell_config as config
import loracell_site_beacons as air


def compare(runs=1024):
    _, plans = config.book()
    source, = plans['solo']
    profiles = [air.Admission('closed'), air.Admission(), air.Admission('open', paused=True),
                air.Admission('open')]
    packets = [air.beacon([replace(source, home=replace(source.home,network=i),
                                   args=dict(source.args,enrollment=[p.enrollment]))], 1, policy=p)
               for i,p in enumerate(profiles)]
    any_site = eligible = checks = selected = 0
    for seed in range(air.SEED, air.SEED+runs):
        heard = {}
        visits.trial(seed,4,'balanced',2,heard=heard)
        candidates = sorted((t,i) for i,t in heard.items() if t<=300*air.SECOND)
        any_site += bool(candidates)
        for _,i in candidates:
            checks += 1
            if air.decode(packets[i])[-1].offers('claim'):
                selected += 1
                eligible += 1
                break
    return dict(starts=runs, any_site=any_site, open_site=eligible,
                checks_blind=checks, checks_filtered=selected)


if __name__ == '__main__':
    print(compare())
