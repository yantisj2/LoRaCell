# Ten-second chat scheduling under uneven coverage

Offline QK experiment · Jonathan Yantis · MIT

**Give active conversations a short lease, keep an entry opportunity open and return borrowed slots when sensors accelerate.** A tower can do this locally every ten seconds while the regional route, RF profiles, admission and sensor assignments remain stable. A weak control path still limits service. The link margins below are simulated.

[Scheduling](#scheduling) · [Coverage assumptions](#coverage-assumptions) · [Reproduce](#reproduce) · [Earlier three-minute design](qk-adaptive.md)

The [zero-gain airtime comparison](qk-airtime-options.md) tests stronger grants, message packing, extra access positions and alternate turnaround allowances against a paired baseline.

## What changed

Replay the [changing day](qk-adaptive.md#traffic-changes-in-one-run) on 12 MR/IP hubs, six LR extensions and six SR venues. There are 1,728 clients and 36 LoRa radios. Each extension has two nodes linked via BLE within 2 m. Each tower has local PPS. Neither the IP path nor BLE provides timing. Assume authenticated admission, qualified timing at the tower and the existing [encrypted packet sizes](qk-v1.md). No firmware, key material, board or timing precision is under test.

The main trials use four repeat speakers for the two venue surges. Spread trials keep the old random pairs across 128 seats. Private and chat arrivals get random offsets inside each original three-minute interval. The venue generates 1,200 private posts/h during a surge. Regional chat peaks at 120 posts/h with 431 other subscribers per post. Sensor and chat loads overlap during hours 18–20. Regional, venue and weather streams request no positive subscriber receipts. Private delivery here means first reception, without an optional end-to-end receipt. Sensor success means arrival at the IP hub.

Pool numerators and denominators across seeds 1710 and 83171 for the full days. Give the range of the two individual p95 values in seconds for successful first receptions. Include unfinished work in failure counts. The complete-hour measure requires every intended regional post for a listener in that source hour to reach them before expiry. Exclude the last source hour so every post in the cohort has its full hour to recover. A complete hour can still include long delays.

## Coverage comparison

Use the zero-gain case for planning until observations support better coverage. The +6 dB cases give the same clients a modeled improvement in received margin. They could represent different siting or shorter paths. There is no assumed permission to raise power or evidence that the hardware provides this gain. The RX-only variant changes the uplink threshold. It does not create an independent second copy of a packet.

| Full-day case | Local p95 | Regional p95 | Regional received | Weak listeners | Complete hours | Readings at IP |
|---|---:|---:|---:|---:|---:|---:|
| Original assignments, no fallback protection | 260–306 | 251–850 | 98.061% | 90.941% | 93.695% | 98.378% |
| Protected slots and balanced admission | 130–135 | 172–321 | 98.644% | 94.308% | 87.012% | 99.451% |
| Also expand quiet slots under pressure | 127–128 | 165–341 | 98.636% | 94.292% | 89.010% | 99.484% |
| One quiet loan, +6 dB RX only | 61–64 | 98–186 | 99.172% | 96.068% | 96.347% | 99.726% |
| One quiet loan, +6 dB both ways | 53–54 | 68–73 | 99.947% | 99.734% | 99.829% | 99.927% |
| Expand quiet slots, +6 dB both ways | 52–55 | 64–81 | 99.947% | 99.735% | 99.753% | 99.934% |
| Same, plus persistent multicast blocking | 57–60 | 530–561 | 99.840% | 99.465% | 97.444% | 99.929% |

The zero-gain adaptive case reassigned 248 of 3,456 simulated client placements over the two days. It reached 146,864/155,754 weak and 300,566/301,430 strong listener deliveries. Of 43,560 destination-cell copies, 120 failed to arrive. Regional reception was 771,593/782,265 but only 17,688/19,872 listener-hours were complete. Balancing improved weak reception yet lost complete hours versus the original assignments. Delivery to the cell, especially the initial sender upload, matters as much as repeated delivery from it. A single missing regional post can spoil hundreds of listener-hours. Keep a durable, bounded local history for recovery after a fade. History fetch is a proposal outside these results.

In the adaptive two-way +6 dB case, 23 placements still began service below the nominal threshold after reassignment. All 43,560 destination-cell copies arrived. Regional listeners received 781,850/782,265 posts, including 155,342/155,754 weak, 325,078/325,081 middle and 301,430/301,430 strong deliveries. Only 19,823/19,872 listener-hours were gap-free. Five source posts overflowed the 16-entry sender queues across all traffic. There were 68 overwritten readings. The weakest clients account for 412 of the 415 missing regional receptions.

| Adaptive +6 dB service | Received / offered | Median | p95 | All offers within 60 s |
|---|---:|---:|---:|---:|
| Local private | 81,319 / 81,407 | 10 s | 52–55 s | 95.89% |
| Routed private | 57,716 / 57,869 | 14 s | 66–67 s | 93.53% |
| Regional listener | 781,850 / 782,265 | 15 s | 64–81 s | 93.50% |
| Regional during combined surge | 199,388 / 199,553 | 15–16 s | 75–90 s | 91.34% |
| Four venue senders during both surges | 14,387 / 14,396 | 14 s | 50–51 s | 96.53% |
| Sensor to IP | 362,256 / 362,496 | 14 s | 194 s | 84.08% |

The adaptive plan delivered 7,547 readings/h in the changing day. Of the original 160 affected sensors' reports during the combined surge, 12,790/12,800 reached IP. With every client reporting every three minutes across the whole day, the same +6 dB case offered 34,560 readings/h. Without chat, 1,654,004/1,658,880 arrived (34,458.4/h). With chat, 1,653,883 arrived (34,455.9/h), a difference of 2.5/h. The fraction reaching IP before 180 s changed from 83.99% to 83.80%. No idle primaries were available to lend at this load. The weak cohort lost 3,661 of its 342,720 readings. The previous [dense sensor study](qk-profiles.md#sensors-and-scale) averaged 99.786% at IP with different loss and service assumptions. These results cannot establish equal performance on hardware.

**Prefer two planned copies.** In the +6 dB single-loan comparison, a third planned regional broadcast increased regional transmissions from 100,887 to 134,508. It trimmed p95 from 68–73 s to 64–67 s but listener reception was 99.939% versus 99.947%. Allowing up to four quiet epochs instead of one achieved 62–66 s with 99.927% reception. Neither variant demonstrated a reliability advantage. A 12 dB common attenuation from 18:15 to 18:25 at the busy LR/SR sites reduced the one-loan combined-surge edge sensor result from 99.844% to 99.633%.

**Keep the older fade test.** The three-minute baseline had regional p95 of 15 minutes and 99.08% complete hours. Replaying the same spread speakers and 50% residual persistence per 180 s on the new flat beat model gave 439–453 s and 97.736% complete hours. Faster first delivery can still leave more gaps. With both distance-dependent fading and that additional persistence the adaptive +6 dB plan reached 19,364 complete hours and p95 of 530–561 s. Do not assume changing frequency clears obstructions.

## Contention and weak active clients

Repeat hours 17–21 from empty queues for seeds 1710, 83171, 1711 and 83172. One hour of earlier traffic precedes the two-hour combined surge and one hour follows. Use the same 9,598 venue offers across each policy, including offers routed to another cell after reassignment. Keep the +6 dB two-way sensitivity assumption except where indicated. Percentages delivered within a minute use all offers. The p95 range is across four separate runs.

| Venue senders and access | Received | Within 60 s | p95 range |
|---|---:|---:|---:|
| Four, 20 s access cadence | 9,161 | 29.8% | 178–276 s |
| Four, 10 s, no leases | 9,263 | 50.9% | 139–316 s |
| Four, 10 s, two-beat leases | 9,593 | 88.9% | 71–228 s |
| Four, 10 s, four-beat leases | 9,594 | 91.8% | 49–337 s |
| Four, four-beat leases and extra quiet slots when busy | 9,596 | 91.4% | 53–245 s |
| Four, also allow two longer SF7 grants | 9,594 | 93.3% | 53–303 s |
| All seats, four-beat leases | 9,593 | 53.8% | 245–313 s |
| All seats, extra quiet slots when busy | 9,596 | 66.1% | 172–254 s |
| All seats, also defer drained sensors during bursts | 9,597 | 73.2% | 182–278 s |

The one-minute result for four repeat senders improved substantially with leases. An attempt to give two marginal senders SF7 on longer grants charged an extra 80 ms of frame space. It improved the one-minute figure but left a five-minute tail. Seed 1711 had two busy clients at estimated margins of 6.8 and 7.3 dB. With extra quiet slots and the ordinary RF layout its venue p95 was 245 s. The other three runs gave 53–71 s. An additional 3 dB on both directions in all four runs reduced the worst p95 to 129 s. There is no demonstrated universal one-minute guarantee.

Allowing batch deferral for the many-sender case reduced the fraction of readings at IP in under 180 s from 83.73% to 77.82%. Keep that as an explicit chat-first overload mode. The quiet-only controller keeps the short primary cadence during unanticipated storms. Its main benefit was for many simultaneous senders. A crowded event with that delay still needs more independently reusable access capacity or a lower admission rate.

## Scheduling

- Retain the 18-beat epoch. The two management beats have no routine primary uploads. Allocate 8/4/2 primaries on each of the other 16 beats at SR/MR/LR, one per seat per epoch. The previous extra MR and LR primaries fund faster access and trunk service. A primary prioritizes a private or group post, then a repair mask, then up to four pending 16 B readings as space permits. Track a four-reading FIFO and charge overwrites.
- Each beat offers 7/2/1 express upload positions at SF5/7/9. Up to 6/1/1 can be leased. Leave one position open at SR and MR, and open LR on alternate beats. A sender can send a complete first message without an extra request round trip. Collisions fail for all contenders. Back off randomly over 1–2, 1–4, then 1–8 beats. Grant after observed backlog or a repeated successful post within four beats. Renew for 40 s on activity. Expiry returns the slot without ending admission. Short SR uploads can pack two 40 B sealed messages under a 24 B link envelope, plus an 8 B repair request. The resulting 112 B takes 19.344 ms, within a 110 ms slot with 90 ms reserved.
- After a successful drain, a periodic client can advertise idle primaries only before its next due reading. The conservative loan uses at most the next primary, up to two per cell per beat. After three occupied open positions on an SR beat, expand for six beats, reclaim leases unused in the preceding beat and offer up to six announced idle positions. Use up to four forecast idle epochs while expanded. A successfully received change to faster sampling revokes ordinary loans at that site for 36 beats, renewed by further fast reports. The optional batch variant can defer one primary after a confirmed drain, never two consecutive batch deferrals. Occupancy detection and the reporting-mode bit are assumed available.
- Rank marginal clients by measured margin. Spread them across the 16 primary rows. Move at most one primary per row below 10 dB estimated margin to the first fallback slot at SF7/9/10. If unassigned on a data beat, share it among backed-off senders with at least two failures. Change the last ordinary downlink to a second fallback position. Prefer weak destinations and repeats. Allow delayed work to spill into ordinary service. A permanently marginal primary reduces the shared rescue opportunities.
- Send two local group copies on distinct centers, regional copies on successive eligible beats. After the planned copies, report missing sequences in an 8 B mask on a primary or alongside data. Coalesce requests before a local repair. Wait at least 1, 3, 9, 18, 36, 54 and 72 beats after preceding transmissions for up to seven regional repairs. Limit event and weather to five total attempts, private data to four. Private gaps use recent addressed selectors. No positive receipt is inferred. Expire chat after one hour and weather after 15 minutes. The simulator assumes reconstructible sequence state and request suppression once the tower has a report. Late control, duplicate reports and cache limits need a packet-level implementation.
- Route once per shared edge with chat first. Model 100 ms IP transit, two upstream opportunities and one downstream opportunity per link per beat. Use SF7 on SR–LR and SF9 on LR–MR. A 216 B parcel carries up to eight trusted 24 B reading records or four 48 B private records. Reserve eight of 256 directed queue entries for chat. Retry lost parcels on a later beat. Charge status even on empty turns. Allow 224 B of BLE staging per full turn at 400 B/s over each local interconnect. Custody, the successful-upload bitmap, secure deduplication and available IP are assumptions. An ACK can still cost time and energy in a real implementation.

## Airtime and controls

The [beat timeline](../tools/qk_beats.py) serializes the three access cells and both relay directions within each branch. Reserve signed 128 B grants at SF7/8/9 from +460 ms, then schedule from +1.2 s to +9.576592 s. Include 90 ms per radio turnaround. The normal layout leaves 223.408 ms to the earliest next QK transmission at +9.8 s. Management pages and up to five 48 B admission records use otherwise vacant primary windows on beats 0 and 9. A possible grant budget is 64 B signature, 16 B authentication tag and 48 B for context, lease IDs, masks, prior selectors and group sequence state. This is a size allowance. The wire codec, lost-map recovery and listening energy are unverified. Assume active listeners monitor relevant downlinks even when a new message arrives after a grant.

Use the existing [regional hop construction](qk-regions.md#dwell-and-rf-accounting) with public fixture keys and 32 logical centers. Bound each site by nine non-QK TX positions per beat including controls and relays. Reduce SR downlinks on management beats. Assign one distinct position per transmission and exclude adjacent beats. Only downlink center selection and retry avoidance are exercised packet by packet here. The rest relies on the schedule construction. The nominal minimum reuse gap is 10.2 s, or 10.12 s for extended SF7 leases. The largest scheduled RF burst is 356.608 ms. The simulator limits each site to 1,800 s across 361 consecutive beats, counting both site radios and excluding QK, BLE and clients. Treat 400 ms per center in 10 s and 50% site TX as study constraints. Actual interference, power, spectral occupancy and equipment authorization still need verification.

The adaptive +6 dB changing day averaged about 105.5 s of site TX per hour. Grants alone used 44.57 s/h, relays including empty status about 35.46 s/h, data downlinks 21.99 s/h and other controls 3.46 s/h. The busiest rolling charge was 325.53 s, rising to 348.60 s with all sensors at three-minute cadence. Scheduling, contention and coverage exhausted service opportunities well before the airtime ceiling. Only 32,879 of 317,788 offered quiet positions had a contender. A next optimization is to signal idle capacity more selectively and measure receive energy.

## Coverage assumptions

Use the offset, hysteresis and time-to-trigger principle from [3GPP TS 36.331 §5.5.4.4](https://www.etsi.org/deliver/etsi_ts/136300_136399/136331/08.04.00_60/ts_136331v080400p.pdf#page=67) and the destination-capacity check motivated by [3GPP TS 36.300 §22.4.1](https://www.etsi.org/deliver/etsi_TS/136300_136399/136300/11.03.00_60/ts_136300v110300p.pdf#page=180). Choose experimental LoRa thresholds. A neighbor must beat the serving margin by more than 3 dB in three observations with 2 dB measurement noise and have at least 6 dB in each. Full same-profile sites can only exchange equal numbers of seats. This models initial assignment, with a fresh authorized context assumed before service. It omits live roaming, rekeying, admission latency, varying backhaul load and moving terminals.

An [urban LoRa field study](https://arxiv.org/pdf/2109.07768#page=4) retained 112,372 observations and found substantial reception by multiple gateways. It supports testing distance and alternate paths. Its observations do not calibrate these particular radios or sites.

The [synthetic model](../tools/qk_coverage.py) uses area-uniform client placement down to a 4% radius floor. SR, MR and LR radii are 60 m, 2.5 km and 12 km. The paired neighbor is 1.3 radii away. Use log-distance exponents 3.0, 2.65 and 2.3, with a median 12 dB above the profile threshold at the planned radius. The earlier model's SF5 threshold is −110 dBm and improves 3 dB per SF. Add 4 dB standard deviation of fixed path scatter, a 12 dB obstruction on 20% of paths, 4 dB slow fading with correlation 0.65 across 180 s and 4 dB fast variation. A 12 dB notch occurs independently on 1/32 of attempts. Uplink power is 3 dB lower. Classify the original minimum of uplink and SF7 timing margins as weak below 6 dB, middle below 14 dB and strong otherwise. Keep those cohorts fixed after any assignment or margin change.

Require a decodable signed grant and approximate at least one of three QK observations at the current slow-fade level. A missed control prevents service. Add residual erasures of 5% for control, 10% for access UL, 6% for DL and 5% for trunks, plus 2% common multicast loss. Physical runs default to no additional miss persistence. The flat comparison retains a 50% conditional miss persistence at 180 s raised to the actual inter-copy time in epochs. Combining both is a severe sensitivity case. Neither the physical model nor the older residual errors have been fitted to field measurements.

Keep offered traffic and original subscriber identities fixed by seed. Different scheduling decisions consume random samples in different orders. The trial count is small and subscribers share outages. A lost sender upload can spoil an entire regional listener-hour across hundreds of members. Avoid interpreting these counts as independent trials. Simultaneous service in separate areas assumes adequate isolation even when a client can see a neighbor. The model omits calibrated PER curves, capture, cross-cell blocking, adjacent-channel leakage, BLE coexistence, clock holdover, receiver energy and finite firmware memory. Measure both directions, control visibility, channel, spreading factor, failed attempts and fade duration before selecting coverage boundaries.

## Reproduce

Use Python 3.9 or newer with standard-library dependencies from the repository root. The [driver](../tools/qk_beat_runs.py) outputs JSON Lines, one CSV row per case and seed with `--csv`, or a pooled comparison with `--summary`. Use the four-hour run to iterate before longer comparisons.

```sh
python3 -B tools/qk_beats.py --hours 4 --start-hour 17 --elastic quiet --json
python3 -B tools/qk_beat_runs.py stress --seeds 1710 83171 1711 83172 --csv
python3 -B tools/qk_beat_runs.py coverage --summary
python3 -B tools/qk_beat_runs.py legacy --csv
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

Use `--cases field plan dense blocked` with the coverage suite for the main dynamic comparisons. The default individual simulation uses balanced admission with zero assumed margin improvement and no lending. Original simulated outputs and derived data are CC BY 4.0, Jonathan Yantis.
