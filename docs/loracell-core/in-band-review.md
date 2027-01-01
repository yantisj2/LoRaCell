# LoRaCell 2G (TDMA) operations, from ad hoc to managed

**Approved direction, first bench implementation.** The [diagnostics CLI](diagnostics.md) requests a short client report over LoRa on an explicitly armed pair. [On-air results](../two-node-results.md#on-air-client-diagnostics) separate tower-only replay from the independent USB and PPS checks. The [field visit](diagnostics.md#authenticated-field-visit) supports pairwise authenticated activation from the tower. Fleet subscriptions, routed management and configuration writes remain design work. The airtime examples below are calculations.

## Start ad hoc, add a controller later

**One protocol, three operating modes.** A small network needs no computer, WAN, permanent management radio or controller election. Its ordinary discovery, admission, access grants, route repair, receipts and safety limits operate locally. Adding software-defined networking (SDN) changes who can plan and authorize long-term changes. It does not change the client address, air interface or fast scheduling loop.

| Mode | Operator experience | Fleet reporting |
|---|---|---|
| Ad hoc, default | Give a claimed node an ID and role. Discover nearby sites, accept a compatible assignment and use the local display or a nearby operator tool. | None scheduled. Counters stay local. Request a snapshot when needed. |
| Observe | Attach an operator computer locally over tower Wi-Fi or IP. Import running topology, roles, versions and policies into the digital twin. Preview alternatives. | Explicit, expiring subscriptions. Start with one representative per site. No write privilege. |
| Managed | Delegate limited changes, such as selecting from approved backhaul plans for specified links. Review higher-risk recommendations. | Same records, with short investigations where service degrades. Reporting can stop independently of control. |

**No controller dependency.** A laptop can connect briefly for maintenance. A permanent controller can stay on the private network. Neither is a packet forwarder, time source, client directory replica or mandatory admission server. A controller is also distinct from an SD-backed directory appliance or the embedded queue controller. Keep [credential and directory roles](findings.md) independent. No fleet credentials or registry dump are needed to observe load.

### Grow without re-enrolling clients

* **Add a site.** Keep [public discovery](../loracell-site-beacons.md) small. Only the site representative advertises. A prepared spare uses a device credential and seeks an authenticated offer. A truly unclaimed board needs an owner-approved physical or local commissioning step. A discovered ID is a candidate, never authority. A nearby authorized node can sponsor a restricted claim. Until the claim and assignment are accepted, the board cannot forward service traffic. Require valid PPS before the tower transmits scheduled traffic.
* **Keep initial setup small.** Reuse the [automatic placement proposals](../loracell-discovery/medium.md). Without SDN, an authorized local node offers a compatible unused role and schedule within the owner's approved limits. Preserve existing assignments. If the neighborhood cannot reconcile a conflict, leave the proposed addition pending. Avoid optimizing the whole region on the radio.
* **Adopt an existing network.** Pair the controller with an operator-authorized node. Read authenticated inventory progressively, beginning with generation and plan identifiers. Reconcile only mismatches. Preserve working assignments, client IDs and locally managed sites. Do not download a replacement plan on connection. Show uncovered or stale sites before suggesting changes.
* **Delegate or disconnect.** Give one writer per scope a bounded authorization and expected base generation. Local emergency controls always retain their safety veto. Reject conflicting writers and stale changes. On controller loss let subscriptions expire and keep the last installed plan, local recovery and explicitly allowed local expansion. Expire uncommitted work safely. A returning controller reads current generations before proposing another write. Revoking it does not restart the network.

## Put long-term decisions in the digital twin

Keep the per-beat work on the radio. Use local timers and counters, bounded queues, cached allowed next hops, preauthorized fallbacks and the last known good config. The optional controller stores time series, compares both ends of each directed link and replays the observed demand through candidate layouts. It can separate a capacity problem from an RF problem before recommending a purchase.

| What the controller needs to distinguish | Smallest useful evidence | First action to compare |
|---|---|---|
| Busy access cell, healthy backbone | Offered vs served turns, queue age and drops by service, spare backhaul turns | Adjust access mix or add an access radio |
| Feeder or backbone congestion | Occupied vs usable turns per direction, queue age, retries and successful custody | Move a paired turn, try a permitted alternate route, then price a dedicated radio |
| Weak or asymmetric link | Matched TX and RX counts at both ends, CRC vs timeout and a short signal sample | Inspect placement and compare a more robust scheduled SF before adding capacity |
| Intermittent timing or restart | PPS state, boot, carrier misses, muted beats, queue resets and plan disagreement | Restore the reference or repair the node before tuning its schedule |
| Missing or delayed evidence | Report age, interval, boot, generation, observation count and counter overflow | Retrieve the missing interval or mark it unknown. Never infer spare capacity from silence |

**Report exceptions first.** Keep a short ring of local aggregate counters, with no packet contents. Send a coalesced state transition for a degraded or recovered link. Suppress repeats until material change. During a partition retain the current condition and time since onset. On reconnection send a summary with a gap flag. Avoid replaying a backlog of alerts. Source-side counts matter because an overloaded receiver cannot count packets it never heard.

For optional continuous monitoring, keep the [existing service report](../../tools/loracell_tower_reports.py) intact. A separate proposed 48-byte resource report could reuse the 20-byte header and hold two 14-byte rows. Each row has a plan-local resource index, flags and six 16-bit counters for usable turns, occupied turns, queued demand, attempts, confirmations and peak queue age. Use a fixed interval per report type and explicit units. Request this only for an exception or rotate through resources slowly. Detailed RF counters stay local until requested. This is a sizing proposal. Four 48-byte objects already fill a maximum parcel, so additional evidence must be metered.

In the existing [24-site final-hop model](telemetry.csv), batching four 48-byte site records over busy link 0→1 gave the following results. Each interval was evaluated separately over 16 two-hour trials. This is a concentrated hop of the reporting path, excluding gathering, config changes and stream competition.

| Cohort interval | Reports received / offered | Coverage | Mean transmitted seconds per hour |
|---|---:|---:|---:|
| Every minute | 8,612 / 46,080 | 18.7% | 22.54 |
| Every five minutes | 6,680 / 9,216 | 72.5% | 17.50 |
| Every fifteen minutes | 2,912 / 3,072 | 94.8% | 7.63 |

More than 5% were missing even at fifteen minutes. Stagger sites by deterministic offsets where collection permits. Let the controller request a missing aggregate within retention. Mark a site with poor reporting as uncertain.

**Change policy for review.** Keep healthy, lightly loaded sites on their current plan. Require sustained pressure across multiple complete intervals and a meaningful projected improvement under both ordinary and outage replay. Compare expected 10-second delivery, eventual confirmations, critical sensors, group reach, capacity displaced and remaining guard margin. Change at most once per hour per affected site. Stage both ends, drain existing grants including their holdover beat, activate together and verify a canary before expanding. Immediate protective failover remains local. Recommend infrastructure only when safer schedule or path changes cannot meet the objective. Show the incremental benefit per added radio and the evidence gaps.

## What the operator sees

Select a link on the local tool or in the optional [digital twin](digital-twin.md). Show the last authenticated observation, which end measured it and its age. A blank direction means unknown. For the recent bench losses, the useful distinction is “the client heard my downlink and sent its receipt, but the tower never decoded the return.” RSSI alone cannot answer that question.

| Action | Client or tower behavior | Service cost |
|---|---|---|
| Inspect | Read the serving tower's local counters and recent samples | No new RF when already available locally |
| Snapshot | Request one client observation, then stop | One request and one response if both need their own frames |
| Watch | Request six 10-second reports over one minute. An explicit stop ends it early | One lease, no polling per sample. Drop obsolete samples |
| Trace | Request recent exceptions from a short local buffer | Bounded data transfer in spare turns. No continuous log streaming |
| Apply config | Stage one signed image at one node, verify and report installed generation | Reliable transfer with status separate from the live stream |

**Recommendation.** Start with Inspect and Snapshot. Add Watch for bench and field troubleshooting with explicit local enablement. Leave client reporting off at startup. Use the same records on tower Wi-Fi and LoRa. Prefer the local IP path when available. One tower member represents the site, distributes commands over Wi-Fi and sends one summary back. Multiple viewers share one subscription. A remote viewer consumes backhaul. Do not make each client, cell radio or operator send a periodic heartbeat.

## Three ways to get a command through

| Strategy | Benefit | Limitation |
|---|---|---|
| Spare turns only | No service turns displaced | A busy path can delay even a stop request for minutes |
| Fixed slot every beat | Predictable scheduling while the path is up | Capacity reserved on every link even when management is silent |
| **Borrow on demand** | Prefer unused bytes, then a free turn, then bounded displacement for a pending command | Requires a local budget and explicit accounting for deferred traffic |

The [16 controller traces](native.csv) contain 4,026 free turns out of 63,360 from site 0 to 1. Only 2,603 of 11,520 ten-second beats had any vacant turn in that direction. The 95th-percentile spacing between consecutive vacancies within a trace was 111.6 seconds. In direction 2 to 3, 10,345 beats had a vacancy and the corresponding spacing was 11.23 seconds. These are gaps between recorded opportunities, not command latency percentiles. Two links with the same radio can behave very differently.

**Proposed scheduler.** Keep commands, current samples and bulk transfers distinct inside the existing priority queues. Use the same next hop and protected link feedback as ordinary traffic. A management class grants no forwarding authority across a peer boundary.

1. Merge a pending record into a compatible authenticated frame when the destination, trust scope, MTU, remaining dwell and guard allow. Charge the actual increase in LoRa symbols. Never overwrite a receipt, scheduling state, tag or user payload.
2. Offer a free turn next. If still waiting, let **one small command or its status** borrow a turn from deferrable traffic at the next eligible beat. Reschedule and count the displaced work. Keep timing, alarms, receipts and recovery ahead of management. No borrowing for streams or image fragments.
3. For a first trial, limit that expedited service to one record per radio per beat and 1 second of borrowed RF time per rolling five minutes across all destinations. Also cap all management traffic using the radio's existing airtime, dwell and queue limits. Suppress fresh watches under pressure. Reply busy with a retry time when feasible. Do not queue an unbounded backlog.
4. Aim to send the first command within one eligible beat per hop. Report actual time to acceptance separately from time to the first observation and verified completion. A standby client may listen only every 30 seconds. Dormant sensors wait until their next permitted contact. An outage has no latency guarantee.

## Use the existing sensor path

Start with a **16-byte link reading**. Reuse the [sensor envelope](../../tools/test_qk_envelope.mjs), admission context and assigned slot. An authenticated request names a target, operation, request ID, start beat, cadence and short expiry. Bind the reply to the current authenticated session, target and request. Short references below work only inside that context.

| Bytes | Proposed reading |
|---|---|
| 0–3 | Version and type, short request reference, sample beat modulo 256, flags for lock, holdover, missing data and saturation |
| 4–7 | Last valid receive position, packed SF and channel index, RSSI in negative half dBm, signed SNR in quarter dB |
| 8–11 | Downlink opportunities expected, valid packets, CRC errors, receives without a valid completion |
| 12–15 | Uplink sends, receipts expected, valid receipts and missed timing carriers |

Use a finalized observation interval. Exclude sleep and intentional muting from expected receives. Separate unknown or stale radio measurements from successful receptions. Saturate counters and flag overflow. At the tower, join tower-side RSSI, SNR, transmitted packets and observed returns by scheduled position. A count cannot identify a particular packet. For an ambiguous loss, a follow-up trace can return the valid-downlink and receipt-sent bitmaps for the previous beat, using the known calendar instead of sending per-packet IDs. Four one-beat records need just 32 bytes for two 32-bit maps per beat, plus their context. A lost status packet must display as missing.

**Optional timing extension.** For a longer test without client USB, explore one additional 16-byte reading after the measured beat. Select five known positions spanning at least seven seconds. The current fixed calendar permits positions 4, 6, 13, 19 and 29. Budget four bytes for type, request reference, beat and validity, two for the client's transmit timer span relative to the nominal span, and ten for five signed receive-minus-transmit intervals relative to the scheduled gaps and peer airtimes. At 16 MHz a signed 16-bit residual covers roughly ±2.048 ms. Reject overflow, missing pairs, invalid hardware triggers or a changed schedule. Do not silently clamp. The tower retains its corresponding local captures. Validate compressed results against the full [diagnostic](../two-node-test.md#ten-second-timing-check-without-client-pps) and withheld PPS before trusting them. Five samples cannot certify unsampled transmissions.

## Price the whole path

A dedicated 16-byte sensor reading plus 8 bytes of header and a 16-byte authentication tag is **40 bytes** in the direct envelope fixture. A nested envelope is 64 bytes. Neither fits inside a 16-byte bench receipt. The [airtime model](../../tools/qk_cell.py) uses BW500, CR 4/6, a 12-symbol preamble, explicit header and CRC.

| Access SF | One direct report | Six direct reports | Six nested reports |
|---|---:|---:|---:|
| 5 | 8.208 ms | 49.248 ms | 72.288 ms |
| 7 | 24.640 ms | 147.840 ms | 212.352 ms |
| 9 | 86.272 ms | 517.632 ms | 701.952 ms |
| 10 | 160.256 ms | 961.536 ms | 1,256.448 ms |

These totals exclude requests, relay hops, retries, timing extensions and guard time. Add 30 ms of scheduled guard per separate turn when required. A report can replace test filler in a bench packet at unchanged length. A live service packet may have no spare space.

For the [existing SF9 backhaul estimate](../../tools/loracell_interregion.py), one 48-byte object with its 24-byte parcel wrapper costs 129.280 ms. Four together cost 325.888 ms instead of 517.120 ms separately. Batching saves 37% of that RF time when they are ready together. Do not wait to fill a batch for urgent commands. At a shared bottleneck, 24 reports every ten seconds would consume 1.955 seconds per beat **even when packed four to a parcel**, before acknowledgments and forwarding. In managed operation reuse the [48-byte site summary](../../tools/loracell_tower_reports.py) every 15 minutes instead, with event-driven detail only on the selected path. This budget assumes the object fits its existing protection envelope. Reprice any extra target authentication or routing fields.

## Keep changes recoverable

Use read-only operator permissions for diagnostics and a separate change authority for configuration. Authenticate management end to end under the [network trust model](../loracell-security.md). No remote shell, arbitrary memory reads, raw GNSS, secret export or broadcast write. Reject wrong network, stale epoch, expired lease and replay. Duplicates return the same command status without extending a watch. Clear subscriptions on reboot, roam, authority loss or plan change. An operator stop is useful, expiry is mandatory.

Reuse the [digital twin and signed binary](digital-twin.md#proposed-management-contract). Compare generation and digest before sending anything. One record can report current generation, wanted generation and transfer progress. Keep a bounded missing-fragment bitmap. A lost acknowledgment should cause a status query before repeating a full image. Treat hop custody, target acceptance, verified staging and installed-state evidence as different events. Stage the inactive bank, read it back, coordinate both ends before a PPS activation, preserve recovery and require a fresh authenticated installed-state response. Keep the original signed format for v1. Of 127 examples, 125 already fit one forward parcel.

The [existing push replay](push.csv) put a 122-byte signed update at 34.1 seconds median and 224.1 seconds worst on the busy single hop. It used 0.40 RF seconds on average. Its median over two hops was 104.1 seconds. Those results exclude competing management flows. On a partition, stop streaming, retain only bounded durable change state and reconcile after recovery.

## Decisions to test before adoption

Compare spare-only, borrowing and fixed turns on the same controller traces. Include one, four and 24 concurrent watches, a config change, a failed link and a sleeping client. Measure time to acceptance, age of the newest sample, installed generation, command retries, missed alarms, DM receipts, group reach, displaced traffic and radio queue high-water marks. Compare the client summary and exception bitmaps against the full USB captures including the eleven known losses. Keep the longer-range timing extension experimental until blind replay rules out false passes.

© 2026 Jonathan Yantis. Text MIT.
