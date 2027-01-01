#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Aggregate tables CC BY 4.0.
"""Check complete SF10 and dwell sweeps, pool opportunities and compare paired seeds."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from random import Random

import loracell_roam_sf10 as sf
from loracell_region_scale import save

COHORTS = {"original": sf.PRIMARY, "additional": sf.FRESH, "holdout": sf.HOLDOUT}
SPEED = (60, 90, 100, 120, 150, 180, 240, 300)
FIELDS = ("weak weak_proved weak180 weak_moves weak_activated weak_beats weak_onair never_confirmed "
          "guest_planned guest_verified guest_delivered guest_proof180 guest_complete "
          "scheduled before_next resident_planned resident_verified samples landed alarms alarms_done "
          "listeners heard g60 target_turns blind_tx gate_miss forced_block lost_clock cues cue_us cue_tries "
          "cue_ok cue_timed cue_reclock extra_waves active_turns active_ok active_us rescue_up "
          "rescue_down rescue_up_ok rescue_down_ok reserved_us backhaul_us tower_us "
          "access_client_us access_tower_us").split()
METRICS = {
    "weak_dm": ("weak_proved", "weak"), "weak_180": ("weak180", "weak"),
    "weak_activation": ("weak_activated", "weak_moves"),
    "weak_available": ("weak_onair", "weak_beats"),
    "visitors": ("guest_verified", "guest_planned"),
    "activation": ("before_next", "scheduled"), "residents": ("resident_verified", "resident_planned"),
    "routine": ("landed", "samples"), "alarm": ("alarms_done", "alarms"),
    "groups": ("heard", "listeners"), "groups60": ("g60", "listeners"),
}


def expected():
    for policy in sf.PLANS:
        yield policy, 120
    for policy in ("share", "fixed"):
        for t in SPEED:
            if t != 120:
                yield policy, t


def validate(r, policy, seconds):
    assert r["weak"] > 0 and r["weak"] % 24 == 0
    assert 0 <= r["weak180"] <= r["weak_proved"] <= r["weak"]
    assert r["weak_moves"]*seconds == r["weak"]*600
    assert r["weak_beats"] == r["weak"]*60
    assert r["guest_planned"] == 576 and r["scheduled"]*seconds == 345600
    assert r["scheduled"] == r["finished"]+r["departed"]+r["roam_open"]
    assert r["before_next"] == r["finished"] and not r["skipped"]
    assert r["peak_us"] <= 1800*sf.S
    assert 0 <= r["blind_tx"] <= r["gate_miss"] <= r["target_turns"]
    assert sf.PLANS[policy].fixed or not r["blind_tx"]
    if sf.PLANS[policy].fixed:
        assert r["access_tower_us"] >= sf.rf(10,64)*r["blind_tx"]
        assert not r["access_tower_us"] % sf.rf(10,64)
    assert r["cue_us"] == sf.CUE*r["cues"]
    assert r["cue_ok"] == r["cue_timed"]+r["cue_reclock"] <= r["cue_tries"]
    assert sf.PLANS[policy].timestamp or r["cue_reclock"] == 0
    waves = r["target_turns"]+r["extra_waves"]
    assert r["cues"] == (waves if sf.PLANS[policy].repeat else 0)
    assert r["extra_waves"] == 0 or policy == "third"
    assert r["reserved_us"] == waves*724640
    assert r["rescue_up"]+r["rescue_down"] <= r["active_turns"] <= waves
    assert r["active_us"] <= sf.MAX_FRAME*r["active_turns"]
    assert all(0 <= r[n] <= r[d] for n,d in METRICS.values())


def read(paths):
    runs, trace = defaultdict(dict), {}
    for path in paths:
        with path.open(newline="") as source:
            for r in csv.DictReader(source):
                policy, seconds, seed = r["policy"], int(r["dwell"]), int(r["seed"])
                assert r["trial"] == "rotate" and r["level"] == "ten" and r["radios"] == "28"
                assert seed not in runs[policy,seconds]
                key = tuple(r[k] for k in ("resident_trace", "guest_trace", "guest_planned", "weak",
                                          "resident_planned", "samples", "alarms", "listeners"))
                assert trace.setdefault(seed, key) == key
                # Early grant-dependent controls predate the deaf-downlink
                # charge. Never impute that counter on the fixed-SF trials.
                if not sf.PLANS[policy].fixed:
                    r.setdefault("blind_tx", "0")
                row = {k:int(r[k]) for k in FIELDS+["peak_us","finished","departed","roam_open","skipped"]}
                validate(row, policy, seconds)
                runs[policy,seconds][seed] = row
    assert set(runs) == set(expected())
    assert all(set(v) == set(sf.SEEDS) for v in runs.values())
    return runs


def passing(r, name):
    n,d = METRICS[name]
    return r[n]*100 >= r[d]*99


def summarize(runs):
    for policy, seconds in expected():
        for cohort, seeds in (("pooled",sf.SEEDS), *COHORTS.items()):
            cases = [runs[policy,seconds][i] for i in seeds]
            total = {k:sum(r[k] for r in cases) for k in FIELDS}
            hours = 4*len(seeds)
            rates = {k+"_pct":round(total[n]*100/total[d],4) for k,(n,d) in METRICS.items()}
            yield dict(policy=policy, dwell_s=seconds, cohort=cohort, runs=len(seeds),
                       speed_kmh_per_km=round(3600/seconds,3),
                       weak_pass=sum(passing(r,"weak_dm") for r in cases),
                       activation_pass=sum(passing(r,"weak_activation") for r in cases),
                       service_pass=sum(passing(r,"weak_dm") and passing(r,"weak_activation") for r in cases),
                       joint_pass=sum(passing(r,"weak_dm") and passing(r,"residents") for r in cases),
                       min_weak_pct=round(min(r["weak_proved"]*100/r["weak"] for r in cases),3),
                       peak_s=round(max(r["peak_us"] for r in cases)/sf.S,2),
                       cue_s_h=round(total["cue_us"]/sf.S/hours,3),
                       extra_data_s_h=round(total["active_us"]/sf.S/hours,3),
                       tower_s_h=round(total["tower_us"]/sf.S/hours,3), **rates, **total)


def resamples():
    rng = Random(83019)
    return [[start+rng.randrange(16) for start in (0,16,32) for _ in range(16)] for _ in range(5000)]


def speed_limits(runs):
    # Draw whole simulations. Weak users, messages and visits within a
    # given run can be strongly correlated.
    draws = resamples()
    for seconds in SPEED:
        cases = [runs["fixed",seconds][k] for k in sf.SEEDS]
        for name in ("weak_dm", "weak_activation"):
            n,d = METRICS[name]
            hits = [r[n] for r in cases]
            counts = [r[d] for r in cases]
            ratios = sorted(100*sum(hits[i] for i in ids)/sum(counts[i] for i in ids)
                            for ids in draws)
            yield dict(policy="fixed", dwell_s=seconds, metric=name, hits=sum(hits),
                       offered=sum(counts), pct=round(100*sum(hits)/sum(counts),4),
                       lower_pct=round(ratios[124],4), upper_pct=round(ratios[4874],4))


def paired(runs):
    # Preserve all dependent users and messages in a seed. Resample within
    # each cohort so that its share of the overall result stays fixed.
    draws = resamples()
    for policy in sf.PLANS:
        if policy == "base":
            continue
        base, trial = runs["base",120], runs[policy,120]
        for name,(n,d) in METRICS.items():
            assert all(trial[k][d] == base[k][d] for k in sf.SEEDS)
            delta = [trial[k][n]-base[k][n] for k in sf.SEEDS]
            counts = [base[k][d] for k in sf.SEEDS]
            ratios = sorted(100*sum(delta[i] for i in ids)/sum(counts[i] for i in ids)
                            for ids in draws)
            yield dict(policy=policy, metric=name, numerator_change=sum(delta), denominator=sum(counts),
                       change_pp=round(100*sum(delta)/sum(counts),4), lower_pp=round(ratios[124],4),
                       upper_pp=round(ratios[4874],4), declined=sum(x<0 for x in delta))


def details(runs):
    for key in expected():
        for seed in sf.SEEDS:
            yield dict(policy=key[0], dwell_s=key[1], seed=seed, **runs[key][seed])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("inputs", type=Path, nargs="+")
    a = cli.parse_args()
    if not __debug__:
        cli.error("Enable assertions")
    data = read(a.inputs)
    a.output.mkdir()
    save(a.output/"summary.csv", summarize(data))
    save(a.output/"paired.csv", paired(data))
    save(a.output/"speeds.csv", speed_limits(data))
    save(a.output/"seeds.csv", details(data))


if __name__ == "__main__":
    main()
