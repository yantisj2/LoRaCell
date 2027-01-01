# LoRaCell 2G (TDMA) · Local delivery at two busy venues

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Jonathan Yantis · QK-TDMA candidate simulation · Code and text MIT · Generated data CC BY 4.0

[Results](loracell-cadence.csv) · [Individual trials](loracell-cadence-seeds.csv) · [Simulator](../tools/loracell_cadence.py) · [Original two-venue study](loracell-radio-scaling.md)

**Give each of 24 clients on a busy SR radio three assigned uplink opportunities every ten seconds.** With four SR radios and three constrained LoRa links at each venue, 101,448 of 107,340 local private messages reached the recipient within ten seconds (94.51%). The earlier schedule delivered 65,149 (60.69%). Another eight seeds gave 94.49% versus 60.82%. The [MeshCore US comparison](loracell-venues.csv) reached 105,519 (98.30%) on the original local workload with direct local peers. LoraCell routed every message through a tower.

## Same traffic and radios

Each venue served 96 clients. The network offered 9,597 ordinary direct messages per hour, 70% local, plus 3,840 routine sensor readings, 16 urgent messages, 16 alarms and multicast. Wi-Fi linked radios within each venue. LoRa carried all inter-venue traffic. Each of the three links had one scheduled two-way exchange per ten seconds. Each row pools eight paired seeds, with 16 scored hours. Rates are observed at that load.

| Outcome | Earlier schedule | Three assigned uplinks |
|---|---:|---:|
| Local messages delivered in ten seconds per hour | 4,072 | 6,341 |
| Local median / 90th percentile | 6.6 s / 54.9 s | 2.9 s / 7.0 s |
| Local openers within ten seconds | 60.24% | 89.92% |
| Local replies within ten seconds | 60.78% | 95.43% |
| Local, at least one weak endpoint, within ten seconds | 57.29% | 91.54% |
| Local, other endpoint pairs, within ten seconds | 62.54% | 96.12% |
| Local receipts returned within a minute | 85.74% | 98.52% |
| Inter-venue receipts returned per hour | 2,870 | 2,876 |
| Inter-venue receipts returned within a minute | 10.00% | 21.91% |
| All planned messages with endpoint receipt by deadline | 99.46% | 99.65% |
| Conversations with all six receipts | 98.80% | 99.17% |
| Regional post recipients reached in a minute | 71.10% | 81.45% |
| Routine readings collected | 98.98% | 99.58% |
| Urgent receipts / alarms collected | 256/256 each | 256/256 each |

All eight original seeds improved local ten-second delivery by 32.14 to 35.01 percentage points. Inter-venue confirmations improved in seven seeds, with a worst change of −5.5 per hour. Overall receipt rate also improved in seven seeds, with a worst change of −0.042 percentage points. The results support a gain on average. They do not guarantee unchanged reliability for every deployment.

Local delivery includes both same-cell and cross-cell destinations. With the new schedule these reached 94.60% and 94.48% respectively. Of 5,892 local messages outside ten seconds, 2,845 had no successful uplink by then, including blocked replies. Another 1,117 had no completed downlink attempt by then. The remaining 1,930 had at least one attempt without a timely decode. Even perfect downlink reception on this trace would have reached only 96.31%.

## Which change helped

| Calendar | Local within ten seconds | All messages confirmed | Inter-venue receipts/h |
|---|---:|---:|---:|
| Original venue reference | 60.69% | 99.46% | 2,870 |
| Three shared rounds of eight positions | 66.19% | 99.62% | 2,875 |
| Six shared rounds of four | 62.96% | 99.39% | 2,865 |
| Eight shared rounds of three | 30.62% | 81.17% | 2,349 |
| Six shared rounds of five | 70.64% | 99.58% | 2,873 |
| Six mixed-SF shared rounds of six, repeated grant and downlink | 83.27% | 99.58% | 2,872 |
| Two assigned uplinks, repeated grant | 88.23% | 99.69% | 2,878 |
| Two assigned uplinks, repeated grant and downlink | 91.73% | 99.64% | 2,874 |
| Three assigned uplinks, single grant, repeated downlink, 6 ms staging | 87.80% | 99.44% | 2,868 |
| Three assigned uplinks, repeated grant, ordinary downlink, 6 ms staging | 91.62% | 99.71% | 2,878 |
| Three assigned uplinks, repeated grant and downlink, 6 ms staging | 94.52% | 99.59% | 2,872 |
| **Three assigned uplinks, repeated grant and downlink** | **94.51%** | **99.65%** | **2,876** |

In the shared comparison, 24 SF8 positions divided into smaller windows concentrated retries. Eight rounds produced 946,192 colliding attempts over all 32 simulated hours, compared with 157,146 for three. Each occupied shared round budgets a signed 100-byte SF8 result. Senders need a decoded negative result to retry in the beat, with a three-attempt limit. The mixed variant uses two SF8, three SF7 and one SF6 position per round with estimated-margin eligibility. These shared experiments replace the original SR access schedule. Only the three, six and eight equal-position rows isolate the effect of splitting that pool, including the associated feedback cost.

The three-opportunity calendar also changes receipt scheduling, spreading factors and the use of copies. Its entire gain cannot be attributed to frequency alone. A 6 ms pause after each uplink round had little benefit. The selected version uses the normal local Wi-Fi queue, which can push a last-position transfer to the next downlink.

## What fits in one beat

* Keep the 30 ms guards, ten-second beat, full schedule every 60 seconds and 30-second standby with 90/180-second active timers. The second grant is a copy of the current authenticated map. Only clients that checked the first grant, have timing and the right cached context and were outside the forced loss interval can recover transmit authority from it.
* On each SR radio, rank 24 admitted clients once by estimated link margin. Split them into three groups of eight, distributing adjacent ranks across groups. Cycle through the three groups three times. Each round reserves one SF9, two SF7, two SF6 and three SF5 positions in that order, each sized for 72 bytes with guard. Clients keep their position and PHY across the beat. All nine rounds occupy 4.806 seconds. The tightest beat has about 111 ms of spare time before the 9.7-second cutoff, spread across the nine rounds.
* Follow each round with one SF8 downlink carrying up to two sealed objects. A warm private message gets one prompt repeat on a different logical center behind fresh work. The existing priority, cold paging, optional repair and gap mechanisms remain. A repeat consumes space even if the recipient already decoded the message.
* An endpoint creates one receipt on the first successful decode. The two-opportunity version keeps 18 dedicated return positions. In the three-opportunity version the recipient puts the receipt into its normal queue, charged as a full 64-byte object. Two positions remain for priority clients. Sensor appointments, catch-up service, the SF10 rescue map and three rescue opportunities retain their widths and counts, with revised times. The backbone keeps the exact original turns.
* At an assigned uplink a fresh queued object takes precedence. Otherwise a client may repeat its previous batch once that beat without knowing the outcome. The tower suppresses duplicates. The next grant resolves held batches under the existing [leased access model](../tools/qk_conversations.py). The fixed plan budgets nine status bytes for 72 uplinks, five-bit local selectors and a 152-byte compact grant limit. The model can drop older gap selectors when the four-beat history does not fit. It assumes stable admission, authenticated schedules and next-grant custody accounting. It does not implement a wire codec or simulate every lost custody bit.

Control TX rose from 143.9 to 195.2 seconds per SR radio per hour. Downlink TX rose from 210.1 to 225.2 seconds. Aggregate client TX per cell fell from 186.8 to 142.8 seconds. The sum increased by 22.4 seconds per cell per hour, excluding the timing carrier and separate backbone. These are actual transmissions in the model. Reserved idle positions consume calendar space. A cell cannot add a 25th full-rate client to this fixed assignment. Receiver energy and the cost of admitting or moving clients remain unmeasured.

## The backbone still determines regional service

The same three-opportunity calendar ran at two loads. Every link requires a radio at both ends. Six exchanges require more free airtime on the one link. The constrained cases reserve the unused calendar without generating background traffic there.

| Planned DMs/h | Backhaul per venue | Local ≤10 s | Inter-venue confirmed | Inter-venue receipts ≤60 s | All confirmed | Regional group reach ≤60 s |
|---:|---|---:|---:|---:|---:|---:|
| 9,597 | Three radios × one exchange | 94.51% | 99.57% | 21.91% | 99.65% | 81.45% |
| 9,597 | One radio × three exchanges | 94.80% | 99.60% | 9.74% | 99.69% | 68.66% |
| 9,597 | One radio × six exchanges | 94.40% | 99.64% | 95.06% | 99.73% | 98.73% |
| 12,062 | Three radios × one exchange | 93.42% | 86.74% | 0.00% | 95.68% | 48.62% |
| 12,062 | One radio × six exchanges | 92.70% | 99.38% | 85.43% | 99.48% | 97.43% |

At the higher load, only three of 58,554 inter-venue messages made ten seconds on the constrained links. Opening six exchanges on one radio raised that count to 26,684. For a site with available backbone time, four client radios and one such backbone radio gave the strongest regional service in this panel.

## Limits and reproduction

A sensitivity run with all clients listening every beat reached 95.50% local delivery in ten seconds. A separate run blocked half of otherwise eligible second-grant opportunities before the usual loss draw and reached 91.10%. The main model retains slow fading, forced weak-client grant outages, RF draws and 9% inter-venue frame erasure. Independent fast fades can overstate the benefit of repeats. The [two-site channel check](loracell-radio-scaling.md#local-ip-and-channel-coordination) covers distinct logical centers and bursts up to 400 ms. Receiver blocking, co-site isolation and regulatory qualification require separate tests. This is a candidate study outside frozen v1.

Each run has a one-hour warm-up, two hours of scored conversation starts and one hour to finish. Ten seconds measures first receipt of the message by its addressee from that message's submission. Verification requires the bound endpoint receipt to return before one hour from conversation start. Replies depend on the previous message being decoded. Blocked replies stay in the denominator. Percentiles count misses and round up to 100 ms. Blank percentiles were never reached. Multicast is measured per intended listener without individual receipts. Cost counters cover all four hours.

Run from the repository root with Python 3.11 and the standard library. The first command runs the original and selected calendars on one paired seed. The full study covers 27 configurations of eight runs each, including eight additional paired seeds for validation. The final two rows use those additional seeds. The original and candidate share the workload and slow-fade paths within each pair. Their packet loss draws can diverge with traffic.

```sh
python3.11 -B tools/loracell_cadence.py --seeds 1710 --workers 2
python3.11 -B tools/loracell_cadence.py --study --workers 8 \
  --per-seed /tmp/loracell-cadence-seeds.csv > /tmp/loracell-cadence.csv
cmp docs/loracell-cadence.csv /tmp/loracell-cadence.csv
cmp docs/loracell-cadence-seeds.csv /tmp/loracell-cadence-seeds.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell*.py'
```
