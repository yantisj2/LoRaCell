# LoRaCell 2G (TDMA) · Delivery within a ten-second beat

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Jonathan Yantis · Offline QK-TDMA candidate study · MIT · Generated CSV data CC BY 4.0

[Explore the results](../sites/loracell/public/index.html) · [Pooled results](loracell-pipeline.csv) · [Individual trials](loracell-pipeline-seeds.csv) · [Backbone comparisons](loracell-backbones.csv) · [Mesh sensitivity](loracell-mesh-sensitivity.csv)

**Keep the four-site ring and coordinate the two feeder directions around backbone turns.** In the four-event model, 10,147 of 35,082 intercell messages reached the recipient within ten seconds, up from 4,280. The median fell from 23 to 17 s. Local delivery changed much less. The largest local gain came in the field and sensor workloads, where clients at the high sites could use the extra access windows.

## Results on the 24-site ring

Each row compares the original calendar with **sync** on the same radios, over eight paired seeds and 16 scored hours per configuration. The ten-second columns measure private chat. The receipt column measures all planned ordinary messages confirmed by the conversation deadline. The last column counts routine readings reaching the district collector by the end of the run.

| Workload | Radios | Local ≤10 s | Intercell ≤10 s | Intercell median | Receipts | Readings collected |
|---|---:|---:|---:|---:|---:|---:|
| Field, 624 turns/h | 32 | 42.78 → 56.91% | 17.25 → 30.02% | 25 → 18 s | 99.26 → 99.27% | 98.45 → 98.46% |
| Sensor-heavy, 13,440 readings/h | 32 | 40.94 → 56.16% | 17.12 → 28.21% | 25 → 19 s | 99.41 → 99.21% | 98.18 → 98.22% |
| Busy, 1,728 turns/h | 32 | 68.36 → 73.42% | 11.01 → 17.42% | 29 → 23 s | 99.54 → 99.33% | 98.35 → 98.36% |
| One event, 1,800 turns/h | 33 | 56.03 → 58.77% | 17.12 → 30.80% | 23 → 17 s | 99.53 → 99.51% | 98.49 → 98.45% |
| Four events, 5,568 turns/h, reserved | 32 | 57.44 → 57.84% | 13.24 → 17.32% | 26 → 24 s | 99.41 → 99.46% | 98.18 → 98.24% |
| Four events, 5,568 turns/h, town | 36 | 56.93 → 58.01% | 12.20 → 28.92% | 23 → 17 s | 99.43 → 99.46% | 98.29 → 98.33% |

### Where time was saved

* With four dual-radio towns, the share of intercell turns uploaded within ten seconds rose from 64.71% to 68.43%. Arrival at the destination tower rose from 18.89% to 40.80%. The largest improvement came between towers. The 90th percentile for recipient delivery fell from 96 to 80 s. Long waits still occur.
* **Within the original beat**, the corresponding delivery counts rose from 1,451 to 4,440 (4.14% to 12.66%). For local messages the rate rose from 36.69% to 38.18%. A message written near the end of a beat can arrive several seconds later and miss this stricter test.
* Intercell receipt completion within one minute rose from 59.44% to 68.59%. Just 0.08% completed the entire round trip within ten seconds. The schedule protects the next-beat return. It does not promise instant confirmation.
* Across all eight paired four-event trials the intercell ten-second gain ranged from 15.18 to 17.83 percentage points. The local change ranged from −0.73 to +2.38 points. Routine delivery rose by 52 readings out of 133,120. Fresh delivery rose from 78.42% to 78.59%. Alarm delivery within 180 s fell from 3,071 to 3,069 out of 3,072. Regional multicast rose from 14.00% to 15.96% of intended listeners within ten seconds, but fell from 82.63% to 81.37% within a minute.
* With four single-radio towns and a reserved lane, **chain** reached 17.49% between cells, 99.49% receipts and 98.21% routine collection. The timing change alone cannot substitute for a second feeder at each busy town. In the sensor-heavy case the primary schedule still offered all 215,040 readings. Sync collected 65 more, yet verified 9,911 of 9,990 planned turns against 9,931 at baseline. Equal slot counts do not establish equal reliability.

### Replication with 16 new seeds

After comparing the schedules, I repeated only **base** and **sync** under the two heaviest workloads using seeds 40201–40216. The [replication CSV](loracell-pipeline-holdout.csv) covers another 32 scored hours per configuration. All 16 pairs in each workload improved both intercell ten-second delivery and one-minute receipt completion.

| Workload | Local ≤10 s | Intercell ≤10 s | Receipts ≤60 s | Receipts by close | Readings collected |
|---|---:|---:|---:|---:|---:|
| Four towns | 56.99 → 58.02% | 12.32 → 28.17% | 73.63 → 77.14% | 176,592 → 176,534 of 177,492 | 261,847 in both of 266,240 |
| Sensor-heavy | 44.68 → 58.11% | 17.32 → 29.41% | 65.94 → 72.94% | 19,315 → 19,314 of 19,470 | 422,600 → 422,514 of 430,080 |

Median intercell delivery fell from 23 to 18 s at four events and from 25 to 18 s in the sensor-heavy run. The paired improvements in ten-second delivery ranged from 14.02 to 18.27 percentage points and from 8.40 to 16.18 points, respectively. Four-event intercell receipt completion held at 99.36% in both schedules. The decrease in total confirmations was local.

**Keep the same sampling capacity and receipt rules, but allow for small changes in achieved reliability.** The largest individual seed regressions in confirmations were 0.48 points in the event case (40214) and 0.64 points under sensor load (40215). Critical alarms on time fell from 6,141 to 6,139 and 6,140 to 6,139 out of 6,144, respectively. The sensor-heavy group's eventual listener delivery fell from 99.65% to 99.49%. Seed 40203 alone fell from 99.44% to 97.36%. Retain these cases for regression testing. The simulations support trying sync in a controlled trial. They do not demonstrate zero loss or a ten-second service guarantee.

### How many turns are worthwhile?

On the four-event town plan, changing only the feeder and backbone times brought ten-second intercell delivery from 12.20% to 22.55%. Extra MR access alone reached 15.64%. Combining them reached 25.55%. A third feeder pair brought it to 28.57%. Moving the final MR downlink later reached 28.92%. Five feeder pairs with the short weak-client lease rule reached 29.11%, at 2,169 aggregate feeder TX seconds/h against 1,701 for sync. That difference buys less than 0.2 percentage points. Keep three pairs where a second radio exists.

With the **third** schedule fixed, the ring led the four-event topology comparison at 28.57% intercell delivery in ten seconds. The full mesh reached 26.61%, the line 24.56% and the star 18.88%. All four confirmed at least 99.47% of planned messages by close. More links split the fixed six backbone rounds among more potential pairs. The site also shows a separate older outage experiment. This new comparison uses intact links.

### Matched mesh runs

The same four-event demand placed 53,652 planned turns within a single cell and 35,082 between cells. Local peer shortcuts strongly affect the pooled result. Inspect each scope separately. The hourly numbers below count successful endpoint receipts for the offered conversations.

| Model | Radios | Local ≤10 s | Intercell ≤10 s | Intercell receipts | All receipts | Verified/h |
|---|---:|---:|---:|---:|---:|---:|
| LoraCell sync | 36 | 58.01% | 28.92% | 99.52% | 99.46% | 5,516 |
| MeshCore US | 24 | 99.33% | 21.44% | 12.98% | 64.68% | 3,587 |
| Meshtastic LongFast | 24 | 90.28% | 2.03% | 1.67% | 61.10% | 3,389 |
| Meshtastic MediumFast | 24 | 99.77% | 29.66% | 22.25% | 69.19% | 3,837 |

**The comparison depends heavily on the RF assumptions.** Suppressing all hidden-terminal collisions in the mesh model raised the four-event intercell receipt figures to 82.30% for MeshCore and 74.45% for MediumFast. Requiring a repeater even for local messages reduced their ten-second local results to 93.22% and 78.33%. The [sensitivity table](loracell-mesh-sensitivity.csv) records both experiments. These ranges illustrate model uncertainty. They cannot establish measured repeater capacity, field performance or a speed multiplier.

## Experiment

The [pipeline simulator](../tools/loracell_pipeline.py) reuses the [two-tier fixture](loracell-tiers.md). Four elevated MR sites each serve one town and four quiet SR extensions. Each tower has its own PPS. Radios at a site exchange packets over local Wi-Fi. All traffic between sites travels by LoRa. A private message must reach a client via its tower, including when both endpoints share a cell. Only receipt of the endpoint's response by the original sender counts as verification. Group listeners and sensor reports never generate endpoint receipts.

The new runs correct how the earlier simulator scheduled the local Wi-Fi bus. A radio can schedule a transfer at the end of its future receive interval. An independent board may still have time to send its own packet to the controller before that reservation. The previous single busy-until time incorrectly closed the whole intervening gap. The new interval calendar preserves the 3 ms transfer, 0.1% loss and up to two retries. Use the **base** rows from this experiment as timing controls. The earlier tiers table is separate historical output.

### What changed inside a beat?

All times below are seconds from the start of the beat. Data guards remain 30 ms. A full 216-byte SF9 exchange in one direction occupies 325.888 ms of RF plus the guard. Each nonzero board stages outgoing data 40 ms before transmission. A late packet waits for another eligible turn.

| Schedule | Changes to the baseline |
|---|---|
| base | Original 1.5 s spacing between six backbone rounds. Upgraded SR feeders start at 0.65 and 8.20. |
| phase | Start the six backbone rounds at 0.510, 1.370, 3.210, 4.020, 6.650 and 7.460. Reverse direction follows 405 ms later. Place the upgraded feeder uplinks at 2.350 and 6.210 and downlinks at 4.470 and 8.300. |
| access | Keep original links. Add MR opportunities at 5.500 and 7.000 with three SF8 positions each. |
| chain | Combine phase and access. |
| third | Add a bidirectional 0.550 and 0.980 exchange on the upgraded feeder to serve queued traffic. |
| sync | Use third where possible and chain elsewhere. Move the last MR downlink to 9.280, retaining its receipt index. |
| open, pace | Use third. Release all SR chat leases or keep only weak clients heard within one beat. |
| relay, pulse | Add two further upgraded feeder exchanges at 3.190 / 3.660 and 5.210 / 6.900 to third. Pulse also uses the pace lease rule. |

For example, a queued SR message can leave in the first wave around 1.47 s, use the dedicated 2.35 s feeder, traverse the ring from high site 0 to 1 at 3.21 and 1 to 2 at 4.02, travel down to the other town at 4.47, and reach a listening client around 6 s. The reverse direction through the last 4.425 s backbone turn misses that feeder. This example depends on route direction, available space, successful decodes and a client already listening.

The MR windows occupy 604.704 ms of previously unallocated receiver time per ten seconds. Each authorized contender uses at most one new position after a successful schedule check. A collision or RF loss uses the ordinary retry rule. Existing primary sampling positions, all scheduled returns, three SR access waves, SF10 alarm windows, 30-second standby, 90/180-second activity holds, 60-second full schedules and four custody status opportunities remain in place. Blind retries, pages, erasures, contention and queueing remain charged. All windows are fixed by scenario. The tower does not need to predict future traffic.

### How the results are counted

* The 32-radio split plan has three boards at each high site and one at each of 20 extensions. Reserved gives the local town one of the two SF7 feeder lanes in each district. One adds a board at the single event town to the split plan. Town adds one at all four towns. In the latter two cases SF9 feeder turns share an existing high-site board with the SF7 service.
* Each seed runs four hours. Score the six planned turns of every conversation opened during the middle two. Each reply waits for the previous endpoint decode and a 5–90 s pause. The deadline for all six posts and their receipts is one hour from the opener. Missed or blocked replies stay in the denominator. For a successful turn, elapsed time begins at its own generation. The **same beat** test requires generation and decode in the same fixed ten-second interval. The **within ten seconds** test allows crossing a boundary. Mesh comparisons use the same fixed grid for the first metric.
* Local means one serving site. Remote means any two different sites. Across requires different districts. Both SR means separate SR endpoints and includes paths within one district. The stage columns count upload completion, arrival at the destination site and recipient decode within ten seconds. Path counts decode within the beat of upload completion. Delay quantiles round up to whole seconds and retain losses in the denominator. An unreached quantile is empty. Stage means include only completed turns.
* Sensor load is 20 scheduled reports per client per hour. The sensor-heavy run has 672 clients and all other main runs have 416. Fresh means collected by the district hub in less than 180 s. LoraCell can buffer missed readings and send them later. Each hour also includes eight three-second incident bursts with 192 critical alarms and 192 urgent private messages in total. Alarms have a 180 s deadline. Group offers include 30 regional chat posts, 48 district posts and four weather publications per hour. Listener counts exclude the publisher. Regional percentages measure the first reception per intended listener. They have a different denominator from private messages.
* Counts per hour refer to scored cohorts. Openers are random, so the observed rate can differ from the plan. Airtime uses the full four hours and sums transmissions across concurrent radios. It can exceed wall time. Comparisons hold traffic draws and placement fixed. Packet draws and reply times can diverge. Seed ranges are descriptive. The workload grid does not establish a saturation maximum, guaranteed delivery rate or statistical equivalence.

## Single-radio comparisons

The [lightweight simulator](../tools/loracell_mesh.py) starts from the same fixture without running the TDMA scheduler. It processes frame starts and ends only on the relevant links. Each site gets one half-duplex repeater on a common channel. Client devices do not act as infrastructure. Separately simulated networks do not interfere with one another.

| Model | Radio parameters | Representative private frame with three repeaters | Time on air |
|---|---|---:|---:|
| MeshCore US | SF7, 62.5 kHz, 4/5, 8-symbol assumed preamble | 44 B | 184.832 ms |
| Meshtastic LongFast | SF11, 250 kHz, 4/5, 16 symbols | 48 B | 600.064 ms |
| Meshtastic MediumFast | SF9, 250 kHz, 4/5, 16 symbols | 48 B | 170.496 ms |

MeshCore uses the [910.525 MHz US community profile and two-byte path hashes](https://idahomesh.org/repeater-settings/). The model uses [direct paths and flood path lengths](https://github.com/meshcore-dev/MeshCore/blob/main/docs/packet_format.md), with [payload and ACK sizes](https://github.com/meshcore-dev/MeshCore/blob/main/docs/payloads.md) approximated for a 16-byte application object. Each direct hop removes two path bytes. The base ACK costs six bytes plus remaining hops. The [chat implementation](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp) supplies the 200 ms ACK delay. Three private source attempts awaiting an endpoint receipt are a configurable application choice.

Meshtastic uses the published [modem presets](https://meshtastic.org/docs/overview/radio-settings/) and [LoRa preamble](https://github.com/meshtastic/firmware/blob/develop/src/mesh/RadioInterface.h). The packet estimate includes a 16-byte header, 4 bytes for protobuf and 12 bytes for private encryption. The estimated protected ACK is 37 bytes. The [routing description](https://meshtastic.org/docs/overview/mesh-algo/) and [next-hop implementation](https://github.com/meshtastic/firmware/blob/develop/src/mesh/NextHopRouter.cpp) inform the warm-route approximation. A reliable source has up to five attempts, a learned relay up to three, and the final failed-route retry uses a flood. A successful next-hop decode approximates overheard forwarding and can stop retries, but earns zero receipt credit. The configured rebroadcast budget equals the longest route's relay count, five on the ring. The [usual Meshtastic setting](https://meshtastic.org/docs/configuration/radio/lora/) of three would exclude some paths.

### What is approximate?

* Both mesh models start with known routes. Same-site peers may bypass the repeater using a single RF draw based on the weaker of their serving links. Direct peer geometry was unavailable. A sensitivity forces local traffic through the repeater. Other paths follow the same site graph. The model assumes that the longer-range presets can use the favorable SF9 feeder loss class and the same backbone erasures and one-minute outages. Client sensitivity extrapolates the existing synthetic slope by spreading factor and bandwidth. No measured link gain is assumed.
* Randomized contention widens after a busy channel check. Local clients sense their cell, towers sense adjacent towers, and overlapping frames at a common listening tower are lost. The ideal sensing run serializes all such overlaps. Removing hidden losses can increase waiting when more traffic survives and generates replies. Neither case bounds real performance. There is no capture, adjacent-channel model, dynamic route discovery, management chatter, platform queue limit, exact firmware backoff, application integration or regulatory throttle in these lightweight runs.
* Floods allow one forwarding transmission per receiving site per attempt. Weather starts at site 0. District broadcasts can consume airtime outside their local subscriber set. Private replies start at first decode. A retry can elicit another ACK, never a second application delivery. Readings use the same generation times with random access jitter within ten seconds. A periodic report has one source send and no endpoint receipt. A critical report uses three blind source sends at 0, 30 and 90 s. Final collector hops do not use implicit relay retries. These are modeled applications, not stock sensor modules.
* LoraCell has more radios, channel reuse and independently clocked schedules. The model assumes isolated co-located radios and adequate hopping separation. It does not qualify inter-cell interference, aggregate dwell, key handling, timing accuracy, RF coexistence or the conditional SF10 alarm control receiver. The 400 ms burst test applies to the LoraCell schedule only. No simulator result authorizes operating any profile on air.

## Reproduce

Use a fresh cache after changing the models or input assumptions. The Python simulators use the standard library. A single scenario runs LoraCell and all three mesh presets by default. The three comparison rows are reused when LoraCell changes its radio mix or schedule under identical conditions.

```sh
python3 -B tools/loracell_pipeline.py --load event --plan town --mode third --seeds 1710 --workers 4
python3 -B tools/loracell_pipeline.py --study --cache artifacts/local/pipeline --workers 6 > docs/loracell-pipeline.csv
python3 -B tools/loracell_pipeline.py --study --cache artifacts/local/pipeline --per-seed > docs/loracell-pipeline-seeds.csv
python3 -B tools/loracell_pipeline.py --sensitivity --cache artifacts/local/pipeline --workers 6 > docs/loracell-mesh-sensitivity.csv
python3 -B tools/loracell_pipeline.py --backbones --cache artifacts/local/pipeline --workers 6 > docs/loracell-backbones.csv
python3 -B tools/loracell_pipeline.py --holdout --cache artifacts/local/pipeline --workers 6 > docs/loracell-pipeline-holdout.csv
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
python3 sites/loracell/build.py
python3 sites/loracell/build.py --check
```

Use `--holdout --per-seed` to inspect replication outliers. Use `--network us`, `--network longfast`, `--network mediumfast` or `--network loracell` for a single network. The mesh controls include `--no-peers`, `--ideal-cad` and `--attempts` for the MeshCore application. The [static website](../sites/loracell/PUBLISH.md) has no runtime dependency on the simulator.
