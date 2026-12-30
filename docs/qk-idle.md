# QK client listening and paging

Offline simulation · Jonathan Yantis · MIT · Generated data CC BY 4.0

**A client can retain its authorization without sending a poll every beat.** Separate the lifetime of its ID from its chat reservation, reporting schedule and inbound reachability. A sleeping client cannot receive an unscheduled message. The tower must know when to hold a message and when to send it.

The [mixed-traffic study](qk-standby.md) tests promotion and inactivity timers with the same client, multicast and relay queues. It supersedes the initial 40 s receive timer suggestion below.

## Proposed client modes

| Mode | Listen | Transmit |
|---|---|---|
| Active chat | Own QK and grant every 10 s and the relevant data windows, including late arrivals | Data, needed gap feedback and selected retries |
| Reachable standby | Check the serving grant on a staggered 30 s or 60 s schedule. If named, receive the first ordinary downlink that beat. | None for paging |
| Sensor only | Wake ahead of the next reading, retry or planned maintenance. Check link feedback after sending. | Readings with retries and occasional renewal |
| Parked | Sleep until local work, a scheduled maintenance window or renewal. No immediate inbound service. | None during quiet time |

Keep a responding client active during its conversation. Use the existing four-beat demand lease as an initial 40 s inactivity timer. Revert to a previously agreed wake schedule when the lease ends. An outbound event can wake the client early. Timed transmission still requires current authenticated admission, a matching plan, an eligible QK clock and that beat's grant. After losing layout state, seek a verified full schedule. A new serving or trust context needs fresh admission. The 60 s full broadcast does not by itself require every receiver to wake once per minute.

The proposed [authorization policy](qk-cell.md#registration-and-renewal) has a 30-day hard end and seven-day inactivity limit. Only confirmed accepted traffic extends the client's view of inactivity. An otherwise silent client that needs to retain service could schedule a staggered maintenance attempt around day five, leaving time to retry. Otherwise let the assignment expire and rejoin. A signed transition can [release an idle lane](qk-scenarios.md#timed-wait) without immediately losing the identity. These long-term procedures are outside the four-hour runs.

## Receiver load per hour

The [existing control model](qk-control.md) samples weak-client eligibility 360 times per hour, including quiet periods. Other clients are evaluated on demand. The model knows who is targeted. An actual listener would need a way to identify the right slots. The scan row illustrates checking every possible payload position in its own cell. It is an upper reservation for the payload windows, not a measured receiver duty cycle.

| No inbound data | Grant checks/h | Data windows/h, SR / MR / LR | SR RX s/h | MR RX s/h | LR RX s/h |
|---|---:|---:|---:|---:|---:|
| All possible data windows | 360 | 2,120 / 1,080 / 1,080 | 310.58 | 209.09 | 365.02 |
| Addressed paging every 10 s | 360 | 0 | 101.90 | 82.73 | 138.86 |
| Every 30 s | 120 | 0 | 33.97 | 27.58 | 46.29 |
| Every 60 s | 60 | 0 | 16.98 | 13.79 | 23.14 |
| Every 180 s | 20 | 0 | 5.66 | 4.60 | 7.71 |
| Every 900 s | 4 | 0 | 1.13 | 0.92 | 1.54 |

All rows have zero idle TX. Budget one QK packet window and the maximum current grant length at each appointment, averaged over offsets. Include the full data size only when checking a downlink. Ignore unrelated roles, BLE, backhaul, active subscriptions and management traffic. Sixteen ordinary QK packets and two longer ones per epoch total 17.024 seconds per hour at the full cadence.

The table excludes acquisition time. If every QK check has to cover the entire 450 ms launch range, add 162 s/h at 10 s or 27 s/h at 60 s. The latter gives 43.98 / 40.79 / 50.14 s/h. That sensitivity is separate from oscillator drift, radio startup, failed synchronization, CPU and cryptographic work. Three QK observations before a sensor attempt follow the simulator's gate. Clock validity after sleep and acquisition time still require measurement. No battery-life estimate follows from these numbers alone.

## Sensor-only runs

Each reporting rate spans 55,296 client-hours from eight populations of 1,728 clients over four hours. The [focused slots](qk-slots.md) carry only readings. Disable user messages, weather, subscriptions and sampling surges. Include natural losses and six forced grant misses for all weak clients every half-hour. Charge each necessary timing check once, the current grant, one subsequent grant per send for link feedback and a durable page after each epoch with a send. Receipt listening is a conservative allowance. The model does not simulate page loss or a complete resynchronization procedure. There are no per-reading application receipts.

| Reporting | TX attempts/h | TX s/h | QK checks/h | Grant checks/h | Page checks/h | RX s/h | RX with full QK search s/h |
|---|---:|---:|---:|---:|---:|---:|---:|
| Every 15 min | 4.64 | 0.170 | 16.24 | 10.05 | 4.56 | 3.70 | 11.01 |
| Every 15 min, weak | 5.00 | 0.345 | 23.13 | 12.71 | 4.67 | 4.85 | 15.26 |
| Every 3 min | 19.29 | 0.741 | 64.08 | 40.65 | 18.72 | 14.82 | 43.65 |
| Every 3 min, weak | 19.60 | 1.415 | 76.38 | 45.06 | 17.72 | 16.79 | 51.16 |

For a 15-minute sensor, TX averages 0.062 / 0.188 / 0.529 s/h at SR / MR / LR. A blocked client may miss a turn or pack several readings together. Attempts can therefore fall below offered readings. The underlying simulator retains the full weak-client channel process for comparison. The counts above select the checks needed for actual work from that process. They do not establish identical delivery after a hardware sleep.

## Addressed paging

Allocate one authenticated byte for an idle recipient in the serving grant. Use a valid bit and a seven-bit local seat index mapped to the current admission generation. Retain the existing short client ID and full protected payload. The index only directs listening. The tower chooses one eligible queued recipient before the grant and commits the first ordinary downlink of that role. If nobody is named, ordinary queue service keeps the position. Use the same keyed hopping schedule. Never accept a wake hint as a TX grant, proof of delivery or lease renewal.

The current SR plan has four repeatable assignments with two open positions. It budgets six assignment bytes. Reuse one spare byte. MR and LR have at most three private selectors per beat, so four previous counts need one byte instead of two. The revised maximum compact sizes fit the original 152 / 111 / 111 B. Allowing an additional byte on each full map also fits the same modeled LoRa symbol duration. This is a size check for the current seat caps and plan. The wire encoding and transitions remain proposals.

The tower should spread appointments evenly within each cell. For the cold-start experiment, one private message per client arrives uniformly over three hours, already at its destination tower. The tower has one page-directed downlink per beat and schedules up to three blind copies. The second uses the next eligible appointment. The third is at least 70 seconds after the first. Conflicts wait for the next appointment. Unsent and incomplete work remains in the one-hour expiry denominator. There is no client poll or receipt. Competing active traffic, IP transport and RF backhaul are excluded here. Reuse of this position in a mixed workload can delay active traffic.

| Check interval | Median to receive | p95 | Received by 60 s | By expiry | Weak by expiry |
|---|---:|---:|---:|---:|---:|
| 10 s | 10.46 s | 37.60 s | 96.33% | 99.00% | 95.69% |
| 30 s | 25.05 s | 105.08 s | 85.14% | 99.05% | 95.89% |
| 60 s | 46.31 s | 214.10 s | 65.29% | 99.05% | 95.89% |
| 180 s | 127.37 s | 573.57 s | 22.26% | 99.13% | 96.34% |
| 900 s | 547.18 s | 1,791.88 s | 5.14% | 99.09% | 96.58% |

Each row includes 13,824 offers, including 2,921 to weak recipients. Six consecutive grants are erased for weak clients each half-hour in addition to the same modeled RF impairments. The 30 s row reached 86.43% on the first copy and 99.05% across all three. Extra copies cost tower airtime, even when the first was heard. At 900 s, random offsets left 92 offers entirely unsent. Balanced offsets reduced this to zero, although 441 offers still lacked the full set of three attempts before expiry.

Live multicast subscribers still need their group windows. A separate digest at an elected interval can trade completeness for low power. No group digest, active-session transition, verified end-to-end receipt or simultaneous busy-cell paging result is assumed in this study.

## Reproduce

Run the [client simulator](../tools/qk_idle.py) with Python 3 from the repository root. The default simulations use the same eight seeds as the slot study.

```bash
python3 -B tools/qk_idle.py windows
python3 -B tools/qk_idle.py sensors
python3 -B tools/qk_idle.py paging
python3 -B tools/qk_idle.py paging --random-phase
python3 -B tools/qk_idle.py paging --burst 0
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
```
