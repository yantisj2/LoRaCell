# How far can automatic setup go?

[First two buildings](findings.md) · [Multi-radio towers and gateways](gateways.md) · [Backhaul capacity](capacity.md) · [Placement results](placement.csv) · [Admission costs](install.csv)

**Try automatic deployment at 12–16 sites first.** A new 24-site network is plausible with a good RF survey. Plan placement at the authority and send one assignment to each device. Keep existing assignments fixed during expansion. The planner can refuse a site when it cannot prove a safe placement.

This is an experiment alongside the approved revision 1 configs. The wider calendar, optional slow access and local provisioning proposals are outside that grammar. No production default has changed.

## What the installer needs

| Starting point | Installer action | What must already be available |
|---|---|---|
| Prepared batch | Install a board, select Auto | A unique device credential and a signed, tentative role and placement. Confirm the intended local network and fresh admission at the site. |
| Registered spare | Enter the node ID and choose Building or Tower | A trusted device credential and an approved role. A local offer identifies the current candidate network. The authority assigns the remaining fields. |
| Unclaimed board | Authorize a one-time enrollment from an existing trusted board in physical proximity | An independent proof of possession and an authenticated channel. The issuing node must have an active, restricted enrollment right. A new station receives only its own credentials and scoped grant. |

The node ID is a label and duplicate check. Never use it, proximity, RSSI or knowledge of the mesh-wide hopping secret to establish ownership. Factory-blank equipment needs a trust step. A previously claimed board can keep the ID-and-mode experience. No setup button flow is selected. No online controller or Internet connection is required for the operating concept. An unreachable local authority means new claims wait.

Reuse local Wi-Fi when available. Check the cost before including a second server on every image. [Espressif protocomm](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/provisioning/protocomm.html) documents its Security 2 session and HTTP transport. Treat issuer and client integration as separate work. Keep a live AP on its working channel during enrollment. The [ESP32-S3 Wi-Fi guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/wifi-driver/overview.html) describes channel priority when combining AP and station modes. Current trials assume a trusted local commissioning path. They do not implement that path.

## Calendar candidates

Every site has one access cell. The root has up to three branches. Towns form a breadth-first tree with up to two further children per relay. A corridor grows along a road in two directions. A dense network uses the town tree with every access radio in the same interference area. These are synthetic geometries. Town variants add a 14% chance of interference edges to each of the next four sites in placement order. The ground truth treats every one- and two-hop neighbor as conflicting. Real hidden transmitters can exceed this model.

A ten-second beat can hold six rounds of four independent backhaul pairs. A pair reserves two aligned 400 ms intervals. Each turn fits a 216-byte SF9 transmission and 30 ms guard. A single board cannot serve two links in the same round. Four lanes times six rounds give 24 links, enough for a 25-site tree with no spare link. Additional capacity or redundancy needs a different calendar, a demonstrated reuse area or a managed design. The first four-link profile remains separate.

Access positions can repeat only in separate interference areas or different phases. The candidate reserves 24 access positions including crossover and carryover, four aligned backhaul positions and one discovery position. The arithmetic check covers the nominal MeshCore US and Meshtastic MediumFast masks, tested separately. It does not exercise the complete access scheduler, physical isolation, dwell compliance or propagation. Counts below are **conflict-free placements**, independent of application throughput.

| Policy in the town geometry | 12 sites | 16 sites | 24 sites |
|---|---:|---:|---:|
| First available position, complete two-hop view | 233/256 | 224/256 | 198/256 |
| Plan the new installation before assigning boards | 256/256 | 255/256 | 252/256 |
| Plan first, split only position 8 if needed | 256/256 | 256/256 | 256/256 |

First try eight access positions. For a fresh plan, assign the most constrained site first, breaking ties by degree and site index. If necessary, test a ninth color by alternating only position 8 between two groups. Ten of 6,144 site placements across the 24-site trials then received 20-second access. All other positions retained ten-second opportunities. These figures assume complete conflict knowledge. A live installation must not silently rearrange its existing cells. Splitting an occupied position requires a coordinated change.

**Discovery alone is insufficient for safe reuse.** At 24 sites, one-hop-only assignment created hidden conflicts in every town trial. With 10% of nonadjacent conflicts missed, the incremental planner produced 202 conflicting runs. Combining three independent scans and planning first still left 10 conflicting runs. Persistent blind spots could be worse. Require a second viewpoint or measured separation before permitting reuse. A conflict, missing evidence or unsupported profile puts the site on hold.

In one fully shared RF area, eight sites fit ten-second access, sixteen fit twenty-second access and twenty-four fit thirty-second access under the time-sharing alternatives. This is a material latency trade. The corridor fit 24 at ten seconds with complete geometry, but required much longer control paths. Neither synthetic extreme is a field sample.

## Management cost

The separate [serialized replay](install.csv) starts at first authorized local contact. It assumes an available provisional management turn, one admission at a time, no competing traffic, a preselected physical parent and a free control path. Each hop budgets one complete data/ACK pair, a 48-byte return and up to twelve attempts. Loss per transmission is 5% or 12% on every sixth link. The pressure case adds ten percentage points. Both flows include a fresh offer, proof, activation and installed-state confirmation. A prepared installation already has the candidate assignment. The field flow also sends a combined assignment and waits for readiness. The nearby pairing exchange itself, travel, discovery scans and operator time are excluded.

| Complete network | Field enrollment median | Prepared median | Prepared median RF seconds |
|---|---:|---:|---:|
| 12 town sites | 16.3 min | 10.3 min | 20.6 |
| 24 town sites | 42.3 min | 26.2 min | 55.6 |
| 24 corridor sites | 90.8 min | 56.7 min | 126.6 |

With complete maps, 252/256 town layouts at 24 sites fit the unsplit plan. All 252 finished the management replay in both cases. The other four were never admitted. At higher loss, median 24-site town time increased to 57.5 and 35.5 minutes respectively. Time is the sum of serialized admissions over the whole installation. It is not normal DM latency.

## Is the device logic small?

[ESP32-S3 link measurements](pricing.csv) use an inert copy of the R2 probe, ESP-IDF 5.5.5 and Xtensa GCC 14.2.0 with the same dependency configuration. Each row adds link references without starting a driver. The existing R2 sources are unchanged.

| Link roots included | Image bytes | Increase from matched baseline |
|---|---:|---:|
| Existing R2 roots | 737,184 | — |
| Assignment and admission functions | 737,616 | 432 B |
| Also Security 2 session functions | 764,976 | 27,792 B |
| Also the protocomm HTTP transport | 801,968 | 64,784 B |

The [C probe](../../tools/loracell_join.c) compiled to 364 instruction bytes as an isolated object, with a reported 32-byte static frame per function. The fixed host state is 28 bytes. The simulation calls its position selector. The probe assumes authentication, approvals, time and durable writes come from other components. Its size excludes the installer, full network planner, OTP or credential lifecycle, protocol code on the commissioning client, diagnostics and UI. The full HTTP variant moved the linker's heap start by 296 bytes. Runtime allocation, stack peaks and the existing internal RAM reserve remain unverified. No device was operated.

## Reproduce

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/auto.XXXXXXXX)
python3.11 -B tools/loracell_auto.py "$out/study" --seeds 256
python3.11 -B tools/test_loracell_auto.py
~~~

Seeds 61305–61560. The [planner](../../tools/loracell_auto.py) uses a host C compiler. Optional sizing uses an activated ESP-IDF 5.5.5 environment with its ESP32-S3 tools on PATH. Use `python tools/loracell_join_size.py` for the object and `python tools/loracell_join_link.py` for the four link probes. Both use temporary directories.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
