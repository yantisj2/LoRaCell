# A variable-range LoRa cell on QK

Offline design proposal · Jonathan Yantis · MIT

**Start with one half-duplex tower, a three-minute schedule and one signed receipt page for the whole cell.** Give each sensor a durable local address and a recurring transmission opportunity with a reserved longer-range alternative. A successful sensor needs no additional request, range negotiation or individual ACK. A failed transmission can move to the alternative without asking the tower.

The proposed starting limit is **256 attached devices and 512 independent uplink reservations**. A strong nearby client can hold up to four. Give every admitted sensor one before allocating extras. Under the balanced demand model the cell carries up to **48,128 application bytes every 180 seconds** before errors. For routine reporting, start at one sample per reservation every nine minutes. When every reservation received a new sample every epoch, 9.44% of samples were superseded before transmission.

The two main constraints are time spent listening at the tower and capacity for **downstream** grants and messages. Keep the carrier and [cell service budgets](qk-airtime.md) separate. QK timing remains unchanged in this study. The 1 µs target and 5 µs cutoff are inputs. All traffic results below assume an eligible clock unless a gate is explicitly exercised.

[Frame](#frame-and-range-classes) · [Registration](#registration-and-renewal) · [ACKs and retries](#receipts-and-retries) · [Messaging](#downstream-and-peer-messages) · [Plan changes](#changing-the-mix) · [Roaming](#roaming-and-routing) · [Reproduce](#reproduce-the-study)

## Frame and range classes

A **beat** is ten seconds. An **epoch** is 18 beats. A **lane** is one logical reservation with a primary slot, a later alternative slot and one bit in the receipt page. For a given plan each physical slot has fixed direction, spreading factor (SF), bandwidth, coding, maximum length and relative time. The RF center changes on every occurrence. Only one packet may use a lane in an epoch.

| Beat in the epoch | QK at the start | Cell activity, seconds from the nominal beat |
|---|---|---|
| 0 | META and time | +1.2 receipt page, +2.0 optional grant batch, +2.8 through +7.4 optional downlinks |
| 1–8 | Time | +1.2 through +8.8 uplink row, once per beat |
| 9 | Time | +2.0 through +5.84 random access, remaining time for scanning or future capacity |
| 10–17 | Time | Eight more uplink rows |

Use the **nominal** grid even after a missed or late timing packet. QK retains ±200 ms displacement, 0–50 ms launch allowance, 12 preamble symbols, explicit header, CRC, full 16-byte tag and three exact prior launch reports. Beat 0 is 108 B SF8 4/7, beat 9 is 76 B SF8 4/6 and the other 16 are 76 B SF7 4/6, all at 500 kHz. No catch-up packets. The latest modeled QK end is +362.768 ms. The previous cell window closes by −1.2 s. Keep these boundaries if a later timing profile fits them.

### One balanced uplink row

Use 500 kHz and 4/6 for all cell packets. A data packet has 8 B of control and a 16 B authentication tag. The application column is the maximum remaining payload. Send only the bytes needed. The tower visits the pairs in table order, primary then alternative, repeated by the count. Each of the 16 data beats gets the same row.

| Primary → alternative | Pairs per row | App B | RF ms at maximum, primary / alternative | Reserved ms, primary / alternative |
|---|---:|---:|---:|---:|
| SF5 → SF7 | 14 | 128 | 25.488 / 73.792 | 70 / 120 |
| SF6 → SF8 | 7 | 96 | 34.848 / 107.648 | 80 / 150 |
| SF7 → SF9 | 7 | 64 | 46.144 / 147.712 | 90 / 190 |
| SF8 → SF9 | 2 | 32 | 58.496 / 104.704 | 100 / 150 |
| SF9 → SF10 | 2 | 16 | 86.272 / 160.256 | 130 / 210 |

Number the 16 data rows from zero, skipping beats 0 and 9. The ACK index is `32 × row + pair`. In row zero the first primary starts at +1.200 s, its alternative at +1.270 s and the next pair at +1.390 s. Each row lasts 7.410 s and ends at +8.610 s. The last 190 ms in the row envelope stays free.

- **Useful rate.** Four full SF5 reservations offer 512 B per epoch, about 22.8 bit/s, against 16 B or 0.71 bit/s for a single SF9 reservation. Distribute a device's lanes across different beats. Its next fragment can use a different lane while it waits for the first receipt.
- **Efficiency.** At maximum payload the 512 primary packets occupy 19.413 s per epoch. With a common 16 B report they use 10.418 s, compared with 12.616 s at all SF7 or 44.171 s at all SF9. These comparisons hold every report size equal. An all-SF7 tower loses weak links.
- **Price of independent fallback.** The tower reserves 42.08 s for primaries and 76.48 s for alternatives per epoch. That is 65.9% of wall time even if few clients send. Empty slots consume no TX airtime. The tower can skip an alternative after a valid primary. Do not sell that time twice. This design assumes a powered tower.
- **Switching budget.** The tightest slot has 41.504 ms beyond modeled RF. Allocate 10 ms for TX overhead, 30 ms for radio turnaround, tuning and processing, and 1 ms combined for residual launch, propagation and boundary error. Center that last allowance around the nominal arrival. Pre-arm timers in hardware, keep storage writes off the retune path and skip an operation that cannot finish. These are unmeasured requirements. A slower radio needs a smaller row. The 5 µs clock cutoff is distinct from this guard.

The [Semtech driver airtime calculation](https://raw.githubusercontent.com/Lora-net/sx126x_driver/master/src/sx126x.c) has a special branch for SF5/6. With the above settings and total radio payload B, set `k = ceil((8B + 36 − 4SF + h) / (4SF))`. For SF5/6 use h = 0 and 26.25 fixed symbols. Otherwise use h = 8 and 24.25. Add `k × coding denominator` symbols and multiply by `2^SF / 500000` seconds. Keep the 12-symbol preamble and check silicon compatibility, particularly legacy SF6 and the 500 kHz TX workaround in [SX1261/2 §§6.1 and 15.1](https://uelectronics.com/wp-content/uploads/2022/12/Datasheet-LoRa-SX1262.pdf#page=38).

### Choosing the shortest usable slot

Use a filtered estimate of **uplink** RSSI, calibrated noise floor, SNR, delivery history and client capabilities. Correct beacon RSSI for tower/client power and antenna asymmetry. Compare it with tower observations from registration and later uplinks. Discount isolated strong packets and include missed opportunities. Do not turn RSSI into a distance estimate.

Start with the fastest available class having about 12 dB margin at both ends, measured over several channels. If none fits, test a lower rate under a provisional grant where timing is still valid, seek another tower or defer. Use SF7 registration for a comfortable link and SF9 when uncertain. Never change a reserved slot's SF in place. Apply changes through its alternate or a new grant. If an alternative is used for a sustained period, reduce the offered rate and renegotiate a smaller payload at a stronger primary. Preserve the original payload capacity until the current message settles.

The traffic model uses illustrative SF5…SF10 thresholds of −110, −113, −116, −119, −122 and −125 dBm. The 12 dB rule therefore starts SF5 at −98 dBm and SF9 at −110 dBm. Replace the thresholds with per-board packet tests. [LR2021 Table 3-17](https://www.mouser.com/pdfDocs/61979758LR2021_V1_1_datasheet.pdf#page=55) lists typical 500 kHz, 64 B, 4/5 sensitivities from −116 dBm at SF5 to −130 dBm at SF10. The SX126x sheet gives −117 dBm for SF7/500 in its boosted split path. These are different test conditions. A tower may hear SF10 well beyond the area where the device can maintain QK and receive the control page.

A separate sweep gave 12,000 equally sampled link-class draws a 16 B report and 2 dB standard deviation of estimation error. Each row uses the same draws. Success is conditional on attempting. The deferred column matters.

| Selection | Deferred | First sends received / attempted | RF ms per success |
|---|---:|---:|---:|
| Fixed SF7 | 0 | 11,206 / 12,000 | 26.39 |
| Fixed SF9 | 0 | 11,486 / 12,000 | 90.13 |
| 6 dB margin | 1 | 10,779 / 11,999 | 16.49 |
| 9 dB | 64 | 11,128 / 11,936 | 25.45 |
| 12 dB | 795 | 10,657 / 11,205 | 36.37 |
| 15 dB | 2,795 | 8,811 / 9,205 | 44.37 |

Choose 12 dB for a roughly 95% first-send target on admitted links. A 9 dB provisional service admits more devices at lower cost. With an uncorrected +6 dB estimate bias, the 12 dB rule fell to 89.83% success. Validate the return path before granting a durable fast rate.

## Registration and renewal

Keep three names separate. A **tower ID** identifies the serving cell within a region. An **8-bit client ID** from 0 to 255 is local to that tower and lease generation. A stable home identity stays in the authenticated registry. A lane number names airtime. A short ID alone never authorizes a packet or identifies a destination outside the serving cell.

1. Discover nearby candidates using enrolled regional search schedules and local observations. Cycle through authorized discovery contexts and tower phases. Verify QK META, its source and a current tower-signed page using enrolled trust anchors. No production image pins a mesh. A ±45 s hint is for search only. A new context requires a new authenticated admission.
2. In beat 9 open 16 SF7 slots of 90 ms followed by 16 SF9 slots of 150 ms. Choose one slot in the appropriate pool with a per-device keyed draw. Registration includes the upstream request. Budget 48 B for an 8 B rotating lookup hint, 8 B durable transaction number, 16 B encrypted request and 16 B tag. The request describes capabilities, demand, observed margin and any renewal or roam handle. Verify using a **unique device PSK** or the home admission service. Never transmit the PSK.
3. At beat 0 of a later epoch, one SF8 packet carries up to five individually sealed 48 B grants. Try the small bounded set against the outstanding request. Bind the response to the authenticated request and current tower. Allow 32 B before the tag for a fresh 8 B session value, 4 B each for lease generation, start and end epochs, 2 B plan generation, 1 B client ID, 1 B lane count and initial receipt bits, and four 2 B lane indices. Unused entries are canonical. These are byte budgets for review.
4. Persist the allocation before sending. Queue retries idempotently by device and transaction, reserving one mapping until safe expiry. A grant becomes useful on the first scheduled uplink, which doubles as confirmation. A lost reply cannot free a live assignment. Re-issue the same mapping in a freshly protected response. When full, close new admission on the signed page, preserve existing lanes and honor the announced backoff. No per-device denial storm.
5. Propose a 30-day maximum authorization and seven-day inactivity limit. Refresh activity with an authenticated data acceptance. The client extends only on positive feedback, conservatively from that message's first send. Never exceed the hard grant end. Renew early via ordinary data and stagger by device. For an idle device use a scheduled keepalive or let the lane expire. At 256 clients a standalone 48 B renewal grant per client every 30 days averages 8.53 grants and 0.532 charged tower seconds per day. Daily renewal costs 15.962 s/day before losses.

A sensor restart retains its mapping, pending payload, counters, outstanding transaction and replay floors. Reacquire timing and fresh signed authority before transmitting. Resume silently only if the same context, lease and receipt state can be proven. Require a fresh PSK exchange on changed tower, boot, trust context or uncertain state. On tower restart fence the old generation, recover the ledger and reconcile outstanding messages. Quarantine abandoned IDs and lanes through their last possible validity or a proven authenticated cutover. Revoke access at the tower immediately and rotate group material when required.

### Join storms

Use uniform random backoff over 1…2, 1…4, then 1…8 epochs after unanswered requests. When the signed page reports a backlog of at least two grant batches, use 1…8 immediately. For a planned installation spread first attempts over `ceil(expected clients / 4)` epochs, announced as a power-of-two window rounded up. Existing valid leases avoid this process on ordinary loss.

The model ran 120 cold bursts per case with 75% SF7 and 25% SF9, collision loss for every overlapping request in a slot, 10% singleton loss, 5% common grant loss then 5% recipient loss. A FIFO holds unique waiting clients. Delays run from the first access window to grant reception on a 90 s half-cycle grid, excluding discovery, training and first data. Unfinished requests remain counted at six hours.

| New clients | Policy | Requests per client | P95 client wait | Bursts fully granted | Clients unfinished |
|---:|---|---:|---:|---:|---:|
| 16 | Bounded, five grants | 1.89 | 19.5 min | 120/120 | 0 |
| 64 | Spread first attempts, five | 1.64 | 52.5 min | 120/120 | 0 |
| 256 | Retry every epoch, five | 94.77 | Survivor bias | 0/120 | 23,031 |
| 256 | Backoff to 32 epochs, one grant | 9.31 | Survivor bias | 0/120 | 17,789 |
| 256 | Backoff to 32 epochs, five | 5.55 | 202.5 min among completions | 97/120 | 24 |
| 256 | Bounded, five | 8.59 | 172.5 min | 120/120 | 0 |
| 256 | Spread first attempts, five | 1.78 | 187.5 min | 120/120 | 0 |

For 256 spread starts the P95 **last** grant took 238.5 minutes. The ideal no-loss floor is 52 batches. Spreading reduced total requests from 263,944 to 54,664 across the bursts. Five grants together cost 209.808 ms charged versus 311.760 ms separately. For routine single arrivals send the next available batch without waiting to fill it. The access test assumes sufficient class capacity and measures grant service separately from the layout admission test.

## Receipts and retries

Send one SF8 page at +1.2 s each epoch. A 160 B page has 16 B of plan and downlink control, a 64 B bitmap, a 64 B tower signature and a 16 B group authentication tag. This borrows the scheduled bulk feedback principle from [FREE](https://arxiv.org/pdf/1812.05744#page=4). The key difference here is that the bit **persists**.

Each lane uses stop-and-wait with one immutable outstanding message and a full durable sequence counter. The page publishes the low bit of the last committed counter as of the preceding epoch's close. A new grant establishes the starting counter and bit. Ignore snapshots predating either the grant or the attempt. Accept exactly the next counter once, atomically with durable custody and duplicate suppression. Repeated delivery of the same message leaves the bit unchanged. Only advance after a newer, verified page for the same lease and plan confirms the expected transition. A stale, unavailable or incomplete snapshot must never assert a negative. Skip the page if its state is uncertain. On ambiguous recovery reconcile the full counter in a private grant before reuse.

| Observation | Client action |
|---|---|
| Bit advances | Retire that message. The next one may use this epoch's lane. |
| Page missing | Hold the outstanding message. No retry and no range penalty. Stop scheduled TX after three missed pages or earlier expiry. |
| First distinct attempt explicitly unconfirmed | Retry in the next available primary, normally 180 s after the attempt. |
| Two distinct attempts explicitly unconfirmed | Use the paired alternative from the next opportunity, normally 360 s after the first send. Keep the same logical message. |
| Four total attempts with no acceptance | Limit further probes to one per eight epochs, with explicit negative feedback. Seek a new grant or tower when available. Expire at the authority boundary. |
| Two consecutive alternate successes and three consecutive high-margin observations | Probe the primary with new data. A persistently weak client stays on the alternate and can request a permanent change on its next data packet. |

Example with no feedback loss. A sensor sends in epoch 40, sees an unchanged bit in 41 and retries. In 42 it sees the second negative and sends on the alternative. The tower accepts it. If page 43 disappears, page 44 still carries the changed bit. The sensor sends no duplicate and needs no separate command to change SF. Never skip an in-flight counter to send a fresher reading. Coalesce only unsent telemetry. Queue messages requiring reliable delivery separately with explicit deadlines and failure reports.

### How the policies compared

Each policy faced the same generated packet outcomes. A sample arrives every three epochs with random phase. Results count delivery to the tower including a 16-epoch drain. RF cost includes failed sends and retries. The longer path test makes the uplink 15 dB weaker for 20 of every 80 epochs and the downlink 4 dB weaker.

| Policy change | Busy delivered | Busy RF ms per delivery | Fading delivered | Fading RF ms per delivery |
|---|---:|---:|---:|---:|
| **One page, two negatives, two successes** | **99.84%** | **48.47** | **97.33%** | **67.93** |
| Switch after one negative | 99.92% | 69.54 | 98.13% | 76.89 |
| Switch after three | 99.84% | 44.34 | 95.41% | 63.96 |
| Never switch | 99.84% | 43.61 | 88.58% | 49.27 |
| Stay for eight successes | 99.85% | 58.71 | 97.50% | 85.19 |
| Wait two epochs per retry | 99.46% | 48.40 | 96.32% | 65.34 |
| Offer alternative every fourth epoch | 96.40% | 47.49 | 86.77% | 59.72 |
| Repeat page within beat 0 | 99.88% | 48.41 | 97.27% | 68.25 |
| One page per two epochs | 95.31% | 48.59 | 93.06% | 64.37 |

Switching after one miss was expensive on stable links. Two misses recovered most of the fading loss. Long waits after a known miss saved little at ordinary loads. Blind retry on missing feedback added **7,751 redundant transmissions** in the busy run. With a page every 180 seconds the tower can confirm 512 lanes for 148.368 ms charged. Even one 24 B SF8 response per client would cost 11.244 s per epoch at full participation.

| Selected policy | Unique delivered / offered | Coalesced before send | Attempts per delivery | P95 epochs to receipt from sample |
|---|---:|---:|---:|---:|
| Mixed | 61,439 / 61,440 | 1 | 1.055 | 2 |
| Busy | 61,343 / 61,440 | 97 | 1.146 | 3 |
| Repeated fades | 59,799 / 61,440 | 1,641 | 1.219 | 3 |
| Five consecutive lost pages every 80 epochs | 60,501 / 61,440 | 939 | 1.054 | 3 |
| Mixed, every lane offered data every epoch | 166,928 / 184,320 | 17,392 | 1.054 | 2 |

There were no open samples after the drain in these rows. SF5 delivered 26,366/26,880 under fades, SF9 delivered 3,582/3,840. The aggregate is weighted toward fast lanes. Across the 12 primary trials, the share delivered in at most three epochs under fades ranged from 95.35% to 97.15%. The second seed gave 97.03% eventual delivery under fades and 88.63% without fallback. At saturation a second page improved mixed delivery to 94.58% but doubled receipt airtime. Prefer another lane or a lower offered rate before repeating feedback across the whole cell.

## Downstream and peer messages

Reserve **240 ms of charged optional tower TX per epoch** shared by grants, private control and delivery. Grants have priority. Use up to five downstream opportunities at +2.8, +3.8, +4.8, +5.8 and +6.8 s in beat 0. Within each, predefine three separate positions at offsets 0, 200 and 400 ms. Select at most one.

| Position | SF | Maximum packet | Charge with reserve |
|---|---:|---:|---:|
| Nearby | 5 | 152 B | 35.488 ms |
| Medium | 7 | 88 B | 56.144 ms |
| Distant | 9 | 88 B | 157.712 ms |

One proposed 16 B page header fits a version and layout byte, a two-byte plan generation, next layout byte, four-byte activation epoch, one byte for grant count, commissioning window and load flags, and seven bytes containing five 10-bit selectors. Each combines a two-bit choice including idle with an eight-bit recipient. Bind the current absolute epoch and tower in the authenticated context. Use an individual session key for the actual message. A missed page costs a receive opportunity. A receiver need only wake for its advertised position. All unused positions stay silent.

A five-grant packet leaves 30.192 ms, so no full message fits alongside it. A single grant leaves enough for a distant message. The scheduler scans oldest eligible messages, deferring ones that cannot fit. In service, monitor oldest age per class and reserve a future epoch for a repeatedly deferred distant recipient. Report queue expiry and shed best-effort messaging before taking time from control.

**Allow the mix to vary each epoch.** With independent Poisson arrivals, 50/35/15% nearby/medium/distant, a ten-epoch queue lifetime, three attempts maximum and three epochs between attempts, compare fixed one-per-class delivery with five selectable opportunities. Assume 90% composite success per attempt including the return receipt. P95 is in epochs to the successful send, conditional on success. Actual receipt latency is additional.

| Messages/hour | Grant records/hour | Fixed delivered | Flexible delivered / offered | Flexible P95 | Expired / failed / pending |
|---:|---:|---:|---:|---:|---:|
| 10 | 1 | 99.76% | 2,856 / 2,862 | 3 | 0 / 2 / 4 |
| 30 | 20 | 96.79% | 8,661 / 8,718 | 4 | 10 / 5 / 42 |
| 50 | 1 | 71.20% | 14,415 / 14,467 | 4 | 1 / 14 / 37 |
| 50 | 20 | 68.20% | 14,004 / 14,523 | 8 | 415 / 5 / 99 |
| 80 | 20 | 42.80% | 16,188 / 23,224 | 9 | 6,591 / 0 / 445 |

Initially limit accepted peer traffic to about **30 single-packet downlinks/hour** while carrying 20 grant records/hour. Account by bytes, class and retries. This is a load target for the simulated mix. At all SF9 even one full message per epoch tops out at 20 attempts/hour. Long messages, remote receipts and relay hops lower capacity further.

Use tower-mediated store-and-forward first. The source uploads a destination handle, origin message ID, expiry and end-to-end protected body. The receiving tower ACKs **local custody**. Home delivery and recipient confirmation are distinct application events. Piggyback receipts on ordinary uplinks. Deduplicate across towers by origin and message ID. For example, an 8 B routing/fragment header and a 16 B end-to-end tag leave 40 B inside 64 B of link payload. A 16 B edge uplink needs fragmentation or a smaller application. With a 4 B fragment header per 16 B slot, a 64 B protected object needs six sends before retries. Rate-limit reassembly. A direct peer slot would need a mutual link test, two compatible schedules and its own receipt policy.

## Changing the mix

Choose a small catalog of row templates. Each plan keeps the epoch, control positions, ACK indices and PHY definitions. For every possible integer allocation up to 32 pairs and 7.6 s per row, first require one lane per admitted client. Maximize the smallest fraction of requested lanes served across classes, then payload bytes, then unused time. This objective protects medium-range clients from an allocation that only maximizes bytes. Break ties between equally qualified clients with a stable fair queue for extra leases.

In the study each row represents 16 devices asking for 4/2/2/1/1 lanes by SF5…9. An unmet primary request is a blocked client. This test holds class membership fixed. It allows neither untested cross-class service nor unlimited admission.

| Clients per row, SF5…9 | Best lane counts per row | Blocked with balanced plan → adjusted | Granted / requested lanes | Payload B per epoch |
|---|---|---:|---:|---:|
| 5/4/3/2/2 | 16/7/5/2/2 | 0 → 0 | 512 / 608 | 50,176 |
| 4/4/4/2/2 | **14/7/7/2/2** | 0 → 0 | 512 / 576 | 48,128 |
| 2/3/6/3/2 | 8/6/11/3/2 | 16 → 0 | 480 / 496 | 38,912 |
| 1/2/4/4/5 | 4/4/8/4/5 | 80 → 0 | 400 / 400 | 25,856 |

For balanced demand, 16/8/4/2/2 would carry 50,688 B, but fill only half of SF7 requests. The chosen plan fills 87.5% in each of the three faster classes. When extra lanes are scarce, preserve the primary and grant extras individually. For low-duty clients, offer longer application reporting intervals without transferring a sleeping device's slot to someone else.

**Rotate rarely.** Examine a week of service by class, including denials, actual bytes, alternate occupancy and queue age. As an initial operating rule, require sustained blocked demand or at least 10% more useful capacity for two review windows. Freeze the decision, distribute replacement grants privately, and repeat the signed next layout and activation epoch for at least a day. The activation generation is current + 1. Never wrap into an old context. Changed templates need a reviewed common catalog.

Stop issuing old-plan permits that could extend through cutover. A client missing three pages must already be quiet. Freeze new old-plan submissions early enough to settle or explicitly carry over outstanding IDs. Emit the final old receipts before activation. At the boundary require the new signed page and a matching new grant, even if the old allocation looked identical. Keep unresolved deliveries for full-counter reconciliation. Lost announcements produce silence and recovery. Rollback is another generation. A complete regrant of 256 devices costs at least 52 grant packets and roughly 2.6 hours of epochs. Prefer localized lease changes.

## Roaming and routing

Keep a stable home record and one authoritative serving lease. A neighboring tower can forward a duplicate over authenticated IP to the serving tower without taking over the client. For actual movement, prefer a candidate after **two consecutive observations at least 6 dB better**, subject to timing, load, backhaul reachability and admission. Use spare windows or staggered neighboring control phases. A receiver cannot monitor simultaneous pages on different channels. If current authority expires, cease TX and search immediately.

In 120 two-crossing tracks, independent 4 dB observation noise around a 15-epoch equal-power plateau per crossing produced 1,354 changes for strongest-now selection, 284 with 3 dB twice and 240 with 6 dB twice. The last spent 213 of 14,400 cycles attached to a tower over 10 dB worse outside the modeled two-cycle handoff. Requiring 6 dB three times also gave 240 moves but 472 weak cycles. The second seed gave 240 moves and 221 weak cycles for the selected rule. This is slow mobility. Six minutes of evidence plus join time cannot promise seamless vehicle handoff.

Use the [LoRa Alliance roaming roles](https://lora-alliance.org/wp-content/uploads/2020/11/TS002-1.1.0_LoRaWAN_Backend_Interfaces.pdf#page=22) as a precedent. Keep tower and regional roaming separate.

- Within a region, authenticate a new PSK request, stage a new short ID and grant, then fence the old lease with a monotonic home binding generation. Stop old-context transmissions before changing source. Require new QK admission, fit and session keys. Forward pending messages toward home with a bounded lifetime and duplicate cache. Only one tower may advance the serving binding.
- Across regions require a roaming agreement, delegated authorization, compatible regional radio plan and reachable home service. Bind the route to region, home tower, stable endpoint and binding generation. Never route on the eight-bit ID alone. On partition, buffer within established custody and expiry limits. Defer new ownership when home cannot fence the old lease.
- Prefer IP or independent backhaul. For RF-only sites, qualify both directions and measure overlap along actual routes. Budget separate scheduled store-and-forward slots, TTL, bounded queues and per-hop charges. Even one 88 B SF9 forward costs 157.712 ms of the 240 ms budget at the forwarding tower. Sharing a band or a clock provides no backhaul guarantee. Include adjacent tower collisions and front-end blocking in field tests.

### Two overlapping towers

The overlap test compares two independent cells on the same 64-center grid. For 480 epochs, probe all 512 lanes of the balanced cell. Select an alternative on 10% of opportunities at each tower, otherwise the primary. Use full-length packets, independent uniform channels and an independently active neighbor. Count each probe once if at least 10% of its duration overlaps a packet at the same or adjacent center. This is exposure to a potential collision. Received power and capture determine actual loss.

| Neighbor and occupancy | Aligned starts | Neighbor rows 120 ms later |
|---|---:|---:|
| Balanced, one third | 1.261% | 0.286% |
| Balanced, full | 3.783% | 0.854% |
| Edge, one third | 0.626% | 0.588% |
| Edge, full | 1.871% | 1.775% |

With both balanced rows full, only 3,078 of 245,760 probes overlapped a co-channel packet. Another 6,220 had adjacent-only exposure. The offset fits the spare 190 ms but helped much less across different templates. In the second seed the full edge case went from 1.849% to 1.853%. Do not count an offset as guaranteed capacity. This test excludes timing packets, pages, access and other transmitters. Evaluate those separately before using multiple towers.

## Trust, time and channel hopping

Retain QK's direct GNSS timing rules. Confirm only a locally captured, authenticated physical event whose exact tag and slot match a later report for n−1, n−2 or n−3. Never slide reports over skipped slots. Use each capture once. Age from physical launch, mark 60 s, expire by 62 s and keep the independent 780 s META limit. Four missed 180 s renewals can fit, a fifth cannot. Cache estimates for search only after expiry. A receipt page cannot renew META and META cannot renew a data grant.

For scheduled data TX require the same admitted source, boot, stream, capture and trust context, current page and lease, unexpired time through the packet end and a defensible error bound ≤5 µs. An initial access request requires all the same checks except an existing data lease. Unknown bounds inhibit TX. The accuracy goal is 1 µs. Include residual path delay, drift and hardware calibration. One-way propagation alone is about 3.34 µs/km from the [SI speed of light](https://www.nist.gov/pml/special-publication-330/sp-330-section-2). Use surveyed paths, bounded ranging or a defensible short-distance bound. A roaming position invalidates a stale path correction. The [Fixed500 measurements](ptob-sources.md#radio-timing) include a 6.224 µs maximum on 359 later TC-04 samples under a different profile. They cannot qualify this design.

Use a new cell protocol domain. Follow [HKDF](https://www.rfc-editor.org/rfc/rfc5869.html) separation for admission, uplink, downlink, group page and hopping material. Use reviewed [ChaCha20-Poly1305](https://www.rfc-editor.org/rfc/rfc8439.html) implementations and keep full tags. Use a tower-only [Ed25519](https://www.rfc-editor.org/rfc/rfc8032.html) signing key for the page, including the bitmap, plan and context. A group PSK holder can generate group-authenticated traffic. A signed page protects receipts and control but cannot by itself establish the source of every QK timing packet. Treat mutually untrusted timing receivers as an open source-authentication requirement before deployment.

Bind region, tower, key epoch, absolute epoch, plan, lease generation, direction, role, lane, leg, PHY and center as applicable. Use disjoint keys per tower, key generation, session, direction and role. Allocate a never-repeated packet nonce, for example absolute epoch [8] plus unique physical opportunity [4] under each traffic key. Scope registration protection to the device and durable request number. Bind grant subrecord position as well. A retry uses a new opportunity and nonce while retaining its application ID. The proposed 8 B data header can hold lane message counter [4], type/flags [1], port [1] and two control bytes. Infer the owner from the scheduled lane. Authenticate before acting. Commit nonce reservations, replay floors, counters, custody and airtime debt across crashes. Burn uncertain reservations. Halt on rollback. Canonical encodings, failure injection and independent protocol review remain open.

Use the [TSCH principle of separate time and frequency assignments](https://www.rfc-editor.org/rfc/rfc7554.html) and [MSF's distinction between stable and negotiated allocations](https://www.rfc-editor.org/rfc/rfc9033.html). Keep QK's frequency sequence independent of traffic. Use a stable regional discovery schedule and separate per-tower control hop key independent of the current data plan. This lets a client recover after missing a plan change. Derive separate secret data hop keys for the serving cell, plan generation and role. For each lane, rank the 64 center indices by HMAC-SHA256 over fixed-width stream, absolute 64-epoch block and index. Break ties by index. Use position k for primary and k+32 modulo 64 for the alternative. At a block boundary keep the first pair disjoint from the previous last pair by swapping with the first eligible pair at position 1 or 2. The last pair is unaffected, so random access needs only the previous raw permutation. The public fixture checked 32,768 pairs. Skipped opportunities still advance. Neither ACKs nor signal measurements choose the next channel.

This balances opportunities per leg. Actual transmissions may be sparse and biased. Hopping supplies diversity and keyed scheduling. It cannot hide the existence of a periodic network. Use membership rotation on compromise. Never use an ID as a credential or a frequency as proof of admission.

## Airtime and RF limits

The original carrier study counts complete charges touching any 3,660 s window with 10 ms reserved per packet. It uses 18 s for timing alone. Calculate cell traffic independently. These engineering estimates grant no permission to transmit.

| Tower component | Conservative seconds |
|---|---:|
| 367 QK transmissions, RF only | 17.385984 |
| QK with the reserve | 21.055984 |
| Cell only, 21 signed pages | **3.115728** |
| Cell pages plus 21 × 240 ms optional TX | **8.155728** |
| Two pages in each epoch and the same optional traffic | 11.271456 |

The cell control transmissions are grouped inside beat 0, so at most 21 groups touch a rolling hour. A future layout that moves them must recompute this bound. Track carrier and cell service separately for planning. Include both and every other transmitter using the same frequencies in physical RF and compliance assessments. Preserve debt on reboot, roam and plan changes.

The modeled US grid uses 902.4 + 0.4 × index MHz. Adjacent 500 kHz channels overlap by 100 kHz nominally. Count one radio at a time. [Croce et al.](https://iris.unipa.it/handle/10447/301652) measured inter-SF interference. A strong nearby packet may erase a distant one. Test adjacent centers, blocking, antenna isolation, frequency error, temperature and packet length. Close clients should reduce power only with verified return margin.

Check the actual grant, radio configuration and local law for each region. Under [47 CFR §15.247](https://www.law.cornell.edu/cfr/text/47/15.247), a US 902–928 MHz hopping evaluation depends on measured 20 dB width, spacing, channel count, equal average use, occupancy and power. For 250–500 kHz measured width the rule specifies at least 25 frequencies and at most 0.4 s per frequency in 10 s. A width above 400 kHz conflicts with 400 kHz spacing on that route. Digital modulation requires at least 500 kHz measured 6 dB bandwidth and applicable PSD limits. Hybrid assessment and the coordination restrictions in paragraphs (f)–(h) matter for multiple towers. Configured bandwidth and a keyed schedule alone establish none of these. Recheck equipment, antennas, band edges and unwanted emissions before any RF work.

## Reproduce the study

Run from the repository root with Python 3.9+ and the standard library.

```sh
python3 -B tools/test_qk_cell.py
python3 -B tools/qk_cell.py
python3 -B tools/qk_cell.py --seed 83171
```

The design input is the supplied Quiet Keyed proposal (`ptsk/QK.md`, SHA-256 `45773d6c68d9f2ad8adba17ed049af981726a8a2674b96b4ae3950a9954abd15`). The radio sizes, cadence and operating assumptions needed for the calculation are specified here. No outside checkout, enrollment or hardware is required.

The [simulator](../tools/qk_cell.py) emits JSON lines with counts, component charges, loss and latency. Use `--only layout`, `traffic`, `management`, `down`, `roam` or `exposure` for a subset. The [tests](../tools/test_qk_cell.py) check airtime, layout bounds, permutations, authority expiry, missed receipts, parity wrap, fallback, retry limits and join accounting. Original model output and derived datasets are CC BY 4.0, Jonathan Yantis. Code and this proposal are MIT.

- Primary seed 1710, check seed 83171. Each traffic scene has 12 trials of 480 epochs plus 16 for draining, with one representative 32-lane row per trial. The policies replay identical per-lane draws. Queue depth is one immutable in-flight sample and one replaceable waiting sample. Simultaneous RF from scheduled clients is excluded by construction. This models lane service and cannot estimate correlated whole-cell outage probability.
- Synthetic RSSI means are −96/−100/−103/−106/−109 dBm. Slow Gaussian variation has 4 dB stationary standard deviation and 0.65 correlation between epochs, with independent 4 dB packet fades. Filtered margin observations add 2 dB noise. One of 64 centers, four in busy conditions, costs 12 dB on uplink. Independent erasure is 3% or 7%. Effective overlapping bursts arrive at 0.055 or 0.20/s with a vulnerable interval of 100 ms plus packet time. These assumptions are stress inputs. They are not measurements of a local band.
- The model separates admission, per-lane delivery, downstream queueing and roaming. The 120-burst access tests assume eligible clocks. The downstream model covers 288 simulated hours per row. Roaming assumes two epochs of interrupted service per change. Roaming omits cross-tower RF, backend partitions and detailed discovery. The overlap test is a separate geometric calculation. The timing replay, power draw, real radio switching, signature validation and propagation estimation are outside the traffic model.
- First validate the alternating receipt state through reboot, replay, lost grants and plan cutover in a protocol harness. Then measure retune tails, corrected RSSI/SNR, airtime and packet error by profile on the intended radios. Test simultaneous recovery and asymmetric tower overlap with known independent clocks under a separately authorized RF plan. Record offered packets, skipped slots, missed receipts, duplicate custody, queue expiry and time outside the 5 µs gate.
