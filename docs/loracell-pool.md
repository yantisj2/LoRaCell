# Sharing one SR cell across access radios

Earlier simulation · [Current LoRaCell 2G (TDMA) planning figures](../DATASHEET.md)

Offline LoRaCell 2G experiment by Jonathan Yantis. This extends the
[three-opportunity calendar](loracell-cadence.md) in a separate model.
The frozen v1 comparison and firmware are unchanged.

**Use four access radios and one LoRa backhaul radio per busy venue when
demand approaches 9,600 DMs/h across two venues.** With 96 clients in each
venue, sharing four access radios raised ten-second local delivery from
85.48% to 92.61%. Every one of the 16 paired runs improved, by 4.50 to
9.63 percentage points. The shared schedule returned 305,221 of 306,594
endpoint receipts. Inter-venue delivery in ten seconds reached 63.84%.

At half that traffic the four shared radios delivered **90.34% of all DMs
in ten seconds**. Two shared radios per site sustained the receipt target
at that load, with 74.60% reaching the destination in ten seconds.

[Scenario totals](loracell-pool.csv) · [Individual trials](loracell-pool-seeds.csv)
· [Simulator](../tools/loracell_pool.py) · [Report generator](../tools/loracell_pool_report.py)

## What an operator gets for each radio

The same 96-client venue size is used throughout these two tables. Each
venue also has one backhaul radio with six scheduled two-way exchanges per
ten seconds. A four-access-radio site therefore has five boards. The load
is the target across both venues, excluding urgent DMs, group traffic,
sensor readings, retries and receipts, which also consume airtime.
Ten seconds refers to delivery to the recipient. Confirmation requires
the sender to receive the recipient's proof within the conversation deadline.

| Target DMs/h | Access per venue | Local ≤10 s | Between venues ≤10 s | All ≤10 s | Confirmed | Trials above 99% |
|---:|---|---:|---:|---:|---:|---:|
| 2,400 | 1 | 43.73% | 31.50% | 40.10% | 99.53% | 7/8 |
| 4,800 | 1 | 33.32% | 22.65% | 30.13% | 87.05% | 0/8 |
| 4,800 | 2 independent | 78.06% | 61.89% | 73.22% | 99.63% | 16/16 |
| 4,800 | 2 shared | 79.77% | 62.48% | 74.60% | 99.66% | 16/16 |
| 4,800 | 4 independent | 93.08% | 79.53% | 89.03% | 99.79% | 16/16 |
| 4,800 | 4 shared | 94.36% | 80.91% | 90.34% | 99.76% | 16/16 |
| 9,600 | 1 | 0.00% | 0.00% | 0.00% | 64.49% | 0/8 |
| 9,600 | 2 independent | 48.29% | 29.16% | 42.55% | 83.72% | 0/8 |
| 9,600 | 2 shared | 66.18% | 42.53% | 59.08% | 87.41% | 0/8 |
| 9,600 | 4 independent | 85.48% | 58.39% | 77.34% | 99.51% | 16/16 |
| 9,600 | 4 shared | 92.61% | 63.84% | 83.96% | 99.55% | 16/16 |

The single-radio case has only one possible access calendar at a time.
At 9,600 DMs/h it entered the scoring period with persistent queues and
no scored DM met ten seconds. Admission throttles and a hardware queue
cap could change which messages are dropped. This is an overload example.

### One access board fails at the busy site

The board serving the busiest quarter of venue A goes dark for 15 minutes,
starting 30 minutes into the two-hour scoring interval. The controller,
Wi-Fi, PPS and backhaul keep working. Each row covers the entire scored
workload including the outage and recovery. The last column isolates
conversation openers submitted **during the outage** with at least one
endpoint in the failed calendar. Independent cells retain their assignments
and wait for repair. There is no emergency roam or spare radio.

| Target DMs/h | Access per venue | Local ≤10 s | Between venues ≤10 s | All ≤10 s | Confirmed | Trials above 99% | Affected openers ≤10 s |
|---:|---|---:|---:|---:|---:|---:|---:|
| 4,800 | 1 | 27.07% | 16.44% | 23.88% | 81.26% | 0/8 | 0.00% |
| 4,800 | 2 independent | 72.07% | 55.52% | 67.12% | 99.12% | 13/16 | 0.00% |
| 4,800 | 2 shared | 75.08% | 57.54% | 69.84% | 99.64% | 16/16 | 13.64% |
| 4,800 | 4 independent | 88.02% | 73.99% | 83.83% | 99.78% | 16/16 | 0.00% |
| 4,800 | 4 shared | 92.34% | 78.61% | 88.24% | 99.75% | 16/16 | 60.13% |
| 9,600 | 1 | 0.00% | 0.00% | 0.00% | 55.54% | 0/8 | 0.00% |
| 9,600 | 2 independent | 39.98% | 23.02% | 34.89% | 81.26% | 0/8 | 0.00% |
| 9,600 | 2 shared | 58.51% | 36.16% | 51.80% | 84.15% | 0/8 | 6.06% |
| 9,600 | 4 independent | 78.74% | 51.87% | 70.66% | 98.95% | 6/16 | 0.00% |
| 9,600 | 4 shared | 90.27% | 62.22% | 81.83% | 99.58% | 16/16 | 52.33% |

At 9,600 DMs/h the four-radio shared scheduler delivered 1,777 of 3,396
affected openers in ten seconds. Of all 20,376 planned DMs in those
conversations, **20,319 received proof** by deadline, versus 18,938 with
independent cells. These counts include replies that never started.
Across all conversations, the share with all six receipts rose from
95.94% to 99.19%. The worst shared run had 99.42% DM confirmation.

The result assumes that a surviving board can follow another group's
schedule. An independent deployment replicating schedules and custody
state could recover some of the same benefit. The study has no controller
failure, full-site power loss, re-registration storm or live transfer of a
radio's private state.

## Did chat displace sensors and groups?

At 9,600 DMs/h, 96 clients and four access radios per venue, each row
includes 122,880 ordinary readings and 512 alarm reports across 16 runs.
Each client generates 20 readings/h. Multicast needs no end-user receipt.
Regional chat reach uses intended listeners as the denominator. The
all-groups column includes regional, event and weather traffic.

| Layout | Regional ≤60 s | All groups eventual | Readings <180 s | Collected | Alarms <180 s |
|---|---:|---:|---:|---:|---:|
| Independent, healthy | 95.40% | 99.71% | 94.74% | 99.78% | 512/512 |
| Shared, healthy | 98.28% | 99.99% | 94.65% | 99.76% | 512/512 |
| Independent, outage | 90.39% | 99.45% | 93.16% | 99.12% | 503/512 |
| Shared, outage | 98.31% | 99.98% | 93.94% | 99.75% | 512/512 |

Healthy shared service was down 0.02 percentage points on collection and
0.09 points on freshness. At 4,800 DMs/h, healthy four-radio regional
reach within a minute also slipped from 99.26% to 99.11%. The evidence
supports a small tradeoff. These trials do not prove equivalence or
99.9% field reliability.

The main comparisons give both policies a sensor retry in an unassigned
primary position where space exists. A separate switch-off comparison
uses the original eight seeds. For four healthy shared radios, adding
this opportunity raised readings within three minutes from 85.31% to
94.59% and eventual collection from 99.57% to 99.74%. Local ten-second
DM delivery moved from 92.72% to 92.61%. Off-primary client TX rose
by about 0.45 seconds per radio-hour. The estimate excludes listening
energy. During the failure, timely readings rose from 84.13% to 93.97%.

## When sharing matters

* **Clustered clients.** One quarter of clients attracts 60% of endpoint
  draws. The hot quarter moves every 30 minutes. The failed board is the
  one serving that quarter at the cut. The other venue has a different
  hot quarter. The 60% skew is a stress assumption. The five-minute peak
  weighting comes from the [dynamic workload](../tools/loracell_dynamic.py).
* **Well-distributed clients.** Interleaving those users across independent
  cells shrank the healthy four-radio local improvement to **0.66 points**
  (92.94% to 93.60%). Overall ten-second delivery gained 0.35 points.
  Inter-venue delivery moved from 65.49% to 65.11%. With the outage,
  shared service still reached 58.39% of affected openers in ten seconds.
  This comparison uses the same eight seeds and baseline sensor schedule
  as the clustered control, which gained 7.45 local points.
* **Rotation alone.** During the failure with four clustered radios and
  baseline sensor opportunities, local ten-second delivery reached 78.81%
  independent, 81.48% with rotating calendar coverage only and 90.36%
  with rotation plus shared private downlinks. Overall DM confirmation was
  99.04%, 99.42% and 99.62% respectively.
* **Different numbers of clients at the same load.** With 48 clients per
  venue and two shared radios at 4,800 DMs/h, healthy confirmation averaged
  99.58% but cleared 99% in only 14/16 runs. The outage average was 99.54%
  with 14/16 passes and a 98.75% worst run. With 96 clients, both passed
  16/16 but first delivery was slower. Per-client load, placement, weak
  links and membership also change when repopulating a venue. A rate alone
  cannot determine a safe occupancy cap.

## How the simulator schedules one logical cell

1. The controller retains one client binding. The implementation uses
   existing SR calendar indexes as internal groups, with one grant page
   per group. A client keeps its group, alias, queue, link estimate and
   receipt history. The local Wi-Fi router still charges transfers between
   groups. No client sends directly to another client.
2. Each radio offers nine rounds of eight ranked uplinks and nine
   downlinks carrying at most two objects in a 10 s beat. With 24 clients
   on a radio each gets three uplink turns per beat. With 48 or 96 sharing
   those ranks, cycle two or four blocks through the same opportunities.
   The average falls to 1.5 or 0.75 turns per beat. Both models use five,
   six or seven selector bits as needed, an eight-byte piggyback gap
   request when available, repeated grants and one endpoint receipt per
   decoded DM. Fallback windows, alarm opportunities, 30 ms guard, 60 s
   full schedules and standby behavior follow the [calendar study](loracell-cadence.md).
3. Independent cells keep all nine downlinks on the original radio. Shared
   cells retain five home rounds for multicast, DMs and proofs. In the four
   interleaved private rounds each listener computes one carrier from its
   rank, group, beat, round and the live group mask. The controller
   redistributes ready private jobs to those carriers. A borrowed job
   must have been ready at least 12 ms before that downlink. Unsent jobs
   return to the original queue. This design uses predictable listening
   assignments and no per-message carrier negotiation. It preserves
   multicast copies per group and takes no credit for a shared broadcast.
4. Failures remove exactly 90 access-radio beats at one venue. The first
   two are silent for the affected group. A shared controller then rotates
   which group loses a beat, shifting phase every 18 beats to prevent
   repeated starvation of the same sensor row. Each surviving radio serves
   at most one calendar per beat. The calendar keeps its RF sequence.
   The extra mask costs one compact grant byte. Full maps assume it fits
   their existing 160-byte budget. A silent group cannot transmit or
   receive. Repair restores the original layout at the beat boundary.
5. The protected sensor option reserves one more compact grant byte
   and preassigns an unused ordinary sensor position two to eight beats
   after the original where possible. Only a client with a pending sample
   and a usable grant can transmit. The model does not remove a regular
   sensor appointment or open a chat slot in that position. Fewer empty
   positions are available with 96 users per radio.

## Scope and checks

Each of 528 runs has one warm-up hour, two scored hours of conversation
starts and one drain hour. The study covers 48 configurations and 1,056
scored region-hours. The same eight original traffic seeds run across
the full matrix. A further eight seeds repeat the protected 24-client
per radio cases and the two- and four-radio 96-client cases at 4,800 DMs/h.
They exposed the two 48-client misses. These repetitions are simulated
sensitivity checks. A 16/16 result does not establish a field guarantee.

The generator schedules six-turn conversations, 70% within the same venue.
Replies require prior decode. Recipient latency starts at each message's
submission. A proof must return within one hour of the opener. Unstarted
replies stay in denominators. Rates pool counts over seeds. Each pass
requires strictly over 99% using unrounded counts. At four radios and
96 clients the nominal 4,800 and 9,600 loads realized 4,804.69 and
9,581.06 DMs/h respectively. Eight-seed rows have different realized rates,
available as `offered_h`. For each policy pair the report verifies matching
opener times, endpoints and reply delays by digest, along with traffic,
sensor and listener counts. Trials at different radio counts use the
same demand construction with their own radio populations, placement
and membership draws. Fast-loss draws can diverge as schedules change.

The cold-start, missed grant, RF and retry approximations of the underlying
simulator remain. The model uses a 3 ms local Wi-Fi attempt, 0.1% loss
and up to three tries on the base site path. The additional 12 ms
cross-radio staging allowance is a fixed cutoff. It does not model an
extra Wi-Fi queue, a late controller or loss of the distributed schedule.
Group assignment and mask signaling are budget assumptions. A wire codec,
admission changes, credential transfer, energy consumption and actual HTV4
queue limits are outside the experiment. Very heavy overload can retain
more work than an embedded tower.

The two-venue [frequency feasibility test](loracell-radio-scaling.md#local-ip-and-channel-coordination)
checks simultaneous logical access and trunk positions. All sites use local
PPS. There is no Internet path or assumed 6 dB improvement. Co-site
receiver blocking, intermodulation, interference from other networks and
regulatory qualification remain untested. A failed controller or a common
interference source can affect every radio at once.

### Reproduce

Use Python 3.11 from the repository root. The two check panels use the
additional seeds. The default report command checks the retained trial
counts, paired workloads and denominators without running the simulator.

```sh
for panel in main protect mixed scale
do
  python3.11 -B tools/loracell_pool.py --panel "$panel" --workers 8 > "/tmp/pool-$panel.csv"
done
for panel in protect check96
do
  python3.11 -B tools/loracell_pool.py --panel "$panel" --workers 8 \
    --seeds 71301 71302 71303 71304 71305 71306 71307 71308 > "/tmp/check-$panel.csv"
done
python3.11 -B tools/loracell_pool_report.py /tmp/pool-main.csv /tmp/pool-protect.csv \
  /tmp/pool-mixed.csv /tmp/pool-scale.csv /tmp/check-protect.csv /tmp/check-check96.csv \
  --seeds-out /tmp/loracell-pool-seeds.csv > /tmp/loracell-pool.csv
cmp /tmp/loracell-pool-seeds.csv docs/loracell-pool-seeds.csv
cmp /tmp/loracell-pool.csv docs/loracell-pool.csv
python3.11 -B tools/loracell_pool_report.py | cmp - docs/loracell-pool.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell*.py'
```

The CSV fields `clients` and `radios` are per venue. `target` counts network
DMs per hour. `failure`, `mixed` and `catchup` flag the outage, interleaved
population and sensor retry option. `fixed` means independent, `rotate`
shares only outage coverage and `pool` adds private downlink sharing.
`affected` counts openers and `affected_messages` counts their six planned
turns each. Columns ending in `_pp` compare the share delivered with the
paired independent case in percentage points. Air counters cover four
hours. The off-primary counter includes existing sensor recovery turns.

Code and documentation © 2026 Jonathan Yantis, MIT. Both derived CSV
datasets © 2026 Jonathan Yantis, CC BY 4.0.
