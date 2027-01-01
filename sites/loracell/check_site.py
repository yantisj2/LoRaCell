#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Exercise the shipped site over file:// with a local Playwright browser."""
import argparse
import csv
import math
from pathlib import Path
import re

from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parent / "public"


def exercise(page,capture=False):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # Downloads abort the navigation request. Verify their actual bytes below.
    page.on("requestfailed", lambda request: None if request.url.endswith(".csv")
            else errors.append(request.url))
    page.set_default_timeout(5000)
    page.goto((SITE / "index.html").as_uri())

    assert not errors, errors

    def select(id_, key):
        control = page.locator("#" + id_)
        if control.input_value() != key:
            control.select_option(key)

    def visible():
        logo=page.locator("a.brand img")
        assert logo.count()==1 and logo.is_visible()
        assert logo.get_attribute("src")=="assets/loracell.svg"
        assert page.locator('link[rel=icon][href="assets/favicon.svg"]').count()==1
        assert logo.evaluate("img=>img.complete && img.naturalWidth>0"),page.url
        overflow=page.evaluate("""() => {
            if (document.documentElement.scrollWidth <= innerWidth) return null;
            const culprits=[...document.querySelectorAll('body *')].filter(el =>
                el.getBoundingClientRect().right > innerWidth && !el.closest('.scroll'));
            return [innerWidth, document.documentElement.scrollWidth,culprits.slice(0,6).map(el =>
                [el.tagName,el.id,el.getAttribute('class'),el.getBoundingClientRect().right])];
        }""")
        assert overflow is None, overflow
        text = page.locator("main").inner_text()
        for marker in ("undefined", "NaN", "[object Object]"):
            assert marker not in text, marker
        assert not errors, errors

    def expand(selector):
        panel=page.locator(selector)
        if panel.get_attribute("open") is None:
            panel.locator(":scope > summary").click()
        assert panel.is_visible(), selector

    def choose(name,value):
        button=page.locator(f'input[name="{name}"][value="{value}"]')
        if not button.is_checked():
            button.locator("..").click()
        assert button.is_checked()

    def shot(name,width,height):
        page.set_viewport_size({"width":width,"height":height})
        page.evaluate("document.fonts.ready")
        page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        page.screenshot(path=str(SITE.parent/".impeccable"/"review"/f"{name}-{width}.png"),
                        animations="disabled")

    assert page.locator("h1").count() == 1
    assert page.locator(".brand sub").inner_text() == "(TDMA)"
    assert page.locator('#messaging a[href="operators.html"]').count() == 1
    assert page.locator('#messaging a[href="compatibility.html#chat"]').count() == 1
    assert page.locator('#municipal a[href="designer.html"]').count() == 1
    assert page.locator('#overview a[href="compatibility.html"]').count() == 1
    assert page.locator('script[src*="data.js"]').count() == 0
    for service in ("atak", "municipal", "lpwan", "messaging"):
        page.locator(f'.service-tabs [href="#{service}"]').click()
        page.locator('#' + service).wait_for()
        assert page.locator('#services article:visible').count() == 1
        for width in (320,390,768,961,1440):
            page.set_viewport_size({"width":width, "height":850})
            visible()
    assert page.locator("#messaging td").all_text_contents() == ["18.29%", "97.80%", "31.65%", "85.87%"]
    assert "262 of 264" in page.locator("#atak").text_content()
    with (SITE.parents[2] / "docs/capacity/engineering/backup.csv").open() as source:
        alerts = [r for r in csv.DictReader(source) if r["arm"] == "priority"]
    municipal = page.locator("#municipal").text_content()
    for field in ("alert_proof180", "alert_n", "window_180", "window_n"):
        assert f"{sum(int(r[field]) for r in alerts):,}" in municipal
    assert f"{sum(int(r['meets']) for r in alerts)} of {len(alerts)} runs" in municipal
    assert page.locator('#municipal a[href="engineering.html#municipal"]').count() == 1
    repo = "https://github.com/yantisj2/LoRaCell"
    assert page.locator("header nav a").count() == 6
    github = page.locator(f'header nav a[href="{repo}"]')
    assert github.inner_text().strip() == "GitHub"
    expand("#build")
    assert page.locator(f'#build a[href="{repo}/blob/main/docs/simulator.md"]').is_visible()
    assert page.locator("#build code").inner_text() == "python3.11 tools/simulate.py"
    for width in (320, 390, 768, 961, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        assert github.is_visible()
        visible()
    page.locator("#build summary").click()
    page.locator('#messaging [href="compare.html"]').click()
    page.locator("#error").wait_for(state="hidden")
    assert page.locator("h1").count() == 1
    assert page.locator("#offered").input_value() == "packed"
    assert page.locator('#compare a[href="#regional"]').is_visible()
    rows = []
    for name in ("compat-before.csv", "compat-handsets.csv"):
        with (SITE / name).open() as source:
            rows.extend(csv.DictReader(source))
    for protocol in ("meshcore", "meshtastic"):
        choose("legacy", protocol)
        for load in ("normal", "surge", "packed", "event"):
            select("offered",load)
            panel = page.locator("#upgrade-results [data-load]:visible")
            assert panel.count() == 1 and panel.get_attribute("data-protocol") == protocol
            for index, boards in enumerate(("0", "2", "3", "4")):
                group = [r for r in rows if (r["protocol"],r["load"],r["boards"],r["sites"]) ==
                         (protocol,load,boards,"4")]
                assert len(group) == 4
                expected = [sum(int(r[key]) for r in group) for key in ("delivered","proof10","proof")]
                row = panel.locator("tbody tr").nth(index)
                assert row.locator("span").all_text_contents() == [f"{n:,}" for n in expected]
            for width in (320,390,768,961,1440):
                page.set_viewport_size({"width":width, "height":850})
                visible()
    with (SITE / "compat-blank.csv").open() as source:
        blocked = list(csv.DictReader(source))
    note = page.locator('#towers p:has(a[href="compat-blank.csv"])').inner_text()
    for protocol in ("meshcore", "meshtastic"):
        for dataset in (rows, blocked):
            sample = [r for r in dataset if (r["sites"], r["protocol"], r["boards"], r["load"]) ==
                      ("4", protocol, "4", "event")]
            assert len(sample) == 4 and sum(int(r["remote"]) for r in sample) == 37131
            assert f"{sum(int(r['proof']) for r in sample) / 37131:.2%}" in note
    page.locator('.subnav a[href="#compare"]').click()
    assert page.url.endswith("#compare")
    assert page.locator("#compare-title").bounding_box()["y"] < 100
    page.locator('.subnav a[href="#controller"]').click()
    page.locator("#controller").wait_for()
    page.goto((SITE / "index.html").as_uri()+"#roaming")
    page.wait_for_url("**/compare.html#roaming")
    page.locator("#roaming").wait_for()
    for group in page.locator("details.study-group").all():
        if group.get_attribute("open") is None:
            group.locator(":scope > summary").click()
    assert page.locator(f'#questions a[href="{repo}/discussions/categories/operator-reports"]').is_visible()
    print("Passed service views, matched tower upgrades and bookmarked comparisons")

    with (SITE / "loracell-stories.csv").open() as source:
        stories=list(csv.DictReader(source))
    assert len(stories)==36
    assert page.locator("#fleetRadios :checked").input_value()=="range"
    assert page.locator("#fleetMix :checked").input_value()=="dynamic"
    assert page.locator("#fleetLoad").input_value()=="event"
    if capture:
        for width,height in [(1440,1210),(390,1190),(320,1280),(768,1260),(1024,1150)]:
            shot("comparison",width,height)
    expand("#history")
    assert page.locator('input[name="topology"]').count()==3
    assert page.locator('input[name="demand"]').count()==4
    for control,default in (("topology","star"),("demand","event")):
        selected=page.locator(f'input[name="{control}"]:checked')
        assert selected.input_value()==default
        forward,back=("ArrowRight","ArrowLeft") if control=="topology" else ("ArrowLeft","ArrowRight")
        selected.focus()
        page.keyboard.press(forward)
        assert selected.input_value()!=default,(control,forward,selected.input_value())
        page.keyboard.press(back)
        assert selected.input_value()==default
    assert page.locator("#advanced").get_attribute("open") is None
    expand(".results-files")
    assert page.locator("#downloads a").count()==69
    assert page.locator("#controller").count()==1
    assert page.locator("#outagePlan").input_value()=="hybrid"
    assert page.locator("#outageLoad").input_value()=="matched-plus"
    assert "98 KiB" in page.locator("#outageMemory").inner_text()
    with (SITE/"loracell-outage.csv").open() as source:
        outage_rows=list(csv.DictReader(source))
    assert len(outage_rows)==32
    expand("#outageMethods")
    for x in outage_rows:
        select("outageLoad",x["traces"]+"-"+x["level"])
        if x["option"]=="base":
            continue
        select("outagePlan",x["option"])
        bars=page.locator("#outageRuns .runPair")
        assert bars.count()==2
        assert bars.last.locator(".pass").count()==int(x["weak_pass"])
        assert bars.last.locator("i").count()==int(x["runs"])
        total=int(x["cut_weak_planned"])
        verified=int(x["cut_weak_verified"])
        results=page.locator("#outageResults tbody tr").last.inner_text()
        assert f"{verified:,} / {total:,}" in results
        assert f"{100*verified/total:.2f}%" in results
        assert f"{int(x['overflow']):,} missed" in page.locator("#outageMemory").inner_text()
        assert x["worst_seed"] in page.locator("#outageWorst").inner_text()
        visible()
    select("outageLoad","matched-plus")
    select("outagePlan","hybrid")
    page.locator("#outageMethods summary").click()
    with (SITE/"loracell-routes.csv").open() as source:
        roaming={r["case"]:r for r in csv.DictReader(source)
                 if r["population"]=="all" and r["radios"]=="28"}
    with (SITE/"loracell-routes-operators.csv").open() as source:
        home={r["case"]:r for r in csv.DictReader(source) if r["prefix"]=="34" and r["radios"]=="28"}
    assert page.locator("nav a[href='#roaming']").count()==1
    for key,cuts in (("transit-one",0),("partition-one",2),("single",1)):
        choose("roamPath",key)
        row=roaming[key]
        assert page.locator("#roamDiagram .breakMark").count()==cuts
        assert page.locator(".receiptMarks i").count()==int(row["first_n"])
        assert page.locator(".receiptMarks .early").count()==int(row["first_proof180"])
        assert f"{row['first_verified']} of {row['first_n']}" in page.locator("#roamOutcome").inner_text()
    for idx,name in enumerate(("closed","downlink-one","downlink-two","downlink-four")):
        row=roaming[name]
        shown=page.locator("#roamCapacity tbody tr").nth(idx).locator("td").all_text_contents()
        assert shown[-1]==f"{100*int(home[name]['resident_60'])/int(home[name]['resident_planned']):.2f}%"
        assert shown[-2]==f"{100*int(row['resident_verified'])/int(row['resident_planned']):.2f}%"
        if idx:
            assert shown[:3]==[f"{row['admitted']} / {row['requested']}",
                               f"{100*int(row['guest_verified'])/int(row['guest_planned']):.2f}%",
                               f"{row['guest_passes']} / {row['runs']}"]
    for cells in (6,16,32,64,128,256):
        select("routeCells",str(cells))
        for networks in (4,16,64,128,256,512):
            select("routeCount",str(networks))
            local,external=(cells-1)*4,(networks-1)*8
            hub=local+external
            sizes=[local,external,hub,hub+local,(hub+local)*networks]
            assert page.locator("#routeMemory dd").evaluate_all("els=>els.map(x=>x.title)")==[
                f"{b:,}–{2*b:,} bytes" for b in sizes]
            assert f"{cells*networks:,} cells" in page.locator("#routeEstimate").inner_text()
    assert "4.99–9.98 KiB" in page.locator("#routeMemory").inner_text()
    assert "2.99–5.98 MiB" in page.locator("#routeMemory").inner_text()
    visible()
    assert page.locator("#layout36 :checked").input_value()=="six-fast"
    assert page.locator("#deadline36 :checked").input_value()=="ten"
    page.evaluate("document.fonts.ready")
    assert page.evaluate("[...document.fonts].some(f => f.family.includes('Schibsted') && f.status === 'loaded')")
    if capture:
        for width in (390,1280):
            page.set_viewport_size({"width":width,"height":900})
            for section in ("migration","storyMap","venues","scale","regional","cadence","limits","delivery","recovery","roaming"):
                page.locator("#"+section).screenshot(
                    path=str(SITE.parent/".impeccable"/"review"/f"{section}-{width}.png"),animations="disabled")
    with (SITE / "loracell-air-venues.csv").open() as f:
        venues=list(csv.DictReader(f))
    with (SITE / "loracell-air-passes.csv").open() as f:
        regions=list(csv.DictReader(f))
    assert len(venues)==21 and len(regions)==50
    with (SITE / "loracell-air-regional.csv").open() as f:
        latest={r["mode"]:r for r in csv.DictReader(f)}
    with (SITE / "loracell-overload.csv").open() as f:
        stress=list(csv.DictReader(f))
    assert len(stress)==144
    def data(name):
        with (SITE / f"loracell-{name}.csv").open() as f:
            return list(csv.DictReader(f))
    levels={r["load"] for r in stress}
    stress=[r for r in stress if r["mode"]=="busy2"]
    stress.extend(r for r in data("assigned") if r["load"] in levels)
    mesh=data("receiver")
    stress.extend(r for r in data("selective") if r["load"] in levels)
    stress.extend(r for r in mesh if r["reach"]=="open")
    assert len(stress)==216
    from collections import Counter,defaultdict
    ledger=data("service-seeds")
    totals=defaultdict(Counter)
    for r in ledger:
        key=tuple(r[k] for k in ("traffic","policy","graph","load","plan"))
        totals[key].update({k:int(v) for k,v in r.items() if v.isdigit()})
    records=[]
    for (traffic,policy,graph,load,plan),t in totals.items():
        assert t["hours"]==8 and t["radios"]%4==0
        r=dict(t,traffic=traffic,policy=policy,graph=graph,load=load,plan=plan,mode=plan,
               local_proof=t["lag_local_proof"],remote_proof=t["lag_remote_proof"])
        r["radios"]//=4
        for k,num,den in (("all_verified","all_verified","all_planned"),("all_delivered","all_delivered","all_planned"),
                          ("remote_proof","lag_remote_proof","lag_remote_n"),("landed","landed","samples"),
                          ("regional60","regional60","regional_wanted")):
            r[k+"_pct"]=100*t[num]/t[den]
        records.append(r)
    for panel,n in (("safe_eight",24),("safe_pair",8)):
        choose("restartSites",panel)
        for i,mode in enumerate(("baseline","first","roster","roster_first","roster_pair")):
            cases=[r for r in data("restart-runs") if r["panel"]==panel and r["mode"]==mode]
            assert len(cases)==n
            proof=sum(int(r["pending_180"]) for r in cases)
            pending=sum(int(r["pending_n"]) for r in cases)
            shown=page.locator("#restartTable tbody tr").nth(i).inner_text()
            assert f"{proof:,} / {pending:,}" in shown and f"{proof/pending:.2%}" in shown
    choose("restartSites","safe_eight")
    for load in ("eighth","event","plus"):
        choose("recoveryLoad",load)
        for g in ("all","star","line","ring"):
            choose("recoveryGraph",g)
            for i,(plan,policy) in enumerate((("range","control"),("range","service"),("range4","control"),("range4","service"))):
                trials=[r for r in records if r["traffic"]=="dynamic" and r["policy"]==policy and r["plan"]==plan
                        and r["load"]==load and (g=="all" or r["graph"]==g)]
                def total(k):return sum(r[k] for r in trials)
                shown=page.locator("#recoverySummary tbody tr").nth(i).inner_text()
                assert f"{total('all_verified')/total('all_planned'):.2%}" in shown
                assert f"{total('passed')} / {len(trials)*4}" in shown
                group=page.locator("#recoveryGroups tbody tr").nth(i).inner_text()
                for t in (10,60,180,600,3600):
                    assert f"{total('listeners'+str(t))/total('regional_wanted'):.2%}" in group
    expand("#recovery details")
    assert page.locator("#recoveryChecks tbody tr").count()==4
    deadlines=[r for r in records if r['traffic']=='dynamic' and r['policy']=='service']
    for load,plan in (("eighth","range"),("event","faster"),("plus","range4")):
        choose("deliveryLoad",load)
        for metric in ("everyone","dm","proof","listeners"):
            choose("deliveryMetric",metric)
            den={"everyone":"posts","listeners":"regional_wanted"}.get(metric,"all_planned")
            for limit in ("10","180","600","60"):
                choose("deliveryClock",limit)
                for name in (plan,"us","mediumfast"):
                    rows=[r for r in deadlines if r["plan"]==name and r["load"]==load]
                    def percent(field):
                        return f"{100*sum(int(r[field]) for r in rows)/sum(int(r[den]) for r in rows):.2f}%"
                    row=page.locator(f'#deliveryChart [data-plan="{name}"]')
                    assert percent(metric+limit) in row.inner_text()
                    assert percent(metric+"3600")==row.locator("b").inner_text()
    expand("#deliveryDetails")
    expand("#deliveryUpgrades")
    assert page.locator("#deliveryChecks tbody tr").count()==4
    paired=[r for r in data('repair-order') if r['plan']=='range4' and r['traffic']=='dynamic']
    assert len(paired)==12
    assert f"{sum(int(r['ordered_passed']) for r in paired)} / 12" in page.locator('#repairOrder').inner_text()
    assert "8,439 DMs/h" in page.locator("#deliveryVerdict").inner_text()
    assert page.locator("#deliveryCounts tbody tr").count()==7
    stories=[r for r in stories if r["mode"]=="busy2"]+data("receiver-opening")
    stories.extend(r for r in stress if r["load"]=="plus" and r["mode"] not in ("busy2","triple"))
    assert len(latest)==13
    assert "94.51%" in page.locator("#cadenceLead").inner_text()
    assert "60.69%" in page.locator("#cadenceLead").inner_text()
    def rounded(r,k):
        return f"{math.floor(int(r[k])/int(r['hours'])+.5):,}"
    expand("#fleetTables")
    expand("#fleetSources")
    dynamic=deadlines
    individual=[r for r in ledger if r["traffic"]=="dynamic" and r["policy"]=="service"]
    steady=[r for r in records if r["traffic"]=="steady" and r["policy"]=="service"]
    assert len(dynamic)==252 and len(steady)==252
    for mix,records in (("steady",steady),("dynamic",dynamic)):
        choose("fleetMix",mix)
        assert page.locator("#fleetLoad option").count()==12
        for graph in ("star","line","ring"):
            choose("fleetGraph",graph)
            for level in ("event","plus"):
                select("fleetLoad",level)
                panel={(r["mode"] if r.get("network","loracell")!="loracell" else r["plan"]):r
                       for r in records if r["graph"]==graph and r["load"]==level}
                assert len(panel)==7
                for plan in ("range","range4","faster","expanded"):
                    choose("fleetRadios",plan)
                    assert sum(map(int,page.locator("#fleetMap text").all_text_contents()))+16==int(panel[plan]["radios"])
                    assert page.locator("#fleetRows table").count()==(4 if mix=="dynamic" else 3)
                    assert page.locator("#fleetRows table").first.locator("tbody tr").count()==7
                    for k in (plan,"us","mediumfast","longfast"):
                        row=panel[k]
                        item=page.locator(f'#fleetChart [data-plan="{k}"]')
                        assert item.locator("b").all_text_contents()[:2]==[rounded(row,col) for col in ("all_delivered","all_verified")]
                        assert str(row["radios"])+" radios" in item.inner_text()
                        for got,(n,d) in zip(item.locator(".bar strong").all_text_contents(),
                                             (("all_verified","all_planned"),("regional60","regional_wanted"))):
                            assert abs(float(got.strip("%"))-100*int(row[n])/int(row[d]))<=.00501
                    if mix=="dynamic":
                        assert "DMs" in page.locator("#fleetSummary").inner_text()
                        assert page.locator("#fleetMap .hotspot").count()==1
                        passes=sum(100*int(r["all_verified"])>=99*int(r["all_planned"]) for r in individual
                                   if (r["graph"],r["plan"],r["load"])==(graph,plan,level))
                        assert f"{passes} of 4 runs" in page.locator("#fleetFinding").inner_text()
                        for k in ("hot","rest"):
                            v=100*int(panel[plan][k+"_ok"])/int(panel[plan][k])
                            assert f"{v:.2f}%" in page.locator("#fleetFinding").inner_text()
                    visible()
    select("fleetLoad","event")
    choose("fleetGraph","star")
    choose("fleetRadios","range")
    for width in (1280,320):
        page.set_viewport_size({"width":width,"height":950})
        for layout in ("shared","ridge","four-fast","six-fast"):
            choose("layout36",layout)
            assert sum(map(int,page.locator("#regionMap text").all_text_contents()))+24==int(latest[layout]["radios"])
            assert page.locator("#regionMap .quiet").count()==24
            assert page.locator("#regionMap .pass").count()==2
            for deadline in ("minute","ten"):
                choose("deadline36",deadline)
                for mode in (layout,"us","mediumfast","longfast"):
                    row=latest[mode]
                    result=page.locator(f'#regionChart [data-mode="{mode}"]')
                    assert result.locator("b").inner_text()==rounded(row,"all_verified")
                    got=result.locator(".bar strong").all_text_contents()
                    want=[100*int(row[k+deadline])/int(row[k+'n']) for k in ("lag_local_","lag_remote_")]
                    assert len(got)==2 and all(abs(float(x[:-1])-y)<=.00501 for x,y in zip(got,want)),(mode,deadline,got,want)
                    air=page.locator(f'#airChart [data-mode="{mode}"]')
                    assert air.locator("strong").inner_text()==f"{float(row['tx_s_h']):,.0f} s"
                visible()
        for cells in (1,2,4):
            choose("accessCells",str(cells))
            for option,lanes,pairs in (("limited",1,1),("parallel",3,1),("spare",1,3)):
                choose("trunks",option)
                row=next(r for r in venues if (r["clients"],r["cells"],r["lanes"],r["pairs"])==
                         ("192",str(cells),str(lanes),str(pairs)))
                assert page.locator("#venueChart .series").count()==4
                assert page.locator("#venueMap .hub").count()==2*cells
                assert page.locator("#venueMap .town").count()==2*lanes
                assert page.locator("#venueMap .path").count()==lanes
                assert page.locator("#venueChart .series").first.locator("b").all_text_contents()==[
                    rounded(row,k) for k in ("all_verified","area_proof","bridge_proof")]
                visible()
        for link in ("pass","bypass"):
            choose("crossing",link)
            for mode in ("shared","lean","boost","ridge"):
                choose("upgrade",mode)
                row=next(r for r in regions if (r["graph"],r["mode"],r["load"])==(link,mode,"uneven"))
                assert page.locator("#scaleMap .hub").count()==6
                assert page.locator("#scaleMap .town").count()==6
                assert page.locator("#scaleMap .quiet").count()==24
                assert page.locator("#scaleMap .pass").count()==1+(link=="bypass")
                assert sum(map(int,page.locator("#scaleMap text").all_text_contents()))+24==int(row["radios"])
                assert page.locator("#scaleChart .series").first.locator("b").all_text_contents()[:2]==[
                    rounded(row,k) for k in ("all_verified","pass_proof")]
                assert page.locator("#radioSteps tbody tr").count()==4
                visible()
    for selector in ("#venueDetail","#scaleDetail","#copies","#regionalDetail","#airDetail","#stressDetail","#peerDetail","#thresholdDetail","#dmDetail","#radioDetail"):
        expand(selector)
    assert page.locator("#regionSteps table").count()==3
    assert page.locator("#airSteps table").count()==2
    assert page.locator("#duplicates table").count()==2
    assert page.locator("#venueSteps table").count()==4
    visible()
    geometry={}
    for width in (1280,375):
        page.set_viewport_size({"width":width,"height":920})
        for graph,edges in (("star",3),("line",3),("ring",4)):
            choose("stressGraph",graph)
            assert page.locator("#stressLoad option").count()==12
            assert page.locator("#thresholdTables tbody tr").count()==12
            for l in ("plus","event"):
                select("radioLoad",l)
                assert page.locator("#radioTable table").first.locator("tbody tr").count()==7
                assert page.locator("#radioTable table").count()==(2 if l=="plus" else 1)
            for l in ("eighth","event","plus"):
                select("dmLoad",l)
                expected=[r for r in data("dm-control") if r["graph"]==graph and r["load"]==l]
                assert page.locator("#dmTable tbody tr").count()==len(expected)==5
                confirmed=page.locator("#dmTable tbody tr td:nth-child(3)").all_text_contents()
                for v,r in zip(confirmed,expected):
                    assert abs(float(v.strip("%"))-100*int(r["confirmed"])/int(r["planned"]))<=.00501
            for l in ("quad","event","plus","double"):
                select("peerLoad",l)
                assert page.locator("#peerTable tbody tr").count()==3
                values=page.locator("#peerTable tbody tr td:nth-child(3)").all_text_contents()
                for k,v in zip(("open","split","relay"),values):
                    ref=next(r for r in mesh if (r["graph"],r["load"],r["reach"],r["mode"])==(graph,l,k,"us"))
                    assert abs(float(v.strip("%"))-float(ref["all_verified_pct"]))<=.00501
            for metric in ("all_verified_pct","throughput","remote_proof_pct","landed_pct"):
                choose("stressMetric",metric)
                assert page.locator("#curve circle").count()==84
                assert page.locator("#stressBreakdown table").first.locator("tbody tr").count()==12
                for level in ("plus","quad"):
                    select("stressLoad",level)
                    for r in dynamic:
                        if (r["graph"],r["load"])!=(graph,level):
                            continue
                        values=page.locator(f'#stressNumbers [data-mode="{r["mode"]}"] td').all_text_contents()
                        assert values[:2]==[rounded(r,k) for k in ("local_proof","remote_proof")]
                        if metric=="throughput":
                            assert values[2]==rounded(r,"all_verified")
                        else:
                            assert abs(float(values[2].strip("%"))-float(r[metric]))<=.00501
                visible()
            page.locator("#curve svg").click(position={"x":40,"y":60})
            assert page.locator("#stressLoad").input_value()!="quad"
            choose("topology",graph)
            for load,extra in (("field",0),("solo",1),("event",4),("plus",4)):
                choose("demand",load)
                figure=page.locator("#storyMap svg")
                assert figure.get_attribute("aria-label")
                for selector,n in ((".path",edges),(".hub",4),(".branch",20),(".quiet",16),
                                   (".town",4),(".upgrade",extra)):
                    assert figure.locator(selector).count()==n,(graph,load,selector)
                links=tuple(figure.locator(".path").evaluate_all("paths => paths.map(p => p.getAttribute('d'))"))
                assert geometry.setdefault(graph,links)==links
                assert str(32+extra) in page.locator("#routeName").inner_text()
                assert page.locator("#storyChart .series").count()==4
                rows=[r for r in stories if r["graph"]==graph and r["load"]==load]
                assert len(rows)==4
                for row in rows:
                    item=page.locator(f'#storyChart .series[data-mode="{row["mode"]}"]')
                    rates=item.locator(".bar strong").all_inner_texts()
                    assert len(rates)==2
                    for shown,key in zip(rates,("all_verified_pct","regional60_pct")):
                        assert abs(float(shown.strip("%"))-float(row[key]))<=.00501,(graph,load,shown)
                    for key in ("all_delivered","all_verified"):
                        expected=math.floor(int(row[key])/int(row["hours"])+.5)
                        assert f"{expected:,}" in item.inner_text(),(graph,load,key,expected)
                    heard=math.floor(int(row['regional60'])/int(row['regional_posts'])+.5)
                    assert f"{heard} of 103" in item.inner_text()
                    assert f"{int(row['radios'])} radios" in item.inner_text()
                    if row['network']!='meshtastic':
                        assert f"{expected:,}" in page.locator('#lead').inner_text()
                tables=page.locator("#storyCounts table")
                chart_modes=["busy2" if r["network"]=="loracell" else r["mode"] for r in rows]
                scaling=tables.first.locator("tbody tr")
                assert scaling.count()==4
                for j,level in enumerate(("field","solo","event","plus")):
                    cohort={("busy2" if r["network"]=="loracell" else r["mode"]):r for r in stories if r["load"]==level and r["graph"]==graph}
                    totals=[int(v.replace(",","")) for v in scaling.nth(j).locator("td").all_text_contents()]
                    assert totals==[math.floor(float(cohort["busy2"]["all_planned_h"])+.5)]+[
                        math.floor(int(cohort[m]["all_verified"])/int(cohort[m]["hours"])+.5) for m in chart_modes]
                for row,record in zip(rows,tables.nth(2).locator("tbody tr").all()):
                    n,s,d,v=(int(row[k]) for k in ("all_planned","submitted","all_delivered","all_verified"))
                    values=[int(v.replace(",","")) for v in record.locator("td").all_text_contents()]
                    assert values==[n,n-s,s-d,d-v,v],values
                assert not re.search(r"\bturns?(/h| per hour|\b)",page.locator("#compare").inner_text(),re.I)
                visible()
            if capture:
                shot(graph,width,1120)
        assert len(set(geometry.values()))==3
    page.set_viewport_size({"width":1280,"height":900})
    expand("#storyDetails")
    expand("#storyDetails details")
    assert page.locator("#storySeeds tbody tr").count()==16
    choose("demand","event")
    assert page.locator("#storySeeds tbody tr").count()==32
    visible()
    expand("#advanced")
    expand("#timing")
    with (SITE / "loracell-pipeline.csv").open() as source:
        runs = list(csv.DictReader(source))
    for r in runs:
        if r["network"] != "loracell":
            continue
        select("load", r["load"])
        select("plan", r["plan"])
        select("mode", r["mode"])
        assert page.locator("#ring .upgrade").count()=={"one":1,"town":4}.get(r["plan"],0)
        for metric in ("same", "proof", "proof10", "proof60", "ok", "minute", "ten"):
            select("metric", metric)
            bars = page.locator("#chart .series").first.locator(".bar strong")
            for i, scope in enumerate(("local", "remote")):
                expected = float(r[f"{scope}_{metric}_pct"])
                actual = float(bars.nth(i).inner_text().strip("%"))
                assert abs(actual - expected) <= .00501, (actual, expected)
        assert page.locator("#chart .meshcore").count() == 1
        assert page.locator("#chart .meshtastic").count() == 2
        visible()
    for option in page.locator("#network option").all():
        select("network", option.get_attribute("value"))
        for scope in ("local", "remote"):
            select("scope", scope)
            assert page.locator("#trials tbody tr").count() > 0
            visible()
    for details in page.locator("#timing details").all():
        details.locator("summary").click()
        if page.locator("#holdout").is_visible():
            with (SITE / "loracell-pipeline-holdout.csv").open() as source:
                rows = list(csv.DictReader(source))
            rendered = page.locator("#holdout tbody tr").all()
            assert len(rows) == len(rendered) == 4
            for row, tr in zip(rows, rendered):
                cells = tr.locator("td").all_inner_texts()
                assert cells[0] == row["mode"].title()
                assert cells[3] == f"{int(row['all_verified']):,} / {int(row['all_planned']):,}"
                for i, k in ((1, "local_ten_pct"), (2, "remote_ten_pct"), (4, "landed_pct")):
                    assert abs(float(cells[i].strip("%")) - float(row[k])) <= .00501
        if page.locator("#stress").is_visible():
            select("stress", "field")
            assert page.locator("#sensitivity tbody tr").count() == 9
        visible()
        details.locator("summary").click()
    expand("#backbone")
    for scenario in ("event town", "field split", "event split"):
        select("outage", scenario)
        for graph, n in (("star", 3), ("line", 3), ("ring", 4), ("mesh", 6)):
            select("graph", graph)
            for cut in (False, True):
                page.locator("#cut").set_checked(cut)
                assert page.locator("#cutmap .path").count() == n - cut
                assert page.locator("#impact tbody tr").count() == 4
                visible()
    with (SITE / "loracell-backbones.csv").open() as source:
        backbones = list(csv.DictReader(source))
    for load in ("field", "event"):
        select("graphload", load)
        for metric in page.locator("#graphmetric option").all():
            key = metric.get_attribute("value")
            select("graphmetric", key)
            cells = page.locator("#topologies .bar strong").all_inner_texts()
            expected = [float(row[key]) for mode in (
                "chain" if load == "field" else "third", "us", "longfast", "mediumfast"
            ) for graph in ("star", "line", "ring", "mesh") for row in backbones
                if row["load"] == load and row["mode"] == mode and row["graph"] == graph]
            assert len(cells) == len(expected) == 16
            for got, want in zip(cells, expected):
                assert abs(float(got.strip("%")) - want) <= .00501
            visible()
    expand("#radios")
    for load in ("field", "sensors", "solo", "event", "coastal", "busy"):
        select("tier", load)
        for sort in ("radios", "town_landed_pct", "peak_queue", "all_ten_pct"):
            select("sort", sort)
            assert page.locator("#planes tbody tr").count() >= 4
            visible()
    # The one-route and one-group links should reproduce the figures on the home page.
    paper = "loracell-2g-v1.pdf"
    assert "2G first edition" in page.locator("#paper").inner_text()
    assert "17 pages" in page.locator("#paper").inner_text()
    assert "99.16%" in page.locator("#questions").inner_text()
    assert not page.locator('a[href$="scaling-v1.pdf"]').count()
    assert page.locator('footer small a[href="loracell-1g-scaling-v2.pdf"]').count() == 1
    assert (SITE/paper).read_bytes() == (SITE.parents[2]/"papers"/paper).read_bytes()
    assert page.locator(f'#paper [download][href="{paper}"]').count()==1
    assert page.locator(f'#compare [href="{paper}"]').count()==1
    examples=page.locator("#gateways .cases a").evaluate_all("nodes=>nodes.map(el=>el.href)")
    assert len(examples)==3
    for i,(mode,plan,label) in enumerate((("us","shortcut","58.0% to 91.1%"),
                                          ("mediumfast","groups","44.3% to 69.5%"))):
        page.goto(examples[i])
        assert page.locator(f'a[href="{paper}"]').count()==2
        assert page.locator("#gwMode").input_value()==mode
        assert page.locator("#gwPlan").input_value()==plan
        assert label in page.locator("#busy-route").inner_text()
        visible()
    page.goto(examples[2])
    assert "2,852" in page.locator("#throughput").inner_text()
    assert page.locator("#directions tbody tr").count()==6
    assert page.locator("#midpoints tbody tr").count()==3
    for kind,label in (("group","Meshtastic"),("contact","LoRaCell"),("tunnel","MeshCore")):
        choose("path",kind)
        assert page.locator("#right-client").text_content()==label
    with (SITE/"loracell-transition.csv").open() as f:
        stages={(r["level"],r["plan"],r["share"]):r for r in csv.DictReader(f)}
    for demand in ("plus","event","ten"):
        select("demand",demand)
        for strategy in ("shared","phased"):
            select("strategy",strategy)
            buttons=page.locator("#flow button")
            assert buttons.count()==(7 if demand=="plus" else 6)
            for button in buttons.all():
                button.click()
                share=button.get_attribute("data-share")
                row=stages[demand,"shared" if share=="100" else strategy,share]
                assert button.get_attribute("aria-pressed")=="true"
                assert f"{row['adopted']} of 352" in page.locator("#selection").inner_text()
                assert int(button.locator("b").inner_text().replace(",",""))==math.floor(float(row["gateway_planned_h"])+.5)
                values=page.locator("#outcomes dd").all_text_contents()
                for v,key in zip(values,("native_pct","sensors_pct","alarm_pct","region_60","event_60")):
                    if row[key]:
                        assert abs(float(v.strip("%"))-float(row[key]))<=.00501
                    else:
                        assert v=="No native DMs"
                if row["eligible_runs"]!="0":
                    assert f"{row['all_checks_runs']} of 8 passed" in page.locator("#guardrails").inner_text()
    page.goto(page.locator("#pilot .cases a").last.evaluate("a=>a.href"))
    assert page.locator("#flow [aria-pressed=true]").get_attribute("data-share")=="75"
    assert "regional reach" in page.locator("#operator-note").inner_text()
    for d in page.locator("#rollout details").all():
        d.locator("summary").click()
    for width in (320,360,390,440,541,760,768,921,961,1024,1151,1440):
        page.set_viewport_size({"width":width,"height":850})
        visible()
    assert page.locator("#paths a[href='#ble']").count() >= 1
    assert page.locator("#ble .ble-results dd").all_text_contents() == ["94.53%", "94.06%", "80.83%"]
    assert "1,920 DMs" in page.locator("#ble").inner_text()
    assert "768 sensor reports" in page.locator("#ble").inner_text()
    assert page.locator("#ble a[download]").get_attribute("href") == "hotspot-trials.csv"
    fallback = page.locator("#chat").inner_text()
    for phrase in ("Switch back to the local mesh", "Switch manually", "stay separate", "pending receipts"):
        assert phrase in fallback
    print("Passed proposal, three gateway paths, migration scenarios and source totals")
    with (SITE / "loracell-migration.csv").open() as f:
        gateway_rows = list(csv.DictReader(f))
    for mode in ("us","mediumfast"):
        select("gwMode",mode)
        for engine in ("lan","joint"):
            select("gwEngine",engine)
            for case in ("normal","surge","packed"):
                select("gwCase",case)
                available = page.locator("#gwPlan option").evaluate_all("els => els.map(e => e.value)")
                assert "shared" in available and "ring" in available
                for key in available:
                    select("gwPlan",key)
                    variant = key+"-paced" if engine=="joint" and not key.endswith("-bundled") else key
                    r, = (x for x in gateway_rows if (x["engine"],x["case"],x["mode"],x["plan"])
                          ==(engine,case,mode,variant))
                    vals = page.locator("#gwReading .series strong").all_text_contents()
                    assert len(vals)==10
                    for k,v in zip(("arrived_pct","first_pct","proof10_pct","proof60_pct","group60_pct"),vals[1::2]):
                        assert abs(float(v.strip("%"))-float(r[k]))<=.0501
    expand("#gwMethods")
    for w in (320,390,768,1280):
        page.set_viewport_size({"width":w,"height":900})
        visible()
    print("Passed operator migration options and verified gateway charts against saved runs")

    page.goto((SITE / "compare.html").as_uri()+"#data")
    page.locator("#error").wait_for(state="hidden")
    for link in page.locator("#downloads a").all():
        expand(".results-files")
        if page.context.browser.browser_type.name == "webkit":
            # WebKit treats separate local files as cross-origin and opens CSVs.
            source = SITE / link.get_attribute("href")
            link.click()
            page.wait_for_url(source.as_uri())
            page.go_back()
            continue
        with page.expect_download() as pending:
            link.click()
        download = pending.value
        assert download.path().read_bytes() == (SITE / download.suggested_filename).read_bytes()
    for width in (320, 375, 390, 430, 640, 768, 921, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        visible()
    print("Passed all interactive comparisons, load curves, delivery rates, airtime, CSVs and page widths")

    page.locator('a[href="operators.html"]').click()
    page.locator(".route-note .tunnel").wait_for()
    for width in (320, 390, 768, 961, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        for route in ("existing", "native", "tunnel"):
            page.locator(f'input[value="{route}"]').check()
            assert page.locator(".route-note p:visible").count() == 1
            assert page.locator(f".route-note .{route}").is_visible()
            visible()
    with (SITE / "loracell-outage.csv").open() as source:
        busy = {r["option"]: r for r in csv.DictReader(source)
                if r["traces"] == "matched" and r["level"] == "plus"}
    page.locator('a[href="#diagnostics"]').click()
    notes = page.locator("#diagnostics").inner_text()
    for phrase in ("16-byte", "50-byte", "7 of 180", "Available now in the field prototype",
                   "Planned SD-WAN management console"):
        assert phrase in notes
    receipts = page.locator("#receipts").inner_text()
    for index, option in enumerate(("base", "hybrid")):
        row = busy[option]
        planned = int(row["cut_weak_planned"])
        missing = planned - int(row["cut_weak_verified"])
        assert f"{planned:,} planned" in receipts and f"{missing} missing" in receipts
        assert page.locator(".losses progress").nth(index).get_attribute("value") == str(missing)
    restored = int(busy["hybrid"]["before_restore"])
    assert f"{restored / planned:.2%}" in receipts
    assert "3,880 to 4,040" in page.locator("#capacity").inner_text()
    page.locator('header a[href="compare.html"]').click()
    page.locator("#error").wait_for(state="hidden")
    print("Passed operator guide routes and outage counts")

    page.locator("a.status").click()
    page.locator("#step-heading").wait_for()
    assert page.url.endswith("designer.html")
    assert page.locator(".tower").count() == 6
    assert "1,680" in page.locator("#estimate").inner_text()

    def tower(name):
        page.locator(f'[data-tower="{name}"]').click()

    def step(index):
        page.locator("#steps button").nth(index - 1).click()

    def cross(n):
        assert page.locator(".estimate-labels b").last.inner_text() == str(n)
        visible()

    page.locator('[data-name="region"]').fill("Bridge & Valley")
    page.locator('[data-name="0"]').fill("North <Club>")
    page.locator('[data-add="0"]').click()
    assert page.locator(".district strong").first.inner_text() == "North <Club>"
    assert page.locator(".tower").count() == 7
    for side in [0, 1]:
        page.locator(f'[data-count="{side}"]').select_option("6")
    assert page.locator(".tower").count() == 12
    assert page.locator("[data-add]").last.is_disabled()
    page.locator("#next").click()
    tower("A1")
    tower("A3")
    assert "A3" in page.locator("#estimate .warning").inner_text()
    tower("A3")
    tower("A1")
    assert page.locator(".tower.isolated").count() == 0
    page.locator("#next").click()
    page.locator("[data-pair]").click()
    cross(520)
    page.locator('[data-cut="0"]').click()
    cross(0)
    page.locator('[data-cut="0"]').click()
    tower("B3")
    tower("A3")
    cross(840)
    assert page.locator(".peer-line").count() == 2
    if capture:
        shot("designer-peering", 1280, 960)
    page.locator('[data-cut="0"]').click()
    cross(520)
    assert page.locator(".link-no.cut").count() == 1
    page.locator("#next").click()
    def allowed(status):
        assert page.locator("#decision strong").inner_text() == ("Allowed" if status else "Denied")
    allowed(True)
    page.locator("#dm").uncheck()
    cross(0)
    allowed(False)
    page.locator("#dm").check()
    select("request", "roaming")
    allowed(False)
    page.locator("#roaming").check()
    allowed(True)
    select("groups", "2")
    select("request", "group3")
    allowed(False)
    select("request", "group2")
    allowed(True)
    page.locator("#block").click()
    allowed(False)
    page.locator("#client").fill("34/01207")
    assert page.locator("#block").is_disabled()
    allowed(False)
    page.locator("#client").fill("17/1207")
    allowed(True)
    page.locator("#client").fill("34/32768")
    assert page.locator("#block").is_disabled()
    page.locator("[data-allow]").click()
    page.locator("#next").click()
    assert "Bridge & Valley" in page.locator("#step-heading").inner_text()
    assert "10 visitor" in page.locator("#editor").inner_text()
    for i in (5, 4, 3, 2, 1):
        step(i)
        for width in (320, 390, 768, 911, 1280):
            page.set_viewport_size({"width":width,"height":820})
            visible()
    page.locator('[data-count="0"]').select_option("2")
    cross(0)
    step(3)
    page.locator('[data-cut="0"]').click()
    cross(280)
    page.locator('[data-unpair="0"]').click()
    cross(0)
    assert not errors, errors
    # Continue from the wizard. Changing pages must preserve the operator's plan.
    page.locator("a.cap-entry").click()
    page.locator("#target").wait_for()
    select("target", "B2")
    page.locator('[data-size="2"]').click()
    page.locator(".actions a").click()
    step(5)
    assert "Bridge & Valley" in page.locator("#step-heading").inner_text()
    assert page.locator('[data-tower="B2"] small').inner_text() == "×2"

    # A fresh visit has a ready-to-test constrained link.
    page.goto((SITE / "index.html").as_uri())
    page.locator('a[href="designer.html#capacity"]').first.click()
    page.locator("#target").wait_for()
    assert "3,880" in page.locator(".radio-summary").inner_text()
    for expected in ("4,040", "4,200"):
        page.locator("button.suggested").click()
        assert expected in page.locator(".radio-summary").inner_text()
    tower("A2")
    page.locator('[data-size="2"]').click()
    assert "19 radios" in page.locator(".radio-summary").inner_text()
    assert "4,410" in page.locator(".radio-summary").inner_text()
    select("profile", "venue")
    assert "14,060" in page.locator(".radio-summary").inner_text()
    select("target", "A1-A2")
    for width in (320, 375, 390, 430, 640, 768, 911, 1024, 1440):
        page.set_viewport_size({"width":width,"height":850})
        visible()
    page.locator("#base").click()
    select("profile","regional")
    assert "3,880" in page.locator(".radio-summary").inner_text()
    assert not errors, errors
    print("Passed designer backhaul, peering, outage, ACL and group checks")
    page.locator('header a[href="engineering.html"]').click()
    page.locator('#municipal').wait_for()
    assert page.locator("h1").count() == 1
    assert page.locator('a[href="engineering.csv"]').count() > 0
    assert (SITE / "engineering.csv").read_bytes() == (SITE.parents[2] / "docs/capacity/engineering.csv").read_bytes()
    for width in (320, 390, 768, 961, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        visible()
    print("Passed engineering guide widths and source download")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=["chromium", "webkit"], default="chromium")
    parser.add_argument("--capture", action="store_true",help="save local review screenshots")
    args = parser.parse_args()
    with sync_playwright() as api:
        browser = getattr(api, args.browser).launch()
        page = browser.new_page()
        # WebKit's native offline emulation also rejects file:// navigation.
        page.route("http*://**/*", lambda route: route.abort())
        exercise(page,args.capture)
        browser.close()
