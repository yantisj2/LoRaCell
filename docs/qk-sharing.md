# Shared fallback, roaming and tower transport

Offline QK cell proposal · Jonathan Yantis · MIT

**Pair clients of the same link class. Let them alternate turns. Keep room for a second set of slots when many clients begin failing.** Across 256 clients, this saves 56.00 seconds of receiver schedule every three minutes in ordinary conditions and 35.52 seconds even with both sets open. All towers require independent local PPS.

Use the [64-client first trial](qk-v1.md) for implementation scope. This document examines scaling beyond it. It revises the [dedicated fallback baseline](qk-cell.md), retaining its registration, stop-and-wait receipt bits, PHY table and plan cutover unless changed below. [Client receipts and subscriptions](qk-delivery.md) cover delivery beyond tower custody.

The [mixed regional study](qk-regions.md) models bidirectional extensions with the two radios at the child site and one shared site budget. The receive-only head and earlier dedicated-radio estimates below have different functions and airtime assumptions.

## Confidentiality and airtime

QK specifies an authentication tag for timing. That alone does not establish confidentiality. **Encrypt and authenticate application data with ChaCha20-Poly1305** using separate directional keys derived for each authenticated device session. The link format already includes the full 16 B tag. Encryption preserves plaintext length under [RFC 8439 §2.8](https://www.rfc-editor.org/rfc/rfc8439.html#section-2.8). No explicit nonce bytes are needed when both ends can derive a unique nonce from the absolute epoch and unique physical opportunity under that key. Use crash-safe counter ranges and fresh keys on uncertainty. Do not shorten the tag.

| 16 B reading | Radio bytes | SF5 RF ms | SF7 RF ms | SF9 RF ms |
|---|---:|---:|---:|---:|
| Trusted serving tower, 8 B encrypted control and 16 B tag | 40 | 8.208 | 24.640 | 86.272 |
| Private from serving tower, additional 8 B endpoint reference and 16 B tag | 64 | 12.048 | 35.392 | 116.992 |
| Four readings to a trusted tower under one link header and tag | 88 | 15.504 | 46.144 | 147.712 |

The last two rows exceed the proposed SF9 and SF8 **uplink** payload limits. Regrant or fragment before sending. A transparent receive head can pass the original 40 B ciphertext without having any device traffic key. For a trusted tower, terminate encryption once and re-encrypt batches on the backhaul. For an untrusted serving tower or private peer message, seal the inner object to the endpoint and keep it identical during forwarding. Bind origin, destination, key generation, message ID and expiry. A link ACK then proves local custody only. Size the routes and any proof traffic separately. Neither timing nor packet existence becomes secret.

## Receiver capacity and failure load

The balanced cell has 64/64/64/32/32 clients assigned to SF5 through SF9. Each client has one to four lanes. Every primary retains a separate signed receipt bit, even when sharing a fallback opportunity. The time below includes slot guards. Empty receive slots consume no transmitter allowance.

| Alternative reservation | Slots / 180 s | Reserved RX | Released vs baseline | All clients failing, received by +9 min | By +18 min |
|---|---:|---:|---:|---:|---:|
| One per lane | 512 | 76.48 s | — | 82.83% | 88.07% |
| One per device | 256 | 40.96 s | 35.52 s | 82.83% | 88.07% |
| Two clients alternate | 128 | 20.48 s | 56.00 s | 65.04% | 87.53% |
| Pairs, except dedicated for SF8/9 | 160 | 26.24 s | 50.24 s | 69.79% | 88.33% |
| Four clients alternate | 64 | 10.24 s | 66.24 s | 32.96% | 72.77% |
| Random per class | 128 | 20.48 s | 56.00 s | 22.49% | 31.04% |
| Pairs with expansion | 128–256 | 20.48–40.96 s | 35.52–56.00 s | 75.41% | 87.86% |

This comparison uses the original 512-lane layout and eight-epoch hold after four tries. Each of 24 bursts offers one packet per affected client and forces both primary attempts to fail. At 25%, 50% and 100% affected, the +18-minute shares for pairs were 87.50%, 87.70% and 87.53% against 76.69%, 59.60% and 31.04% for random choice. Denominators are 1,536, 3,072 and 6,144. Random choice lost 14,830 transmissions to modeled pool collisions in the full burst and 15 reports were still missing after drain. Pairs had zero scheduling collisions and no missing reports after drain. This excludes outside interferers from the scheduling collision count.

### Allocation and retries

1. Group by granted PHY and maximum payload. Allocate stable class-local positions in pairs at grant time. Pair membership must never shift when another device leaves. For these templates the rank follows from the assigned lane layout. Never repack active short IDs. Each physical opportunity has a single eligible owner. The first set belongs to the member with rank parity equal to the absolute epoch parity. The second set serves the other member.
2. A client chooses its oldest ready alternate, breaking ties by least recent send and rotating lane order. Limit each client to one alternate per epoch. Other lanes may use their own primaries. No lane sends twice. The tower knows the owner from the schedule and checks up to four possible lane contexts. Require a unique valid AEAD result. Associate the receipt with the original lane. A late or invalid packet cannot change ownership.
3. Place all primaries first in each data row, then the first set of eight alternatives in the original class order, then an identical second set. Each set has 2/2/2/1/1 slots. Only the extra set requires a current signed enable bit. A missing page never opens it. The two sets share no physical opportunity. Keep the normal turn stable under page loss. The simulation opens the extra set for the next three epochs after ≥16 valid alternate receptions in an epoch, extending while busy. The flag always describes the current epoch. A total outage cannot trigger expansion this way.
4. Use [the original receipt rule](qk-cell.md#receipts-and-retries) with **two distinct explicitly negative attempts** before moving. Following the fourth unsuccessful attempt wait two epochs, after the fifth four, then eight, always subject to ownership and fresh authority. Missing pages cause no negative evidence. Stop scheduled sends after three missed pages or earlier authority expiry. After two alternate successes and three favorable margin observations return to the primary. Reclassify persistent problems by grant. Keep the original registration and hard expiry independent of the slot.
5. Retain the separate keyed [hop permutation](qk-cell.md#trust-time-and-channel-hopping) for each role and physical position. Use the absolute epoch even on silent opportunities, with distinct stream IDs for each bank, primary lane, downlink and trunk. The receiver must predict a shared slot without knowing which lane won. Do not derive that channel from the pending message or its lane. Bind the selected lane, owner, region, cell, lease, plan, epoch, physical slot, profile and frequency to authentication. Different role streams can coincide in frequency. Test channel reuse, adjacency, occupancy and regulatory limits on **actual sends**, including sparse users and rotating ownership.

Keep the second set available for preemptible listening or scanning only. If there is no other use for that time, opening both sets continuously is simpler and faster for individual retries. A hard reservation must fit with both sets open.

### How much additional traffic fits?

All rows keep the same 256-client ceiling, 16 data rows, 180 s epoch and 240 ms optional tower TX budget. One lane carries at most one packet per epoch. The largest values require actual demand and qualifying links.

| Plan | Primary counts per row, SF5…9 | Lanes | Maximum app B | Expanded row / 7.6 s | Page B | Cell charge bound |
|---|---|---:|---:|---:|---:|---:|
| Original dedicated | 14/7/7/2/2 | 512 | 48,128 | 7.410 s | 160 | 8.156 s |
| Original with sharing | 14/7/7/2/2 | 512 | 48,128 | 5.190 s | 160 | 8.156 s |
| Match original requests | 16/8/8/2/2 | 576 | 54,784 | 5.500 s | 168 | 8.285 s |
| Intermediate | 16/12/12/2/2 | 704 | 65,024 | 6.180 s | 184 | 8.543 s |
| Higher demand | 16/16/16/2/2 | 832 | 75,264 | 6.860 s | 200 | 8.801 s |
| Tight | 16/16/16/4/4 | 896 | 76,800 | 7.320 s | 208 | 8.930 s |
| Four per client | 16/16/16/8/8 | 1,024 | 79,872 | 8.240 s | 224 | 9.188 s |

Start expansion at **576 lanes** when clients request 4/2/2/1/1. That fills the original demand and adds 13.8% application capacity. The 832-lane plan adds **62.5% more reservations and 56.4% more bytes** relative to the baseline, if medium clients can use all four. It spends 26.72 s of the 35.52 s guaranteed savings on new primaries. Reject 1,024 because the expanded row overflows. These figures charge 21 cell groups with a 10 ms packet reserve. The [independent cell budget](qk-airtime.md) excludes carrier timing. Retain [the airtime gates](qk-cell.md#airtime-and-rf-limits). A wider page is a real cost even when uploads are rare.

### Failure duration matters

Here the revised retry ramp applies. The sustained event lasts one hour, starting at epoch 12. All 256 clients lose 15 dB uplink and 4 dB downlink. Each row counts arrivals born **during** that event, including samples replaced before transmission. The burst is a separate forced-primary failure. The model tracks reception at the serving tower, independently of later receipt delivery to clients.

| Layout and arrivals every 9 min | Dedicated per lane | One per client | Pairs | Pairs with expansion |
|---|---:|---:|---:|---:|
| 512 lanes, one report per client | 38,043 / 40,987 | — | — | 38,042 / 40,987 |
| 512 lanes, one report per lane | 77,295 / 81,862 | — | — | 69,548 / 81,862 |
| 576 lanes, one report per client | Does not fit | — | — | 37,873 / 40,905 |
| 832 lanes, one report per client | Does not fit | 92.83% | 83.28% | 37,877 / 40,914 (92.58%) |
| 832 lanes, one report per lane | Does not fit | 72.16% | 49.54% | 94,243 / 132,974 (70.87%) |

- At 832 lanes, expansion delivered **93.46%** of forced-burst reports by +18 minutes, versus 86.54% with the original retry hold. P95 fell from 13 to ten epochs at a cost of 9,379 versus 9,203 alternate transmissions. Keeping every client's alternate permanently open reached 94.19%. The check seed gave 93.57% for expansion.
- The 16-reception trigger opened the extra set in 0/1,536 normal epochs including drain. Reducing it to eight opened it 210 times and improved affected one-report-per-client delivery from 92.58% to 92.81%. Raising it to 64 reduced that delivery to 86.05%.
- For 832 lanes, normal staggered reports delivered 319,096/319,488. During the fade the per-lane case delivered 74.47/67.26/67.39/85.75/84.00% across SF5…9. The fast clients compete with their own queues. Giving priority to one sensor report per client during trouble is more useful than more high-rate reservations. Even in sensor-only traffic the SF9 class delivered 4,270/5,111. A strong return link remains necessary.
- Five lost signed pages during the fade reduced per-lane delivery to 60.72%. Offering every lane every epoch reduced it to 28.09%. A separate receive head rescuing 50% of non-common failures in time raised the nine-minute per-lane case to **127,736/132,974 (96.06%)**. The second seed gave 71.10% direct and 96.26% with the head. This conditional recovery assumption needs measurement.

## Receive diversity and roaming

**Every tower has its own qualified physical PPS and valid second labels.** On loss inhibit QK, scheduled cell TX and scheduled RF trunk TX locally. Requalify and fence stale context before resuming. Other towers keep their own clocks. Never steer a tower from a neighbor over IP, BLE or LoRa. A local radio peripheral can use the same tower's wired PPS fan-out. A separate transmitting tower needs its own reference. BLE carries data only.

A fixed sensor sends once. A better-positioned receive-only head can listen to that cell's schedule and forward the unchanged ciphertext, slot context and measured signal quality over an authenticated link. Give it only the needed receive schedule. It does not issue grants, receipts or time. A separate serving tower authenticates and deduplicates copies, durably commits one and advances the bitmap. Close the previous snapshot 500 ms before the next epoch in the transport test. Discard uncommitted late copies from closed windows. A published negative cannot be silently reversed by late delivery. A strong receive head cannot repair a weak downlink. Preserve access to the signed page and QK or change cell.

Use [the original two-observation, 6 dB movement rule](qk-cell.md#roaming-and-routing) with margin, backhaul health, load and expiry checks. Prefer forwarding for an isolated better reception. For an actual move, discover locally, authenticate against the device PSK via home, reserve a new local ID and lane, and atomically advance the single serving binding generation at home. Stop using the old context before transmitting at the new tower. Require fresh authenticated admission and session keys. Fence the old lease through expiry or confirmed cutover. Preserve original message IDs and route receipts to the latest serving binding. A delayed grant cannot revive an older generation.

Distinguish [forwarding and handover](https://lora-alliance.org/wp-content/uploads/2020/11/TS002-1.1.0_LoRaWAN_Backend_Interfaces.pdf#page=23). Keep a stable regional home address even as eight-bit client IDs change. Use provisioned route handles mapped to home, endpoint and binding generation. Cache recent origin IDs, enforce [expiry](https://www.rfc-editor.org/rfc/rfc9171.html#section-4.2.6) and a hop limit, and return a stale binding to home for resolution. Forward one copy per interested destination cell. Prefer a direct authenticated link to home. Do not flood. A partition can buffer bounded existing custody, but cannot create competing owners. Cross-region mobility requires delegated trust, reachable authorization, compatible profiles and permitted channels. Reserve admission headroom for visitors. Full-cell tests have none.

## Backhaul choices

The routing model tests one bidirectional edge, separately from RF access and the optional [end-to-end receipt experiment](qk-delivery.md). Each tower has 256 sensors generating one report every nine minutes, ten one-way peer messages and two moves per hour per direction. Only a stated fraction of **accepted** sensor data crosses the link. Remaining sensor data terminates locally. Counts include both directions, 24 runs of 24 hours per case.

| Transport | Max records per direction per epoch | Routed sensors delivered at 2% / 10% / 25% / 100% remote | 10% using compact trusted batches |
|---|---:|---:|---:|
| IP, 10 kB/s | 25,000 | ~100 / 100 / 100 / >99.99% | — |
| Direct BLE between nearby sites, 400 B/s | 1,000 | 100 / >99.99 / >99.99 / >99.99% | — |
| Shared SF7 radio | 4 | 99.92 / 36.15 / 14.55 / 3.64% | 72.28% |
| Second SF7 radio, local BLE | 24 | >99.99 / 99.99 / 99.88 / 25.90% | 99.99% |
| Second SF9 radio, local BLE | 8 | >99.99 / 80.37 / 32.35 / 8.09% | 99.97% |

**Prefer IP where available.** For distant isolated sites, carry queued bytes over BLE locally into a second LoRa radio at each tower. Use SF7 if the measured path supports it. A longer SF9 link can handle the modeled 10% load when towers may aggregate trusted readings. Requiring opaque end-to-end records cuts that rate. Even SF7 with compact batches delivered only 51.81% when every reading needed forwarding. Terminate locally, aggregate or add transport capacity. Give every hop its own bidirectional service budget.

- A 216 B trunk packet contains an 8 B control area with sequence and reverse feedback, 16 B AEAD tag and four 48 B routed records. Each record budgets 8 B of mapped routing metadata plus a 40 B opaque object. A trusted 16 B reading needs 24 B including metadata and shares the outer encryption. Moves and messages always consume 48 B. Reserve reverse slots for feedback even when data is absent. Success probabilities include transport acknowledgement. Partial-packet RF totals in the model omit empty ACK transmissions, so use reserved maxima for admission.
- A single shared-radio SF7 send costs 112.976 ms. With one SF8 grant and one 88 B SF7 downlink it consumes 231.472 of 240 ms. Place opposing directions at beat 0 +7.8 and +8.3 s. This leaves almost no room for group traffic. A dual radio can instead use beat 9 +5.9 to +8.7 s for six SF7 or two SF9 packets per direction. Max charged TX per direction is 677.856 or 671.776 ms per epoch, 14.235 or 14.107 s over 21 groups. These scenarios assume a separately permissible transmitter budget. A second radio confers no automatic extra allowance. Check site limits, isolation, common power and receiver desensitization before counting it.
- Stage both directions ahead of deadlines, with sequence, integrity, flow control, drop reporting and persistent bounded queues. Six full packets each way require at least 2,592 B per epoch at the local bridge before BLE framing. Keep short turnaround and trunk acknowledgements at the radio. At 400 B/s of available application capacity the transfer alone takes 6.48 s. Never depend on BLE to trigger a precise RF transmission. Use [authenticated LE Secure Connections pairing](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core-60/out/en/host/security-manager-specification.html) and application authentication. [BLE throughput](https://docs.silabs.com/bluetooth/11.2.0/bluetooth-fundamentals-system-performance/throughput) depends on the connection, MTU, controller and competing workloads.
- A receive head forwarding **every capture** is a different load. The 832-primary FIFO model adds 32 B transport overhead. At one-third activity, 400 B/s carried all 66,595 small captures on time and 99.89% of full ones. At full activity just 0.29% of 199,680 full captures met cutoff at that rate. 1,000 B/s met all in this model. Target at least 2,000 B/s net with queue telemetry and test reconnects. This model excludes alternates and other simultaneous BLE users.
- Route service prioritizes handoff replies, requests, peers, then remote sensors. Per epoch each local tower can grant once and send one peer message. Each succeeds with 90% probability, retrying grants next epoch and peers three epochs later. A move needs a round trip and a local grant. Lifetimes are ten epochs for moves and messages and twenty for sensors. IP/BLE/LoRa transfer probabilities are 99.9/99/95%. No final drain. At 10% remote with dual SF7, 2,216/2,231 moves and 11,237/11,523 messages completed. Successful P95 was nine minutes for moves and 24 minutes for peer delivery. This excludes discovery, first access, location scanning and final endpoint proof.
- Losing transport for ten epochs twice lowered those completion shares to 98.07% and 96.13%. Losing tower A's PPS for five epochs twice blocked 15 moves, 110 peers and 2,053 remote samples before admission. Among remaining offers 99.32% of moves and 97.13% of peers completed. Both ends must be available for the simulated RF edge. The model resumes immediately after the injected outage. Actual requalification can take longer.

## Reproduce

Run [the shared-cell simulator](../tools/qk_shared.py) from the repository root with Python 3.9+ and NumPy 1.22+ (tested 2.0.2). No hardware or enrollment is involved.

```sh
python3 -B tools/qk_shared.py
python3 -B tools/qk_shared.py --seed 83171
python3 -B tools/test_qk_shared.py
node tools/test_qk_envelope.mjs
```

Each seed emits 289 JSON records. Each pool case has 24 trials of 48 offered epochs plus 16 drain epochs. Epochs 12–31 carry the common impairment for the selected fraction of whole clients. Stagger normal offers independently by lane. Use one immutable in-flight and one replaceable waiting sample. The counts preserve replacements and unfinished samples. Three- and six-epoch deadlines are measured from the birth epoch, inclusive. Burst first-delivery percentiles count missing clients as 999, a censoring sentinel. Trials use common random draws within a layout. The reference and check seeds are sensitivity checks, not confidence bounds.

Use the baseline synthetic mean levels and thresholds, 4 dB slow noise correlated 0.65 across epochs per client and independent 4 dB fast noise. Add 3% erasure, Poisson interferers at 0.055/s covering 100 ms plus packet duration, and a 2% hard uplink loss shared by the direct and remote paths. Receipt page loss is common to a client's lanes. This model has no local RF survey, capture benefit, adjacent-channel geometry or measured channel-specific attenuation. The expansion trigger, margin rule, conditional receive-head gains and backhaul probabilities need field evidence. The [original overlap study](qk-cell.md#two-overlapping-towers) used different slot geometry. No clock precision, RF authorization, BLE coexistence or installed firmware is established. Model output and derived data are CC BY 4.0, Jonathan Yantis.
