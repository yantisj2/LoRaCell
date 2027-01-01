# Dedicated backhaul for existing gateways

[How gateways join](gateways.md) · [Study code](../../tools/loracell_pure.py) · [Backbone trials](ingress-seeds.csv) · [Legacy client trials](edges-seeds.csv)

**Dedicated legacy backhaul is a simulator operating mode.** Run the [two examples](../simulator.md#6-dedicated-legacy-backhaul) with `tools/simulate.py legacy-backhaul`. The mode uses a fixed legacy gateway and one or more scheduled transport radios per site. It leaves revision 1 device configuration unchanged.

A community can keep its existing MeshCore or Meshtastic channel in each town. At every participating site, connect the fixed-channel gateway radio to a dedicated LoRaCell backhaul radio over local Wi-Fi. Only LoRa connects the sites. No native LoRaCell client radio or outside IP connectivity is required for this experiment. Full application traffic on the selected legacy route is explicitly permitted for the second test. Automatic group membership by itself never turns on DM forwarding.

**Start by scheduling more exchanges.** For three sites, the next physical upgrade is one additional backhaul radio at the center. Each outer tower can keep its gateway and single backhaul board.

~~~text
West                      Center                    East
Legacy gateway            Legacy gateway            Legacy gateway
      |                    |          |                    |
  Backhaul 1 ──────── Backhaul 1   Backhaul 2 ──────── Backhaul 1
~~~

The gateways form separate RF segments. The right and left hand radios at Center use different hopping positions. Co-located RF isolation, permitted bands, clocks, hardware compatibility and legacy channel overlap require field validation.

## What the backbone alone carried

Inject complete, original message records at the gateway. Stop at the far gateway after local Wi-Fi handoff. The return path and both handset transmissions are absent in this test. Every rate below is **network-wide across both directions**.

At 19,200 offered records per hour the same wide-frame calendar produced these results. The three-site case benefits most because one board must otherwise alternate between its two neighbors.

| Sites and topology | Infrastructure radios before / after | MeshCore US delivered/h | Meshtastic MediumFast delivered/h |
|---|---:|---:|---:|
| 2, direct | 4 / 6 | 18,548 → 18,557 | 18,125 → 18,568 |
| 3, center and two spokes | 6 / 7 | 16,965 → 18,433 | 14,312 → 18,386 |
| 4, ring | 8 / 12 | 18,389 → 18,381 | 18,261 → 18,392 |

With three towers the extra hub board raised ten-second gateway delivery from 66.97% to 96.01% for MeshCore and 29.28% to 95.76% for Meshtastic. Across the same runs, including warmup and drain, modeled queue overflows fell from 1,530 and 4,387 respectively to zero. At this load the ring had room for most traffic already.

The [full sweep](ingress.csv) uses ten offered rates from 1,200 to 57,600/h. Here is the highest tested rate with at least 95% of injected records reaching the other gateway within 30 seconds. This cutoff locates the load curve for a best-effort tunnel. It is independent of the 99% user receipt objective.

| Layout | MeshCore offered/h → delivered/h | Meshtastic offered/h → delivered/h |
|---|---:|---:|
| Direct, one backhaul at each tower | 19,200 → 18,548 | 14,400 → 13,959 |
| Direct, two at each | 28,800 → 27,415 | 28,800 → 27,411 |
| Three sites, one each | 14,400 → 13,785 | 9,600 → 9,189 |
| Three sites, second radio only at center | 28,800 → 27,553 | 24,000 → 22,949 |
| Four-site ring, one each | 19,200 → 18,389 | 19,200 → 18,261 |
| Four-site ring, two each | 38,400 → 36,819 | 28,800 → 27,623 |

These are discrete sample points. Rates between them remain uncertain. Even the lightest routes experience a 3% modeled loss per LoRa hop, plus 0.1% per local transfer. A one-shot, one-hop tunnel therefore cannot meet 99% transport reliability in expectation. At high load the 16-record per-link queue can overflow, and each gateway's 256-entry duplicate table retains entries for 60 seconds. At 38,400/h across two sites the split wide plan dropped 8,557 new arrivals at full duplicate tables including warmup. Investigate table sizing before adding another pair of radios.

## What a user experiences

The separate [client sweep](edges.csv) adds legacy radios, handset contention, legacy retries, real simulated return traffic and subscribed group posts. A DM counts as confirmed only when the intended recipient's receipt makes it back to the sender. Remote delivery and confirmation both have a 60-second cutoff. The gateway never manufactures a receipt. No results here represent the native one-hour LoRaCell conversation metric.

### Busy center, same frame size

Three towers offered 6,912 ordinary DMs per hour, of which 3,478.5 crossed sites. The table scores all 27,828 cross-site originals per configuration. Both layouts use 216-byte turns. The center changes from sharing one board between the two links to one board per link. The same two outer towers stay in place.

| Legacy channel | Total radios | Handset delivery | Receipt ≤10 s | Receipt ≤60 s | Confirmed/h | Source attempts per DM |
|---|---:|---:|---:|---:|---:|---:|
| MeshCore US | 6 | 99.31% | 75.54% | 96.11% | 3,343 | 1.95 |
| MeshCore US | 7 | 99.55% | 86.01% | 97.20% | 3,381 | 1.56 |
| Meshtastic MediumFast | 6 | 97.44% | 20.40% | 67.35% | 2,343 | 3.90 |
| Meshtastic MediumFast | 7 | 99.94% | 75.22% | 82.91% | 2,884 | 2.00 |

With the seventh radio, shorter 128-byte turns did slightly better at this load. MeshCore returned 27,113/27,828 receipts (97.43%) and Meshtastic returned 23,382/27,828 (84.02%). The corresponding ten-second rates were 89.10% and 78.28%. On the six-radio layout the compact calendar overloaded earlier, especially with larger Meshtastic records. Each short turn has only 104 bytes left for records and labels.

At half this load, the three-site wide layout on six radios already confirmed 97.77% and 85.81%. The extra board helps when a queue is building. It cannot repair a missed receipt on an isolated local RF channel. The Meshtastic model conservatively suppresses another destination ACK for a repeated remote packet ID. A sensitive result is the gap between very high eventual handset delivery and much lower receipt rates. Confirm the assumptions on actual clients before using those rates to promise service.

### Peak-load comparison with shorter turns

| Sites | Cross-site DMs/h | Backhaul boards | MeshCore confirmations/h | Meshtastic confirmations/h |
|---|---:|---|---:|---:|
| 2 direct | 2,331 | 1 per site | 2,279 (97.78%) | 1,979 (84.88%) |
| 2 direct | 2,331 | 2 per site | 2,282 (97.89%) | 1,979 (84.91%) |
| 3 hub | 3,479 | 1 per site | 3,245 (93.29%) | 1,563 (44.93%) |
| 3 hub | 3,479 | Second only at center | 3,389 (97.43%) | 2,923 (84.02%) |
| 4 ring | 4,654 | 1 per site | 4,400 (94.54%) | 2,782 (59.77%) |
| 4 ring | 4,654 | 2 per site | 4,526 (97.26%) | 3,901 (83.83%) |

The direct pair has little reason to add radios at this traffic level. At the three-site hub the extra radio also raised one-minute group reach from 79.73% to 84.13% for MeshCore and from 49.59% to 83.01% for Meshtastic. The busiest backhaul board in that split case averaged at most 407 and 523 TX seconds/h respectively over a full run. Per-radio averages cannot establish legal compliance or instantaneous peak demand.

## Schedules and evidence

All sites have one fixed legacy gateway each. The additional boards below are exclusively for LoRaCell backhaul. Routes are known, static and healthy. No native service, Internet path, simulated backhaul outage or link-layer repair competes here. Only originals explicitly authorized for migration are carried. There is one copy per directed hop per original attempt. Legacy source retries remain possible.

| CSV plan | Boards | Per-link exchanges per 10 s on 2 / 3 / 4 sites |
|---|---|---|
| `parallel` | Legacy reference with one intermediate repeater per edge | No LoRaCell transport |
| `sparse` | One backhaul per site | 1 / 1 / 1, full-size |
| `wide` | One backhaul per site | 12 / 6 / 6, full-size |
| `compact` | One backhaul per site | 20 / 10 / 10, compact |
| `splitwide` | Second at both ends, center only, or every ring site | 24 / 12 / 12, full-size |
| `split` | Same placement as splitwide | 40 / 20 / 20, compact |

Full-size exchanges use two 410 ms **turns**, including guard and slack. A maximum SF9 transmission uses 325.888 ms. Compact turns use 250 ms with maximum 203.008 ms on air. Each radio alternates TX and RX. Disjoint links can operate together. The calculated continuous full-packet load per direction is at most 1,408 or 1,462 TX seconds/h per board, below the simulator's 1,800-second planning budget. This does not validate spectrum masks, rolling dwell, interference, adjacent-channel isolation or geographic regulations. A real deployment needs margin for synchronization, control and retuning.

- [Backbone-only evidence](ingress-seeds.csv) contains 1,200 trials. Four seeds each contribute 15 scored minutes, with 60 seconds of warmup and 40 seconds of drain. Arrivals are random and balanced in expectation. Payload text lengths are 16, 32 and 64 bytes in a 60/20/20 mix. The simulator charges protocol-specific framing, six-byte labels, 24-byte parcel headers, local handoffs, queue expiry, losses and duplicate-table pressure. There is no return traffic in this arm. Highest tested rate is a coarse grid value, not a calibrated maximum.
- [Client evidence](edges-seeds.csv) contains 576 trials using the [migration engine](../loracell-migration.md) with healthy paths. Four paired seeds each run four hours and score the middle two. Each site has 24 legacy clients. Per client the base load is six DMs, one group post and three background frames per hour. Load factors are 1, 4, 8 and 16. About half of DMs are remote. MeshCore allows three modeled source attempts and Meshtastic up to five. The local retry and deduplication rules differ. These are protocol approximations. Counts are per original, including failures. RF and queue counters cover whole trials. The ten-second column counts delivered records in the first study and returned receipts in the second.
- Both arms use seeds 61305–61308 and close-range, 3 ms simulated Wi-Fi transfers. The [simulation limits](../loracell-simulator-verification.md) apply. Neither arm uses an actual device, firmware parser or RF measurement.

~~~sh
mkdir -p artifacts/local
out=$(mktemp -d artifacts/local/pure.XXXXXXXX)
python3.11 -B tools/loracell_pure.py "$out/results" --workers 5 --seeds 4
python3.11 -B tools/test_loracell_pure.py
~~~

© 2026 Jonathan Yantis. Text and code MIT. Original simulation tables CC BY 4.0.
