# Copyright (c) 2026 Jonathan Yantis. MIT. Simulation data CC BY 4.0.
"""Build search metadata and short, source-linked summaries without a network."""
import csv
import hashlib
import io
import json
import re
import struct
import towers
from xml.etree import ElementTree
from html import unescape

BASE = "https://loracell.net/"
AUTHOR = "Jonathan Yantis"
PAPER = dict(title="Planning a shared LoRa network", author=AUTHOR,
             edition=1, status="2G first edition", date="2027-01-01",
             pages=17, url=BASE + "loracell-2g-v1.pdf")
CSV = "loracell-repair-order.csv"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
SCOPE = ("LoRaCell 2G (TDMA) is a proposed multi-protocol standard for LPWAN sensors and reliable messaging over LoRa. "
         "Network capacity, field coverage and gateway interoperability remain unverified on deployed networks.")
PAGES = {
    "index": ("Which services can share a network?",
              "The proposal combines messaging, an optional ATAK profile, municipal alerts and LPWAN "
              "sensors. Fixed-channel gateways carry selected MeshCore or Meshtastic traffic on spare airtime."),
    "engineering": ("How should an operator size a busy network?",
                    "Check cell access, backhaul and return receipts separately. Reserve capacity for "
                    "authorized alerts and urgent messages, then measure how much routine work still arrives."),
    "compare": ("What does a confirmation mean?",
              "A recipient receipt must return to the sender. Count every planned direct message, "
              "including replies that never started because an earlier message was lost."),
    "operators": ("Which in-band diagnostics can operators use today?",
                  "The field prototype supports authenticated snapshots and one-minute watches from the tower CLI. "
                  "A LoRaCell client returns a 16-byte summary or a 50-byte extended report. "
                  "A T096 with a visit saved over USB can resume listening after reboot once GNSS time confirms the visit is still valid. "
                  "The optional SD-WAN management console is planned."),
    "compatibility": ("Can a LoRaCell 2G user roam back to MeshCore or Meshtastic?",
                      "Outside LoRaCell coverage, switch manually to a radio on the local mesh. "
                      "A reachable, trusted gateway can relay approved DMs and group posts to LoRaCell 2G. "
                      "Identities stay separate. Gateway acceptance alone does not prove recipient delivery."),
    "designer": ("What does the regional designer estimate?",
                 "It estimates direct message capacity including return receipts. Try a peering link "
                 "failure and check the return path. The model assumes usable links and fixed background traffic."),
}


LEDGER = "loracell-service-seeds.csv"
LAYOUTS = {
    "range": (24, "One radio at each site."),
    "range4": (28, "Each hub gets a second radio."),
    "faster": (36, "Three radios per hub and two per town. One town radio serves clients."),
    "expanded": (48, "Five radios per hub and three per town. Two town radios share private downlinks."),
}


def results(assets):
    # service.attach has already checked the paired traces against the original trials.
    def trials(file):
        for row in csv.DictReader(io.StringIO(assets[file].decode())):
            if (row["traffic"], row["load"], row.get("policy", "service")) == ("dynamic", "plus", "service"):
                yield row

    original = list(trials(LEDGER))
    replay = list(trials(CSV))
    layouts = []
    for plan, (radios, placement) in LAYOUTS.items():
        sample = [r for r in original if r["plan"] == plan]
        paired = [r for r in replay if r["plan"] == plan]
        if len(sample) != 12 or len(paired) != 12:
            raise ValueError("Expected twelve paired runs for " + plan)

        def total(column):
            return sum(int(r[column]) for r in sample)

        planned = total("all_planned")
        if planned != 8439 * total("hours"):
            raise ValueError("Unexpected offered workload")
        baseline = dict(delivered=total("all_delivered"), confirmed=total("all_verified"),
                        confirmed_within_60s=total("proof60"), passed=total("passed"))
        ordered = dict(confirmed=sum(int(r["ordered_all_verified"]) for r in paired),
                       passed=sum(int(r["ordered_passed"]) for r in paired))
        layouts.append(dict(radios=radios, placement=placement, planned=planned,
                            original=baseline, oldest_first=ordered))
    return dict(scope=SCOPE, paper=PAPER, source=BASE + CSV, original_source=BASE + LEDGER,
                license=LICENSE, creator=AUTHOR, planned_per_hour=8439,
                scenario="Archived LoRaCell comparison, 24 sites, 416 clients, demand shifting between towns, four runs each on star, line and ring networks.",
                threshold_percent=99, deadline="One hour from the opening direct message in each conversation.",
                definitions=dict(planned="All six planned turns count even if an earlier loss prevents a reply.",
                                 delivered="Messages that reached the recipient.",
                                 confirmed="Receipts returned to the sender by the conversation deadline.",
                                 passed="Runs with at least 99% of planned direct messages confirmed by the deadline.",
                                 oldest_first="Paired replay that serves the oldest transmission first when retries tie."),
                runs_per_layout=12, layouts=layouts)


def graph(page, image):
    person = {"@id": BASE + "#jonathan-yantis"}
    site = {"@id": BASE + "#website"}
    project = {"@id": BASE + "#project"}
    paper = {"@id": PAPER["url"] + "#article"}
    dataset = {"@id": BASE + "#repair-order"}
    url = page["canonical"]
    nodes = [
        {**person, "@type": "Person", "name": AUTHOR},
        {**site, "@type": "WebSite", "name": "LoRaCell 2G (TDMA)", "alternateName": "LoRaCell",
         "publisher": person, "url": BASE, "inLanguage": "en"},
        {**project, "@type": "Project", "name": "LoRaCell 2G (TDMA)", "description": SCOPE, "url": BASE, "member": person},
        {"@id": url + "#webpage", "@type": "WebPage", "url": url, "name": page["title"],
         "description": page["description"], "inLanguage": "en", "isPartOf": site,
         "about": project, "author": person, "image": image},
    ]
    if url == BASE:
        nodes[-1]["mentions"] = [paper, dataset, {"@id": BASE + "#native-delivery"}]
        nodes.append({"@type": "Dataset", "@id": BASE + "#native-delivery", "url": BASE + "compare.html#delivery",
                      "name": "Archived LoRaCell direct message delivery simulations", "creator": person, "license": LICENSE,
                      "description": "Simulated deliveries and receipts for 416 clients across 24 sites. Each trial counts every planned message, including replies that could not start.",
                      "distribution": {"@type": "DataDownload", "contentUrl": BASE + LEDGER, "encodingFormat": "text/csv"}})
        nodes.extend([
            {**paper, "@type": "ScholarlyArticle", "url": PAPER["url"], "headline": PAPER["title"],
             "author": person, "datePublished": PAPER["date"], "version": str(PAPER["edition"]),
             "creativeWorkStatus": PAPER["status"], "license": LICENSE, "inLanguage": "en",
             "pageStart": 1, "pageEnd": PAPER["pages"], "encodingFormat": "application/pdf", "about": project},
            {**dataset, "@type": "Dataset", "url": BASE + "compare.html#deliveryUpgrades", "creator": person, "license": LICENSE,
             "name": "Archived LoRaCell paired retry order simulations",
             "description": "Paired simulations compare receipt counts and the number of runs reaching 99% confirmation when tied retries use the oldest transmission first.",
             "distribution": {"@type": "DataDownload", "contentUrl": BASE + CSV, "encodingFormat": "text/csv"}},
        ])
    else:
        nodes[-1]["breadcrumb"] = {
            "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "LoRaCell 2G (TDMA)", "item": BASE},
                {"@type": "ListItem", "position": 2, "name": page["title"], "item": url},
            ]}
    if url == BASE + "compare.html":
        for file, name in (("compat-before.csv", "Original shared channel"),
                           ("compat-handsets.csv", "Scheduled tower upgrades")):
            nodes.append({"@type": "Dataset", "@id": BASE + file + "#dataset",
                          "url": url + "#towers", "name": name + " · Handset simulations",
                          "creator": person, "license": LICENSE,
                          "description": "Cross-site direct message delivery and returned receipts for matched "
                                         "MeshCore US and Meshtastic MediumFast workloads.",
                          "distribution": {"@type": "DataDownload", "contentUrl": BASE + file,
                                           "encodingFormat": "text/csv"}})
    return {"@context": "https://schema.org", "@graph": nodes}


def update_head(html, stem, page):
    head, end, body = html.partition("</head>")
    start = "  <!-- Generated by discovery.py -->"
    finish = "  <!-- End discovery -->"
    if start in head:
        before, _, rest = head.partition(start)
        if finish not in rest:
            raise ValueError("Incomplete discovery block")
        head = before + rest.split(finish, 1)[1].removeprefix("\n")
    image = re.search(r'<meta property="og:image" content="([^"]+)">', head)[1]
    schema = json.dumps(graph(page, image), ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return head + f'''{start}
  <meta name="author" content="{AUTHOR}">
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
  <meta property="og:locale" content="en_US">
  <meta property="og:image:secure_url" content="{image}">
  <link rel="icon" type="image/x-icon" sizes="16x16 32x32 48x48 64x64" href="favicon.ico">
  <link rel="icon" type="image/png" sizes="96x96" href="favicon-96x96.png">
  <link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png">
  <script>
    // WebKit blocks manifest requests from offline file URLs.
    if (location.protocol === "https:" || location.protocol === "http:") {{
      const link = document.createElement("link");
      link.rel = "manifest";
      link.href = "site.webmanifest";
      document.head.append(link);
    }}
  </script>
  <link rel="sitemap" type="application/xml" href="{BASE}sitemap.xml">
  <link rel="describedby" type="text/plain" href="{BASE}llms.txt" title="LoRaCell guides and evidence">
  <link rel="describedby" type="application/json" href="{BASE}results.json" title="Paired simulation results">
  <link rel="describedby" type="application/json" href="{BASE}agent-formats.json" title="Available summaries">
  <link rel="alternate" type="text/markdown" href="{BASE}{stem}.md" title="Markdown summary">
  <link rel="alternate" type="application/json" href="{BASE}{stem}.json" title="JSON summary">
  <script type="application/ld+json">{schema}</script>
{finish}
''' + end + body


def ble_summary(assets):
    """One cohort of the isolated two-hotspot experiment, paired across link settings."""
    rows = list(csv.DictReader(io.StringIO(assets["hotspot-trials.csv"].decode())))
    trials = {}
    html = ['<dl class="ble-results">']
    for sf in (7, 9, 10):
        group = [r for r in rows if (r["scenario"], r["mode"], r["sf"], r["clients_per_gateway"])
                 == ("mixed", "batch", str(sf), "4")]
        seeds = {r["seed"] for r in group}
        if (len(group) != 8 or len(seeds) != 8 or (trials and seeds != trials[7]["seeds"]) or
                any((r["slot_ms"], r["joined"], r["offered_dm"], r["offered_samples"])
                    != ("300", "8", "240", "96") for r in group)):
            raise ValueError("BLE workload changed, review gateway copy")
        totals = {k:sum(int(r[k]) for r in group)
                  for k in ("dm10", "offered_dm", "confirmed", "samples", "offered_samples")}
        if not (totals["confirmed"] == totals["offered_dm"] and totals["samples"] == totals["offered_samples"]):
            raise ValueError("BLE delivery totals changed, review gateway results")
        pct = f'{100 * totals["dm10"] / totals["offered_dm"]:.2f}%'
        html.append(f'<div><dt>SF{sf}</dt><dd><i aria-hidden="true" style="--share:{pct}"></i>{pct}</dd></div>')
        trials[sf] = {"seeds":seeds, "pct":pct}
    html.append('</dl>')
    result = (f'At each setting, all {totals["confirmed"]:,} DMs returned receipts within three minutes '
              f'and all {totals["samples"]:,} sensor reports reached the tower.')
    html.append(f'<p>{result}</p>')
    summary = ("In a separate simulation, two BLE gateways each served four clients. "
               f'The share of DMs delivered in ten seconds was {trials[7]["pct"]} at SF7, '
               f'{trials[9]["pct"]} at SF9 and {trials[10]["pct"]} at SF10. ' + result)
    return "\n          ".join(html), summary



def build(public, assets):
    output = {}

    def write(name, value):
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
        output[name] = value.encode()

    # A new page must never load the previous simulator data, code or CSS
    # from a browser or edge cache. Keep file:// and relative URLs working.
    def asset_url(match):
        attr, name = match.groups()
        content = assets[name] if name in assets else (public / name).read_bytes()
        version = hashlib.sha256(content).hexdigest()[:16]
        return f'{attr}="{name}?v={version}"'

    trials = towers.matched(assets)
    data = results(assets)
    write("results.json", data)
    layout = data["layouts"][1]
    counts = layout["original"]
    finding = (f"In the archived study at 8,439 planned direct messages per hour across 24 sites, 28 radios delivered "
               f"{counts['delivered']:,} of {layout['planned']:,} planned messages. Senders got "
               f"{counts['confirmed_within_60s']:,} receipts within a minute and {counts['confirmed']:,} "
               "by the deadline one hour after each conversation began. With both 24 and 28 radios, "
               "9/12 runs reached 99% confirmation. Serving the oldest transmission first on tied retries "
               "reduced both to 8/12. With 36 radios, 0/12 reached 99% in either test. With 48, 10/12 did. "
               "Where the radios serve clients matters as well as how many are installed.")
    before = trials["meshcore", "packed", "0"]
    after = trials["meshcore", "packed", "2"]
    upgrade = (f"At four simulated sites with 96 handsets, MeshCore US returned {before['proof']:,} "
               f"receipts within 60 seconds on the original channel and {after['proof']:,} with two "
               f"radios per upgraded site. Each layout had {before['remote']:,} planned cross-site DMs. "
               "Only the upgraded sites also served native clients. Radio compatibility remains unverified.")
    ble_html, ble_text = ble_summary(assets)
    examples = {
        "index": ("The simulated backup route returned 18,430 of 18,432 alert receipts within 180 seconds. "
                  "Twenty-three of twenty-four runs met the 99.9% target. One missed uplink cost two destinations.",
                  "Explore municipal service", "#municipal"),
        "engineering": ("With a backup link, 18,430 of 18,432 alert copies were confirmed within 180 seconds. "
                        "Twenty-three of twenty-four simulated runs met the 99.9% delivery target.",
                        "Inspect municipal service tiers", "engineering.html#municipal"),
        "compare": (upgrade, "Compare handset receipts", "compare.html#towers"),
        "operators": ("In 32 simulated outages, conversations opened during a 15-minute break and involving "
                      "a weak client accounted for 31,572 planned direct messages. Home rescue returned 315 "
                      "additional receipts by the one-hour deadline. Only 71.76% were confirmed before restoration.",
                      "Check receipt deadlines", "operators.html#receipts"),
        "compatibility": ("In one simulated MeshCore exchange, 1,914 of 1,920 acknowledgements returned "
                          "within a minute, but only 1,864 messages reached the LoRaCell recipient in that time. " + ble_text,
                          "Follow a gateway message", "compatibility.html#chat"),
        "designer": ("In the 12-tower example, adding a dedicated radio at each hub raises the estimate "
                     "from 3,880 to 4,040 direct messages per hour. This assumes adequate isolation. "
                     "Check the remaining links before expecting a similar increase elsewhere.",
                     "Review the example and assumptions", "operators.html#capacity"),
    }
    links = [f"[Engineering data]({BASE}engineering.csv) · {AUTHOR} · CC BY 4.0",
             f"[Mesh comparison]({BASE}compare.html) · [Original route]({BASE}compat-before.csv) · "
             f"[Tower upgrades]({BASE}compat-handsets.csv) · {AUTHOR} · CC BY 4.0",
             f"[{PAPER['title']}]({PAPER['url']}) · {AUTHOR} · {PAPER['status']} · 1 January 2027 · {PAPER['pages']} pages",
             f"[Simulated deliveries and receipts]({BASE}results.json)",
             f"[Original trials]({BASE}{LEDGER}) · {AUTHOR} · CC BY 4.0",
             f"[Paired retry CSV]({BASE}{CSV}) · {AUTHOR} · CC BY 4.0"]
    formats = []
    guides = []
    for stem, (question, answer) in PAGES.items():
        name = stem + ".html"
        html = re.sub(r'(src|href)="([\w.-]+\.(?:js|css))(?:\?v=[a-f0-9]+)?"',
                      asset_url, (public / name).read_text())
        url = BASE if stem == "index" else BASE + name
        title = unescape(re.search(r"<title>(.*?)</title>", html)[1])
        description = unescape(re.search(r'<meta name="description" content="([^"]+)">', html)[1])
        example, label, section = examples[stem]
        page = dict(canonical=url, title=title, description=description, scope=SCOPE, question=question,
                    answer=answer, simulation=example, details=BASE + section,
                    results=BASE + "results.json", paired_replay=BASE + CSV, paper=PAPER)
        if stem == "compatibility":
            start, end = "<!-- BLE results -->", "<!-- End BLE results -->"
            if html.count(start) != 1 or html.count(end) != 1:
                raise ValueError("Missing BLE study on gateway page")
            html = html.split(start)[0] + start + "\n          " + ble_html + "\n          " + end + html.split(end)[1]
            page["ble"] = dict(url=BASE + "compatibility.html#ble", data=BASE + "hotspot-trials.csv")
        write(name, update_head(towers.render(html, stem, trials), stem, page))
        write(stem + ".json", page)
        if stem == "compatibility":
            example += f" [BLE gateway]({page['ble']['url']}) · [Trials]({page['ble']['data']})"
        write(stem + ".md", "\n\n".join([f"# [{title}]({url})", description, SCOPE, "## " + question, answer,
                                        "## Planning example", example, f"[{label}]({BASE}{section})",
                                        "## Research", *links]) + "\n")
        guides.append(f"[{title}]({url}) · {description}")
        formats.append(dict(canonical=url, markdown=BASE + stem + ".md", json=BASE + stem + ".json"))
    write("agent-formats.json", dict(scope=SCOPE, summaries=formats, results=BASE + "results.json", index=BASE + "llms.txt"))
    write("llms.txt", "# LoRaCell 2G (TDMA)\n\n> " + SCOPE + "\n\n## Guides\n\n- " + "\n- ".join(guides)
          + "\n\n## Research\n\n" + upgrade + "\n\n" + finding + "\n\n- " + "\n- ".join(links)
          + f"\n- [Page summaries in Markdown and JSON]({BASE}agent-formats.json)\n")
    urls = [entry["canonical"] for entry in formats] + [PAPER["url"]]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{url}</loc><lastmod>{PAPER['date'] if url == PAPER['url'] else '2027-01-01' if url in (BASE, BASE+'compare.html', BASE+'engineering.html', BASE+'compatibility.html', BASE+'operators.html') else '2026-12-31'}</lastmod></url>\n" for url in urls) + "</urlset>\n")
    write("site.webmanifest", dict(name="LoRaCell 2G (TDMA)", short_name="LoRaCell", display="browser", start_url="/",
          theme_color="#f7f8f4", background_color="#f7f8f4",
          icons=[dict(src=f"icon-{s}.png", sizes=f"{s}x{s}", type="image/png") for s in (192, 512)]))
    protected = ["/*.pdf", "/*.csv", "/*.js$", "/*.js?", "/results.json", "/operators.", "/compare.", "/engineering.", "/compatibility.", "/designer."]
    write("robots.txt", "User-agent: *\nAllow: /\n\n# Training preferences only. Search and retrieval remain open.\n"
          "User-agent: GPTBot\nUser-agent: ClaudeBot\nUser-agent: __usage_ai-training\nAllow: /\n"
          + "".join(f"Disallow: {route}\n" for route in protected) + f"\nSitemap: {BASE}sitemap.xml\n")
    validate(public, output, assets)
    return output


def validate(public, output, assets):
    """Fail before publication if local evidence, images or page metadata disagree."""
    def check(condition, what):
        if not condition:
            raise ValueError("Discovery check failed for " + what)

    for name, size in (("favicon-96x96", 96), ("apple-touch-icon", 180), ("icon-192", 192), ("icon-512", 512)):
        png = (public / (name + ".png")).read_bytes()
        check(png.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II", png[16:24]) == (size, size), name)
    ico = (public / "favicon.ico").read_bytes()
    check(ico[:6] == struct.pack("<HHH", 0, 1, 4)
          and {ico[i:i+2] for i in range(6, 70, 16)} == {bytes([s, s]) for s in (16, 32, 48, 64)}, "favicon.ico")
    sitemap = ElementTree.fromstring(output["sitemap.xml"])
    pages = {BASE + (stem + ".html" if stem != "index" else "") for stem in PAGES}
    check({loc.text for loc in sitemap.findall(".//{*}loc")} == pages | {PAPER["url"]}, "sitemap")
    check(output["robots.txt"].startswith(b"User-agent: *\nAllow: /\n\n"), "crawler access")
    check(assets[PAPER["url"].removeprefix(BASE)].startswith(b"%PDF-"), "paper")
    layouts = json.loads(output["results.json"])["layouts"]
    check([(r["radios"], r["planned"], r["original"]["passed"], r["oldest_first"]["passed"]) for r in layouts]
          == [(24, 202536, 9, 8), (28, 202536, 9, 8), (36, 202536, 0, 0), (48, 202536, 10, 10)], "paired runs")
    for stem in PAGES:
        head = output[stem + ".html"].decode().split("</head>")[0]
        summary = json.loads(output[stem + ".json"])
        markdown = output[stem + ".md"].decode()
        page, anchor = summary["details"].removeprefix(BASE).split("#")
        check(f'id="{anchor}"' in output[page or "index.html"].decode(), summary["details"])
        check(all(s in markdown for s in (summary["canonical"], summary["answer"], SCOPE, PAPER["url"], BASE + CSV)), stem)
        check(head.count('name="robots"') == 1 and 'noindex' not in head, stem + " indexing")
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', head, re.S)
        check(len(blocks) == 1, stem + " JSON-LD")
        nodes = json.loads(blocks[0])["@graph"]
        webpage, = (node for node in nodes if node["@type"] == "WebPage")
        check(webpage["url"] == summary["canonical"] and webpage["name"] == summary["title"], stem + " WebPage")
        if stem == "index":
            article, = (node for node in nodes if node["@type"] == "ScholarlyArticle")
            check(article["url"] == PAPER["url"] and article["license"] == LICENSE
                  and article["creativeWorkStatus"] == PAPER["status"]
                  and article["pageEnd"] == PAPER["pages"], "article")
            downloads = {node["distribution"]["contentUrl"] for node in nodes if node["@type"] == "Dataset"}
            check(downloads == {BASE + CSV, BASE + LEDGER}, "datasets")
        if stem == "compare":
            downloads = {node["distribution"]["contentUrl"] for node in nodes if node["@type"] == "Dataset"}
            check(downloads == {BASE + "compat-before.csv", BASE + "compat-handsets.csv"}, "handset datasets")
