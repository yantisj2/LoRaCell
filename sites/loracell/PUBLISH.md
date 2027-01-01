# LoRaCell 2G (TDMA) site

From the repository root, run `make serve` or build with `make site`
and open [public/index.html](public/index.html) with JavaScript enabled.
The build copies the CSVs and paper editions and generates chart data.
These files are ignored in Git. `make check-site` restores missing copies
and detects stale outputs. See [hosting](hosting/DEPLOY.md) for container tests.
The contents of `public/` are the complete static site. Copy them together to
any directory on a static host. Keep the CSVs, font files, license notices
and both [header](public/assets/loracell.svg) and [tab](public/assets/favicon.svg) icons
alongside the page. The rest of this directory is for development.

## Tower upgrades

The first comparison uses the [migration study](../../docs/capacity/compatibility.md).
The builder matches handset traffic to the existing route for each seed before
rendering all four loads and both protocols. The legacy channel remains best
effort. Keep these 60-second trials separate from the original one-hour study.

## Network engineering

The [engineering page](public/engineering.html) links to the
[planning figures](../../docs/capacity/engineering.csv). The builder copies
the CSV into the offline site. Keep each result with its workload and
deadline. A demonstrated simulation limit applies only to the tested setup.

## Synchronized comparison

The [comparison notes](../../docs/loracell-refresh/findings.md) describe the
24-site workload, the 36-site and venue receiver assumptions and the independent
[restart cohort](../../docs/loracell-stagger/findings.md). Run from the repository
root with Python 3.11, Node and a C11 compiler.

```sh
python3.11 -B tools/loracell_refresh.py artifacts/local/refresh-check --workers 12
python3.11 -B tools/loracell_stagger/replay_stagger.py --mode full --jobs 12
python3.11 -B tools/loracell_stagger/replay_stagger.py --mode audit --jobs 6
python3.11 -B tools/loracell_stagger/summarize_stagger.py
make check
```

The first command uses a new destination and costs 3,024 four-hour simulator
runs. Compare each generated CSV with its namesake in
`docs/loracell-refresh/`. Keep the traffic fingerprints, all individual
results and both traffic profiles together. To package a reviewed set, run
`make site` followed by `make check-site`. Run the two offline browser suites
below before publishing. Refreshes leave the first-edition paper and its
input checksums intact.

A separate [retry-order replay](../../docs/loracell-refresh/loracell-repair-order.csv)
compares the original results with a fixed order for repeat requests that share a
message number. Rebuild with `python3.11 -B tools/loracell_repair_order.py`.
The original scheduler leaves ties to Python set iteration. Independent runs
can vary even when the offered traffic matches. Compare counts before treating
a difference in the number of passing runs as a policy effect.

The source ledger has a row per plan, topology, seed, traffic profile and
load. The site derives delivery deadlines, the radio comparison and the load
curves from the same rows. The control flag isolates a package of recovery
changes on a fixed hardware layout. The separate placement, routing, gateway
and RF sensitivity experiments retain their own denominators and commands.

## Link previews

The six HTML pages provide canonical addresses and social metadata in the static
head. The chosen logo, favicon and 1200 × 630 [social card](public/assets/loracell-2g-tdma.png)
ship with the site. `make check-site` verifies the image URLs, dimensions and titles.
See the [offline artwork instructions](social/RENDER.md) to reproduce the card.

## Search and answer engines

Run `make site` after changing the six public pages, study inputs or paper.
Edit the page title, description and visible text in HTML. The marked
discovery block comes from [discovery.py](discovery.py). Check with
`make check-site`. To regenerate raster icons, install
[the optional browser packages](../../requirements-site.txt) and Chromium,
then run `python3 sites/loracell/icons.py`. The SVG mark is the master.
The browser loads the web manifest only on HTTP and HTTPS.

- [The sitemap](public/sitemap.xml) covers six canonical HTML pages and the
  2G paper. Both 1G editions remain available at their original URLs
  with a noindex header.
- [The guide index](public/llms.txt) links the pages, proposal and machine-readable
  evidence. [Page summaries](public/agent-formats.json) link back to their source
  pages and sections. Each summary is an extract. Use the page for interactive
  controls and the original CSVs for independent analysis.
- [Results](public/results.json) separate delivery from returned receipts and
  original runs from the paired retry-order check. Its 24-site, 416-client
  comparison uses four seeds on three topologies. The restart cohort is a
  different experiment.
- Site metadata identifies the author, project, study and downloadable datasets for the
  original and migration studies. Search and user-requested retrieval stay open. The crawler rules
  express a training preference for guides, code, study tables and papers.
  The licenses on the published works remain in effect.

The [Nginx configuration](hosting/default.conf) serves HTML by default.
A request for a single supported type such as `text/markdown` or
`application/json` can select a summary. An explicit `?format=markdown`,
`?format=json` or `?format=html` takes precedence. For mixed browser requests
the default is HTML. Static preview servers can use the separate `.md` and
`.json` URLs directly. No live search backend is required. The release
checks verify generated files and HTTP behavior. Only a live crawl can
establish what an external service saw.

## Proposal and compatibility guide

The main paper is the 17-page [2G first edition](../../papers/loracell-2g-v1.pdf).
The footer links to the [previous 1G paper](../../papers/loracell-1g-scaling-v2.pdf).
Keep the [first 1G edition](../../papers/loracell-1g-scaling-v1.pdf) for older citations.
The builder checks all three PDFs against their manifests. Keep other
drafts and private work outside the web directory. Before shipping, check
all inputs from the repository root.

```sh
shasum -a 256 -c papers/loracell-2g-v1.sha256
shasum -a 256 -c papers/loracell-1g-scaling-v1.sha256
shasum -a 256 -c papers/loracell-1g-scaling-v2.sha256
```

[Compatibility](public/compatibility.html) separates forwarding an existing
protocol from translating messages at a trusted gateway. The builder
regenerates the [rollout](../../docs/loracell-transition.md) and
[directional gateway](../../docs/loracell-gateway.md) results from the saved
trials, then embeds the chart data in `compatibility-data.js`. Keep that
file with the page, stylesheet, `compatibility.js` and both migration scripts.
Pages 12–13 of the second 1G edition cover gateways and migration.

Example links open specific saved scenarios.

- [MeshCore route](public/compatibility.html?network=us&route=shortcut#gateways)
- [Meshtastic group](public/compatibility.html?network=mediumfast&route=groups#gateways)
- [Phased rollout at 75% adoption](public/compatibility.html?load=plus&strategy=phased&share=75#rollout)

## Refresh the data

From the repository root, use Python 3 and the checked-in simulation results.

```sh
python3 sites/loracell/build.py
python3 sites/loracell/build.py --check
```

The builder reads study CSVs in [docs](../../docs/), verifies chat
counts and trial totals, computes the lowest and highest observed seed for
each percentage, and writes the tables to `public/data.js` for offline use.
It also copies the original CSV bytes and MIT notice. Each chart uses the
pooled study row. Individual seeds are separate observations. To change
the simulated scenarios, regenerate the source CSVs before rebuilding.

- [Legacy gateways](../../docs/loracell-migration.md) compares partial and full cutovers under ordinary and stressed local Wi-Fi. The builder regenerates the summary from [individual trials](../../docs/loracell-migration-seeds.csv), checks the saved totals and writes `public/migration-data.js`. The site needs both `migration-data.js` and `migration.js`. The coupled runs share the host-compiled controller.
- [Backbone outages](../../docs/loracell-outage.md) and the [R2 controller](../../docs/loracell-r2.md) supply four CSVs. The builder checks the compiled-controller reference against the original traffic and the new recovery options against the same per-run inputs. Both summaries are regenerated in memory and compared before packaging. The browser reads those results offline.
- [Regional routing](../../docs/loracell-routes.md) supplies the four roaming CSVs. The builder uses the repository's routing reporter to reconcile both sets of summaries against the same trials. The page uses the 28-radio ring. Its diagram compares the same network 17 openers, while the admission table uses resident-first downlinks across all three hosts. The calculator below is separate from the simulation.
- [Recovering stalled conversations](../../docs/loracell-recovery.md) contains reproduction commands for the two 24-site layouts, three routes and the separate fresh trials. The builder verifies trace identity and reconciles the original controls with the earlier deadline study.
- [Late and missing messages](../../docs/loracell-delivery.md) compares first reception, returned receipts, group completeness and selective upgrades. The builder checks common traffic signatures, per-seed totals, monotonic counts, original controls and disjoint validation sets.
- [Overload](../../docs/loracell-overload.csv) and [individual trials](../../docs/loracell-overload-seeds.csv) give twelve matched loads on each 24-site layout. Its four paired seeds are a subset of the original eight. The builder checks each overlapping four-town run against the original counts.
- [Receipt targets and controls](../../docs/loracell-reliability.md) explains the new assigned and selective schedules, validation seeds, hardware comparisons and DM-only runs. The [field audit](../../docs/loracell-field-audit.md) explains the receiver replays. The original mesh rows remain available for comparison.
- [Regional](../../docs/loracell-refresh/loracell-air-regional.csv) and [individual trials](../../docs/loracell-refresh/loracell-air-regional-seeds.csv) supply the 36-site timing and airtime comparison. The builder checks all seven baseline plans against the earlier two-pass study.
- [Cadence](../../docs/loracell-cadence.csv) and [individual trials](../../docs/loracell-cadence-seeds.csv) supply the separate fixed-hardware schedule test at two venues. The chart uses the original seed set at 9,600 planned DMs/h with three links.
- [Migration comparisons](../../docs/loracell-stories.csv) and their
  [individual trials](../../docs/loracell-stories-seeds.csv) supply the LoRaCell placement controls. The current mesh rows come from receiver-opening. The fourth example uses the selective and receiver sweeps. Rebuild those with the commands below. The star, line and ring
  refer to four high sites. Each has one town and four quiet extensions.
- [Two busy venues](../../docs/loracell-refresh/loracell-air-venues.csv) and [individual trials](../../docs/loracell-refresh/loracell-air-venues-seeds.csv) compare access cells, local IP transfers and parallel radio links. The [mountain passes](../../docs/loracell-refresh/loracell-air-passes.csv) and [individual trials](../../docs/loracell-refresh/loracell-air-passes-seeds.csv) cover a 36-site region. See the [radio scaling study](../../docs/loracell-radio-scaling.md) for assumptions and limits.
- [Pipeline](../../docs/loracell-pipeline.csv) and [individual trials](../../docs/loracell-pipeline-seeds.csv)
  supply the matched workload comparisons.
- The [replication CSV](../../docs/loracell-pipeline-holdout.csv) compares Base
  and Sync for the sensor and four-event workloads. The builder verifies that
  the 16 fresh seeds are separate from those in the main comparison.
- The [mesh sensitivity CSV](../../docs/loracell-mesh-sensitivity.csv) supplies
  the direct-peer and ideal-sensing controls.
- [Backbones](../../docs/loracell-backbones.csv) compares four intact graphs
  across the same four presets in the pipeline model.
- The [earlier tier study](../../docs/loracell-tiers.md) and
  [tier CSV](../../docs/loracell-tiers.csv) supply the link outages and radio
  placements. The pipeline study changes the Wi-Fi staging model. Do not
  pool the two studies or subtract their results to estimate schedule gains.

## Regional network designer

Open the [designer](public/designer.html) to lay out two networks without
contacting a registry or provisioning any radios. The random 8-bit region
ID is local to this example. Within the region, network prefixes 17 and 34
use the [short dialing scheme](../../docs/loracell-interregion.md). The
letters on the map distinguish towers. Moving between towers leaves a
person’s home address unchanged.

For a quick exercise, choose six towers on each side. Pair the two hubs,
then pair A3 with B3. Take one link offline and check that a DM from
34/1207 still has a return path. Block that client and test the same
request. The block takes precedence over each shared permission. One
reciprocal agreement covers both directions. Each permitted group number
represents a pair of opted-in channels. Subscriber delivery has no
individual receipts. Sensors and transit stay local to the example.

The planner uses rounded reference rates from separate simulations.
The site builder recalculates them in `designer-data.js` from the checked
CSVs. These are planning assumptions for comparing drawings. They do not
predict signal range, peak throughput or the chance of a receipt.

- The [recovery ring](../../docs/loracell-recovery.csv) with 28 radios,
  24 sites and the resend policy delivered 161,953 same-site receipts
  and 106,479 other-site receipts over 32 scored hours. Dividing by
  768 site-hours gives about 210 and 140 DMs per site per hour.
- For this example, split the other-site workload equally between traffic
  inside each operator and traffic across the border. Reserve 70 DMs/h per
  connected site for other towers on its side, divided evenly across
  pairs and routed by shortest paths. Each cross-network DM uses one
  endpoint on each side. Each site can supply or receive 140 such endpoints
  per hour. This counts each DM once across both directions. Towers outside
  the hub’s connected component earn no credit. A lone hub gets only its
  same-site share.
- The [two-venue trial](../../docs/loracell-refresh/loracell-air-venues.csv) with four access
  cells per site and one link exchanging once per beat confirmed 8,323
  cross-site DMs in 16 scored hours. Use about 520 DMs/h as an illustrative
  budget per link and per peering endpoint. Subtract the inside traffic
  first. A maximum-flow calculation uses the remaining capacity, rounded
  down to tens. Two links using the same gateway share its budget.
- Each hub and each additional peering endpoint has one extra radio.
  Each reachable non-hub site offers one visitor place when roaming is
  enabled and a route exists. Permissions control eligibility. The example
  holds background traffic fixed when changing visitor or group permissions.
  It assumes scheduled LoRa links, sufficient radio isolation and usable
  paths in both directions. It does not simulate queues, retries, airtime
  conflicts or changes in demand for a custom layout.

Run `node sites/loracell/test_designer.mjs` for the graph, outage and
policy checks. The [regional study](../../docs/loracell-routes.md) tests
admission, outages and receipts with the full simulation.

### Capacity planning

Open [Capacity](public/designer.html#capacity) directly for the 12-tower
example. From the designer, Capacity keeps the current diagram, traffic
policy, block list and failed links. The planner holds changes in the
current page only.

The example starts with 14 radios and one peering link. Adding a pair on
A1–B1 raises the regional estimate from 3,880 to 4,040 DMs/h. The next
pair on A1–A2 raises it to 4,200. A second access radio at A2 raises it to
4,410. The suggested link is the largest immediate gain from adding one
working pair. It does not search for a minimum-cost network.

* Count one logical cell per tower. Compare one, two or four access radios
  with one to three radio pairs per link. The first pair uses existing
  radios, which may serve other links. Each additional pair needs one
  dedicated radio at each end. The two endpoints must have room on the
  schedule and adequate RF isolation. Simultaneous independent pairs are
  an assumption for this sizing tool.
* The regional profile scales the average site mix by access radio count.
  Busy short-range cells instead use [shared venue results](../../docs/loracell-pool.csv)
  with 96 clients per venue, healthy radios, catchup enabled and targets
  of 2,400, 4,800 and 9,600 across both venues respectively. Divide
  same-site and bridge receipts by two venues and scored hours. Round to
  tens. These cases use different demand levels. Their extrapolation to
  a network of busy cells is illustrative.
* Within a network, each tower pair uses the smaller per-site inter-site
  allowance divided by the number of other connected towers. Split ties
  across shortest paths and proportionally cap traffic at each saturated
  link. Only residual capacity carries inter-network traffic. The separate
  cell and link columns represent their individual budgets. A larger
  budget can leave regional throughput unchanged.

## Estimate forwarding memory

For C cells per network and N networks, assume one core per network.
Both radios share the core's table. Each other cell stores a default route.
Remote cells share their operator's prefix. A backup fits in the same row.

| Location | Rows | Estimated bytes at 6 cells × 4 networks | Estimated bytes at 256 cells × 512 networks |
|---|---|---:|---:|
| One core | C − 1 local and N − 1 regional | 44–88 | 5,108–10,216 |
| One network | Core plus C − 1 defaults | 64–128 | 6,128–12,256 |
| Entire region | N networks with equal cell counts | 256–512 | 3,137,536–6,275,072 |

Use 4–8 bytes per local or default row and 8–16 per regional row.
These examples exclude credentials, bindings, policies, queues, duplicate
tracking, indexing and runtime overhead. Neither the layouts nor the
region sizes establish hardware capacity.

## Reproduce the delivery deadlines

**Run the historical regeneration commands below in a disposable checkout.**
They replace study files in `docs/`. For a fresh simulation that leaves
the reference data alone, follow the [simulator guide](../../docs/simulator.md).

Run from the repository root with Python 3.11. All simulations run offline.
Use a new directory for each optional cache after changing the model. The
two runners use different cache formats. Use fewer workers on smaller hosts.

```sh
python3.11 -B tools/loracell_targeted.py --workers 12 --plans pair1 pair2 pair3 pair4 plain both every hub1 hub2 hub3 hub4 wide1 wide2 wide3 wide4 flow local carry serve quick spread --levels plus --per-seed docs/loracell-targeted-seeds.csv > docs/loracell-targeted.csv
python3.11 -B tools/loracell_delivery.py --workers 14 --plans single us mediumfast longfast expanded pair4 spread fast fill early three core2 core3 core4 repair settle heal2 heal3 heal4 patch2 patch3 patch4 trunk bridge bridgeplus sprint rangefast range range2 range4 retry retry2 retry4 range1 range3 --per-seed docs/loracell-delivery-seeds.csv > docs/loracell-delivery.csv
python3.11 -B tools/loracell_delivery.py --workers 14 --seeds 49111 49112 49113 49114 57101 57102 57103 57104 --levels plus --plans settle bridge heal2 heal4 pair4 retry2 range2 range4 expanded single us mediumfast longfast range1 range3 range --per-seed docs/loracell-delivery-check-seeds.csv > docs/loracell-delivery-check.csv
python3.11 -B tools/loracell_delivery.py --workers 14 --seeds 61305 61319 61330 61342 61343 61353 61356 61359 --levels plus --plans range4 range1 range2 range3 range pair4 expanded us mediumfast longfast --per-seed docs/loracell-delivery-matched-seeds.csv > docs/loracell-delivery-matched.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell*.py'
python3.11 -B sites/loracell/build.py
python3.11 -B sites/loracell/build.py --check
```

## Reproduce the fixed radio controls

The following commands reproduce the seven-load demand calibration and the
radio placement controls. For the synchronized twelve-load chart, use the
comparison runner at the top of this guide. Each run is offline.

```sh
python3.11 -B tools/loracell_dynamic.py --workers 12 --per-seed docs/loracell-dynamic-seeds.csv > docs/loracell-dynamic.csv
python3.11 -B tools/loracell_equal.py --workers 12 --per-seed docs/loracell-equal-seeds.csv > docs/loracell-equal.csv
python3.11 -B tools/loracell_equal.py --workers 4 --plans faster --levels event plus double triple --per-seed docs/loracell-faster-seeds.csv > docs/loracell-faster.csv
python3.11 -B sites/loracell/build.py
python3.11 -B sites/loracell/build.py --check
```

## Reproduce individual calendar and receiver controls

Run the [scenario generator](../../tools/loracell_stories.py) from the repository
root. Use a fresh cache after changing code. Each of the nine scenarios runs
eight seeds on LoraCell, MeshCore US, Meshtastic MediumFast and Meshtastic
LongFast. The second command writes all 288 individual observations using
the same cached trials. Rebuild the site after generating the CSVs.

```sh
python3 -B tools/loracell_stories.py --workers 8 --cache artifacts/local/loracell-stories > docs/loracell-stories.csv
python3 -B tools/loracell_stories.py --per-seed --cache artifacts/local/loracell-stories > docs/loracell-stories-seeds.csv
python3 -B tools/loracell_pass.py --workers 8 --cache artifacts/local/loracell-passes > docs/loracell-passes.csv
python3 -B tools/loracell_pass.py --per-seed --cache artifacts/local/loracell-passes > docs/loracell-passes-seeds.csv
python3 -B tools/loracell_site.py --workers 8 --cache artifacts/local/loracell-site > docs/loracell-venues.csv
python3 -B tools/loracell_site.py --per-seed --cache artifacts/local/loracell-site > docs/loracell-venues-seeds.csv
python3 -B tools/loracell_overload.py --workers 8 --per-seed docs/loracell-overload-seeds.csv > docs/loracell-overload.csv
python3 -B tools/loracell_assigned.py --workers 8 --per-seed docs/loracell-assigned-seeds.csv > docs/loracell-assigned.csv
python3 -B tools/loracell_assigned.py --workers 8 --modes triple busy2 --levels plus rising edge early middle --seeds 49111 49112 49113 49114 --per-seed docs/loracell-assigned-check-seeds.csv > docs/loracell-assigned-check.csv
python3 -B tools/loracell_reliability.py --workers 8 --per-seed docs/loracell-reliability-seeds.csv > docs/loracell-reliability.csv
python3 -B tools/loracell_reliability.py --workers 8 --modes selective --levels plus edge fourteen double event ten eleven late eighth quarter half nine triple quad --per-seed docs/loracell-selective-seeds.csv > docs/loracell-selective.csv
python3 -B tools/loracell_reliability.py --workers 8 --modes selective --levels eleven plus edge middle late ten fourteen --seeds 49111 49112 49113 49114 --per-seed docs/loracell-selective-check-seeds.csv > docs/loracell-selective-check.csv
python3 -B tools/loracell_reliability.py --workers 8 --modes selective --levels eleven plus --seeds 57101 57102 57103 57104 57105 57106 57107 57108 --per-seed docs/loracell-selective-validation-seeds.csv > docs/loracell-selective-validation.csv
python3 -B tools/loracell_radio_steps.py --workers 8 --per-seed docs/loracell-radio-steps-seeds.csv > docs/loracell-radio-steps.csv
python3 -B tools/loracell_receiver.py --workers 8 --per-seed docs/loracell-receiver-seeds.csv > docs/loracell-receiver.csv
python3 -B tools/loracell_receiver.py --opening --workers 8 --per-seed docs/loracell-receiver-opening-seeds.csv > docs/loracell-receiver-opening.csv
python3 -B tools/loracell_dm_control.py --workers 8 --per-seed docs/loracell-dm-control-seeds.csv > docs/loracell-dm-control.csv
python3 -B tools/loracell_regional.py --workers 8 --per-seed docs/loracell-regional-seeds.csv > docs/loracell-regional.csv
python3 -B tools/loracell_cadence.py --study --workers 8 --per-seed docs/loracell-cadence-seeds.csv > docs/loracell-cadence.csv
python3 -B sites/loracell/build.py
python3 -B sites/loracell/build.py --check
```

The [two-layout policy](../../docs/loracell-active.md) applies to the first three migration examples. The fourth uses three scheduled uplinks per town client and selective downlink repeats. Each hub has three radios. Towns with a second radio
have separate client and feeder links. The other sites share one radio. The
comparison models use one repeater per site and allow direct local chat.

| Workload | Target private messages/h | Towns with two radios | LoraCell radios | Radios in each mesh |
|---|---:|---:|---:|---:|
| Everyday | 624 | 0 | 32 | 24 |
| One busy town | 1,800 | 1 | 33 | 24 |
| Four busy towns | 5,568 | 4 | 36 | 24 |
| Busy region | 8,352 | 4 | 36 | 24 |

The labels show rounded average planned messages per scored hour. Random
conversation start times shift the observed load slightly. One DM and a
reply count as two messages. A participant can reply only after reception.
Planned messages include those blocked replies, so delivered and confirmed
rates capture the cost of a stalled conversation. A confirmation requires
a receipt at the sender before the one-hour conversation deadline. The
number of transmissions at a repeater includes forwarding and retries and
cannot stand in for these measures.

The group comparison counts each intended listener once per regional post.
The fixture subscribes one quarter of 416 clients, with the sender excluded
from the resulting 103 recipients. The site counts one-minute reception
separately from final reach. No group recipient sends a delivery receipt.
The study pairs traffic populations and seeds. It varies both the placement
of radios and the offered traffic, and does not establish maximum capacity.

## Check the page

The optional interaction test requires Python Playwright and a local browser.
Run it in a development environment with network access for installation.
The test itself uses an offline browser.

```sh
python3 -m pip install playwright
python3 -m playwright install chromium webkit
python3 sites/loracell/check_site.py
python3 sites/loracell/check_site.py --browser webkit
```

Jonathan Yantis. Site and builder under [MIT](../../LICENSE). Simulation tables,
including the derived chart dataset, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The Schibsted Grotesk variable [Latin](https://ptob.dev/_astro/schibsted-grotesk-latin-wght-normal.Bb8VGrTG.woff2)
and [extended Latin](https://ptob.dev/_astro/schibsted-grotesk-latin-ext-wght-normal.hsMS0n0O.woff2)
files were retrieved from PToB on 2026-12-29. Copyright 2023 The Schibsted-Grotesk
Project Authors. The [upstream license](https://github.com/google/fonts/blob/main/ofl/schibstedgrotesk/OFL.txt)
is included [locally](public/assets/fonts/schibsted-grotesk-OFL.txt).
[Public Sans](https://github.com/uswds/public-sans) Latin subsets via Google Fonts
under the [SIL Open Font License](public/assets/fonts/OFL.txt).
