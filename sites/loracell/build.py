#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation datasets CC BY 4.0.
"""Package public simulation tables, including every seed, for file:// or HTTP."""
import argparse
import csv
import hashlib
import io
import json
import math
import service
import discovery
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parents[1]
PUBLIC = SITE / "public"
TEXT = set("graph plan load rf seeds network mode reach shared_feeders".split())
COMMON = """graph plan load seeds hours radios clients target_h all_planned submitted
all_delivered all_verified all_ten all_minute samples landed_pct fresh_pct alarm_n
alarm_done_pct all_ten_pct all_minute_pct all_delivered_pct all_verified_pct group_heard_pct"""
TIERS = COMMON + """ cut rf peak_queue town_landed_pct high_landed_pct quiet_landed_pct
cut_requests cut180 cut_done cut_groups cut_groups60 core_radios dual_sr"""
PIPELINE = COMMON + """ network mode local_n remote_n local_ten_pct remote_ten_pct
local_same_pct remote_same_pct local_p50_s remote_p50_s local_p90_s remote_p90_s
local_minute_pct remote_minute_pct local_proof_pct remote_proof_pct
local_proof10_pct remote_proof10_pct local_proof60_pct remote_proof60_pct local_ok_pct remote_ok_pct
all_proof60_pct regional10_pct regional60_pct return6_pct dialogs urgent_verified_pct"""
STORIES = PIPELINE + """ all_planned_h all_delivered_h all_verified_h submitted_h
verified_per_radio_h group_posts group_heard group_wanted regional_posts regional_heard
regional_wanted regional_heard_pct regional60 regional10 receipts_per_submitted_pct"""
COPIES = "regional_relays no_progress later_rx listener_dupes relay_dupes cancelled echo_stop"
STORIES += " " + COPIES
OVERLOAD = STORIES + " local_proof remote_proof landed"
DYNAMIC = """plan graph load seeds hours clients radios all_planned submitted all_delivered all_verified
lag_all_proof60 lag_local_n lag_remote_n lag_local_proof lag_remote_proof lag_local_ten lag_remote_ten
dialogs return6 samples landed alarm_n alarm_done urgent_n urgent_verified regional_wanted regional60
regional_heard calm calm_ok busy busy_ok hot hot_ok rest rest_ok"""
RECEIVER = OVERLOAD + " reach direct_planned client_conflicts"
DM = """mode graph load seeds hours clients radios planned submitted delivered confirmed local
local_confirmed regional regional_confirmed ten proof60 all_six"""
VENUES = """network mode clients cells lanes pairs radios_per_site target_h seeds hours all_planned
submitted all_delivered all_verified all_ten all_minute dialogs return6 area_n area_proof area_ok area_ten
bridge_n bridge_proof bridge_ok bridge_ten lan_n lan_proof same_n same_proof samples landed
alarm_n alarm_done regional_wanted regional60 regional_heard area_proof_pct bridge_proof_pct
all_verified_pct area_ten_pct landed_pct return6_pct regional60_pct channel_positions overlap_conflicts"""
PASSES = """graph load network mode plan seeds hours radios clients target_h
leaves0 leaves1 leaves2 leaves3 leaves4 leaves5 all_planned submitted all_delivered
all_verified all_ten all_minute dialogs return6 samples landed alarm_n alarm_done
lag_local_n lag_local_ten lag_local_proof lag_remote_n lag_remote_proof pass_n
pass_minute pass_ok pass_proof regional_wanted regional_posts regional60 regional_heard
all_verified_pct pass_proof_pct regional60_pct return6_pct landed_pct alarm_done_pct
regional_heard_pct peak_queue sample_drops""" + " " + COPIES
REGIONAL = """mode network seeds hours full_hours radios clients all_planned submitted all_delivered
all_verified all_ten all_minute dialogs return6 lag_local_n lag_local_ten lag_local_minute lag_local_proof
lag_remote_n lag_remote_ten lag_remote_minute lag_remote_proof lag_remote_proof60
pass_n pass_proof valley_quick_dm busy_planned_dm busy_quick_dm samples landed alarm_n alarm_done
urgent_n urgent_verified regional_wanted regional60 station_s_h client_s_h tx_s_h carrier_s_h
ctrl_s_h down_s_h feeder_s_h triangle_s_h status_s_h mean_tx_pct max_tx_pct"""
CADENCE = """plan cells lanes pairs clients target_h hours seeds area_n area_ten area_proof
bridge_n bridge_ten bridge_proof all_planned all_delivered all_verified venue_weak_n venue_weak_ten
samples landed regional_wanted regional60 area_p50_s area_p90_s"""


def require(valid, message):
    if not valid:
        raise ValueError(message)


def parse(key, value):
    if key == "seeds":
        require(value.split() and all(token.isdecimal() for token in value.split()), key)
        return value
    if key in TEXT:
        require((all(part.isalpha() for part in value.split("-")) or
                 (key,value) in (("mode","busy2"),("plan","triple8"))) and value.isascii(), (key, value))
        return value
    if key in ("cut", "peers", "ideal_cad"):
        return {"True": True, "False": False}[value]
    if not value:
        return None
    number = float(value)
    require(math.isfinite(number) and number >= 0, (key, value))
    if key.endswith("_pct"):
        require(number <= 100, (key, value))
    return int(number) if number.is_integer() else number


def read(raw, columns):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    rows = []
    for values in reader:
        row = {key: parse(key, values[key]) for key in columns.split()}
        if columns==DM:
            require(row["planned"]==row["local"]+row["regional"] and
                    row["planned"]>=row["submitted"]>=row["delivered"]>=row["confirmed"]>=row["proof60"] and
                    row["confirmed"]==row["local_confirmed"]+row["regional_confirmed"] and
                    row["delivered"]>=row["ten"] and row["confirmed"]>=6*row["all_six"],"DM accounting")
            rows.append(row)
            continue
        n = row["all_planned"]
        if "submitted" not in row:
            require(n >= row["all_delivered"] >= row["all_verified"], "Invalid cadence receipts")
            rows.append(row)
            continue
        require(n >= row["submitted"] >= row["all_delivered"] >= row["all_verified"],
                f"Invalid receipt totals on line {reader.line_num}")
        if columns==DYNAMIC:
            require(n==6*row["dialogs"]==row["lag_local_n"]+row["lag_remote_n"]==
                    row["calm"]+row["busy"]==row["hot"]+row["rest"],"Conversation populations")
            require(row["all_verified"]==row["lag_local_proof"]+row["lag_remote_proof"]==
                    row["calm_ok"]+row["busy_ok"]==row["hot_ok"]+row["rest_ok"],"Receipt populations")
            require(row["all_verified"]>=max(row["lag_all_proof60"],6*row["return6"]) and
                    row["all_delivered"]>=row["lag_local_ten"]+row["lag_remote_ten"] and
                    row["regional_wanted"]>=row["regional_heard"]>=row["regional60"] and
                    row["samples"]>=row["landed"],"Dynamic outcomes")
            rows.append(row)
            continue
        require(row["all_delivered"] >= row["all_minute"] >= row["all_ten"],
                f"Invalid time totals on line {reader.line_num}")
        if "network" in row and "area_n" not in row:
            prefix = "lag_" if "pass_n" in row else ""
            require(row[prefix+"local_n"] + row[prefix+"remote_n"] == n, "Invalid chat split")
        if "regional_relays" in row and row["network"] != "loracell":
            require(row["later_rx"] <= row["regional_heard"] and
                    row["no_progress"] <= row["regional_relays"], "Invalid duplicate counters")
        if "group_posts" in row:
            require(row["regional_posts"] * 103 == row["regional_wanted"]
                    and row["regional_posts"] <= row["group_posts"]
                    and row["regional10"] <= row["regional60"] <= row["regional_heard"] <= row["regional_wanted"]
                    and row["group_heard"] <= row["group_wanted"], "Invalid group counts")
            for metric in ("all_planned", "submitted", "all_delivered", "all_verified"):
                require(row[metric+"_h"] == round(row[metric]/row["hours"], 3), "Invalid message rate")
            for metric, denominator in (("all_verified","all_planned"),("regional60","regional_wanted"),
                                        ("regional_heard","regional_wanted"),("group_heard","group_wanted")):
                require(row[metric+"_pct"] == round(100*row[metric]/row[denominator], 5), "Invalid percentage")
        rows.append(row)
    require(rows, "No data")
    return rows


def summarize(rows, trials, columns=PIPELINE):
    """Preserve trial identities and compute ranges without imputing missing values."""
    def key(row):
        return tuple(row.get(k) for k in ("network", "mode", "graph", "plan", "load", "reach","added_loss"))

    pool = {(key(t), t["seeds"]): i for i, t in enumerate(trials)}
    cohorts = {}
    for t in trials:
        panel = (t["graph"], t["load"], t["seeds"])
        cohort = (t["clients"], t["local_n"], t["remote_n"], t["samples"], t["alarm_n"])
        require(cohorts.setdefault(panel, cohort) == cohort, ("Unmatched population", panel))
    require(len(pool) == len(trials), "Repeated seed")
    require(len({key(r) for r in rows}) == len(rows), "Repeated configuration")
    for row in rows:
        indices = [pool.pop((key(row), seed)) for seed in row["seeds"].split()]
        group = [trials[i] for i in indices]
        row["trials"] = indices
        for col in ("hours", "all_planned", "submitted", "all_delivered", "all_verified",
                    "all_ten", "all_minute", "local_n", "remote_n", "samples", "alarm_n"):
            require(row[col] == sum(t[col] for t in group), (key(row), col))
        if "group_posts" in row:
            for col in ("regional_posts", "regional_wanted", "regional_heard", "regional10", "regional60",
                        "group_posts", "group_wanted", "group_heard"):
                require(row[col] == sum(t[col] for t in group), (key(row), col))
        row["bounds"] = {}
        for col in columns.split():
            if col.endswith("_pct"):
                valid = [i for i in indices if trials[i][col] is not None]
                if valid:
                    rank = lambda i: trials[i][col]
                    row["bounds"][col] = [min(valid, key=rank), max(valid, key=rank)]
    require(not pool, "Orphan trial")


def validate_stories(rows, trials):
    summarize(rows, trials, STORIES)
    expected = {(g, w, m) for g in ("star", "line", "ring") for w in ("field", "solo", "event")
                for m in ("busy2", "us", "mediumfast", "longfast")}
    require(len(rows) == 36 and len(trials) == 288, "Expected eight paired trials for each configuration")
    cohorts = {}
    for row in rows:
        key = row["graph"], row["load"], row["mode"]
        require(key in expected, key)
        expected.remove(key)
        plan, radios, target = {"field": ("split", 32, 624), "solo": ("one", 33, 1800),
                                "event": ("town", 36, 5568)}[row["load"]]
        network = {"busy2":"loracell", "us":"meshcore"}.get(row["mode"], "meshtastic")
        if network != "loracell":
            plan, radios = "single", 24
        require(len(row["trials"]) == 8 and row["hours"] == 16, key)
        for r in [row] + [trials[i] for i in row["trials"]]:
            require((r["network"],r["plan"],r["radios"],r["target_h"],r["clients"]) ==
                    (network,plan,radios,target,416), key)
            pop = tuple(r[k] for k in ("local_n","remote_n","samples","group_posts","group_wanted",
                                       "regional_posts","regional_wanted","alarm_n"))
            require(cohorts.setdefault((r["load"],r["seeds"]),pop) == pop, key)


def validate_passes(rows, trials):
    expected = {(g, w, m, "main") for g in ("pass", "bypass") for w in ("even","uneven","pinched")
                for m in ("ridge","lean","us","mediumfast","longfast")}
    expected.update((g,"uneven",m,"main") for g in ("pass","bypass") for m in ("shared","boost"))
    expected.update((g,"uneven",m,plan) for g in ("pass","bypass") for m in ("us","mediumfast","longfast")
                    for plan in ("single","ideal","routers") if (m,plan) != ("us","routers"))
    def key(r):
        return tuple(r[k] for k in ("graph","load","mode","plan"))
    pool = {(key(r),r["seeds"]):r for r in trials}
    require(len(pool)==len(trials)==8*len(expected), "Check pass trials")
    cohorts = {}
    for row in rows:
        k=key(row)
        require(k in expected, k)
        expected.remove(k)
        seeds=row["seeds"].split()
        require(len(seeds)==8 and row["hours"]==16, k)
        group=[pool.pop((k,seed)) for seed in seeds]
        for r in [row]+group:
            n=r["pass_n"]
            require(r["clients"]==624 and r["target_h"]==5952 and
                    r["radios"]=={"shared":36,"lean":42,"boost":46,"ridge":50}.get(k[2],36), k)
            require(r["network"]=={"shared":"loracell","lean":"loracell","boost":"loracell","ridge":"loracell","us":"meshcore"}.get(k[2],"meshtastic"), k)
            leaves=[r[f"leaves{i}"] for i in range(6)]
            require(leaves=={"even":[5]*6,"uneven":[9,4,2,8,4,3],"pinched":[12,2,1,11,3,1]}[k[1]],k)
            require(r["samples"]==624*20*r["hours"] and r["alarm_n"]==288*r["hours"],k)
            require(r["pass_proof"]<=r["pass_ok"]<=n<=r["lag_remote_n"] and
                    r["pass_minute"]<=r["pass_ok"] and r["regional60"]<=r["regional_heard"]
                    <=r["regional_wanted"]==155*r["regional_posts"],k)
            cohort=tuple(r[f] for f in ("lag_local_n","lag_remote_n","pass_n","regional_posts","samples"))
            require(cohorts.setdefault((k[1],r["seeds"]),cohort)==cohort,k)
            for num,den in (("pass_proof","pass_n"),("regional60","regional_wanted"),
                            ("all_verified","all_planned"),("landed","samples"),("return6","dialogs"),
                            ("alarm_done","alarm_n"),("regional_heard","regional_wanted")):
                require(r[num+"_pct"]==round(100*r[num]/r[den],5),k)
        for field in PASSES.split()[PASSES.split().index("all_planned"):]:
            if field.endswith("_pct") or row[field] is None:
                continue
            reduce=max if field=="peak_queue" else sum
            require(row[field]==reduce(r[field] for r in group),(k,field))
    require(not pool and not expected,"Missing valley configuration")


def validate_venues(rows, trials):
    def key(r):
        return tuple(r[k] for k in ("mode","clients","cells","lanes","pairs"))
    pool={(key(r),r["seeds"]):r for r in trials}
    require(len(pool)==len(trials)==168 and len(set(map(key,rows)))==len(rows)==21,"Two-site study size")
    populations={}
    for row in rows:
        k=key(row)
        group=[pool.pop((k,s)) for s in row["seeds"].split()]
        require(len(group)==8 and row["hours"]==16,k)
        for r in [row]+group:
            require(r["all_planned"]==r["area_n"]+r["bridge_n"]==6*r["dialogs"],k)
            require(r["all_verified"]==r["area_proof"]+r["bridge_proof"],k)
            require(r["area_proof"]==r["same_proof"]+r["lan_proof"],k)
            require(r["area_n"]==r["same_n"]+r["lan_n"],k)
            require(r["area_proof"]<=r["area_ok"]<=r["area_n"] and
                    r["bridge_proof"]<=r["bridge_ok"]<=r["bridge_n"],k)
            require(r["samples"]==20*r["hours"]*r["clients"] and r["alarm_n"]==16*r["hours"],k)
            if r["mode"]=="cell":
                require(r["network"]=="loracell" and r["cells"]+r["lanes"]==r["radios_per_site"]
                        and r["channel_positions"]==6*r["cells"]+2*r["lanes"]<=32
                        and r["overlap_conflicts"]==0,k)
            else:
                require(r["radios_per_site"]==1 and r["cells"] is None and r["overlap_conflicts"] is None,k)
            pop=tuple(r[f] for f in ("area_n","bridge_n","samples","regional_wanted","alarm_n"))
            require(populations.setdefault((r["clients"],r["seeds"]),pop)==pop,k)
            for num,den in (("all_verified","all_planned"),("area_proof","area_n"),("bridge_proof","bridge_n"),
                            ("area_ten","area_n"),("regional60","regional_wanted"),
                            ("return6","dialogs"),("landed","samples")):
                require(r[num+"_pct"]==round(100*r[num]/r[den],5),k)
        for field in VENUES.split()[VENUES.split().index("hours"):]:
            if field.endswith("_pct") or field in ("channel_positions","overlap_conflicts"):
                continue
            require(row[field]==sum(r[field] for r in group),(k,field))
    require(not pool,"Missing venue configurations")


def validate_latency(rows, trials, passes=None):
    """Pair each schedule with its own seeds and check matched demand and TX totals."""
    regional = passes is not None
    keys = ["mode"] if regional else ["plan","cells","lanes","pairs","target_h"]
    def key(r):
        return tuple(r[k] for k in keys)
    boards = dict(shared=36,lean=42,boost=46,ridge=50,two=46,four=50,six=54,
                  us=36,mediumfast=36,longfast=36)
    boards.update({"four-fast":50,"four-feeders":50,"six-fast":54})
    if regional:
        require({r["mode"] for r in rows} == set(boards) and len(rows)==len(boards), "Regional plans")
    pool = {(key(t),t["seeds"]):t for t in trials}
    require(len(pool)==len(trials)==8*len(rows),"Unpaired trials")
    cohorts = {}
    for r in rows:
        group = [pool.pop((key(r),s)) for s in r["seeds"].split()]
        require(len(group)==8 and r["hours"]==16, key(r))
        for t in [r]+group:
            split = ("lag_local_n","lag_remote_n") if regional else ("area_n","bridge_n")
            require(t["all_planned"]==t[split[0]]+t[split[1]],key(t))
            require(t["landed"]<=t["samples"]==20*t["clients"]*t["hours"],key(t))
            cohort = tuple(t[k] for k in (*split,"samples","regional_wanted"))
            panel = (t.get("target_h"),t["seeds"])
            require(cohorts.setdefault(panel,cohort)==cohort,panel)
            if regional:
                require(t["radios"]==boards[t["mode"]] and t["clients"]==624 and
                        t["full_hours"]==2*t["hours"],key(t))
                require(t["lag_local_ten"]+t["lag_remote_ten"]==t["all_ten"] and
                        t["lag_local_proof"]+t["lag_remote_proof"]==t["all_verified"],key(t))
                require(abs(t["station_s_h"]+t["client_s_h"]-t["tx_s_h"])<.00002 and
                        abs(t["station_s_h"]/t["radios"]/36-t["mean_tx_pct"])<.00001 and
                        t["mean_tx_pct"]<=t["max_tx_pct"],key(t))
            else:
                require(t["area_proof"]+t["bridge_proof"]==t["all_verified"],key(t))
        for k in r:
            if k in keys or k in ("network","seeds","clients","radios","area_p50_s","area_p90_s"):
                continue
            if k.endswith("_s_h") or k=="mean_tx_pct":
                if r[k] is not None:
                    require(abs(r[k]-sum(t[k] for t in group)/8)<.00002,k)
            elif k=="max_tx_pct":
                require(r[k]==max(t[k] for t in group),k)
            else:
                require(r[k]==sum(t[k] for t in group),(key(r),k))
        if regional:
            r["range"] = {s:[f(100*t[s+"_ten"]/t[s+"_n"] for t in group) for f in (min,max)]
                          for s in ("lag_local","lag_remote")}
    require(not pool,"Orphan trials")
    if regional:
        controls = [t for t in passes if (t["graph"],t["load"],t["plan"])==("bypass","uneven","main")]
        require(len(controls)==7,"Missing controls")
        for t in controls:
            r = next(r for r in rows if r["mode"]==t["mode"])
            require(all(t[k]==r[k] for k in t.keys() & r.keys()),key(r))


def overload(payload):
    rows = payload["overload"]
    trials = payload.pop("overloadTrials")
    summarize(rows,trials,OVERLOAD)
    targets = [696,1392,2784,5568,6264,6960,7656,8352,9744,11136,16704,22272]
    expected = {(t,g,m) for t in targets for g in ("star","line","ring")
                for m in ("busy2","us","mediumfast","longfast")}
    original = {(t["graph"],t["mode"],t["seeds"]):t for t in payload["storyTrials"] if t["load"]=="event"}
    populations = {}
    for row in rows:
        key = row["target_h"],row["graph"],row["mode"]
        require(key in expected and row["hours"]==8 and len(row["trials"])==4,key)
        expected.remove(key)
        group = [trials[i] for i in row["trials"]]
        for t in [row]+group:
            require(t["clients"]==416 and t["radios"]==(36 if key[2]=="busy2" else 24),key)
            require(t["local_proof"]+t["remote_proof"]==t["all_verified"] and
                    t["samples"]==8320*t["hours"] and t["alarm_n"]==192*t["hours"],key)
            cohort = tuple(t[k] for k in ("local_n","remote_n","regional_wanted","group_wanted"))
            require(populations.setdefault((key[0],t["seeds"]),cohort)==cohort,key)
            if key[0]==5568 and t is not row:
                ref = original[key[1],key[2],t["seeds"]]
                require(all(t[k]==ref[k] for k in ref),key)
        for k in ("local_proof","remote_proof","landed"):
            require(row[k]==sum(t[k] for t in group),(key,k))
    require(not expected,"Missing overload scenario")
    replays(payload, rows, trials)


def assemble_fleet(payload, curves, match, seeds, controls):
    """Match the 24-site control by offered traffic. Keep both schedules on 36 boards."""
    totals={"single":24,"town":36,"faster":36,"expanded":48,"us":24,"mediumfast":24,"longfast":24}
    steady=[r for r in curves if r["mode"] in ("selective","us","mediumfast","longfast")]
    graphs=("star","line","ring")
    loads={r["load"] for r in steady}
    for name,plans,levels in (("equal",("single","expanded"),loads),
                              ("faster",("faster",),("event","plus","double","triple"))):
        rows,source=payload.pop(name),payload.pop(name+"Trials")
        summarize(rows,source,OVERLOAD)
        expected={(p,g,l) for p in plans for g in graphs for l in levels}
        for r in rows:
            expected.remove((r["plan"],r["graph"],r["load"]))
            require(r["seeds"]==seeds,"Radio study seed mismatch")
            for t in [r]+[source[i] for i in r["trials"]]:
                match(t)
                require(t["radios"]==totals[t["plan"]] and
                        t["local_proof"]+t["remote_proof"]==t["all_verified"],"Radio counts")
        require(not expected,name)
        steady.extend(rows)
    fields="""graph load hours radios all_planned submitted all_delivered all_verified regional_wanted
              regional60 samples landed dialogs""".split()
    rates={"all_verified":"all_planned","all_delivered":"all_planned","all_proof60":"all_planned",
           "remote_proof":"lag_remote_n","local_proof":"lag_local_n","remote_ten":"lag_remote_n",
           "local_ten":"lag_local_n","return6":"dialogs","landed":"samples","regional60":"regional_wanted"}
    fleet=payload["fleet"]=[]
    for r in steady:
        plan=r["plan"] if r["network"]=="loracell" else r["mode"]
        require(r["radios"]==totals[plan],plan)
        fleet.append(dict(traffic="steady",plan=plan,**{k:r[k] for k in fields+[k+"_pct" for k in rates]}))
    def key(t):
        return t["plan"],t["graph"],t["load"]
    rows,source=payload.pop("dynamic"),payload.pop("dynamicTrials")
    pool={(key(t),t["seeds"]):t for t in source}
    reference={(t["graph"],t["load"],t["seeds"]):t for t in controls if t["mode"]=="busy2"}
    expected={(p,g,l) for p in totals for g in graphs
              for l in ("eighth","quarter","half","event","ten","plus","double")}
    require(len(pool)==len(source)==len(expected)*4,"Dynamic trial count")
    cohorts={}
    for r in rows:
        expected.remove(key(r))
        require(r["seeds"]==seeds,"Dynamic trial seeds")
        group=[pool.pop((key(r),s)) for s in seeds.split()]
        for t in group:
            control=reference[t["graph"],t["load"],t["seeds"]]
            for col in ("all_planned","local_n","remote_n","samples","alarm_n","regional_wanted"):
                field="lag_"+col if col in ("local_n","remote_n") else col
                require(t[field]==control[col],("Changed four-town total",key(t),col))
        for col in DYNAMIC.split()[7:]+["hours"]:
            require(r[col]==sum(t[col] for t in group),(key(r),col))
        for t in group+[r]:
            require(t["clients"]==416 and t["radios"]==totals[t["plan"]] and
                    t["samples"]==8320*t["hours"] and t["hours"]==2*len(t["seeds"].split()),key(t))
            cohort=tuple(t[k] for k in ("lag_local_n","lag_remote_n","samples","alarm_n","urgent_n",
                                        "regional_wanted","calm","busy","hot","rest"))
            require(cohorts.setdefault((t["load"],t["seeds"]),cohort)==cohort,"Unmatched dynamic traffic")
        item=dict(traffic="dynamic",**{k:r[k] for k in fields+["plan"]+DYNAMIC.split()[-8:]})
        item["passes"]=sum(100*t["all_verified"]>=99*t["all_planned"] for t in group)
        item["low"]=min(100*t["all_verified"]/t["all_planned"] for t in group)
        for metric,base in rates.items():
            col="lag_"+metric if metric.startswith(("all_proof","local_","remote_")) else metric
            item[metric+"_pct"]=round(100*r[col]/r[base],5)
        fleet.append(item)
    require(not expected and not pool and len(fleet)==375,"Incomplete radio comparison")


def replays(payload, rows, trials):
    original = payload.pop("stories")
    earlier = payload.pop("storyTrials")
    stories, seeds, curves, checks, audit = [], [], [], [], []
    graphs = ("star","line","ring")
    loads = {r["load"] for r in rows}
    probes = {"lower","upper","rising","edge","early","middle","late"}
    fine = {"approach","approachhigh","steady","dense","crest","beyond"}
    sensitivity = {"event","plus","double","quad"}
    paired = {}
    def match(t):
        k = t["load"],t["seeds"]
        demand = tuple(t[col] for col in ("clients","hours","target_h","local_n","remote_n","samples",
                                          "alarm_n","group_posts","regional_wanted","group_wanted"))
        require(paired.setdefault(k,demand)==demand, ("Changed offered traffic",k))
    def opening(r,source):
        group = [source[i] for i in r["trials"]]
        start = len(seeds)
        seeds.extend(group)
        stories.append(dict(r,trials=list(range(start,len(seeds)))))
        del stories[-1]["bounds"]
    for t in earlier+trials:
        match(t)
    for r in original:
        if r["mode"]=="busy2":
            opening(r,earlier)
    for r in rows:
        if r["mode"]=="busy2":
            curves.append(r)
        elif r["mode"]=="us" and r["load"] in sensitivity:
            audit.append(dict(r,reach="previous"))
    meshes = ("us","mediumfast","longfast")
    expected = {
        "assigned": {(l,g,m,None) for g in graphs for l in loads|probes
                     for m in (("triple","busy2") if l in probes else ("triple",))},
        "fresh": {(l,g,m,None) for g in graphs for l in ("plus","rising","edge","early","middle")
                  for m in ("triple","busy2")},
        "fine": {(l,g,m,None) for g in graphs for l in fine for m in ("triple","busy2")},
        "validation": {(l,g,"selective",None) for g in graphs for l in ("eleven","plus")},
        "verify": {(l,g,"selective",None) for g in graphs
                   for l in ("eleven","plus","edge","middle","late","ten","fourteen")},
        "selective": {(l,g,"selective",None) for g in graphs for l in loads|{"edge","late"}},
        "receiver": {(l,g,m,a) for g in graphs for l in loads for m in meshes
                     for a in (("open","split","relay","receiver") if m=="us" and l in sensitivity else ("open",))},
        "opening": {(l,g,m,"open") for g in graphs for l in ("event","field","solo") for m in meshes}
    }
    def checkpoint(r,group,fresh=False):
        values = [t["all_verified_pct"] for t in group]
        checks.append(dict(r, fresh=fresh, passes=sum(v>=99 for v in values), low=min(values), high=max(values)))
    for r in curves:
        checkpoint(r,[trials[i] for i in r["trials"]])
    for name,keys in expected.items():
        runs = payload.pop(name)
        source = payload.pop(name+"Trials")
        summarize(runs,source,OVERLOAD)
        expected_seeds = (" ".join(map(str,range(57101,57109))) if name=="validation" else
                          "49111 49112 49113 49114" if name in ("fresh","verify") else
                          original[0]["seeds"] if name=="opening" else rows[0]["seeds"])
        for r in runs:
            l,g,m,a = key = (r["load"],r["graph"],r["mode"],r.get("reach"))
            require(key in keys and r["seeds"]==expected_seeds,key)
            keys.remove(key)
            group = [source[i] for i in r["trials"]]
            for t in group+[r]:
                match(t)
                require(t["clients"]==416 and t["radios"]==(24 if a else 36) and
                        t["local_proof"]+t["remote_proof"]==t["all_verified"] and
                        t["landed"]<=t["samples"]==8320*t["hours"] and t["alarm_n"]==192*t["hours"],key)
                if a:
                    require(t["direct_planned"]<=t["local_n"],key)
            for col in ("local_proof","remote_proof","landed")+(("client_conflicts","direct_planned") if a else ()):
                require(r[col]==sum(t[col] for t in group),(key,col))
            if name=="opening":
                opening(r,source)
            elif name in ("fresh","verify","validation"):
                checkpoint(r,group,True)
            else:
                if not a:
                    checkpoint(r,group)
                if m=="us" and l in sensitivity:
                    audit.append(r)
                if l in loads and (m in ("triple","selective") or a=="open"):
                    curves.append(r)
                    if l=="plus" and m!="triple":
                        opening(r,source)
        require(not keys,name)
    require(len(stories)==48 and len(seeds)==336 and len(curves)==216 and len(audit)==60,"Missing series")
    payload.update(stories=stories, storyTrials=seeds)
    fields = ("load graph mode network target_h hours radios all_planned submitted all_delivered all_verified "
              "all_verified_pct local_proof local_proof_pct remote_proof remote_proof_pct regional60_pct "
              "landed_pct return6_pct all_proof60_pct local_ten_pct remote_ten_pct").split()
    hardware=payload["hardware"]
    stations=payload.pop("hardwareTrials")
    summarize(hardware,stations,OVERLOAD)
    layouts={"lean":28,"split":32,"reserved":32,"wide":36,"town":36}
    want={(p,l,g,0,"busy2") for g in graphs for l in ("event","plus") for p in layouts}
    want.update((p,"plus",g,k,m) for g in graphs for k in (10,20)
                for p,m in (("reserved","busy2"),("town","triple"),("town","selective")))
    for r in hardware:
        key=tuple(r[k] for k in ("plan","load","graph","added_loss","mode"))
        require(key in want,key)
        want.remove(key)
        for t in [r]+[stations[i] for i in r["trials"]]:
            match(t)
            require(t["radios"]==layouts[t["plan"]] and t["shared_feeders"]==
                    {"town":"quiet","reserved":"reserved"}.get(t["plan"],"rotate"),key)
        require(r["seeds"]==rows[0]["seeds"],key)
    require(not want,"Missing radio control")
    payload["hardware"]=[{k:r[k] for k in fields+["plan","added_loss"]} for r in hardware]
    def dmkey(r):
        return r["mode"],r["load"],r["graph"]
    solo=payload["dm"]
    individuals=payload.pop("dmTrials")
    source={(dmkey(t),t["seeds"]):t for t in individuals}
    require(len(individuals)==len(source)==180 and len(solo)==45,"DM control sizes")
    baseline={(dmkey(t),t["seeds"]):t for t in trials}
    for r in solo:
        require(r["seeds"]==rows[0]["seeds"] and r["load"] in ("eighth","event","plus")
                and r["mode"] in meshes+("triple","selective"),"DM scenarios")
        group=[source.pop((dmkey(r),s)) for s in r["seeds"].split()]
        for t in group:
            ref=baseline[(("busy2" if r["mode"] in ("triple","selective") else r["mode"],r["load"],r["graph"]),t["seeds"])]
            require((t["clients"],t["radios"],t["local"],t["regional"])==
                    (ref["clients"],ref["radios"],ref["local_n"],ref["remote_n"]),dmkey(t))
        for k in DM.split()[7:]+["hours"]:
            require(r[k]==sum(t[k] for t in group),(dmkey(r),k))
    require(not source,"Orphan DM control")
    assemble_fleet(payload,curves,match,rows[0]["seeds"],trials)
    payload["overload"] = [{k:r[k] for k in fields} for r in curves]
    payload["checks"] = [{k:r[k] for k in fields+["fresh","passes","low","high"]} for r in checks]
    payload["peerAudit"] = [{k:r[k] for k in fields+["reach"]} for r in audit]


def delivery(payload, assets):
    """Check pooled deadlines against traces, seed counts and original controls."""
    prior = {(r["load"], r["graph"], r["plan"]):r for r in payload["dynamic"]}
    matched = {}
    signatures = {}
    clocks = (10,60,180,600,3600)
    measures = [k+str(s) for k in ("dm","proof","listeners","reach95","reach99","everyone") for s in clocks]
    for study, key in (("delivery","delivery"),("delivery-check","replication"),
                       ("delivery-matched","matched"),("targeted","targeted")):
        pooled, trials = [], []
        for suffix, rows in (("",pooled),("-seeds",trials)):
            filename = "loracell-"+study+suffix+".csv"
            raw = (ROOT / "docs" / filename).read_bytes()
            for item in csv.DictReader(io.StringIO(raw.decode())):
                row = {k:v if k in ("seeds","plan","graph","load","trace","placement","license")
                       else parse(k,v) for k,v in item.items()}
                require(row["plan"].isascii() and row["plan"].isalnum() and
                        row["graph"] in ("star","line","ring") and row["load"] in ("eighth","plus")
                        and row["clients"]==416 and row["samples"]==8320*row["hours"],filename)
                if key=="targeted":
                    boards=list(map(int,row["placement"].split()))
                    require(len(boards)==24 and min(boards)>0 and sum(boards)==row["radios"]
                            and row["peak_board_s"]<=1800, "Board budget")
                else:
                    n, posts = row["all_planned"], row["posts"]
                    require(n==6*row["conversations"] and row["conversations"]>=row["completed"]>=row["return6"]
                            and posts*103==row["regional_wanted"] and row["listeners60"]==row["regional60"]
                            and row["dm3600"]==row["all_delivered"] and row["proof3600"]==row["all_verified"]
                            and row["proof60"]==row["lag_all_proof60"], "Deadline totals")
                    for prefix in ("dm","proof","listeners","reach95","reach99","everyone"):
                        seq = [row[prefix+str(s)] for s in clocks]
                        require(seq==sorted(seq), "Cumulative delivery must increase")
                    for s in map(str,clocks):
                        require(n>=row["dm"+s]>=row["proof"+s] and posts>=row["reach95"+s]>=
                                row["reach99"+s]>=row["everyone"+s] and
                                posts*103>=row["listeners"+s]>=103*row["everyone"+s],"Deadline bounds")
                if suffix:
                    trace=row["trace"]
                    sig=(trace,row["all_planned"],row["regional_wanted"],row["lag_local_n"])
                    require(len(trace)==64 and signatures.setdefault((row["load"],row["seeds"]),sig)==sig
                            and row["passed"]==int(100*row["all_verified"]>=99*row["all_planned"]),
                            "Mismatched traffic or 99% test")
                rows.append(row)
            assets[filename] = raw
            payload["files"].append(dict(name=filename,rows=len(rows),sha256=hashlib.sha256(raw).hexdigest()))
        def ident(r):
            return r["load"], r["graph"], r["plan"]
        seeds = pooled[0]["seeds"].split()
        validation=key in ("replication","matched")
        require(len(set(seeds))==(8 if validation else 4), "Unexpected seed count")
        if validation:
            require(set(seeds).isdisjoint(payload["delivery"][0]["seeds"].split()), "Reused validation seeds")
        if key=="matched":
            require(set(seeds).isdisjoint(payload["replication"][0]["seeds"].split()), "Overlapping checks")
        expected={(l,g,p) for l in (("eighth","plus") if key=="delivery" else ("plus",))
                  for g in ("star","line","ring") for p in {r["plan"] for r in pooled}}
        by_id={(ident(t),t["seeds"]):t for t in trials}
        require(len(by_id)==len(trials)==len(expected)*len(seeds), "Trial coverage")
        fields=DYNAMIC.split()[7:]+["passed"]
        if key!="targeted":
            fields+=measures+["posts","conversations","completed"]
        for r in pooled:
            ix=ident(r)
            expected.remove(ix)
            group=[by_id[ix,seed] for seed in seeds]
            require(r["seeds"].split()==seeds and r["hours"]==len(seeds)*2 and
                    all(t["radios"]==r["radios"] and t["hours"]==2 for t in group)
                    and all(r[k]==sum(t[k] for t in group) for k in fields), "Delivery seed sums")
            if key=="matched":
                require(r["all_planned"]==2*matched[ix]["all_planned"],"Unmatched hourly rate")
            if not validation:
                base=matched.setdefault(ix,prior.get(ix,r))
                require(all(r[k]==base[k] for k in DYNAMIC.split()),"Changed control counts")
            r["low"]=min(100*t["all_verified"]/t["all_planned"] for t in group)
        require(not expected,"Missing delivery trial")
        payload[key]=[{k:v for k,v in r.items() if k not in ("license","trace","placement")} for r in pooled]


def recovery(payload, assets):
    """Keep development and fresh traffic separate, including the per-run threshold."""
    payload["recovery"]=[]
    for load, suffix, prior in (("plus","","matched"),("eighth","-light","delivery")):
        pooled, trials = [], []
        for tag, target in (("",pooled),("-seeds",trials)):
            filename = "loracell-recovery"+suffix+tag+".csv"
            raw = (ROOT / "docs" / filename).read_bytes()
            for item in csv.DictReader(io.StringIO(raw.decode())):
                r = {k:v if k in ("policy","seeds","plan","graph","load","trace","license")
                     else parse(k,v) for k,v in item.items()}
                require(r["load"]==load and r["peak_s"]<=1800
                        and r["hours"]==len(r["seeds"].split())*2
                        and r["radios"]=={"range":24,"range4":28}[r["plan"]]
                        and r["samples"]==8320*r["hours"],"Recovery population")
                for prefix in ("dm","proof","listeners","reach95","reach99","everyone"):
                    seq=[r[prefix+str(limit)] for limit in (10,20,30,60,120,180,600,3600)]
                    require(seq==sorted(seq),"Recovery deadlines")
                require(r["blocked"]+r["submitted"]==r["all_planned"]==6*r["conversations"]
                        and r["listeners60"]==r["regional60"]<=r["listeners3600"]<=103*r["posts"]==r["regional_wanted"]
                        and r["dm3600"]==r["all_delivered"] and r["proof3600"]==r["all_verified"]
                        and r["gap_10"]<=r["gap_20"]<=r["gap_30"]<=r["gap_60"]<=r["group_gaps"],
                        "Recovery totals")
                target.append(r)
            assets[filename]=raw
            payload["files"].append(dict(name=filename,rows=len(target),sha256=hashlib.sha256(raw).hexdigest()))
        controls = {(r["plan"],r["graph"],r["seeds"]):r for r in csv.DictReader(io.StringIO(
            assets["loracell-delivery"+("-matched" if load=="plus" else "")+"-seeds.csv"].decode()))
            if r["load"]==load}
        reference=next(r for r in payload[prior] if r["load"]==load)["seeds"].split()
        seeds=pooled[0]["seeds"].split()
        require(len(seeds)==len(set(seeds))==(16 if load=="plus" else 4) and
                seeds[:len(reference)]==reference, "Recovery seed sets")
        parts=[("study",reference),("fresh",seeds[8:])] if load=="plus" else [("light",reference)]
        def ident(r):
            return r["policy"], r["plan"], r["graph"]
        expected={(q,p,g) for q in ("original","pack","room","mask","resend") for p in ("range","range4")
                  for g in ("star","line","ring")}
        signatures={}
        by_id={(ident(t),t["seeds"]):t for t in trials}
        require(len(by_id)==len(trials)==len(expected)*len(seeds),"Missing recovery runs")
        for t in trials:
            sig=(t["trace"],t["all_planned"],t["regional_wanted"],t["lag_local_n"],t["alarm_n"])
            require(len(t["trace"])==64 and signatures.setdefault(t["seeds"],sig)==sig and
                    t["passed"]==int(100*t["all_verified"]>=99*t["all_planned"]),"Recovery trace or pass")
            if t["policy"]=="original" and t["seeds"] in reference:
                base=controls[t["plan"],t["graph"],t["seeds"]]
                require(t["trace"]==base["trace"] and all(t[k]==int(base[k]) for k in DYNAMIC.split()[7:]),
                        "Original recovery control differs")
        fields="hours all_planned all_verified dm10 regional_wanted listeners10 listeners20 listeners30 listeners60 listeners3600 samples landed alarm_n alarm_done passed gap_20 group_gaps conversations return6".split()
        for r in pooled:
            ix=ident(r)
            expected.remove(ix)
            group=[by_id[ix,s] for s in seeds]
            require(r["seeds"].split()==seeds and all(r[k]==sum(t[k] for t in group)
                    for k,v in r.items() if isinstance(v,(int,float)) and k not in
                    ("clients","radios","peak_s","tower_tx_s_h")), "Recovery seed sums")
            for period,keys in parts:
                rows=[by_id[ix,s] for s in keys]
                result={k:sum(t[k] for t in rows) for k in fields}
                require(result["all_planned"]==(135096 if load=="plus" else 5532),"Unmatched offered load")
                payload["recovery"].append(dict(period=period,policy=r["policy"],plan=r["plan"],
                                                graph=r["graph"],**result))
        require(not expected,"Missing recovery comparison")


def roaming(payload, assets):
    """Ship the four source files, with only the paired core scenarios in JS."""
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import loracell_routes_report as routes
    finally:
        sys.path.pop(0)
    require(__debug__, "Routing checks need Python assertions enabled")
    base = "loracell-routes"
    sources = {}
    for suffix in ("", "-seeds", "-operators", "-operators-seeds"):
        name = base + suffix + ".csv"
        raw = (ROOT / "docs" / name).read_bytes()
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
        sources[suffix] = rows
        assets[name] = raw
        payload["files"].append(dict(name=name, rows=len(rows), sha256=hashlib.sha256(raw).hexdigest()))
    trials = routes.read(ROOT / "docs" / (base + "-seeds.csv"))
    totals = list(routes.summary(trials))
    operators = list(routes.operators(ROOT / "docs" / (base + "-operators-seeds.csv"), trials))
    for suffix, derived in (("", totals), ("-operators", operators)):
        require(sources[suffix] == [{k: str(v) for k, v in row.items()} for row in derived],
                "Routing results differ from the underlying trials")
    home = {row["case"]: row for row in operators if row["radios"] == 28 and row["prefix"] == 34}
    cases = ("transit-one", "single", "partition-one", "closed",
             "downlink-one", "downlink-two", "downlink-four")
    fields = """case admitted requested runs guest_planned guest_verified guest_passes
                resident_planned resident_verified resident_passes joint_passes
                first_n first_proof180 first_verified""".split()
    payload["roaming"] = []
    for row in totals:
        key = row["case"]
        if row["population"] != "all" or row["radios"] != 28 or key not in cases:
            continue
        require(row["graph"] == "ring" and row["runs"] == 16 and row["resident_planned"] == 270192,
                "Unexpected roaming control")
        local = home[key]
        payload["roaming"].append(dict(**{k: row[k] for k in fields},
                                       home60=local["resident_60"], homePlanned=local["resident_planned"]))
    require({r["case"] for r in payload["roaming"]} == set(cases), "Missing roaming scenarios")
    for seed in routes.SETS["all"]:
        matched = [trials[name, 28, seed] for name in cases[:3]]
        require(len({(r["guest_trace"], r["first_n"]) for r in matched}) == 1,
                "Network 17 must have the same openers in all three route views")


def controller(payload, assets):
    """Only the R2 outage series runs the compiled controller in this explorer."""
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import loracell_outage_report as outage
    finally:
        sys.path.pop(0)
    require(__debug__, "Controller checks need Python assertions enabled")
    for path in (outage.SUMMARY, outage.TRIALS, outage.DOCS / "loracell-r2.csv",
                 outage.DOCS / "loracell-r2-seeds.csv"):
        raw = path.read_bytes()
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))
        assets[path.name] = raw
        payload["files"].append(dict(name=path.name, rows=len(rows), sha256=hashlib.sha256(raw).hexdigest()))
        if path == outage.SUMMARY:
            published = rows
    data = outage.validate(outage.read([outage.TRIALS]))
    totals = list(outage.summarize(data))
    require(published == [{k:str(v) for k,v in row.items()} for row in totals],
            "Rebuild the controller summary from all matched and fresh runs")
    raw = io.StringIO(assets["loracell-r2-seeds.csv"].decode())
    replay = io.StringIO()
    outage.r2.report(raw, replay)
    require(replay.getvalue().encode() == assets["loracell-r2.csv"], "Stale controller reference")
    for x in totals:
        x["passes"] = [
            int(100 * r["cut_weak_verified"] >= 99 * r["cut_weak_planned"])
            for seed in outage.SETS[x["traces"]]
            for home in outage.study.r2.sim.CASES
            for r in [data[x["level"], x["option"], seed, home]]
        ]
        require(sum(x["passes"]) == x["weak_pass"], "Weak-client pass count differs")
    payload["outages"] = totals
    payload["controller"] = [outage.r2.capacity(5)]


def designer_reference(assets):
    """Small, offline reference rates from the two validated studies."""
    def rows(name):
        return csv.DictReader(io.StringIO(assets[f"loracell-{name}.csv"].decode()))

    trials=[r for r in rows("service-seeds") if
            (r["traffic"],r["policy"],r["graph"],r["plan"],r["load"])
            == ("dynamic","service","ring","range4","plus")]
    require(len(trials)==4,"Missing planner trials")
    ring={k:sum(int(r[k]) for r in trials)
          for k in ("hours","lag_local_proof","lag_remote_proof","all_verified")}
    link, = (r for r in rows("air-venues")
             if (r["network"], r["cells"], r["lanes"], r["pairs"], r["target_h"])
             == ("loracell", "4", "1", "1", "9600"))
    require(int(ring["lag_local_proof"]) + int(ring["lag_remote_proof"]) == int(ring["all_verified"]),
            "Check the designer's local and routed populations")
    site_hours = 24 * int(ring["hours"])
    rates = {
        "sameSite": round(int(ring["lag_local_proof"]) / site_hours, -1),
        "otherSite": round(int(ring["lag_remote_proof"]) / site_hours, -1),
        "link": round(int(link["bridge_proof"]) / int(link["hours"]), -1),
    }
    # Separate, measured workload anchors for the shared-cell planning option.
    rates["venue"] = {}
    with (ROOT / "docs/loracell-pool.csv").open() as source:
        trials = list(csv.DictReader(source))
    for radios in (1, 2, 4):
        policy = "fixed" if radios == 1 else "pool"
        pooled, = (r for r in trials if (r["radios"], r["clients"], r["target"], r["policy"],
                                         r["failure"], r["mixed"], r["catchup"])
                   == (str(radios), "96", str(2400 * radios), policy, "0", "0", "1"))
        require(int(pooled["area_proof"]) + int(pooled["bridge_proof"]) == int(pooled["all_verified"]),
                "Check the venue planner population")
        rates["venue"][radios] = [round(int(pooled[k]) / (2 * int(pooled["scored_hours"])), -1)
                                   for k in ("area_proof", "bridge_proof")]
    return ("// Simulation data CC BY 4.0, Jonathan Yantis. Generated by build.py.\n"
            f"const designerReference = Object.freeze({json.dumps(rates)});\n").encode()


def migration_assets(assets):
    """Recompute the gateway table before embedding any results."""
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import loracell_migration as study
    finally:
        sys.path.pop(0)
    path = ROOT / "docs/loracell-migration-seeds.csv"
    rows = list(study.summarize(study.read_rows(path)))
    saved = io.StringIO()
    study.base.write(saved, rows)
    require(saved.getvalue().encode() == (ROOT / "docs/loracell-migration.csv").read_bytes(),
            "Gateway summary differs from the individual trials")
    assets[path.name] = path.read_bytes()
    assets["loracell-migration.csv"] = saved.getvalue().encode()
    fields = ("mode case engine plan confirmed_h remote_h groups_h first_pct proof10_pct "
              "proof60_pct hot_pct arrived_pct group60_pct native_pct native_sensor_pct pacing_drop "
              "gateways added_boards radios legacy_s_h tunnel_s_h").split()
    data = [{k: r[k] for k in fields} for r in rows if r["engine"] != "replay"]
    expected = {(mode, case, engine, plan) for mode in study.base.MODES
                for engine, matrix in (("lan", study.LAN), ("joint", study.JOINT))
                for case, plans in matrix.items() for plan in plans}
    require({(r["mode"], r["case"], r["engine"], r["plan"]) for r in data} == expected,
            "Incomplete migration scenarios")
    require(all(r["runs"] == 4 for r in rows if r["engine"] != "replay"), "Gateway seed count")
    assets["migration-data.js"] = ("// Simulation data CC BY 4.0, Jonathan Yantis. Generated by build.py.\n"
                                   f"const gatewayStudy = {json.dumps(data, separators=(',', ':'))};\n").encode()


def proposal_assets(assets):
    """Verify the 2G paper and preserve both 1G citation URLs."""
    primary = discovery.PAPER["url"].removeprefix(discovery.BASE)
    for name in (primary, "loracell-1g-scaling-v1.pdf", "loracell-1g-scaling-v2.pdf"):
        manifest = (ROOT / "papers" / name.replace(".pdf", ".sha256")).read_text()
        pdf = (ROOT / "papers" / name).read_bytes()
        require(f"{hashlib.sha256(pdf).hexdigest()}  papers/{name}" in manifest.splitlines(),
                f"Proposal PDF differs from its edition manifest: {name}")
        assets[name] = pdf

    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import loracell_transition_report as report
        import loracell_transition as transition
        import loracell_gateway_sim as gateway
        import loracell_gateway_pair as paired
    finally:
        sys.path.pop(0)

    def source(stem):
        path = ROOT / "docs" / f"loracell-{stem}.csv"
        assets[path.name] = path.read_bytes()
        return path

    def reconcile(stem, rows):
        out = io.StringIO()
        report.write(out, rows)
        require(source(stem).read_bytes() == out.getvalue().encode(),
                f"Inconsistent {stem} summary")

    main = list(report.read([source("transition-seeds")]))
    fresh = list(report.read([source("transition-check-seeds")]))
    require({(r["seed"], r["level"], r["share"], r["plan"]) for r in main}
            == set(transition.study_matrix()), "Incomplete rollout study")
    require({(r["seed"], r["level"], r["share"], r["plan"]) for r in fresh}
            == {(s, level, 50, plan) for s in transition.r2.SEEDS[8:16]
                for level in ("event", "ten", "plus") for plan in ("control", "shared")},
            "Incomplete midpoint validation")
    stages = list(report.summary(main))
    midpoint = list(report.summary(report.midpoints(main + fresh)))
    reconcile("transition", stages)
    reconcile("transition-check", list(report.summary(fresh)))
    reconcile("transition-midpoints", midpoint)

    edge = list(gateway.summarize(gateway.read(source("gateway-seeds"))))
    with source("gateway-pair-seeds").open() as stream:
        pair = list(paired.summarize(csv.DictReader(stream)))
    reconcile("gateway", edge)
    reconcile("gateway-pair", pair)
    direct = [r for r in edge + pair if r["plan"] == "select" and r["load"] == "busy"]
    require(len(direct) == 4 and all(r["seeds"] == 8 for r in direct), "Missing gateway comparisons")
    fields = ("level share plan adopted runs total_h native_h legacy_local_h incumbent_h "
              "legacy_backbone_h mixed_h mixed_started_h mixed_delivered_h mixed_rx mixed_all "
              "gateway_planned_h gateway_started_h gateway_delivered_h native_pct native_worst "
              "pass_runs all_checks_runs sensors_pct sensor_delta alarm_pct alarm_delta region_pct "
              "region_60 minute_delta event_60 gateway_notice gate limited").split()
    def slim(r):
        return {k: r[k] if r[k] != "" else None for k in fields}

    data = dict(stages=[slim(r) for r in stages if r["plan"] in ("shared", "zones", "phased")
                        and r["level"] in ("event", "ten", "plus")],
                midpoint=[slim(r) for r in midpoint], direct=direct)
    assets["compatibility-data.js"] = (
        "// Generated by build.py. Simulation data CC BY 4.0, Jonathan Yantis.\n"
        f"const adoptionStudy = {json.dumps(data, separators=(',', ':'))};\n").encode()


def build():
    payload = {"files": []}
    assets = {"MIT.txt": (ROOT / "LICENSE").read_bytes()}
    for name, fields, target in (
        ("tiers", TIERS, "tiers"), ("pipeline", PIPELINE, "runs"),
        ("pipeline-seeds", PIPELINE, "trials"),
        ("pipeline-holdout", PIPELINE, "holdout"),
        ("mesh-sensitivity", PIPELINE + " peers ideal_cad", "sensitivity"),
        ("backbones", PIPELINE, "backbones"),
        ("stories", STORIES, "stories"),
        ("stories-seeds", STORIES, "storyTrials"),
        ("overload", OVERLOAD, "overload"),
        ("overload-seeds", OVERLOAD, "overloadTrials"),
        ("assigned", OVERLOAD, "assigned"), ("assigned-seeds", OVERLOAD, "assignedTrials"),
        ("assigned-check", OVERLOAD, "fresh"), ("assigned-check-seeds", OVERLOAD, "freshTrials"),
        ("receiver", RECEIVER, "receiver"), ("receiver-seeds", RECEIVER, "receiverTrials"),
        ("receiver-opening", RECEIVER, "opening"), ("receiver-opening-seeds", RECEIVER, "openingTrials"),
        ("radio-steps", OVERLOAD+" added_loss shared_feeders", "hardware"),
        ("radio-steps-seeds", OVERLOAD+" added_loss shared_feeders", "hardwareTrials"),
        ("dm-control", DM, "dm"), ("dm-control-seeds", DM, "dmTrials"),
        ("reliability", OVERLOAD, "fine"), ("reliability-seeds", OVERLOAD, "fineTrials"),
        ("selective-validation", OVERLOAD, "validation"),
        ("selective-validation-seeds", OVERLOAD, "validationTrials"),
        ("selective-check", OVERLOAD, "verify"), ("selective-check-seeds", OVERLOAD, "verifyTrials"),
        ("selective", OVERLOAD, "selective"), ("selective-seeds", OVERLOAD, "selectiveTrials"),
        ("equal", OVERLOAD, "equal"), ("equal-seeds", OVERLOAD, "equalTrials"),
        ("faster", OVERLOAD, "faster"), ("faster-seeds", OVERLOAD, "fasterTrials"),
        ("dynamic", DYNAMIC, "dynamic"), ("dynamic-seeds", DYNAMIC, "dynamicTrials"),
        ("passes", PASSES, "passes"),
        ("passes-seeds", PASSES, "passTrials"),
        ("venues", VENUES, "venues"),
        ("venues-seeds", VENUES, "venueTrials"),
        ("regional", REGIONAL, "regional"),
        ("regional-seeds", REGIONAL, "regionalTrials"),
        ("cadence", CADENCE, "cadence"),
        ("cadence-seeds", CADENCE, "cadenceTrials")
    ):
        filename = f"loracell-{name}.csv"
        if name.split("-")[0] in ("regional","venues","passes"):
            filename = f"loracell-air-{name}.csv"
            raw = (ROOT / "docs/loracell-refresh" / filename).read_bytes()
        else:
            raw = (ROOT / "docs" / filename).read_bytes()
        payload[target] = read(raw, fields)
        payload["files"].append(dict(name=filename, rows=len(payload[target]),
                                     sha256=hashlib.sha256(raw).hexdigest()))
        assets[filename] = raw
    delivery(payload,assets)
    recovery(payload,assets)
    controller(payload,assets)
    roaming(payload,assets)
    summarize(payload["runs"], payload["trials"])
    validate_stories(payload["stories"], payload["storyTrials"])
    overload(payload)
    validate_passes(payload["passes"], payload.pop("passTrials"))
    validate_venues(payload["venues"], payload.pop("venueTrials"))
    validate_latency(payload["regional"], payload.pop("regionalTrials"), payload["passes"])
    validate_latency(payload["cadence"], payload.pop("cadenceTrials"))
    payload["cadence"] = [r for r in payload["cadence"] if r["lanes"]==3 and r["target_h"]==9600
                          and r["seeds"]==payload["regional"][0]["seeds"]]
    require(len(payload["cadence"])==17,"Unexpected venue study")
    fresh = [row["seeds"].split() for row in payload["holdout"]]
    require(all(seeds == [str(i) for i in range(40201, 40217)] for seeds in fresh),
            "Unexpected replication seeds")
    require(set(fresh[0]).isdisjoint(t["seeds"] for t in payload["trials"]),
            "Replication overlaps main trials")
    for name in ("runs", "sensitivity", "backbones", "holdout"):
        populations = {}
        for row in payload[name]:
            pop = tuple(row[k] for k in ("seeds", "clients", "local_n", "remote_n", "samples", "alarm_n"))
            require(populations.setdefault(row["load"], pop) == pop,
                    f"Unmatched {name} workload {row['load']}")
    service.attach(ROOT,payload,assets)
    # Keep data local even under file://. Each configuration occupies one line.
    lines = ["// Simulation data CC BY 4.0, Jonathan Yantis. Generated by build.py.",
             "const study = {"]
    for name, rows in payload.items():
        lines.append(f"  {name}: [")
        lines.extend("    " + json.dumps(row, separators=(",", ":")) + "," for row in rows)
        lines.append("  ],")
    assets["data.js"] = ("\n".join(lines) + "\n};\n").encode()
    assets["designer-data.js"] = designer_reference(assets)
    migration_assets(assets)
    proposal_assets(assets)
    assets["hotspot-trials.csv"] = (ROOT / "docs/loracell-core/hotspot.csv").read_bytes()
    # Retain the original download URLs alongside the newer receiver study.
    for area in ("regional", "venues", "passes"):
        for suffix in ("", "-seeds"):
            filename = f"loracell-{area}{suffix}.csv"
            assets[filename] = (ROOT / "docs" / filename).read_bytes()
    for filename in ("compat-before.csv", "compat-handsets.csv", "compat-blank.csv", "engineering.csv"):
        assets[filename] = (ROOT / "docs/capacity" / filename).read_bytes()
    for panel, source in (("municipal","backup"), ("sensor","sensors"), ("collector","collectors"), ("atak","atak")):
        assets[panel + "-trials.csv"] = (ROOT / "docs/capacity/engineering" / (source + ".csv")).read_bytes()
    assets.update(discovery.build(PUBLIC, assets))
    return assets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if output is stale")
    parser.add_argument("--prepare", action="store_true",
                        help="restore missing generated downloads and browser data before checking")
    args = parser.parse_args()
    if args.check:
        import checkcard
        checkcard.verify(PUBLIC)
    for name, contents in build().items():
        path = PUBLIC / name
        generated = name.endswith((".csv", ".pdf", "-data.js")) or name == "data.js"
        if args.check and not (args.prepare and generated and not path.exists()):
            require(path.exists() and path.read_bytes() == contents, f"Rebuild {path}")
        else:
            path.write_bytes(contents)
        print(name, len(contents))
