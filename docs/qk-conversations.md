# QK chat, relay capacity and airtime

Offline simulation · Jonathan Yantis · MIT · Generated CSV and JSON data CC BY 4.0

Use the [30 ms data guard](qk-guards.md) for these experiments. For a busy intercell route, give each downstream relay two turns per beat. Keep three short-range access windows with nearby downlinks. A second sensor opportunity is more useful when sensor reliability dominates. These are separate fixed layouts. Only the leases and open slots change every beat. No target or radio was operated.

The [compact control follow-up](qk-control.md) tests signed snapshots, lost grants and suppression of empty relay status.

## Where the airtime goes

The [airtime ledger](../tools/qk_airlog.py) reconciles every modeled TX with the simulator's client, downlink, relay and control counters. The dense workload uses 24 sites and 1,728 clients, each generating one reading every three minutes. It includes the two-hour venue surge, regional and event chat, and weather, plus one hour on either side. With the two-downstream layout, eight populations give 32 network-hours.

| Traffic | Client TX | Site TX including relay | Total seconds per cell-hour | Share |
|---|---:|---:|---:|---:|
| Sensor readings | 49.39 | 34.15 | 83.55 | 29.36% |
| Private and group chat with feedback | 14.73 | 60.76 | 75.48 | 26.52% |
| Weather | 0 | 1.34 | 1.34 | 0.47% |
| Shared control | 0 | 124.24 | 124.24 | 43.65% |
| All | 64.12 | 220.48 | 284.61 | 100% |

These are transmitter-seconds summed across simultaneous radios and divided by 24. They include colliding transmitters, forwarding and unsuccessful attempts. They exclude listening, idle reservations, BLE and the separately budgeted QK carrier. Only the site column counts toward the modeled 1,800 s/h site limit. The busiest rolling hour in this run was 481.78 s. The average across all sites conceals differences in role and load.

- Sensors use 77.40 s for first attempts on each leg and 6.15 s for retries. There are no per-reading endpoint receipts.
- Chat uses 39.87 s for first attempts on each leg, 25.95 s for planned copies including blind repeats, 4.21 s for access or relay retries, 4.17 s for requested downlink repairs and 1.28 s for gap masks. The masks include all streams. Planned copies go out even when the original arrived. Private and group data separately account for 33.33 and 40.87 s before masks.
- Shared control includes 91.91 s of grants, 28.87 s of relay status, 3.35 s of pages and 0.11 s of admission batches. Grants contain multiple functions including scheduling and prior feedback. Charging the full grant to either sensors or chat would overstate that service.
- Split mixed packets by carried bytes, with whole-packet PHY and encrypted link overhead included. Each relay always transmits a 24 B status packet. Charge its RF cost to control, then apportion the incremental RF cost by 24 B reading and 48 B message records. A new relay edge counts as a first attempt. The classification uses message and reading identities, not a count of queued packets.

With ordinary periodic sensing and the same venue surge, sensors used 24.68 s/h, chat 76.00, weather 1.35 and control 124.24. At three times the private load under dense sensing, sensors used 81.48 s/h and chat 162.68. Grants are the largest fixed cost in all three runs. A useful next experiment would compare signed full grants with bounded authenticated deltas and test recovery from lost maps.

### Reserved time

In one serialized MR–LR–SR branch, the 10 s beat allocates 4.361 s to express uplinks and downlinks, 1.955 s to shared relays, 1.019 s to mixed primaries, 0.592 s to shared fallback, 1.548 s to the opening control window, 0.127 s to management and 0.398 s unallocated. These include the guards and average over 18 beats. A primary can carry chat before readings. A reserved empty window consumes no TX airtime.

## Throughput and reliability

The dense two-downstream experiment delivered **33,911 readings/h** to the core and **3,121 private messages/h** averaged over the entire four-hour workload. The latter includes 1,964 local and 1,157 routed messages. About 248 original regional, event and weather posts/h produced 51,706 listener receptions/h. A multicast reception is a separate metric from a new post. Delivery means first decode, with no optional signed end-to-end receipt in this experiment.

The [load sweep](../tools/qk_capacity.py) repeats private offers on the same routes with independent within-epoch offsets while leaving sensors and groups unchanged. Four seeds contribute eight surge hours per row. Throughput counts private receptions occurring during the surge. Rates within deadlines and final delivery follow all messages offered in that interval, including misses and deliveries during the following hour, bounded by the one-hour TTL.

| Private offered/h | Served/h during surge | Within 10 s | Within 60 s | Delivered | Source overflows |
|---:|---:|---:|---:|---:|---:|
| 3,642 | 3,629 | 61.02% | 94.34% | 99.54% | 0 |
| 4,553 | 4,534 | 57.88% | 91.64% | 99.54% | 0 |
| 5,451 | 5,415 | 54.86% | 88.15% | 99.44% | 28 |
| 7,284 | 7,132 | 48.98% | 80.40% | 99.01% | 70 |
| 10,925 | 10,459 | 31.61% | 67.77% | 97.39% | 258 |

At 4,553 offered/h, originating cell averages were 455 SR, 126 MR and 50 LR deliveries/h. This reflects the demand distribution, including a hot SR venue. Sensor delivery over the four-hour runs was 98.06%, weak sensor delivery 92.45% and regional listener delivery 99.25%. The first observed source overflow was at the next sampled load. Overflows count all source traffic across the full runs. Use roughly 4,500 private messages/h as a planning point for this mix. A one-minute guarantee or a hard maximum would require different evidence.

## Scheduling choices

The [conversation simulator](../tools/qk_conversations.py) retains the [network and RF assumptions](qk-beats.md), the 90 ms grant allowances, independent tower PPS, unchanged TX time gate, channel exclusions, 400 ms burst limit, client packing and zero additional link gain. Within the SR cell, renew up to six short leases from prior decoded demand, keep an open position per speed class and remove recurring grants when more than six distinct senders were heard in four beats. Leases repeat across windows. A fresh batch takes priority. An otherwise idle leased position can repeat the previous batch once on another channel. Only the first successful decode is forwarded. Resolve outstanding batches together on the next beat. No mid-beat ACK or knowledge of a lost packet is assumed in choosing a replay.

Use SF8/9/10 on SR/MR/LR downlinks. For active SR chat, give fresh messages priority over a second private copy. A weak MR/LR recipient gets a second private copy next beat and another after 12 beats. Space a third regional copy similarly at MR/LR. The simulator permits a previously admitted listener with a stable plan to seek the current authenticated grant when QK is unavailable. It applies the grant SF, link losses and control error, with no second attempt after a failed grant. This permits RX only. A client still needs valid timing and current authority to transmit, request a repair or renew a lease. Coarse acquisition, power, map capacity and packet-level confirmation remain unverified.

| Data plan | SR uplinks | SR starts in seconds | Relay turns per direction | Close |
|---|---:|---|---|---:|
| reference | 24 | 1.548 | 2 up, 1 down | 9.516 s |
| forward | 21 | 1.548, 4.679, 8.559 | 2 up, 1 down | 9.650 s |
| forward-catch | 18 | 1.548, 4.500, 8.756 | 2 up, 1 down | 9.668 s |
| double | 18 | 1.548, 4.989, 8.690 | 2 up, 2 down | 9.602 s |

The last two use three SF8 and three SF7 slots per window, each sized for two sealed messages plus a repair mask, and two SR downlinks. The leased pipeline keeps masks separate from its fresh batches. The extra sensor option serves the weakest estimated seat from the primary row nine beats earlier, only with pending readings and no chat or requests. It raised dense weak-sensor delivery from 92.61% in the reference to 94.50% and overall sensor delivery from 98.12% to 98.54%. The double layout gives that time to relay traffic instead.

For four repeat speakers, the double layout delivered 15,570/18,012 same-cell offers in 10 s (86.44%), up from 6,618/18,012 (36.74%). Same-cell median fell from 12.08 to 3.23 s and p95 from 58.87 to 20.83 s. Across the network weak private delivery rose from 95.28% to 97.53% and weak regional reception from 95.75% to 97.84%. When 128 seats compete, the forward layout delivered 51.27% of venue offers within 10 s against 47.84% for double. Tail latency remains substantial. The simulator has no plan-change or wire-format validation.

### Close-range BLE

Keep both radios at each extension connected over a short BLE link. Target 8,000 application B/s, budgeting 28 ms per 224 B handoff. At an ATT MTU of 247 with data length extension, a notification can carry 244 B. See [Espressif BLE performance](https://docs.espressif.com/projects/esp-techpedia/en/latest/esp-friends/advanced-development/ble-application-note/performance.html) and [Silicon Labs throughput](https://docs.silabs.com/bluetooth/11.2.0/bluetooth-fundamentals-system-performance/throughput). The [ESP configuration](../firmware/w12/sdkconfig.defaults) prefers 247. Verify both peers negotiate the needed size or fragment. The [Nordic configuration](../firmware/t096/prj.conf) uses a smaller MTU. No 2M PHY is required. The modeled goodput includes host and link overhead. BLE reconnects, event losses and measured coexistence still need a bench test.

In the cross workload every venue post crosses SR → LR → MR → IP → MR → LR → SR. One downstream turn carries four 48 B messages per 10 s at best, or 1,440/h before competing traffic and losses. With the same four populations, the early relay schedule at 8,000 and 16,000 B/s gave the same 218.83 s median under a 1,200/h surge. Adding a second downstream turn reduced median to 10.12 s. Across eight populations the double layout delivered 9,229/19,198 inside 10 s, 99.19% within 60 s and 99.98% before expiry or the observation cutoff. The 10.22 s median and 31.16 s p95 show the limits of multi-hop service.

## Reproduce

Python 3 only. The common eight seeds include four additional populations after the first scheduling sweeps. The capacity sweep uses the first four. Samples share fades and multicast senders. The field results needed for deployment include turnaround with active BLE, independent RF measurements, authentication and timing recovery, sparse and dense load tests, and finite queue and memory behavior.

```bash
seeds=(1710 1711 83171 83172 1953 2492 3781 9440)
python3 -B tools/qk_conversations.py hot --seeds "${seeds[@]}"
python3 -B tools/qk_conversations.py wide --seeds "${seeds[@]}"
python3 -B tools/qk_conversations.py dense --seeds "${seeds[@]}"
python3 -B tools/qk_conversations.py cross --cases double --seeds "${seeds[@]}"
python3 -B tools/qk_conversations.py cross --cases forward --ble-Bps 16000
python3 -B tools/qk_capacity.py --cases double
python3 -B tools/qk_airlog.py dense --seeds "${seeds[@]}"
python3 -B tools/qk_airlog.py hot --seeds "${seeds[@]}"
python3 -B tools/qk_airlog.py dense --factor 1.25
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```
