# Public site discovery with fewer listening windows

For enrolled ATAK clients with GNSS, the [private discovery study](loracell-core/private-discovery.md) tests omitting public announcements.

**One 100 ms window every 100 seconds reserves 0.10% of a tower radio.** In a four-site neighborhood, 728 of 1,024 cold clients found any network in five minutes. Only 278 found the specific network they wanted. A 40-second interval raised those counts to 985 and 580 at 0.25% reservation. With [separate visits per site](#separate-the-visits-for-each-site) at 0.10% local cost, those counts rose to 1,012 and 754, with slower background discovery of unpeered towers.

This is an [offline Python study](../tools/loracell_site_beacons.py). It adds no transmissions to the existing simulator, controller or devices.

## Lower-cost fixed-channel schedules

On the fixed public center, keep the 100 ms window at +9.700 s within a ten-second beat but open it only when the absolute beat number is divisible by 4, 6 or 10. Other beats have no discovery reservation. All sites listen in every open window except their own TX. Each site draws **one** transmit opportunity per block of N open windows and redraws in the next block. Here N equals the assumed number of mutually audible sites. This favorable load estimate requires planning and uses no learned peer list.

| Window interval | Reservation | Reserved s/h | RF s/h at 4 sites | At 8 | At 16 |
|---|---:|---:|---:|---:|---:|
| 40 s | 0.25% | 9.0 | 0.625 | 0.312 | 0.156 |
| 60 s | 0.167% | 6.0 | 0.417 | 0.208 | 0.104 |
| 100 s | 0.10% | 3.6 | 0.250 | 0.125 | 0.062 |

Reservation includes listening, tuning and transmitting. RF is mean beacon transmission time per site, including collisions. For example, at four sites with 100-second windows, 36 opportunities/hour give 9 TX and 27 listening windows on average. The designated radio spends 0.9 s/h in TX windows, including 0.250 s/h on air, plus 2.7 s/h in listening windows. Each other radio held quiet loses the same 3.6 s/h of scheduling time.

**Cold clients.** Each row has 1,024 starts. Counts show clients hearing any network within each deadline. The final column requires the specified network. Cold clients pay for continuous listening until detection or timeout.

| Sites | Interval | ≤1 min | ≤5 min | ≤15 min | p95 | Specific ≤5 min |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 40 s | 481 | 985 | 1,024 | 276 s | 580 |
| 4 | 60 s | 358 | 881 | 1,022 | 439 s | 394 |
| 4 | 100 s | 211 | 728 | 1,002 | 726 s | 278 |
| 8 | 40 s | 477 | 980 | 1,024 | 291 s | 324 |
| 8 | 60 s | 332 | 884 | 1,019 | 429 s | 214 |
| 8 | 100 s | 217 | 727 | 992 | 717 s | 133 |
| 16 | 40 s | 447 | 969 | 1,023 | 315 s | 163 |
| 16 | 60 s | 340 | 864 | 1,024 | 461 s | 88 |
| 16 | 100 s | 208 | 707 | 1,002 | 775 s | 57 |

**Unpeered neighbors.** One tower per start observes each of the other N−1 sites. The last column counts complete lists out of 1,024 starts. A p95 beyond 30 minutes means the experiment ended before 95% of observations succeeded.

| Sites | Interval | Planned | ≤1 min | ≤5 min | ≤15 min | p95 | All ≤15 min |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | 40 s | 3,072 | 392 | 1,715 | 2,839 | 1,045 s | 814 |
| 4 | 60 s | 3,072 | 272 | 1,225 | 2,499 | 1,588 s | 554 |
| 4 | 100 s | 3,072 | 161 | 786 | 1,888 | >30 min | 242 |
| 8 | 40 s | 7,168 | 480 | 2,143 | 4,814 | >30 min | 57 |
| 8 | 60 s | 7,168 | 284 | 1,428 | 3,658 | >30 min | 7 |
| 8 | 100 s | 7,168 | 198 | 909 | 2,497 | >30 min | 2 |
| 16 | 40 s | 15,360 | 471 | 2,360 | 6,290 | >30 min | 0 |
| 16 | 60 s | 15,360 | 328 | 1,551 | 4,370 | >30 min | 0 |
| 16 | 100 s | 15,360 | 177 | 913 | 2,745 | >30 min | 0 |

Even at 40-second intervals, none of the 1,024 observers in the 16-site scenario heard all 15 neighbors within 30 minutes. Silence gives no reliable indication of free channel positions.

## Separate the visits for each site

For faster client discovery at the same **0.10% local reservation**, test one transmit visit and one receive visit per site every 200 seconds. There are ten possible positions on a public center, one every 20 seconds. Each site draws two distinct positions per block, independently of the others. Each visit takes 100 ms. One radio handles both for the whole tower. No device must decode a neighbor first.

This uses 18 transmit and 18 receive windows per aligned hour, totaling **3.6 seconds of radio time including 0.500 seconds on air**. Only the two selected positions need the local pause. With a common pause across every site for all ten possible positions, protection would cost **0.50%**. Use the shared 100-second schedule instead if other traffic cannot coexist outside selected visits. The model assumes the existing service gap or adequate frequency isolation and the same losses as the fixed-center study. It does not demonstrate that isolation.

| Sites | Any by 60 s | Any by 5 min | Specific by 5 min | Neighbor observations by 15 min | By 1 h |
|---:|---:|---:|---:|---:|---:|
| 4 | 588 | 1,012 | 754 | 862/3,072 | 2,226/3,072 |
| 8 | 738 | 1,019 | 537 | 1,338/7,168 | 4,023/7,168 |
| 16 | 658 | 1,019 | 252 | 1,298/15,360 | 4,512/15,360 |

Each client column uses 1,024 independent starts. Clients without a clock listen continuously during search. This option helps them find a candidate sooner and trades away background neighbor coverage. Prefer the shared 100-second interval for steady operation when seeing other sites matters more. Choose a single published schedule within a deployment. Different schedules can share the encoding yet miss one another.

A new site could listen before serving clients. A receive-only survey of every 20-second position heard 3,027 of 4,096 possible four-site observations within five minutes. That costs a separate 1.5 seconds over five minutes on the installing receiver. No existing tower sends extra packets. Each observation counts one site. The receiver may still have an incomplete inventory.

The [per-site simulation](../tools/loracell_beacon_visits.py) also tests a quieter three-second budget and a client-heavy 3.5-second budget. It uses the same seed range and one fixed center, with one hour per trial. Reproduce the table using the rows with `mode=balanced` and `every_beats=2`.

~~~sh
python3.11 -B tools/test_loracell_beacon_visits.py
python3.11 -B tools/loracell_beacon_visits.py --runs 1024
~~~

## Common radio settings and every-beat control

- All participating networks need the same public center, PHY, beat origin and window, independent of membership. Use a published regional profile with logical center A for the fixture. Frequency assignment and the common epoch still need agreement. PPS alone supplies no beat number.
- Reserve +9.700 to +9.800 s between the [service cutoff](../tools/loracell_waves.py) and the [earliest next QK transmission](qk-beats.md). Keep co-located transmitters quiet for that interval unless isolation has been verified. The native schedule can reuse A outside the window only after checking combined occupancy, adjacent carriers and guards.
- One designated half-duplex radio listens in each open window except its own transmission. Pick one opportunity uniformly in each aligned block, independently per site. Redraw every block so two sites cannot stay locked together by ID. Skip a transmission if timing, schedule, site inventory or exclusive ownership is uncertain. A replacement must wait for the old assignment to expire.
- The every-beat control starts with four beats per block for a small neighborhood. Where eight or more sites can hear one another, lengthen the block toward the expected number of sites. The receiver listens on the same schedule regardless. These are planned settings. Counts inferred from missed packets would underestimate congestion.

**Every-beat control cost per site.** The [airtime model](../tools/qk_cell.py) gives 27.776 ms for 18 bytes at SF8, BW500, 4/6, preamble 12, explicit header and CRC. Allow 30 ms to tune in, 10 ms TX overhead, ±0.5 ms residual timing error around +9.7405 s and 30 ms to return. Total budget is 98.776 ms with 1.224 ms left. The whole reservation costs **1% or 36 seconds/hour per radio held quiet**, including empty windows. At four beats per block, 90 TX windows occupy 9 s/h of that reservation, of which 2.500 s/h is RF and 3.400 s/h includes TX overhead. The other 270 windows cost 27 s/h. Eight beats halve average RF time while leaving the reservation unchanged. This uses existing calendar margin. The model assumes no service displacement and does not replay traffic or prove retune feasibility.

## What a receiver learns

The fixture takes one complete, validated [manual site plan](loracell-core/configuration.md#eight-access-slots) for one network. The lowest native node ID announces the union across boards. At Ridge in the eight-radio `maximum` plan, node 101 advertises cells 1, 3, 5 and 7 on the corresponding access positions and all four backhaul positions. Peer radios contribute to the backhaul mask. IP boards and legacy gateway channels are excluded. Preset calendars must first supply explicit position mappings.

| Bytes, big endian | Meaning |
|---|---|
| 0–4 | Type/version 0xB2, region u8, network u16 (0–511), site u8 |
| 5–7 | Announcer node u16, beat modulo 256 |
| 8–9 | Access mask (8 bits), backhaul including peering (4 low bits of byte 9), admission (4 high bits). Bit zero means position 1. |
| 10–17 | Cell ID at each access position. Clear mask bits require zero padding. Cell 0 is valid at an occupied position. |

Positions describe the site's configured channel use. No hop sequence, secret, client ID, gateway name or peer list is sent. Cross-network slot matches indicate potential overlap only when the plans align. A public ID and bitmap expose presence and activity to observers.

### How a client requests access

Read byte 9 before spending time on control traffic. Bits 5–4 are 00 for closed to new clients, 01 for an invitation, 10 for an open ID claim and 11 reserved. Bit 6 explicitly offers a temporary local session. Bit 7 pauses new attempts, including temporary sessions. The network directory supplies the policy, with invite as its configuration default. No current policy or no access radio means closed. Older B1 packets with a clear upper nibble mean unknown. Neither peering nor a backhaul radio implies public access.

1. Scan the regional discovery center. Show candidates with region, network, site, access positions and policy. A client with no invitation may request an open ID claim. This creates a durable registration after proof and ownership checks. Only the separate temporary option allows requesting service without registering a permanent ID. It defaults off and conveys no home address, priority or roaming rights.
2. Listen for the selected cell's current signed control. The regional profile must publish the bootstrap control location and time for clients without a hopping secret. A preconfigured trust anchor and verified timing are still required. A missing page, stale context, missed timing or hold means wait. The experiment takes verification as input. It does not schedule a new public control transmission.
3. On the specified admission turn, use the current signed contention divisor. A client draws once per opportunity, waits on a failed draw and retries under the next signed gate. The [admission model](../tools/loracell_onboarding/admission.py) starts with a 48-byte SF9 request, bounds work in progress and schedules responses separately. No immediate public reply, identity or traffic grant follows from a beacon. Only the request decision is modeled for temporary access. Actual challenge handling, resource assignment and expiry for temporary sessions remain open design work.

[Matched five-minute scans](../tools/loracell_join_scan.py) with one closed, one invitation, one paused and one open network gave 1,012/1,024 starts with any hint and 754 with an open one. Checking each distinct candidate in arrival order until the open one required 2,173 checks without hints and 754 with them. This counts candidate checks only. It assumes truthful advertisements, no scan interruption and the balanced one-transmit, one-listen policy every 200 seconds. The B2 packet is still 18 bytes at 27.776 ms. Public spoofing can waste scans or hide opportunities, so expire hints locally and keep resident and authenticated return traffic separate.

A cold client without PPS listens continuously until it finds a candidate or its search budget expires. The fixed-center p95 below is also roughly the required listening time. A clocked client could instead cover the window plus its own uncertainty. At 20 ppm allow another 1.2 ms per minute on each side and widen or resume continuous search after misses.

Treat the hint as untrusted even with a valid CRC. Bound and expire the candidate list by local receive time. Show unpeered sites separately from verified links. Neither a new ID nor silence authorizes a channel change, peering or access. Do not discipline time from the beat byte. Clients still verify current signed control and timing, then obtain [fresh authenticated admission](qk-cell.md#registration-and-renewal) for the selected context before normal service. [Tower commissioning](loracell-discovery/findings.md) remains a separate authorized exchange. No reply goes in the public window.

## Every-beat comparison

Each row uses 1,024 starts. The client can hear all sites. One transmitting site also observes the other sites, all initially unpeered. Neighbor totals count each directed observation once. The last column counts runs where that observer heard everyone. All rows use A alone.

| Sites | Beats/block | Any client hint ≤60 s | Any p95 | Specific site ≤60 s | Neighbors ≤5 min | Neighbor p95 | All ≤30 min |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4 | 931 | 74 s | 931 | — | — | — |
| 2 | 4 | 901 | 85 s | 752 | 1,023/1,024 | 130 s | 1,024 |
| 4 | 4 | 956 | 67 s | 500 | 2,968/3,072 | 269 s | 1,024 |
| 8 | 4 | 840 | 106 s | 168 | 4,322/7,168 | 1,030 s | 983 |
| 8 | 8 | 943 | 70 s | 243 | 5,535/7,168 | 596 s | 1,024 |
| 16 | 4 | 258 | 620 s | 11 | 1,243/15,360 | >30 min | 0 |
| 16 | 16 | 934 | 79 s | 126 | 7,809/15,360 | 1,254 s | 826 |
| 32 | 32 | 938 | 71 s | 64 | 9,126/31,744 | >30 min | 21 |

**Interference tradeoff.** With four sites and four beats per block, permanently blocking A left zero detections. Alternating A/B every beat lets clocked towers follow both centers. Cold clients start on A and alternate every 60 local seconds. With A blocked, 950/1,024 found any site by five minutes, 459/1,024 found the specified one and the tower heard 2,384/3,072 neighbors. Without persistent blocking, alternating cut first-minute client detections from 956 to 753 and raised p95 from 67 to 138 s. Use one interoperable profile per area. A second center trades cold-start speed for resilience.

## Reproduce

~~~sh
python3.11 -B tools/test_loracell_site_beacons.py
python3.11 -B tools/loracell_join_scan.py
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/beacons.XXXXXXXX)
python3.11 -B tools/loracell_site_beacons.py --sparse > "$trial/sparse.csv"
python3.11 -B tools/loracell_site_beacons.py > "$trial/results.csv"
~~~

The sparse CSV includes the matching every-beat control and all deadlines for each metric. Seeds 61305–62328 pair random starts within an hour, client clock rates uniform over ±20 ppm and per-beat loss draws. Sites share exact beat timing. Any simultaneous senders collide without capture. Each beat has 5% common erasure, then each listener independently loses 10% of remaining singletons. A cold receiver needs 30 ms after tuning and the full packet. Quantiles include misses ranked beyond the 30-minute cutoff. One site represents each network. The model excludes hidden terminals, path asymmetry, out-of-budget tower drift, energy, spoofing, admission delay and RF qualification. No center or operating permission is assigned here.

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
