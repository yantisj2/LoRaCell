# LoRaCell 2G (TDMA) and LoRaWAN under mixed traffic

**Use unconfirmed LoRaWAN Class A as the first benchmark for sparse telemetry.** The harder LoRaCell test is whether a scheduled network can carry those readings while returning message receipts, delivering group posts and handling movement over the same infrastructure. No paired LoRaWAN service run establishes a winner.

## What the existing evidence supports

The [dormant study](loracell-dormant.md) uses a 24-site ring with 20 single-radio sites and four dual-radio hubs. One network ID has room for 32,767 assigned local identities in this stress test. Subtract 416 active residents to get 32,351 dormant sensors, averaging 4,043.875 new readings per hour. Each access radio has a **hard limit of 2,048 dormant assignments**. The standard placement peaked at 1,556. Split or refuse a concentrated roster above the limit. Keep the two SD copies on separate Wi-Fi controllers. Reserve address and airtime headroom for visitors in production.

Eight matched four-hour simulations with compiled R2 queue and admission logic scored the middle two hours for steady traffic. The 104-member panel included 8,443.5 planned direct messages (DMs), 8,320 resident readings and 192 critical reports per hour. RF outcomes and routing were simulated.

| Outcome | Busy network with staggered sensors |
|---|---:|
| New readings at district by close | 64,192 / 64,733 (99.16%) |
| Weak subset at district | 15,813 / 16,230 (97.43%) |
| Recipient receipts back at sender by conversation close | 134,038 / 135,096 (99.22%) |
| Runs clearing 99% DM proof | 5 / 8, down from 6 / 8 without new sensors |
| Group listener deliveries within 60 seconds | 48,017 / 50,779 (94.56%) |
| Critical reports within 180 seconds | 3,072 / 3,072 |

With a prearranged simultaneous batch and a chat reserve, 249,160 / 258,808 readings reached the district in three hours (96.27%). The eight-hour result of 257,449 / 258,808 (99.47%) ends at **local reception**. Earlier overlapping estimates cannot fill the missing district interval. The [published service comparison](simulator.md) uses different seeds, topology coverage and scheduler.

The [Antwerp replay](loracell-policy/findings.md) uses 105,844 consecutive-counter pairs drawn from 130,430 received LoRaWAN frames. A second eligible listener raised next-record coverage from 86.05% to 90.67% at 38,518 extra listens. Packets missed by every gateway are absent. This supports testing receiver diversity, without establishing sent-packet reliability or handover success.

## A common unit of demand

Take 2,048 sensors, each generating 16 application bytes every eight hours. Assume 75% ordinary and 25% weak. At 256 readings per hour the offered application load is only 4,096 bytes per hour. The estimates below count client transmission time before collisions or schedule clipping.

| Illustrative uplink | Ordinary and weak packet times | Mean per reading | TX seconds/hour | MHz·seconds/hour |
|---|---:|---:|---:|---:|
| LoRaWAN Class A, one unconfirmed copy | 66.816 / 226.304 ms | 106.688 ms | 27.31 | 3.41 |
| Same, two copies | 66.816 / 226.304 ms | 213.376 ms | 54.62 | 6.83 |
| LoRaCell short-range site, four or six copies | 14.112 / 46.208 ms | 111.648 ms | 28.58 | 14.29 |

Multiply each packet duration by its copy count, weight by population, then multiply by 256 and nominal bandwidth in MHz for the final column. LoRaCell uses the [40-byte calendar frame](../tools/loracell_dormant/rotation.py) at SF6/8, 500 kHz, coding rate 4/6 and 12 preamble symbols per the [airtime function](../tools/qk_cell.py). Each sensor gets up to four ordinary or six weak-link opportunities per reading, without a per-reading receipt.

LoRaWAN uses [minimal data framing](https://read.uberflip.com/i/1428395-ts001-1-0-4-lorawan-l2-1-0-4-specification/14) of 1 + 7 + 1 + 16 + 4 bytes, SF7/9 at 125 kHz, coding rate 4/5 and eight preamble symbols. For these explicit-header uplinks with CRC and low-data-rate optimization off, use [Semtech's symbol calculation](https://github.com/Lora-net/LoRaMac-node/blob/master/src/radio/sx126x/radio.c) before millisecond rounding. For spreading factor S the duration in seconds is `(20.25 + 5 × ceil((8 × 29 + 44 − 4S) / (4S))) × 2^S / 125000`.

Near-equal transmit time conceals a fourfold difference in channel width. These profiles have different link margins and overhead. The table excludes timing, guards, listening, downlinks and forwarding. Neither column predicts coverage, battery life or usable network capacity.

## Where delivery costs change

- For **routine reports**, [Class A](https://www.thethingsnetwork.org/docs/lorawan/classes/index.html) offers two receive windows after an uplink. If a client reports once every eight hours and an independent command arrives uniformly, the mean wait to its next uplink is four hours. Test polling costs for faster service.
- For **commands and groups**, Class B adds beacon-synchronized receive slots. Class C listens nearly continuously when idle. Charge beacon recovery and receiver energy respectively. Use [unconfirmed multicast](https://read.uberflip.com/i/1428395-ts001-1-0-4-lorawan-l2-1-0-4-specification/55) for compatible groups. Score whole-post success alongside listener reach.
- For **confirmed traffic**, one standalone ACK per reading would request 256 gateway transmissions per hour per full roster, before retries. At an illustrative 50 or 250 ms each that consumes 12.8 or 64 seconds per hour. Account for blocked uplinks on half-duplex gateways and missed windows even when average demand looks low. [Van den Abeele et al.](https://biblio.ugent.be/publication/8544311) found downstream contention hurt confirmed delivery in a duty-cycle-constrained simulation. Recalculate for each region. A network ACK cannot prove recipient delivery. A standalone DM and returned application receipt via a server require two uplinks and two downlinks before polling or retries. Allow batching on both systems.
- For **infrastructure sizing**, model one [SX1262](https://www.semtech.com/products/wireless-rf/lora-connect/sx1262) as one half-duplex appointment at a time. A [Semtech SX1302](https://www.semtech.com/products/wireless-rf/lora-core/sx1302) has eight SF5–12 and eight SF5–10 demodulators alongside its multichannel detectors. This gives parallel receive paths with finite limits, without implying sixteen independent downlinks. Include gateway diversity, channel masks, capture, overlapping spreading factors and actual TX isolation.

## One transport for different clients

1. **Keep a common delivery record.** Carry origin, destination or group, message ID, binding generation, expiry, priority and requested proof across local access, district forwarding and peering. Distinguish local decode, district custody, recipient delivery and proof returned. Deduplicate before forwarding. Require a fresh validated generation after reset.
2. **Budget both directions.** Protect alarm and receipt opportunities, then interactive traffic and group fan-out. Give routine readings a guaranteed share with staggered phases and bounded retries. Reserve capacity for reattachment. Publish per-site queue age, missed opportunities, clipped retries and weak-link tails. Reject excess demand explicitly.
3. **Separate service ownership from reception.** Borrow the [LoRa Alliance forwarding and handover distinction](https://lora-alliance.org/resource_hub/ts002-110-lorawan-backend-interfaces/). A helper can forward a duplicate without becoming the serving site. During partitions retain bounded custody, expire stale routes and prevent competing assignments. For existing LoRaWAN clients, test a dedicated concentrator and local network server feeding the common transport through an authorized application adapter. Keep credentials and ACK semantics separate. Shared LoRa modulation provides no wire interoperability.

## Next matched experiment

| Stage | Matched conditions and decision |
|---|---|
| Sparse access | Replay identical generation times and positions at 416, 20,000 and 32,767 total identities. Compare unconfirmed Class A with one and two copies, selective confirmation and scheduled 4/6. Include adaptive data rates, equal application bytes and a second pass with equal application security overhead. |
| Infrastructure | Compare equal sites first, then equal equipment cost, energy and spectrum budgets. Use a real [US915 channel plan and data rates](https://read.uberflip.com/i/1540208-rp002-1-0-5-lorawan-regional-parameters/26). Run both with local sinks, then charge each for its actual path to district. Separate IP-connected, disconnected and constrained backhaul cases. |
| Mixed demand | Add the light and busy resident traces, groups of 24 and 104, alarms and six-turn conversations. Compare Class A polling, B and C for interactive clients. Include planned and surprise batches, a concentration above 2,048 and radio splits. Count refused users and blocked replies. |
| Failure and recovery | Sweep correlated fades, adjacent-channel interference, lost timing, gateway and directory outages, visitor bursts and simultaneous rejoins. Run multiple complete eight-hour cycles plus drain. Score synchronized batches at one, three and eight hours at the same sink. |

Start with the [eight dormant seeds](loracell-dormant.md), pair outcomes by seed and site and report individual failures, worst-site performance and uncertainty across independent runs. Increase replication before claiming tail reliability. Report joules and radio seconds per unique on-time delivery, DM proof within 60 seconds and by conversation close, alarm misses, listener and whole-group reach, handoff gaps and time to clear backlog. Choose admission limits from the first service objective that fails under load. Hardware timing, energy, receiver isolation and interoperability still need independent measurement.

© 2026 Jonathan Yantis. MIT. Original simulation data CC BY 4.0.
