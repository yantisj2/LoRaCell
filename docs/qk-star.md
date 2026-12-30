# Scaling LoRa backhaul without internet

Offline design study · Jonathan Yantis · MIT · Derived CSV files CC BY 4.0

**Use the shortest viable LoRa path and share the client radio’s spare backhaul turns first.** The best eight-spoke upgrade in this study needs two radios at the hub and one per spoke. It depends on four spokes qualifying for SF7. For eight SF9 spokes serving heavy chat, use three mixed radios at the hub in good conditions and four for loss margin. A second hub radio dedicated to the same two backhaul opportunities does little for transit capacity.

This experiment starts at the source tower router and stops at the destination tower router. Both the forward message and any requested receipt must traverse the LoRa network. In service a sender needs an uplink. The recipient must hear its page, decode a tower downlink and, if requested, confirm it. **These rates are backhaul budgets.** Do not use them as end-to-end service claims or as client admission limits. [Frozen v1](qk-cell-v1.md) is unchanged. The [roaming](qk-mobility.md) and [infrastructure recovery](qk-infrastructure.md) studies used an earlier transport model.

## A cell without backhaul

Every private message passes through a tower. A standalone cell handles local client traffic by uplink and downlink. It cannot reach a different cell. Adding a dedicated backhaul interface is optional when the tower can share scheduled turns on one radio. The word *peer* below always refers to a tower.

The separate [local access runs](qk-reply-roaming.md) offered 1,800 messages per SR tower-hour to 96 clients in a messaging-only cell, with no intersite messages. The early-feedback plan delivered 72.57% to clients in ten seconds and 93.81% in one minute for listeners awake each beat. With standby the first eight seeds gave 65.19% and 91.44%. These numbers measure the client path without end receipts. An extra backhaul radio cannot fix local contention on its own.

## What fits in one minute

Each row offers 1,800 private posts per network hour, without sensors or multicast. Every post requests a return receipt. The table pools three independent 24-hour runs per loss level. The receipt clock starts when the post enters the source router. Both deadlines use **all planned turns**, counting missing replies and missing receipts as failures.

| Layout | LoRa radios in network | Post by 10 s | Post by 60 s | Receipt by 60 s | Post by 60 s at 15% loss | Receipt by 60 s at 15% loss |
|---|---:|---:|---:|---:|---:|---:|
| Eight SF9 spokes, one hub radio | 9 | 0% | 0% | 0% | 0% | 0% |
| Eight SF9, two at hub, one strictly for backhaul | 10 | 0% | 0% | 0% | 0% | 0% |
| Eight SF9, two mixed | 10 | 0.2% | 22.3% | 1.6% | 0.6% | <0.1% |
| Eight SF9, three mixed | 11 | 14.3% | 96.6% | 70.6% | 76.1% | 27.8% |
| Eight SF9, four mixed | 12 | 32.1% | 99.5% | 94.5% | 93.5% | 67.1% |
| Four SF7 and four SF9, two mixed | 10 | 28.6% | 99.5% | 94.8% | 93.6% | 67.6% |
| Eight SF9, isolated backhaul at both ends | 18 | 13.5% | 99.0% | 91.0% | 90.6% | 58.9% |
| Eight peers, one shared radio each, sender chooses destination | 8 | 1.0% | 6.3% | 0.6% | 2.0% | 0.1% |
| Eight peers, two radios each, fixed pairs | 16 | 16.6% | 95.4% | 79.7% | 84.2% | 60.7% |
| Eight peers, two radios each, sender chooses destination | 16 | 40.2% | 98.5% | 93.5% | 91.5% | 76.7% |
| Three peers, two radios each, one RF hop | 6 | 95.1% | 99.99% | 99.97% | 99.7% | 98.7% |

The first three percentage columns assume 5% independent LoRa frame loss. The overloaded single-radio star still forwarded 1,069 unique posts/h. Just 0.04% of conversations completed before expiry. With two mixed radios, 1,796 posts/h crossed the network and all six turns eventually arrived in the scored conversations. Its queues were still too slow for live chat. Reducing receipt demand to 10% of conversations raised one-minute post delivery from 22.3% to 93.7% with two mixed radios and from 96.6% to 99.3% with three. Reserve receipts for work that needs proof. The hop ACKs remain enabled in every case.

### How the layouts spend radio time

* **Shared star.** Each ten-second beat has two paired SF9 opportunities per participating hub radio. All simultaneous lanes have the same direction. Each spoke tunes its single radio during its own appointments. Eight spokes on one lane get a pair about every 40 seconds. On four lanes they get one every ten seconds. A two-radio split reserves one radio for access and leaves one lane. Mixed service makes the access radio available during scheduled trunk windows too.
* **Tiered star.** In each beat, also use two already reserved SF7 pairs per lane. Half the spokes have strong enough links to use them. Compare the same two hub radios with and without those usable slots. No extra link gain is assumed. Field qualification of each hop at the intended bandwidth and packet length is essential.
* **Dedicated star.** A separate radio at each end allows eight SF9 pairs per beat. The same eight pairs can run on two parallel lanes at the hub. This holds the trunk channel allocation constant. An extra receiver alone cannot create more positions.
* **Peer cell.** All towers can hear one another. The fixed plan rotates through unordered pairs and reverses direction for the return turn. A second option (`pool`) rotates transmitters on a shared channel. Each picks a peer by local queue and ACK demand. A second radio per tower increases the plan from two to eight paired turns per beat. The three-peer triangle stays one hop. The number of possible pairs grows quickly with more sites.
* **Three districts.** Equal SF7 stars reuse spectrum in geographically separated areas. Their hubs form an SF9 triangle. A cross-district post takes three hops. The `district` plan sends readings to one regional sink. The `local` plan keeps readings at each district hub. With multiple radios in either plan, edge towers also get a second radio. The `cluster` alternative uses single-radio spokes and shares existing hub turns. The `hybrid` plan adds a dedicated regional radio at each cluster hub for six SF9 pairs per beat.

Every tower has independent PPS. Stable routes are preset, with shortest-hop forwarding and a single copy of each multicast per outgoing branch. No external connection, timing relay or internet path is available. Inside each tower, the controller hosts one private Wi-Fi AP. Additional boards and the busiest co-located collectors are stations within 1 m. The model charges 3 ms for an exchange, 0.1% independent failure per attempt, and at most two retries before the deadline. These are design assumptions. Across 458,258,229 modeled local transfers outside deliberate collector outages and failover scenarios, 473,828 retries were scheduled. None exhausted the retry budget or missed the staging deadline. The runs reuse seeds and give no field reliability estimate. All towers use the same local model. No local routing protocol or transport selection is simulated.

### Offered rate that cleared 90% by one minute

The [full sweep](qk-star.csv) uses four four-hour seeds per point, with two scored hours in each seed. Entries are the highest **tested** planned posts/h where at least 90% arrived within 60 s. A dash means no tested point passed, even at low demand. Capacity is discrete, and these are samples of a curve. Every post in this table requests a receipt. The last column requires 90% of all planned posts to get the receipt back within that same minute.

| Network | Hub radios | 5% loss | 15% loss | Receipt by 60 s at 5% loss |
|---|---:|---:|---:|---:|
| Four SF9 spokes | 1 / 2 / 3 / 4 mixed | 300 / 1,500 / 2,700 / 3,600 | Not swept | — / 1,200 / 2,100 / 3,000 |
| Eight SF9 spokes | 1 or two split | — | Not swept | — |
| Eight SF9 spokes | 2 / 3 / 4 mixed | 900 / 2,100 / 3,000 | — / 1,200 / 2,100 | — / 300 / 2,100 |
| Eight tiered spokes | 2 mixed | 3,000 | 2,100 | 2,100 |
| Eight dedicated spokes | 2 split | 3,000 | 1,800 | 1,800 |
| Twelve SF9 spokes | 1 / 2 / 3 / 4 mixed | — / — / 1,500 / 2,700 | Not swept | — / — / — / — |
| Eight peers, fixed pairs | 2 per site | 3,600 | Not swept | — |
| Eight peers, sender chooses destination | 2 per site | 3,600 | Not swept | 2,100 |
| Three peers | 1 / 2 per site | 1,500 / ≥7,200 | Not swept | 1,200 / ≥7,200 |

At 15% loss no swept eight-spoke layout returned 90% of receipts within 60 seconds. Two LoRa hops in each direction, time waiting for the next scheduled turn and the 20-second retry interval compound. For eight SF9 spokes at 5% loss with receipt demand reduced to 10%, two, three and four mixed hub radios supported 2,100, 4,200 and 6,000 posts/h respectively at the post deadline. At 10% receipt demand the two-radio tiered hub and the fully dedicated star both reached 6,000 posts/h.

**Scaling a backhaul cell.** With two radios at every site, the one-hop fixed-pair cell at 1,800 posts/h and 5% loss delivered 99.99%, 99.55%, 95.39%, 88.16% and 35.87% by one minute at 3, 6, 8, 9 and 12 sites respectively. The eight-site rotating transmitter plan improves that to 98.49% and increases ten-second delivery from 16.61% to 40.15%. It needs all members within direct SF9 range. At 12 sites, three groups of four with dual-radio edges and three radios per district hub reached 84.53% in ten seconds and 99.90% by one minute. That costs 33 radios and assumes separated district coverage and good short links.

### Single-channel comparison

The [reference sweep](qk-star-reference.csv) replays the same eight originating and destination routers, opening times and human delays in a single collision domain with a learned two-leg route through one repeater. Each post seeks a two-leg receipt with up to three attempts at the message. At 1,800 planned posts/h all comparisons use 14,304 scored turns. There is no sensor load, flooding, path discovery or external traffic. These are model sensitivities using the [common US MeshCore profile](https://meshcorelearning.org/your-first-meshcore-configuration/) and wider alternatives. The [MeshCore chat source](https://github.com/meshcore-dev/MeshCore/blob/main/src/helpers/BaseChatMesh.cpp) and [observed relay loads](https://ve6slp.ca/projects/meshcore/load/) provide context. The observer does not implement MeshCore firmware.

| SF7, 4/5 coding, 38 B message before path | Highest rate at 90% by 60 s, 5% loss | Same at 2% loss | By 60 s at 1,800/h, 5% loss | Receipt before expiry, 5% loss |
|---|---:|---:|---:|---:|
| 62.5 kHz | 300–900 | 525–1,200 | 56.0–76.9% | 40.6–64.5% |
| 250 kHz | 2,100–4,200 | 2,700–5,400 | 94.0–98.3% | 89.1–96.6% |
| 500 kHz sensitivity | 4,200–≥7,200 | 5,400–≥7,200 | 98.1–99.1% | 96.0–98.1% |

The range varies busy-channel detection from 50% to 80%. Overlaps erase both transmissions. In the matching four-hour, 5% loss experiment the tiered two-radio star delivered 99.45% by a minute, 28.71% in ten seconds and returned 94.43% of receipts in a minute. All planned receipts eventually reached the origin router. A clear single channel can win on latency. The tiered star achieved roughly 3.3–10 times the deadline-qualified offer of the 62.5 kHz reference. The wider single-channel results overlap or exceed it. The star spends additional radios and parallel 500 kHz channels, uses different spreading factors, and assumes isolation. No general multiplier, equal-area comparison or measured field advantage follows.

## Balancing clients, sensors and multicast

A client workload supplies 20 readings and 1.2 planned cross-cell posts per hour. Ten percent of conversations request receipts. The network also originates 60 multicast posts/h, each destined for every other edge tower. The [capacity grid](qk-star-capacity.csv) asks for at least 90% of planned posts within 60 seconds, 98% of readings collected and 99% of multicast tower copies within 180 seconds. These are pooled design screens. Individual spokes can do worse. The following selected 24-hour runs use **15% frame loss**. They show passing points, without claiming a continuous maximum.

| Arrangement | LoRa radios | Client workloads | Per radio | Planned posts/h | Posts by 60 s | Readings by 180 s |
|---|---:|---:|---:|---:|---:|---:|
| Three peers, two radios each | 6 | 288 | 48.0 | 346 | 99.6% | 100% |
| Six peers, rotating transmitters, two each | 12 | 480 | 40.0 | 576 | 98.9% | 99.1% |
| Eight SF9 spokes, three mixed | 11 | 384 | 34.9 | 461 | 93.4% | >99.99% |
| Eight SF9 spokes, four mixed | 12 | 512 | 42.7 | 614 | 95.7% | >99.99% |
| Four SF7 and four SF9 spokes, two mixed | 10 | 512 | 51.2 | 614 | 96.1% | 100% |
| Three clusters of four, three shared per hub | 21 | 960 | 45.7 | 1,152 | 92.9% | 100% |
| Three clusters of six, four shared + one regional per hub | 33 | 1,728 | 52.4 | 2,074 | 93.4% | >99.99% |
| Three clusters of eight, four shared + one regional per hub | 39 | 1,536 | 39.4 | 1,843 | 92.2% | >99.99% |
| Three groups of eight, dual-radio edges, three per hub, district sinks | 57 | 2,304 | 40.4 | 2,765 | 92.4% | 100% |
| Same 57 radios, one regional sink | 57 | 384 | 6.7 | 461 | 92.9% | >99.99% |

All these cases reached at least 99.98% multicast tower delivery. A subscriber can still miss the local broadcast. The counting unit is a tower copy. A sent multicast and its multiple successful receptions are different quantities.

For eight sources at 5% loss the six-hour screen passed 192 workloads for fixed pairs (16 radios), 384 for rotating transmitters (16), 256 for a two-radio mixed SF9 hub (10), 512 for three mixed (11), and 640 for either four mixed (12), a two-radio tiered hub (10) or a fully dedicated star (18). At 15%, just 95.56% of its readings arrived on time at that load. Reducing to 512 preserved both traffic classes. Unequal populations also matter. At 480 unevenly distributed workloads (96 / 48 / 24 repeating) and 600 posts/h, even at 5% loss this star delivered 99.67% of posts in a minute but just 97.43% of readings in three minutes. Equal turns leave unused service on quiet spokes. Plan against the busiest individual link.

At 24 edge sites and 5% loss, keeping readings at three district hubs raised the passing grid point from 576 to 2,304 with the very same 57 radios. At 15%, the shared 36-radio clusters missed the chat target at 1,536 workloads (89.23%). Adding one dedicated regional interface per hub passed at 92.23%, while 1,920 workloads missed the sensor target. The 18-edge layout passed more workloads on fewer radios because its four parallel lanes serve only six spokes per district. Adding edge sites to a fixed hub can lengthen the worst wait.

### Where to collect readings

Ordinary sensors still transmit to a tower. A co-located Wi-Fi collector is optional only for busy sites. The experimental threshold is 80 clients, equivalent to 1,600 readings/h, or a fourfold storm during the first ten minutes of each hour. At those sites, batch up to six readings at the next ten-second boundary. Keep quiet sites on normal forwarding. Count collector appliances separately from LoRa radios.

| Eight tiered spokes with 96 clients each, 922 posts/h, 5% loss | Network LoRa TX s/h | Raw at busy site | Forwarded records received in time |
|---|---:|---:|---:|
| All raw to hub | 812.9 | — | 88.93% |
| Also mirror locally | 812.9 | 100% | 88.93% |
| Keep raw locally, send one summary per minute | 471.6 | 100% | 100% of summaries |
| Keep raw locally only | 437.6 | 100% | — |

In a separate storm case with 48 clients at each site, 600 planned private posts/h and 5% loss, the tiered star delivered 82.28% of raw readings in time. Using the local collectors only during the bursts brought both local readings and forwarded records to 100% in the trial. It reduced LoRa TX from 674 to 595 seconds/h with summaries and left one-minute chat at 99.68%.

For the steady 96-client case, summaries save 42% of backhaul airtime. The remote application loses access to individual readings. When all 24 edge sites are busy, the 39-radio hybrid with 24 Wi-Fi collectors handled 2,304 workloads at 15% loss, with 92.62% of posts by one minute, 99.996% of multicast copies by three minutes and all summaries on time. This arrangement requires 24 local destinations willing to hold raw data. It cannot substitute for a service requiring delivery of every sample to a regional server.

The outage trial forcibly disconnects collectors for 15 minutes every hour. Local capture drops to 75%. Automatically redirecting all failed batches in the 57-radio single-sink layout delivered only 49.48% of the diverted records in time at 2,304 workloads. Prefer a visible gap when a collector is down. Retain any locally stored data under a separate storage policy. No deferred replay or flash durability is assumed.

**Field event correlation stays independent.** The [passive receiver study](qk-field.csv) follows sensor uplinks from the mixed access simulator. Authorized short-range receivers listen on the scheduled channel without transmitting or acknowledging. They cannot carry client messages. The model assumes position and key knowledge, 1% common blackout per site per beat and either 2% or 10% independent packet loss. All readings in one packet share its outcome.

For 92,160 busy SR triplets at 2% independent loss, one receiver heard 89.62% of individual readings and all three readings in 72.16% of events by the end of their three-minute epoch. Two receivers raised the complete-event result to 76.35% when either receiver alone had all three. Only 78.85% of triplets even had three usable transmission attempts by then. At nine minutes one receiver reached 91.73% and the tower reached 95.53%. At 10% independent loss one receiver got 55.89% by the first deadline. Extra receivers cannot recover readings still waiting to be sent. The trial uses the first 60 epochs per seed, groups clients into synthetic triplets and isolates tower reception from trunk delivery. It does not measure detection of a physical event.

## Assumptions and reproducibility

* The [backhaul simulator](../tools/qk_star.py) uses a fixed ten-second schedule, a 30 ms guard and 500 kHz LoRa with 4/6 coding, 12-symbol preamble, explicit header and CRC. A full 216-byte parcel takes 102.976 ms at SF7 or 325.888 ms at SF9. The cost includes 24 bytes for protection and trunk metadata plus 28 bytes of IPv4/UDP. A parcel carries up to three 48-byte posts, receipts or group records, up to six 24-byte readings or a mixture. A local TX on an extra radio stages 40 ms before the RF start. Delivery uses the end of the reserved RF interval before the guard, even for short packets.
* Selective custody ACKs use an eight-parcel window per directed hop, four reverse opportunities and a retry after 20 seconds. Send a heartbeat after 60 seconds of silence. An overdue parcel gets priority. A queue admits 256 records, closing to new readings at 248. After retries, posts, receipts and multicast take priority over sensor traffic. Link ACKs do not verify application delivery. Duplicate suppression operates per hop. The model charges service for batched packets and control. It assumes protection overhead and successful verification, without implementing a new wire format.
* Per dialogue, schedule six alternating posts between distinct towers. Each reply waits for first delivery and then 5–90 seconds of human delay. Conversations expire one hour after opening. The first and last hours are excluded from opener scoring. `planned` includes stalled turns. `served_h` counts actual first decodes in the scored hours, including conversations spanning the boundaries. `acked_pct` is conditional on delivery of a post needing a receipt. Use `acked_planned_pct` and `ack60_planned_pct` for all-turn comparisons at 100% receipt demand. Sensor and group TTL is 180 seconds. Report missing denominators as blanks.
* The [full results](qk-star.csv) cover 1,877 configurations, 6,268 runs and 49,468 simulated network-hours. Three six-hour seeds screen loads of 8, 16, 24, 32, 48, 64, 80 and 96 workloads per edge. The next tested level is shown where available. Zero means no tested level passed. No saturation limit is inferred beyond the sweep. Twelve-hour rows cover mixed and storm cases. Selected 24-hour rows check sustained load. Shared seeds hold offered traffic constant. Retries change subsequent RF draws. Percentages are descriptive pooled results.
* The test channel plan permutes 32 logical centers with a public fixture key. It alternates disjoint sets of 16, reserving eight for access and eight for the trunk. Checks cover all 18 schedule phases, half-duplex conflicts and ≤400 ms of maximum trunk TX per site and center in a beat. They do not test a physical band plan or regulatory compliance. `air_s_h` sums network backhaul TX including simultaneous transmissions. `peak_tx_s` tracks the hub in a shared star and the busiest site otherwise over a conservative hour plus one beat. The highest such value was 853.23 TX seconds. Client service, timing and external RF users are outside these backhaul counters. A 1,800 s/h engineering target is not a shared pool of seconds that any waiting transmitter can claim.
* Independent packet losses stand in for real channels. Co-site blocking, adjacent-channel interference, correlated fades, district isolation, changing routes, clock failure, access congestion and physical installation remain unverified. Dedicated radios in particular must be able to receive while a nearby access transmitter is active. The most useful hardware check is packet loss on each intended link with the other local transmitters on and off. No firmware or hardware was prepared.

Run from the repository root. Use a new output directory for each sweep. The second command reads the stored runs to derive the grid. The [field simulator](../tools/qk_field.py) and single-channel comparison run separately.

```sh
runs=$(mktemp -d)
python3 -B tools/qk_star.py --study --workers 6 --save "$runs" > /tmp/qk-star.csv
python3 -B tools/qk_star.py --study --capacity --read "$runs" > /tmp/qk-star-capacity.csv
python3 -B tools/qk_star.py --compare --workers 6 > /tmp/qk-star-reference.csv
python3 -B tools/qk_field.py --workers 6 > /tmp/qk-field.csv
python3 -B tools/qk_star.py --route tiered --spokes 8 --radios 2 --rate 1800 --hours 24 --loss 15
python3 -B tools/qk_star.py --route pool --spokes 8 --radios 2 --rate 1800 --hours 24 --acks 10
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```
