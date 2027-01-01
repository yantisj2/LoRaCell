# Alert handoffs between regions

**Optional municipal backup.** An authorized alarm must reach both dispatch
desks. Each desk returns a separate application receipt. Within 180 s
the origin received **18,430 of 18,432 receipts (99.989%)**. That covers
9,215 of 9,216 alarms at both desks. **23 of 24** runs met 99.9%.
A missed uplink in the sensor-heavy run with seed 61330 prevented the
two copies from entering the network. All other copies arrived.
By 60 s, 16,093 copies had arrived and 14,084 receipts had returned.

The [SF10 and neighboring tower experiment](municipal-rescue.md) traces the
missing alarm, compares five workload sets and measures the cost to routine traffic.

| Same 15-minute cut, same sources | Delivered ≤180 s | Confirmed ≤180 s | Delivered during cut¹ | Runs ≥99.9% |
|---|---:|---:|---:|---:|
| FIFO with alternate path | 9,414 | 9,027 | 1,148 | 6/24 |
| Tiered, primary path only | 16,198 | 16,186 | 108 | 0/24 |
| Tiered with alternate path | 18,430 | 18,430 | 2,304 | 23/24 |

¹ Copies created while A–B was down that reached the desk by expiry,
including arrivals after restoration. Each row has 18,432 planned
copies, of which 2,304 were created during cuts. The last column
uses delivery. Only the last row also returned every successful
delivery's receipt by the deadline.

Each mix uses eight seeds. All arms replay identical native arrivals,
permissions, outage and per-turn RF loss draws. The FIFO control keeps
the backup and removes the priority order and reserved space together.
The primary-only control keeps all queue rules. The queue and detour
change which traffic occupies a turn. A packet cannot claim success
on enqueue. The four-seed design comparisons below remain separate.

[Backup trials](engineering/backup.csv) · [Shared and FIFO controls](engineering/controls.csv) · [Reproduce](method.md#engineering-runs) · [Operator tiers](../../DATASHEET.md#municipal-service-tiers)

[Trial counts](qos-peering.csv) · [Driver](../../tools/loracell_qos_peering.py) · [Cell policy](qos.md) · [Addressing and permissions](../loracell-interregion.md)

## Enabling backup

The municipal profile starts with a primary route. Enable `--backup` to
protect approved alerts, dispatch DMs and their receipts. An unavailable
or unauthorized return leg disables the detour. Ordinary service stays
on its primary route unless `--share-spare` is also enabled. A failure
never changes a destination ACL. Other profiles keep their normal
queues and schedules.

| Configuration | Alert receipts | Urgent receipts | Routine DM receipts | Detour TX s/h | Total peer TX s/h |
|---|---:|---:|---:|---:|---:|
| Default, primary only | 16,186 | 7,954 | 33,102 | 0 | 629.1 |
| Backup for priority | 18,430 | 9,147 | 33,041 | 30.3 | 668.4 |
| Also share spare turns | 18,430 | 9,153 | 37,616 | 104.2 | 768.8 |

Each row offers 18,432 alert copies, 9,216 urgent DMs and 70,080 routine
DMs. TX sums data and acceptance feedback over the peering radios per
scored hour across 24 runs. Forwarding during recovery can also increase
traffic on primary legs. The extra A–D and D–B links require four
600 ms turns per 5 s across both directions, including time held open
for reception. Idle turns cause no transmissions. The simulation keeps
primary turns at their original offsets in every case. It assigns no
benefit for reclaiming the unused calendar when backup is off.

Keep **one 192-entry pool** per modeled peer radio. Admission thresholds
of 136 for routine, 160 for urgent and 192 for alerts preserve accepted
work. Reaching 192 rejects new work. No separate backup queue or packet
clone is needed. The [host controller](../../tools/loracell_r2/controller.h)
uses 18,456 bytes for a queue of this depth. Its native queues are per
directed link. The shared peer admission rules run in Python. Confirm
that mapping and duplicate history on target before budgeting firmware.

Reducing the alert reserve from 32 to 24 lost eight more copies and
two runs fell below target. Keeping 32 alerts but cutting urgent space
from 24 to 16 lowered urgent confirmations from 9,147 to 8,588.
The operational profile suppresses sends on a declared-down primary
until recovery. The earlier `no_backup` control in `controls.csv`
continued attempts, giving it a different result near restoration.

```sh
python3.11 -B tools/simulate.py municipal backup.csv --compare-backup --workers 4 --seeds 61305 61319 61330 61342 61343 61353 61356 61359
cmp backup.csv docs/capacity/engineering/backup.csv
```

## Which work reaches the border?

One 24-site ring in region A runs the five-second schedule under ten-second
authorization. Each site has one radio, with a second at each of four
hubs. The [native model](../../tools/loracell_windows.py) uses the idle
repair policy and [bounded queues](../../tools/loracell_qos.py). All four
hubs may receive alarm copies. Only hub 0 may export. It waits for real
home collection and, when needed, an actual branch to hub 0. Ordinary
samples must land in hub 0's own district. All 24 sites generate one alarm
and one priority DM each during eight three-second incidents per hour.

| Mix | Native DMs/h¹ | Native samples/h | Samples offered across border/h | Community DMs/h | Bulletins/h |
|---|---:|---:|---:|---:|---:|
| Balanced | 2,747 | 8,320 | 2,080 | 540 | 60 |
| Sensors | 656 | 24,960 | 6,240 | 240 | 36 |
| Chat | 8,439 | 8,320 | 2,080 | 3,600 | 240 |

¹ Average planned ordinary turns across four seeds, rounded. Every mix
retains native groups, alarms, priority DMs and all routine services.
The sensors mix adds 832 reporting clients to the normal 416.

Each alarm has two authorized recipients, a municipal desk at B and another
at C via B. At A a separate dispatch application offers 192 urgent DMs/h
at the incident times, independently of alarm reception. These and
community kiosk DMs split evenly between B and C. Bulletins and selected
samples go only to C. The desks and kiosks are at the peering sites.
Only the destination application can generate a proof after decoding a
DM or alarm. It must return by radio to A. No proof is implied back at
a sensor. Native handset receipts, group listeners and sampling outcomes
stay separate in the `native_` columns.

## Provisioning the peering point

The study adds one dedicated SF9 radio at each of A (5/34), B (8/17),
C (9/17) and D (10/34). Every five seconds each direction gets a 600 ms
turn, in the order A→B, A→D, D→B, B→C and then the reverse sequence.
The cut removes A–B in both directions 30 minutes into scoring for 15
minutes. The backup switches to A→D→B and back 30 s after each change.
Static agreements authorize these paths in both directions. Control,
unknown services and re-export to any other recipient are excluded.

A full parcel carries four 48-byte objects or eight 24-byte samples within
216 bytes including its envelope. The model charges SF9 airtime, two 30 ms guards
and a separate 24-byte acceptance bitmap after decode. Data and feedback
each have independent 3% erasure per scheduled turn, matched across arms.
A lost bitmap leaves the sender responsible for a retry. Duplicate suppression
preserves the first arrival. Expiry stays fixed at 180 s from original
creation through every hop and proof. No late work earns credit.

Each peer shares 192 queue slots across neighbors. FIFO admits any
class to capacity. The eight-slot policy stops ordinary work at 184.
Larger reserves leave 24 more slots for urgent DMs under the alert
reserve. For example, 32 alert slots stop ordinary work at 136 and urgent
DMs at 160. Existing custody stays intact. Priority order is alerts,
urgent DMs, resident proofs, resident starts, then bulletins and samples.
Alert and urgent proofs inherit priority.

## What the reserve and backup buy

Each row has 9,216 planned alert deliveries. These controls keep the
same bounded native source policy (`shed_repeats=0`). Only the last
three rows have a link failure. All three use 32 alert slots plus 24
for priority DMs. The 48-slot case is `burst` in the CSV.

| Peer policy | Delivered by 180 s | Proof back by 180 s | Runs ≥99.9% |
|---|---:|---:|---:|
| FIFO | 4,790 | 4,572 | 2/12 |
| Eight shared critical slots | 8,076 | 8,076 | 4/12 |
| 24 alert + 24 urgent | 9,211 | 9,211 | 10/12 |
| 32 alert + 24 urgent | 9,214 | 9,214 | 11/12 |
| 48 alert + 24 urgent | 9,214 | 9,214 | 11/12 |
| Cut without alternate | 8,218 | 8,199 | 0/12 |
| Cut with backup | 9,214 | 9,214 | 11/12 |
| Backup with shared best effort | 9,214 | 9,214 | 11/12 |

Of 1,152 copies created during the cut, 176 made the deadline without
an alternate and all 1,152 made it with the backup. Under `backup`, B
accepted 4,076 of 4,608 handoffs toward C by 60 s and 4,607 by expiry.
The same 4,607 alarms reached both destinations. By 60 s, 8,023 copies
arrived and 6,985 proofs returned. The slowest run's delivery p95 was
73.0 s. The largest peer queue held 190 of 192 records.

| Backup mix | Alert arrivals | Urgent proofs | Community proofs | Bulletins at C | Samples at C |
|---|---:|---:|---:|---:|---:|
| Balanced | 3,072/3,072 | 1,528/1,536 | 4,312/4,320 | 480/480 | 13,397/16,640 |
| Sensors | 3,070/3,072 | 1,513/1,536 | 1,697/1,920 | 253/288 | 29,887/49,920 |
| Chat | 3,072/3,072 | 1,500/1,536 | 15,166/28,800 | 0/1,920 | 0/16,640 |

**Strict priority starved routine traffic under chat overload.**
The `share` arm serves community starts, bulletins and samples in arrival
order after proofs and critical work. In chat it delivered 897 bulletins
and 3,909 samples, with 12,885 community proofs and 1,513 urgent proofs.
Alert results were unchanged. The comparison covers four seeds per mix.

**Source coverage still matters.** Seed 61330's missed alarm had an
estimated margin of −18.39 dB and zero rescue attempts. In a separate
`placed` sensitivity the [priority roster](../../tools/loracell_priority.py)
reassigned 8–14 of 48 critical roles per seed to clients with estimated
margins of at least 6 dB. With backup the new population delivered and
confirmed 3,072/3,072 copies in four sensor-heavy trials. This changes
who can send critical traffic. A detour cannot recover an unheard alarm.

**Current native policy.** The final 12 rows repeat `share` with
`shed_repeats=1`. A first downlink can displace an ordinary repeat
under pressure. The protected route again delivered and confirmed
9,214/9,216 alert copies. In chat, native confirmations rose from
65,209 to 66,995 of 67,512 planned turns. Peer arrivals changed too.
Urgent proofs fell from 1,513 to 1,508 of 1,536 and community proofs
from 12,885 to 12,871 of 28,800. Bulletins reached 900 of 1,920 and
samples 3,914 of 16,640. Balanced and sensor-heavy counts were unchanged.

## Reproduce and interpret

Run with Python 3.11 from the repository root. The driver runs each native
control once and replays its arrivals across all eight arms. It then
runs the current policy separately for the three original mixes. The
four seeds are 61305, 61319, 61330 and 61342. Each trial includes one
hour of warm-up, two scored hours and one hour of drain.

```sh
mkdir -p artifacts/local
trial=$(mktemp -d artifacts/local/peer.XXXXXXXX)
python3.11 -B tools/loracell_qos_peering.py "$trial/runs.csv" --source both --workers 7
cmp "$trial/runs.csv" docs/capacity/qos-peering.csv
python3.11 -B tools/test_loracell_qos_peering.py
```

Count `_n` from creation, `_ready` when available at A before expiry,
`_refused` at A's full admission threshold, `_180` at destination and
`_proof180` back at A. The cutoff includes admission, retries and all
intermediate waits. Remaining failures after refusal include expiration.
`handoff_180` measures B accepting custody toward C. `both_180` counts
sources reaching both destinations. `alert_p95_ms` covers successful
deliveries only. Radio counters cover the scoring window, while queue
and peer TX peaks cover all four hours.

This experiment assumes dedicated spectrum, common time, preauthorized
service rosters, established routes and reliable local connections at
each desk. It excludes setup airtime, lost grants on the peer links,
shared interference, resend limits other than expiry and memory costs
for duplicate history. It exercises one source region and three peer
sites. The return path carries responses. Traffic ends at each destination desk or kiosk,
so incoming work uses no access downlinks. Wire compatibility,
controller limits and hardware performance remain untested.

© 2026 Jonathan Yantis. Documentation and code MIT. Original CSV data CC BY 4.0.
