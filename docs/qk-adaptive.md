# Changing traffic and regional chat repair

Offline QK experiment · Jonathan Yantis · MIT

**Use a stable MR/IP core, a prearranged venue frame and local repair of missing regional messages.** Give the affected area a temporary increase in upstream forwarding when sensor traffic rises. Leave routes and neighboring areas unchanged. The [coverage profiles](qk-profiles.md) describe the 24-cell layout, 1,728 clients and two-node BLE extensions.

Across two simulated days, **19,690 of 19,872 subscriber-hours were complete**. Of 1,815 original regional posts, 780,933 of 782,265 intended listener deliveries succeeded by cutoff (99.83%). Only one of the 43,560 destination-cell copies remained missing. The principal loss occurred on the last radio link.

For interactive service, the [ten-second scheduling experiment](qk-beats.md) compares active leases, quiet sensor slots and weak coverage on the same changing day.

## Traffic changes in one run

Use seeds 1710 and 83171, one 24-hour trial each, pooling counts. Keep queues, retries, outstanding repairs and the rolling TX ledger across phase boundaries. The traffic generator knows the phases. The controller receives previous local collection counts, current queues and prior downlink demand. It has no input from future phases.

| Hours | Traffic |
|---|---|
| 0–6 | All sensors every 15 minutes. Regional chat 12 posts/h, each venue chat 24/h, weather every 15 minutes. Private offers of 200, 100 and 40 per SR, MR and LR cell-hour. |
| 6–10 | Regional chat rises to 120 posts/h and each venue chat to 36/h. |
| 10–14 | Normal groups. One SR venue offers 1,200 private messages/h, all local. |
| 14–18 | Private load returns to normal. The 128 SR and 32 LR clients in that branch generate a reading every three minutes. |
| 18–20 | Combine the three surges. |
| 20–24 | Return to ordinary traffic. Count unfinished jobs at cutoff as missing. |

The fixed comparison keeps four group slots per epoch, two broadcasts separated by three minutes, four queued new jobs per sender and the balanced layout. Both use 256 bridge entries per direction and reserve eight for group posts. The candidate changes several parameters together. The aggregate improvement belongs to this combination.

| Outcome | Fixed | Adaptive venue |
|---|---:|---:|
| Intended regional listener deliveries by cutoff | 68.07% | 99.83% |
| Subscriber-hours with no gap | 43.67% | 99.08% |
| Regional successful reception P95 | 57 min | 15 min |
| Private deliveries by cutoff | 99.33% | 99.53% |
| Local private successful delivery P95, slower trial | 39 min | 12 min |
| All readings reaching IP | 94.38% | 99.72% |
| Affected sensors reaching IP during the combined surge | 36.30% | 97.43% |
| Venue private messages delivered within 15 minutes during that surge | 35.88% | 95.32% |

Each subscriber-hour counts a listener with at least one intended regional post in that hour. Include only entire source hours with the full 60-minute lifetime available for every post. A complete hour means every intended post eventually arrived within that lifetime. It does not imply real-time reception. The full-window cohort missed 889 of 770,628 intended deliveries. All other headline percentages include the unfinished tail. Time is on a three-minute grid.

| Source phase | Regional reception | Venue P2P received | Venue within 15 min | Affected sensor collection at core | Other sensor collection at core |
|---|---:|---:|---:|---:|---:|
| Normal | 99.997% | 99.83% | 99.36% | 100.00% | 100.00% |
| Chat surge | 99.993% | 99.82% | 99.14% | 100.00% | 100.00% |
| Private surge | 99.96% | 99.86% | 95.52% | 100.00% | 100.00% |
| Sensor storm | 99.98% | 99.69% | 99.33% | 99.55% | 100.00% |
| Combined surge | 99.58% | 99.92% | 95.32% | 97.43% | 100.00% |
| Recovery including cutoff | 98.89% | 96.97% | 96.28% | 98.52% | 99.02% |

The changing workload averaged 7,531 core readings and 2,888 private deliveries per network-hour, plus 37.8 original regional posts/h producing 16,269 unique listener deliveries/h. A mean cell contributed about 314 readings and 120 private deliveries per hour. Payload throughput counts each application object once. The sensor freshness fraction was only 89.15% before the next sample. Late data may be unsuitable for alarms.

## Chat policy

1. Carry a single authenticated post along each common path. Branch at the forwarding node. Use local cell custody, cumulative link controls, retry on loss and a bounded cache. Do not request individual positive receipts from the audience.
2. Give regional posts two planned copies per participating cell, at least two epochs apart. Use another hop center for each retry. The first valid arrival displays the item. Suppress subsequent copies using the stable origin and message ID. Keep weather and venue chat at two copies one epoch apart, without subscriber reports.
3. Add eight bytes to the signed page for local sequence state. Retain up to 128 regional sequence positions for at most 20 epochs. A member missing posts uses an otherwise available uplink after the planned copies. One authenticated 32 B request identifies a sequence base and a 32-bit gap mask. Repeat an unheard request on a later opportunity. Combine reports for the same post into one local rebroadcast on a subsequent epoch, with at most seven repairs. No additional regional transfer is needed. This exception to feedback-free multicast applies only to regional chat. Sensor and other group data never request endpoint receipts.
4. Charge requests and repairs. Across the two runs, 35,450 requests produced 33,266 local repairs. All group broadcasts together averaged 7.49 RF seconds per site-hour. Client requests added 0.68 s/h per cell. Keep the mask service restricted to authenticated members, with rate limits and a bounded identity window. The simulation assumes local sequence state is reconstructible when a page is heard. It does not implement the control wire format or test malicious clients.

A separate steady-load comparison used 12 regional posts/hour, the normal sensor workload and 12 group opportunities per epoch. With a 50% residual miss persistence per epoch, two proactive copies gave 44.39% complete subscriber-hours. Six copies two epochs apart achieved 99.29%. Two copies one epoch apart plus up to seven requested repairs achieved 99.945% (11 missing deliveries of 242,222 with full windows). Their respective combined group broadcast and gap-request costs were 3.57, 5.97 and 4.53 s per cell-hour. These steady-load results do not predict an overloaded venue.

## Local controller

- Provision both access plans before use. The venue reserves seven 110 ms SR downlinks per row. Its 248 B page uses one group/private bit and seven address bits per selector. Reserve group address 127 for idle and distinguish private message and proof in protected payload. Two spare neighbor frequency positions serve the extra leaf downlinks. Keep the per-site maximum at ten distinct TX positions including timing.
- Increase a cell's group quota from a floor of eight to at most 32 opportunities per epoch subject to its own remaining scheduled downlinks after the previous ready private backlog. Unused group service returns to private traffic. First copies take priority over repeats. Allow 16 waiting private jobs per endpoint.
- If a branch collects at least 32% of its edge population in an epoch or an upstream queue reaches half depth, activate an extra upstream turn on each branch link in the following epoch. Hold the setting for three quiet epochs before releasing it. Simulate one instrumented branch. Do not use offered traffic or the phase name to decide the switch.
- Keep all primary client lanes. Omit two secondary MR and one secondary LR uplinks per row on a rotating basis while boosted. Preserve all seven venue downlinks. The largest row uses 7.527728 of 7.6 s. Signal the epoch profile in the signed control page. An endpoint missing it stays silent. Preprovisioning and fault-free agreement between tower and head are assumptions.
- During boost, phase sensor attempts by seat parity and epoch. Permit an earlier attempt when at least two readings are outstanding. Keep up to four recent readings and deduplicate at custody. A compatible client upload can add a 16 B reading with 8 B identity if the complete frame still fits 88 B. This produced 11,006 deferrals and 73,574 piggybacked readings in two days. The study assumes bitmap feedback for ordinary client custody. It does not count per-sensor return receipts.

## Limits and reproduction

In the severe case, a miss can persist with 90% probability per epoch, reducing recovery on a repeated attempt by that probability raised to the gap since the preceding copy. The same venue plan then achieved 96.37% overall regional listener reception but only **53.73% complete subscriber-hours**. Cell transfer was still 99.995%. Measure a second geographically distinct downlink, an alternate serving cell or a later local history fetch for those clients. The existing co-located BLE head provides no demonstrated spatial diversity. Correlated blocking on control and request traffic could further reduce recovery.

The model keeps independent PPS per site, the [regional 400 ms hop constraint](qk-regions.md#dwell-and-rf-accounting) and the 1,800 s/h site simulation allowance. It assumes isolation across independent service areas and available IP links. No board has been configured or qualified. A three-minute service epoch cannot provide interactive chat latency.

```sh
python3 -B tools/qk_profile_runs.py venue --trials 1 --seed 1710
python3 -B tools/qk_profile_runs.py venue --trials 1 --seed 83171
python3 -B tools/qk_profile_runs.py conversation
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```

The [workload and local controller](../tools/qk_traffic.py) run inside the [profile simulator](../tools/qk_profiles.py). Use the [sweep driver](../tools/qk_profile_runs.py) to produce JSON Lines. Each row includes the individual arguments, denominators, per-phase counts, plan, slots, controls and airtime. Original model outputs and derived data are CC BY 4.0, Jonathan Yantis.
