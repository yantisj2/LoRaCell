# LoRaCell 2G (TDMA) · Local chat and cell layout changes

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

Jonathan Yantis · Offline QK-TDMA candidate study · MIT · Generated CSV data CC BY 4.0

[Simulator](../tools/loracell_active.py) · [Pooled results](loracell-active.csv) · [Individual trials](loracell-active-seeds.csv) · [Previous Sync calendar](loracell-pipeline.md)

**Keep Range and Mixed available. Leave a working layout alone.** Adding local opportunities helped substantially. Changing layouts contributed much less. A third layout improved the busy workload by 0.41 percentage points, lost 0.56 points at four busy venues and added 50 switches across the scored scenarios. The 90% local target remains open.

## What the extra opportunities buy

Each entry measures the percentage of planned local replies delivered to the recipient within ten seconds. Each configuration has eight seeds and 16 scored hours. The last two columns use the same demand test and cooldown. The [management audit](loracell-management.md) separates reserved time from actual transmissions.

| Steady load | Sync | Fixed Range | Fixed Mixed | Fixed Short | Two layouts | Three layouts |
|---|---:|---:|---:|---:|---:|---:|
| Field | 61.00 | 70.50 | 70.87 | 69.43 | 70.50 | 70.50 |
| Sensor-heavy | 59.93 | 69.90 | 70.70 | 69.80 | 69.90 | 69.90 |
| Busy | 76.95 | 81.17 | 81.05 | 80.85 | 81.36 | 81.77 |
| One event | 59.83 | 67.55 | 68.53 | 67.19 | 68.48 | 68.05 |
| Four events, shared town radios | 58.25 | 65.94 | 67.06 | 65.61 | 66.62 | 66.21 |
| Four events, dual-radio towns | 58.60 | 65.44 | 66.27 | 65.65 | 66.73 | 66.17 |

With dual-radio towns, Echo alone reached 62.37%. Fixed Mixed reached 66.27%. Two layouts reached 29,836 of 44,710 replies, 0.46 points above fixed Mixed. The paired difference ranged from −0.47 to +1.22 points. In the busy workload Echo reached 79.78%. Two layouts beat fixed Range in only three seeds. Leave adaptation disabled where the fixed layout works well.

Across all 11 workloads, the two-layout policy initiated 16 drains, cancelled four and changed 12 times over 4,224 scored cell-hours. Three layouts initiated 75 drains, cancelled 13 and changed 62 times. All scored changes happened in the towns. The 16 quiet extensions had zero over 2,816 scored cell-hours per policy. The four-event dual-radio towns were already in Mixed for 99.45% of scored beats with two layouts. Warm-up matters when interpreting switch counts.

### Changing demand at the four towns

These percentages isolate **town-local replies**. They exclude conversations at the hubs and quiet extensions. For the first three rows the same event demand is offered to each profile. The last two repeat the exercise at lower peaks.

| Profile and nominal peak per town | Replies | Sync | Range | Mixed | Short | Two layouts | Three layouts |
|---|---:|---:|---:|---:|---:|---:|---:|
| SR 1,200/h | 14,965 | 67.59 | 73.12 | 72.49 | 72.26 | 72.82 | 72.80 |
| MR 1,200/h | 14,965 | 7.22 | 20.07 | 20.55 | 20.43 | 20.07 | 20.07 |
| LR 1,200/h | 14,965 | 0.66 | 7.91 | 11.29 | 10.20 | 11.32 | 10.07 |
| MR 240/h | 3,805 | 47.02 | 60.16 | 59.76 | 58.84 | 60.16 | 60.16 |
| LR 120/h | 1,875 | 20.11 | 56.53 | 50.40 | 44.80 | 56.53 | 56.53 |

The highest LR demand overloaded the cell. Two layouts improved on fixed Range in every seed, but only 75.94% of all network messages received verification. The MR overload had almost no flexible-window contention, so both controllers held Range. Network verification reached 93.27% and routine collection fell from 97.90% to 97.50%. Neither profile can absorb SR event traffic by changing slot sizes alone.

### Reliability and remaining delay

* In the busy run, 85.88% of local replies reached their tower in ten seconds. 84.74% had a downlink attempt and 81.36% reached the recipient. Including openers gives 77.64%. Even perfect reception of every attempted downlink would miss the target.
* At four dual-radio events, two layouts improved local delivery including openers from 58.01% to 66.25%. Replies involving a weak endpoint reached 61.62%, compared with 69.34% for the others. Network receipts within a minute rose from 77.45% to 80.14%. Eventual receipts fell from 88,253 to 88,218 of 88,734. Routine collection rose by 61 of 133,120. On-time alarms rose from 3,069 to 3,070 of 3,072.
* Under sensor load the schedule admitted all 215,040 readings. Collection rose from 211,202 to 211,270, with 78.40% fresh within three minutes. Receipts rose by 23 of 9,990, while on-time alarms fell from 3,071 to 3,070. Preserving the appointments does not guarantee identical RF outcomes.

## What changes inside a beat

Each tower retains its coverage profile and backhaul assignment. Only two optional local uplink windows can change size internally. The larger frame, timing signal, signed schedule cadence, original leases, sample positions, priority fallback and backbone turns stay in place. The following values describe **one full flexible window**. Each attempt carries a 64-byte frame and uses a 30 ms guard.

| Town profile | Full window | Range | Mixed | Short | Additional downlink and return positions per beat |
|---|---:|---|---|---|---|
| SR | 140 ms | 1 × SF8 | 2 × SF7 | 3 × SF5 | One packet with two objects and two returns |
| MR | 201.568 ms | 1 × SF9 | 2 × SF8 | 3 × SF7 | Three packets and three returns |
| LR | 300 ms | 1 × SF10 | 2 × SF9 | 3 × SF8 | Two packets and two returns |

In 18 beats, SR has 31 full windows, three shorter windows with 1/1/2 attempts and two omitted windows. MR and LR each have 36 full windows. Mixed uses one intermediate spreading factor throughout each flexible window. Existing service still handles distant clients. Eligibility for the optional mixed and short copies requires estimated margins of 6 and 12 dB on SR, or 4 and 8 dB on MR and LR. Range has no extra margin test.

An awake sender may send one early copy of its head local message on a randomly selected position after hearing the current grant. Its ordinary attempt can still go ahead. A collision in the extra window costs airtime without imposing ordinary retry backoff. The tower forwards the first successful copy and suppresses duplicates. A receiver generates one real receipt on first decode, with a charged return opportunity on the following beat. Sensors and multicast have no endpoint receipts.

The model also allows a prompt repeat of a local downlink for a warm receiver. The added downlink positions can drain other waiting traffic. **Sync** is the unchanged reference. **Echo** includes the extra downlinks, returns and repeat policy with no early uplink copies. The three fixed layouts and both demand-driven policies use the same extra opportunities and control budget. This separates the effect of adding opportunities from the effect of changing layouts.

## When a change is allowed

The tower starts in Range. The following thresholds are trial settings. They use observations that a tower could collect locally.

1. Every five minutes count occupied flexible positions in each half of the interval. Require at least six in **each** half and at least 12 decoded original local messages in total. An undecodable occupied position counts once, even if several clients collided.
2. Require at least four failed positions and a failure rate of at least 25% of occupied positions. A healthy busy cell stays put. A quiet cell retains its layout indefinitely, including after a crowd leaves.
3. With two layouts, select Mixed only if two thirds of the observed local messages qualify for it. With three layouts, first consider Short at the same two-thirds threshold. Return to Range only under pressure with fewer than half qualifying for Mixed. Otherwise hold.
4. On a proposed change, close only the flexible positions for one 60-second schedule. Their grants expire within a single beat. Cancel if fewer than three original local messages arrive during the drain. Switch on the next signed schedule boundary. A missed grant never authorizes transmission.
5. Require at least 360 ten-second beats between notices, including aborted attempts. Activations also have a 360-beat minimum separation. Ten-second assignments within a layout continue. A production tower would need to preserve the last notice across restarts.

The extra two compact-grant bytes budget current and pending layout, additional positions and return status. The simulator models size and receiver eligibility. There is no new encoded wire format. As in the parent model, limited selector space can shorten the age of repair hints.

## Workloads and accounting

The ring has four MR hubs, four towns and 16 lightly used SR extensions. Towers are independently timed. Backhaul is LoRa with short local Wi-Fi transfers between co-located radios. No WAN, BLE, direct client path or added link margin is used. Each run has one warm-up hour, two scored hours and one tail hour. Layout state carries across the boundaries. Switch counts cover only the two scored hours, so a town can already be in Mixed with zero additional switches. Radio totals include all four hours. No profile changes occur within a trial.

The five changing-load cases use the 36-radio town plan. Each town has its own access and feeder radios. In the equal-stress sweep, each town starts from a nominal 1,200 private turns/h. Randomly retain 5%, 35%, 100% and 5% of **whole conversations** touching a town over four successive half-hours. Repeat the pattern during the surrounding hours. Reduced-load MR retains 5%, 10%, 20% and 5%. Reduced-load LR retains 2.5%, 5%, 10% and 2.5%. These are offered loads for sensitivity testing, not measured service limits. Coverage changes seat geometry and the RF draw. Compare policies within each row. All policies in a row use the same seeds, conversation offers, sensor samples, group audiences and priority episodes. RF and contention draws can diverge after different decisions.

The steady cases reuse the six workloads in the [Sync study](loracell-pipeline.md). The 32-radio reserved case shares a town radio with its feeder. The 36-radio town case splits those roles. The one-event case equips just the busy town with a second radio. The other 32-radio cases use two feeder lanes at each hub.

Delivery within ten seconds starts at submission and may cross a beat boundary. Local replies are the five planned follow-ups in a six-turn local conversation. They become eligible only after the preceding message is decoded. Blocked replies stay in the denominator. Town results count only same-town conversations in the four test cells. Phase follows the opener. All-local includes openers. Receipts count separately through one hour after the opener. Routine readings are scored at the district collector. Alarms have 180 seconds. Multicast is measured per intended recipient.

## Limits and reproduction

The model assumes that the tower can distinguish an occupied undecodable position from an idle position. It cannot distinguish collision from signal loss, so the pressure rule can misclassify a fading link. It models successful early-copy custody at the next boundary and does not simulate a lost custody notice for those copies. It checks airtime, individual burst lengths and the access calendar. It assumes channel separation, keyed hopping and sufficient radio isolation. Aggregate dwell, interference between cells, receiver energy, clock performance and firmware interoperability remain unqualified. Results are simulations. The frozen v1 profile and target images are unchanged.

Use a new cache directory after changing the model. The default study uses eight paired seeds. The second invocation reuses the first run's cached counters.

```sh
python3 -B tools/loracell_active.py --study --workers 8 --cache artifacts/local/active-study > docs/loracell-active.csv
python3 -B tools/loracell_active.py --study --per-seed --cache artifacts/local/active-study > docs/loracell-active-seeds.csv
python3 -B -m unittest discover -s tools -p 'test_qk_active.py'
```
