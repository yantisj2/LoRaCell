# LoRaCell 2G (TDMA) · Home extender standby

Earlier simulation · [Current LoRaCell 2G planning figures](../DATASHEET.md)

**Keep a first-message opportunity every ten seconds.** For an authorized,
PPS-backed home repeater serving three or four devices, slow the additional
SF10 alarm permission to 30 seconds while idle. Restore it every ten seconds
for 90 seconds after observed private traffic. Keep it every ten seconds
throughout if either designated reporter has a negative estimated link margin.
Use the ordinary service when the margin or roster is unknown.

This candidate (`guard10`) saves **11.2% of access management TX in quiet
homes and 7.0% in busier homes**. In both workloads five of 8,192 alarms
missed the three-minute deadline, matching the respective controls. The
model does not establish equivalence, timing qualification or radio performance.
The [operator scenarios](loracell-operator.md) and frozen v1 remain unchanged.

## Why first messages decide the schedule

Each row pools 16 seeds at each home size. Control is RF seconds transmitted
per extender per hour for grants, pages, rescue permissions and other access
management. Savings compare with the ten-second baseline at the same load.
The three latency columns count delivery to the recipient within ten seconds.
Confirmation counts the original sender receiving the recipient's proof by
one hour after the conversation began.

| Home traffic and policy | Control s/h | Saved | All outgoing openers | From standby | Same-home DMs | All home DMs confirmed | Alarms missed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Quiet · baseline | 123.1 | — | 49.01% | 49.42% | 84.05% | 99.817% | 5 |
| Quiet · adaptive rescue (`guard10`) | 109.3 | 11.2% | 48.93% | 49.33% | 84.19% | 99.799% | 5 |
| Quiet · fixed rescue (`safe30`) | 101.1 | 17.9% | 48.93% | 49.50% | 84.59% | 99.799% | 4 |
| Quiet · 30 s standby | 87.8 | 28.7% | 40.92% | 34.41% | 82.48% | 99.881% | 6 |
| Quiet · 60 s standby | 77.6 | 37.0% | 39.69% | 28.89% | 82.17% | 99.845% | 3 |
| Busy · baseline | 127.1 | — | 52.03% | 52.84% | 81.98% | 99.578% | 5 |
| Busy · adaptive rescue | 118.2 | 7.0% | 52.17% | 52.89% | 82.07% | 99.583% | 5 |
| Busy · fixed rescue | 104.0 | 18.2% | 51.86% | 52.35% | 81.85% | 99.568% | 5 |
| Busy · 30 s standby | 108.4 | 14.7% | 50.86% | 40.08% | 81.95% | 99.529% | 9 |
| Busy · 60 s standby | 102.9 | 19.1% | 49.81% | 34.29% | 81.75% | 99.477% | 9 |

The tower cannot see a message waiting on a handset. A 30-second interval
leaves many senders waiting before the tower can even promote them. In quiet
homes this costs 8.09 percentage points across **all 1,212 outgoing openers**.
A descriptive 95% paired bootstrap interval is −10.08 to −6.22 points.
For adaptive rescue the change is −0.08 points (−0.93 to +0.57). The
standby-only subset varies with the policy. It uses the same 90-second
activity test even on the baseline that always transmits.

Local conversations are faster than traffic that crosses the feeder.
With adaptive rescue, 40.25% of *all* quiet-home DMs arrived in ten seconds,
93.34% in a minute, 97.31% had a receipt in three minutes and 99.80%
eventually confirmed. Only 13.75% of incoming openers from outside the
home tier arrived in ten seconds. The corresponding busy-home results
were 39.13%, 92.06%, 96.60%, 99.58% and 12.07%. Slowing grants does
little for that inbound bottleneck.

## Other service and the tradeoff

| Load and policy | Confirmed / planned | Runs ≥99% | Sensor reach | Regional group reach in 60 s / eventual | Weak alarms missed |
|---|---:|---:|---:|---:|---:|
| Quiet · baseline | 10,918 / 10,938 | 31/32 | 97.872% | 86.68% / 99.86% | 2 |
| Quiet · adaptive rescue | 10,916 / 10,938 | 31/32 | 97.884% | 86.54% / 99.80% | 2 |
| Quiet · fixed rescue | 10,916 / 10,938 | 31/32 | 97.892% | 86.87% / 99.80% | 2 |
| Busy · baseline | 85,820 / 86,184 | 29/32 | 97.845% | 85.69% / 99.94% | 4 |
| Busy · adaptive rescue | 85,825 / 86,184 | 29/32 | 97.847% | 85.82% / 99.94% | 4 |
| Busy · fixed rescue | 85,812 / 86,184 | 29/32 | 97.761% | 85.82% / 99.94% | 4 |

Each row includes 71,680 home readings, 6,487 subscriber opportunities and
2,568 weak alarms. The same weak links and alerts recur across treatments.
Weak alarm delivery under adaptive rescue was 99.922% quiet and 99.844%
busy. A pooled alarm result above 99.9% does not ensure it for weak devices.
No group or sensor endpoint receipts are added.

For three-device quiet homes adaptive rescue reduces control from 125.0 to
110.6 seconds/h, with 99.91% confirmation. For four devices it goes from
121.2 to 108.0 seconds/h, with 99.69% confirmation. Total extender TX
including data and relay traffic drops 9.77% quiet and 5.29% busy.
The fixed variant keeps the 30-second interval during chat for eligible
homes. Its savings are attractive, with a small busy sensor regression
and eight fewer busy DM confirmations. Treat this as a tuning option.

## What runs in the simulation

* A 24-site network uses four dual-radio MR hubs, four single-radio SR towns
  and sixteen single-radio SR extenders. The site LAN uses local Wi-Fi. LoRa carries
  all intersite traffic. Homes use their sponsor's network, with an admitted
  roster, no visitors, no transit and no new prefix. The model assumes a
  qualified parent link and a usable channel plan.
* Ordinary dynamic demand averages 8,439 DMs/h. Quiet runs keep a seeded
  one-in-eight sample of whole conversations touching homes and preserve
  other demand, yielding 7,264 DMs/h. Dividing the unique home-involved DMs
  by 16 gives 84.2 and 10.7 per extender-hour. Both include weather,
  event chat, regional multicast, 20 readings per device per hour, 192
  additional urgent DMs/h and 192 alarms/h across the network. Even the
  quieter workload is a stress test. It spends 40% of home beats active,
  compared with 69% in the original workload.
* All six messages in each scored conversation count, including replies
  blocked by earlier losses. First messages originating at an extender
  include same-home traffic. Incoming counts start outside the extender
  tier. Latency starts at each message's creation. Service scores cover
  the middle two hours of each four-hour simulation. Airtime covers all
  four hours, excludes client TX and the separate QK carrier, and does
  not value unused slots as additional throughput or battery savings.
* The frame retains full signed schedules every minute, fresh grants,
  four hop ACK opportunities, a 30 ms data guard, separate client
  standby and 90/180-second activity timers, and six consecutive forced
  weak-client grant misses every half hour. Omitted grants cannot be
  reused. The [fallback model](loracell-fallback.md) still assumes that a
  current, authenticated SF10 map can qualify timing for a one-shot alarm.
  This is a modeling assumption requiring independent verification.
* `standby20/30/60` thin both the regular SF9 grant and the separate SF10
  permission. The scheduler respects primary and catch-up assignments,
  winners, recent downlinks and queued work. A decoded private upload or
  fresh tower downlink triggers ten-second service. It never inspects a
  client's unsent demand. `short30` and `long30` use 30- and 180-second
  holds. `grant30` and `map30` isolate the regular and extra grant changes.
* The extra broadcast exists only where a designated reporter's estimated
  margin is below 6 dB. `guard10`, `safe30` and `protected30` keep this
  rescue at ten seconds below 0 dB. The first two preserve ten-second
  regular access. The last slows both ordinary access and eligible rescue
  in standby. `rescue20/30` use fixed intervals without the margin exception.
  These thresholds are experimental. A client may listen at established
  grant times even if the tower skips a grant. No receiver energy savings
  are credited.
* The protected, fixed and joint variants use two-bit roster positions
  instead of seven-bit selectors in signed compact grants. `labels` alone
  saved 1.23 seconds/h busy (0.97%) with identical scored outcomes. The
  111-byte compact base and selector history stay intact. Bind positions
  to the authenticated roster generation, require fresh admission after
  context changes and reject stale positions. The roster is stable here.
* `joint10/20/30` explore a single SF10 compact control packet at supported
  homes. The number gives the idle interval. Full beats still carry both
  controls. This needs unused LR control time, leaves the first service
  wave unchanged and gives no second independent decode. A missing QK
  observation retains the conservative SF9 receive-only test. `joint10`
  saved 17.2% busy but missed six alarms. The wire encoding, retuning and
  timing performance remain unverified.

## Backhaul savings with identical modeled service

The [existing data packer](loracell-recovery.md) already reconstructs the
fixed IPv4/UDP context at each end of a point-to-point LoRa link. Empty
status packets still carry 28 extra bytes. The `status24` runs apply the
same rule to those packets, preserving the 24-byte link envelope, four
custody report opportunities, keepalives and independent endpoint receipts.
The simulation assumes a stable authenticated link context. Restore the
ordinary format or re-establish context on a mismatch.

| Workload | Network status TX before → after | Backhaul TX saved | Total tower TX saved | Per home saved |
|---|---:|---:|---:|---:|
| Quiet | 909.3 → 562.8 s/h | 346.5 s/h (18.36%) | 4.71% | 1.00 s/h |
| Busy | 938.1 → 580.8 s/h | 357.3 s/h (16.87%) | 4.46% | 1.25 s/h |

These are sums across radios. Most savings occur away from the homes.
All recorded delivery counts, activation and status counts matched their
baselines in all 64 replays. The link model fixes erasure probability and
delivers at the end of the original slot. Shorter transmissions do not
create new turns. This is a separate experiment from access scheduling.
The simulator prices the packet lengths without implementing a wire codec.

## Which MPLS ideas fit

Header suppression above is a link optimization. The following are design
options for a future experiment. No MPLS control plane runs in this sweep.

* **Group traffic bound for the same next hop.** Adopt [MPLS forwarding
  equivalence classes](https://www.rfc-editor.org/rfc/rfc3031.html#section-3.1)
  at the parent. Give the home one default upstream route. At hubs aggregate
  routes by sponsor, region and policy. Reuse the [two-byte scoped
  handle](loracell-interregion.md) for an authorized remote context when
  it fits inside the existing record. Keep the stable destination, policy
  and receipt identity at the endpoints. A handle alone grants no access.
* **Keep the parcel full.** A [standard MPLS stack
  entry](https://www.rfc-editor.org/rfc/rfc3032.html#section-2.1) costs
  four bytes. The 216-byte parcel already holds a 24-byte envelope and
  four 48-byte records. Even one new entry per full parcel would make it
  220 bytes and reduce that batch to three records. Avoid stacked labels,
  per-conversation path setup and periodic per-client refreshes.
* **Refresh only changes.** Borrow [RSVP summary
  refresh](https://www.rfc-editor.org/rfc/rfc2961.html#section-5) for
  routing state. Carry a generation and change acknowledgment in an existing
  authenticated status record if space permits. Resend details on mismatch
  or restart with bounded retries. Keep the minute schedule and all
  custody reports. Invalidate stale link/session bindings on a context change.
* **Budget airtime by class.** Use the [DiffServ scheduling
  model](https://www.rfc-editor.org/rfc/rfc3270.html) to bound urgent
  bursts and guarantee receipt and routine sensor opportunities. Charge
  retries to the same class. Let active chat borrow idle airtime and
  reclaim it when the protected class has work. Trust only admitted policy.
* **Repair a shared link once.** Apply [facility
  backup](https://www.rfc-editor.org/rfc/rfc4090.html#section-3.2) at a hub
  with an authorized alternate. Reuse one preplanned detour for affected
  routes, rate-limit the traffic and expire queued work if the detour is
  full. A one-parent extender accepts an outage. It never floods for a path.
* **Replicate at branches.** Following [point-to-multipoint
  distribution](https://www.rfc-editor.org/rfc/rfc4875.html), carry one
  group copy per shared segment and fan out only to subscribed branches.
  Keep link custody. Avoid per-listener ACK traffic and require explicit
  policy for exports across networks.

## Reproduce and inspect

[Simulator](../tools/loracell_idle.py) · [Audit and aggregation](../tools/loracell_idle_report.py)
· [Per-run counts](loracell-idle-seeds.csv) · [Results by size and pooled](loracell-idle.csv)
· [Tests](../tools/test_loracell_idle.py)

Run from the repository root with Python 3.11 and assertions enabled.

```sh
python3.11 -B tools/loracell_idle.py --workers 12 > /tmp/home-seeds.csv
python3.11 -B tools/loracell_idle_report.py /tmp/home-seeds.csv > /tmp/home-summary.csv
cmp /tmp/home-seeds.csv docs/loracell-idle-seeds.csv
cmp /tmp/home-summary.csv docs/loracell-idle.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell_idle.py'
```

The simulator also accepts a subset such as `--plans quiet-base quiet-guard10
--homes home4 --seeds 61305`. The report requires all 28 workload and
policy combinations × 2 sizes × 16 seeds, or 896 runs. It checks offered
traces, the [historical home controls](loracell-operator-seeds.csv),
airtime and counts before pooling numerators. Columns ending in `_s`
are seconds per hour per extender unless prefixed by `network_`. Raw
airtime counters, including `ext_*`, use microseconds over four hours.
The paired intervals resample 16 whole seeds 2,000 times with both home
sizes kept together. The trial reuses the operator seeds and explores
multiple policies. The intervals are descriptive and the rare alarm losses
have limited statistical power.

Copyright © 2026 Jonathan Yantis. Code and documentation MIT. Both
derived CSV datasets CC BY 4.0.
