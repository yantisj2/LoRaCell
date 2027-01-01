# Keeping a busy cell usable

**Five-second simulator default.** Defer new roaming demand first. Then
shed outside traffic and regional traffic before limiting conversations
inside the cell. Keep authorized alerts eligible at every stage. Make the
decision where airtime or queue space is scarce, even with no central
controller. At a municipal border, [backup routing](qos-peering.md) requires explicit enablement.

[Operator datasheet](../../DATASHEET.md) · [Access tests](method.md#client-access-under-pressure) · [Mobile tests](highway.md) · [HTV4 replay](firmware-replay.md)

## What changes under congestion

[Paired load tests](qos-stress.csv) cover 48 matched cases in each arm.
Each rate pools 12 runs on a ring, a star and a line. Confirmation counts
every planned DM including blocked replies. Regional alarm branches
require explicit permission. The reference uses the same queue limit.

| DMs/h | Reference receipts | Default receipts | Group reach | Samples collected | Alarm copies by 180 s |
|---:|---:|---:|---:|---:|---:|
| 656 | 99.847% | 99.847% | 99.872% | 98.834% | 100% |
| 8,439 | 96.612% | 99.199% | 99.735% | 98.430% | 100% |
| 11,201 | 88.554% | 97.606% | 99.030% | 97.927% | 100% |
| 16,796 | 73.127% | 84.788% | 96.798% | 94.339% | 99.957% |

The [access scheduler](../../tools/loracell_qos.py) paces nonlocal starts
under pressure. Native regional traffic gets one in five contested
ordinary turns. Empty turns are available to either side. First attempts
can displace ordinary repeats. At the highest load ordinary sample collection
fell from 96.976% to 94.339%. Two missing alarms kept two runs below
target even though the aggregate cleared 99.9%.

[Visitors](qos-visitors.csv) · [Gateway policy](qos-interop.md) · [Migration loads](compatibility.md) · [Sensor cache](sensor-cache.md)

## Cell policy and comparison controls

- The [priority model](../../tools/loracell_priority.py) protects sensor
  alarms and priority DMs from two designated users per cell. Priority DM
  receipts inherit urgency. [Idle repair](../../tools/loracell_balanced.py)
  repeats selected parcels in unused turns.
- The [compiled regional queue](../../tools/loracell_r2/regional.c)
  expedites up to eight records, one per new parcel. Routine sensors stop
  at 184. The QoS path holds eight entries for protected work. Due
  retries and full custody windows can delay new parcels. The [municipal
  replay](firmware-replay.md) missed 215 of 16,848 receipts at a peak
  queue depth of 34. Fullness alone would miss this problem.
- The [visitor cap](../../tools/loracell_highway.py) counts bindings and
  pending offers. The [public hint](../../tools/loracell_capacity_ads.py)
  guides selection only. In eight [convoy runs](capacity-ads.csv)
  (`platoon`, `guard`, 10 s IDs), raising the cap from 16 to 24 removed
  2,671 refusals but increased colliding requests from 9,238 to 13,420.
  Visitor receipts fell from 4,568 to 4,494 of 4,608. Requests cover
  four hours per run, DMs the middle two.
- The separate [opener experiment](../../tools/loracell_access_gate.py)
  meters new conversations at the source. Many clients can act on one
  grant bit. It treats all destinations alike and misses inbound load.

The [scope replay](qos-baseline.csv) shows the cost of leaving the gate
on. Each policy covers the same 12 mixed runs across ring, star and line,
four seeds and two scored hours per run. The [driver](../../tools/loracell_qos_baseline.py)
checks every mixed [gate row](gates.csv). Only the scorer knows both
attachments. Regional here means cross-cell within one simulated region.

| Scope and gate | Planned DMs | Admitted | Delivered ≤10 s | Receipt by close |
|---|---:|---:|---:|---:|
| Same cell, open | 101,268 | 101,268 | 74,972 | 100,851 |
| Same cell, 20 s refill | 101,268 | 71,028 | 53,988 | 70,928 |
| Regional, open | 66,060 | 66,060 | 11,257 | 65,841 |
| Regional, 20 s refill | 66,060 | 46,278 | 9,926 | 46,233 |

Uniform gating cost 20,984 timely local deliveries. In
[eight saturated short-range trials](../../DATASHEET.md#client-access-under-pressure)
it raised timely deliveries from 3,440 to 22,491 of 77,388 planned DMs,
while final receipts fell from 40,330 to 34,578. These tests measure
a fixed gate. They do not establish the gain from selective shedding.

## Policy design and remaining controls

Apply [peering and permissions](../loracell-core/configuration.md#peering)
first. Congestion can only narrow them. Classify by verified serving
bindings and route. **Local** stays inside one cell. **Regional** crosses
cells within the network, even at one site. **Outside** crosses a network
border or transits the network. A short address gives no location. With
stale bindings, withhold local preference. Determine visitor status
separately from authenticated home and serving networks.

| State | Action at the affected resource, cumulative while pressure rises |
|---|---|
| Open | Serve authorized demand. Lend spare airtime. Keep the visitor seat cap. |
| Guard | Defer new visitor admissions, elective moves and new guest conversations first. Finish accepted handoffs. Preserve a working attachment and permit a bounded recovery attempt after link loss, subject to the cap and full authorization. |
| Protect local | Refuse outside starts, then regional best effort, then native regional starts. Suppress optional remote repeats and prune congested multicast branches before dropping new originals. Keep the local audience. |
| Limit local | If local demand alone still exceeds service, meter new local starts too. Test six credits, one refill per 20 s with debt carried forward. Keep one pending opener per client for at most 30 s, then report busy without automatic resubmission. |

A convoy can trigger Guard without closing resident access. A busy feeder
should restrict only its own direction. Check inbound work at a hot
destination even if the source is quiet. Refuse before accepting custody.
Never discard accepted custody to make space or return a false ACK.
Remote refusals may still cost upstream airtime and retries.

**Completion order.** Preserve scheduled control, custody feedback and
authorized alarms and priority DMs with their receipts. Next serve
genuine endpoint receipts and bounded replies ahead of new starts.
Favor local over regional over outside within each tier. Bound remote completions to one per new
parcel or one in four contested access turns while local work waits.
Lend unused turns. Match to live exchange state and original expiry.
Unknown continuations count as starts. Cap outstanding work per sender,
rotate equal contenders and count expirations. Never grant a fresh
lifetime on movement. Defer routine sensor batches and coalesce only
replaceable readings or positions. Count overwritten samples. Use multicast
per branch. Avoid per-listener ACKs.

**Alert exception.** Require verified origin, authorized service, destination
scope, expiry and duplicate checks. Meter per origin and per link, including
copies. Reserve eight of the 192 records for protected work by capping
ordinary occupancy at 184. Limit copies before originals. Count rejected
and late alerts separately. The municipal experiment requires an explicit agreement for each
alarm destination and its return path.
A client urgency bit or gateway label alone earns no exception.

## MeshCore and Meshtastic

Treat each enabled interop connection as **regional best effort**, even
when its gateway sits at the local tower. Shed it after outside traffic
and before ordinary native regional traffic. A path crossing a network
border also takes the stricter outside limit. Leave independent legacy
radio traffic operating locally.

The [application gateway](../../tools/loracell_gateway.py) models pinned
contacts, mapped groups and a separately authorized local pair of
adapters. [Configuration](../loracell-core/configuration.md#gateways) binds
each radio to one protocol and channel. A separate [same-protocol tunnel](../loracell-migration.md#forwarding-contract)
allows 16 records per next hop, 30 s expiry, no tunnel retry and no proxy
receipts. Live interoperability remains unverified.

**Optional operator service maps.** Without a map, use spare airtime
only on permitted paths. Managed networks could match gateway identity,
epoch, protocol, channel, direction and approved contact or group. Set
a ceiling, burst and share within best effort. For example, split spare
airtime 2:1 between MeshCore DMs and a Meshtastic group import. Lend
unused shares. Charge copies, returns and retries. Serve genuine returns
first within best effort. A gateway notice never proves native delivery.

Use [edge conditioning](https://www.rfc-editor.org/rfc/rfc2475.html#section-2.3)
and, where an authorized tunnel label already identifies a service,
[infer the class from that label](https://www.rfc-editor.org/rfc/rfc3270.html#section-1.3).
Otherwise enforce at the gateway and treat indistinguishable transit as
one aggregate. Test a bounded local map with no new header. Reject
ambiguous updates and stop expired mappings. Never trust legacy priority
marks. A map cannot open routes, elevate alerts or authorize re-export.

## Admission and proposed client controls

Keep the two 5 s service opportunities under **one 10 s QK authorization**.
At each frame boundary examine each access cell and outbound link
separately. The simulator measures queue age and utilization. The seat thresholds and additional client grant bits below remain proposals.

1. Enter Guard at five-sixths visitor occupancy or after two frames
   with useful slots at least 85% occupied and eligible work still
   waiting. Exclude idle repeats from demand. Count failed contested
   request slots separately. Repeated undecodable requests may indicate
   RF loss. Apply a seat-only trigger just to visitor admission.
2. Enter Protect local if the oldest ready ordinary job waits 20 s
   during sustained saturation. Jump there on ordinary queue refusal
   or exhausted airtime headroom. Enter Limit local only if the local
   queue still ages past 30 s after remote shedding. Always enforce
   hard slot, guard, queue and rolling TX limits immediately.
3. Relax one stage after six clear frames below 70% utilization with
   oldest wait under 10 s and headroom restored. Clear the seat guard
   below two-thirds occupancy. Stagger reentry with randomized backoff.
   Do not penalize the current attachment for a public load hint.

Tower enforcement alone saves no first uplink. Separately test two
authenticated grant bits for open, defer guest starts, protect local and
pause ordinary starts when local credits run out. The tower checks actual
scope and enforces limits for older clients too. Verify format, missed
grants, listening cost and airtime before assuming the bits fit. Keep
public B3 advisory.

For [HTV4](../loracell-pools.md), target 32 bytes of counters and timers
per resource plus at most one classification byte per queue slot
(224 bytes per directed queue, 1,792 for eight). Reuse existing expiry
and binding records. Test a bounded scan over the same 192 slots to
prevent head-of-line blocking. Measure worst-case packing time, RAM and
stack before accepting that budget. Account separately for operator
maps and origin meters. No per-flow queue allocation.

## Prior art and acceptance tests

Borrow category-based access checks and randomized deferral from
[3GPP TS 38.331 §5.3.14](https://www.etsi.org/deliver/etsi_ts/138300_138399/138331/16.04.01_60/ts_138331v160401p.pdf#page=126).
Separate admission and retention from forwarding as in
[TS 23.501 §§5.7.2–3](https://www.etsi.org/deliver/etsi_ts/123500_123599/123501/16.20.00_60/ts_123501v162000p.pdf#page=141).
Use [drop precedence](https://www.rfc-editor.org/rfc/rfc2597.html#section-2),
[bounded expedited service](https://www.rfc-editor.org/rfc/rfc3246.html#section-2.10)
and [early congestion response](https://www.rfc-editor.org/rfc/rfc7567.html).
The locality order and thresholds are LoRaCell design choices.

Replay open, fixed-gate and staged arms with matched seeds, traces and
calendars. Include quiet cells, a convoy, a single hot destination,
asymmetric feeder loss, peer floods, alarm bursts, mixed groups and
sensors, isolation and recovery. Test stale hints, spoofed priority,
full queues, adapter floods, map expiry, duplicate paths and repeated
transitions. Compare Python and host C decisions.

Require more timely local deliveries under overload without losing local
confirmations or authorized alerts against matched controls. Report
quiet-load regressions and worst seeds. Split residents and visitors by
route. Count all six planned turns including blocked replies, busy starts,
delivery by 10 s, sender receipts by 60 s and close per admitted **and**
offered turn, alarms by 180 s, listener reach, sensor freshness, handoff
interruptions, legacy proofs, airtime, starvation and recovery time. A tower ACK never
counts as an endpoint receipt.

© 2026 Jonathan Yantis. Documentation MIT. Original simulation data CC BY 4.0.
