# Keeping a failed venue from overloading the next tower

Offline QK Cell study · Jonathan Yantis · MIT · [Derived results](qk-infrastructure.csv) CC BY 4.0

**Close visitor admission by default.** Keep authorized residents on their existing schedule. An isolated SR outage can make almost a thousand guest requests hit a nearby MR in half an hour, even when the MR refuses everyone beyond eight seats. Put the limit on the clients' permission to send the request. When the SR is ready, give small groups appointments for fresh admission.

This experiment uses the [mixed mobility simulator](qk-mobility.md) and the same 24-site frame. [Frozen v1](qk-cell-v1.md) remains the comparison reference. No hardware or new radio profile is involved.

## A small control rule

1. **Unavailable.** Without local PPS, current authorization, a usable route or a valid serving grant, stop serving that context. Withdraw reachability, cancel old offers, invalidate the local generation and abandon stale transit work. A delivered parcel whose return ACK was lost remains unconfirmed. Do not forward a displaced client's claims to another neighbor.
2. **Probation.** Require three consecutive healthy checks on the minute boundary. Starting on a boundary, that adds 120 seconds. A failure resets the count. Each tower uses its own PPS. A healthy neighbor continues its resident schedule and can advertise a 60-second wait for guests. Clients keep checking their own SR every 30 seconds during the outage.
3. **Reopen.** Advertise a rotating group of six from the authorized waiting population. Each of the three existing SR windows lends two fast positions for 40-byte admission requests. Give each decoded request a regular authenticated downlink response when possible. Reuse the same polling order until the roster is back. No per-request queue at the neighbor is needed. The model uses a preassigned, unique recovery rank for each of the 96 eligible residents. A larger or unknown roster needs a different admission round.
4. **Return to service.** Stop reserving positions when the waiting population drains. Fresh admission and timing must precede any application TX. The model assumes the tower can tell when its roster has returned. A deployment should bound the recovery period and leave silent devices on a slower join schedule. A hard stop for dead clients has not been tested.

One authenticated octet in each schedule grant is sufficient for the tested rules. The current signed beat, tower, generation, plan and admission scope must already be available. A missed or stale grant never gives permission to transmit, even when a locally predicted appointment arrives. Waiting only schedules the next listen. A request is distinct from the subsequent grant to send data.

| Proposed value | Client action |
|---|---|
| 0–63 | Stay silent for admission. Values 1–63 specify the next check in ten-second beats. Use 6 for one minute. Keep 0 closed. |
| 64–95 | One SR group of three. Rank divided by three selects the group and the remainder selects the position. |
| 96–111 | One SR group of six. Rank divided by six selects the group and the remainder selects the position. There are 16 groups. |
| 128–223 | Optional invitation to one guest rank in a single eligible neighbor roster. Disable on a weak recipient or ambiguous origin. |
| Other or invalid | No admission TX. |

A recovery rank is a temporary roster index. It does not confer trust or pin mesh selection. Discover the local network and require a fresh authenticated admission after a change. The simulator assumes the authorized roster and a unique rank already exist. It does not price enrollment of unknown devices, provision a new trust relationship or specify the signed wire format.

The admission byte uses space inside the fixed-length full schedule, an assumed allocation requiring wire review. On compact beats it is explicitly charged before packing winner IDs. Trim the oldest repair history first if needed. Preserve the 152 / 111 / 111 byte limits for SR / MR / LR. Account for actual LoRa symbol rounding and every compact grant, including at unaffected stations. Client requests have a separate TX ledger. Admission responses share application downlinks.

## Protecting the neighboring MR

The base MR has 48 residents and two ordinary shared positions each beat. In the one-SR test, 72 out of 96 displaced clients can hear it. In the two-site stress test 144 out of 192 try the same MR. A self-directed attempt still requires current control. The open-access comparison randomly selects shared positions with exponential backoff capped at 32 beats, respects active leased transmissions and admits at most eight guests. Failed requests can still collide with resident uploads after all seats are taken.

| 30-minute interval, eight populations | Guest attempts per run | Resident shared attempts colliding | MR planned turns by 60 s |
|---|---:|---:|---:|
| Healthy region | 0 | 19.9% | 468 / 534 (87.6%) |
| One SR out, open requests | 962 | 86.1% | 314 / 534 (58.8%) |
| One SR out, closed with signed wait | 0 | 23.8% | 463 / 534 (86.7%) |
| One SR out, signed invitations up to eight | 12.8 | 30.4% | 456 / 534 (85.4%) |
| Weak MR before outage | 0 | 21.1% | 422 / 534 (79.0%) |
| Weak MR, open requests | 964 | 86.4% | 285 / 534 (53.4%) |
| Weak MR, closed | 0 | 19.7% | 434 / 534 (81.3%) |
| Two SRs out, open requests | 2,019 | 91.4% | 260 / 510 (51.0%) |
| Two SRs out, closed | 0 | 20.9% | 444 / 510 (87.1%) |

Weak MR means a synthetic 5 dB loss on existing MR links. The small differences between protected service and the healthy controls are within the variation of a small, correlated sample. The weak and paired closed rows use the deterministic gate without signaling overhead. The signed variants are separately available in the CSV. In the radio-extension outage, the four-seed MR result was 55.7% by one minute with open requests and 93.3% with closure. Outside the affected SRs and the anchor MR, timely private delivery stayed around 94–95% in the resident cases.

**The price is a real local outage.** With closure, no disconnected SR readings or private turns from conversations opened during the 30-minute outage reached their destination. Inviting up to eight guests recovered 6.91% of displaced readings and just 1.77% of affected planned turns. Most pairs could not both get back online. MR resident readings received within three minutes were 80.60% healthy, 80.83% with signed closure, and 80.62% with the eight-guest option.

An unavailable publisher can hurt multicast far beyond the failed cell. Other-area subscriber reception was 99.46% healthy, 94.90% for one closed SR and 90.66% for two. The denominator includes scheduled publications lost at the origin. There is no edge receipt or multicast replay flood. A critical weather stream needs an independent origin if it must survive that outage.

## Reopening and cold starts

The clock below starts when power and service come back, including probation. Percentages are clients with a new serving admission. The time to 90% is the average of the first qualifying time in each run. It is distinct from a message delivery percentile.

| Single failed SR, 96 waiting, eight seeds | Requests / run | Back by 5 min | Back by 10 min | Mean time to 90% | SR planned turns by 60 s in first 10 min |
|---|---:|---:|---:|---:|---:|
| Open contention, immediate | 829 | 8.9% | 36.1% | 21.0 min | 5.2% |
| Fixed groups of three, immediate | 113 | 73.4% | 94.7% | 8.3 min | 45.4% |
| Signed groups of three, probation | 115 | 40.5% | 85.2% | 11.5 min | 26.1% |
| Signed groups of six, probation | 114 | 78.6% | 98.2% | 6.9 min | 45.8% |
| Six, first six invitations missed by everyone | 114 | 50.5% | 96.6% | 7.9 min | 39.0% |

Six appointments per beat fit the available SR positions with no modeled admission collisions. First admission still requires a current signed invitation and a decoded response. Repeating the 16-group rotation allows a retry after 160 seconds. The worst run reached 90% by 440 seconds, or 500 seconds with the forced losses. Recovery took time even with a working radio. For conversations opened in minutes 20–30 after restoration, 97.16% of affected planned turns were decoded within one minute. Busy traffic reduced that result to 92.88% in four runs.

* **Unstable return.** Three one-minute false starts led to four openings under immediate admission. The stability check permitted one reopening. The six-seat policy averaged 112 requests per run. Open contention made 1,610.
* **New authorized SR.** A reserved but previously silent IP site enters the 23-site region at minute 90 with 96 authorized users waiting. Open contention restored 30.73% of clients within ten minutes. Groups of six reached 98.18% and averaged 6.88 minutes to 90% across four runs. This exercises a new admission context with a known roster and reserved frame geometry. It does not simulate arbitrary topology discovery, dynamic route convergence or reassignment of unknown clients.
* **Local BLE bridge and radio trunk.** The radio-backed SR used the same admission rule, with 98.18% back in ten minutes. The experiment disconnects both sides of that SR's radio edge. Across all outage scenarios the model discarded 45 queued records and 25 outstanding unreceived parcels at cuts. Three accepted parcels had unconfirmed custody at the cut. These counts describe different units and must not be summed as lost messages.
* **Control and listening.** The byte changed average site TX by 0.74–0.80 s/h over the entire 24-site region, including silent site-hours. Of 2,224,320 compact grants carrying it, 88 trimmed more history. Compare opportunities to listen only on the recovering SR, from restoration until admission, capped at 30 minutes. For six appointments the average was 6.31 checks/client, versus 8.89 checking every 30 seconds over the same wait. This includes four scheduled listens during silent probation. The neighbor's 60-second hold led to about 33 separate MR checks per eligible device during the outage and probation. These counts exclude application RX, PPS and the cost of discovery. The model assumes clients can hear a neighbor's schedule without a simultaneous conflicting obligation.

## Reproduction and limits

The [experiment](../tools/qk_infrastructure.py) runs 46 scenarios over 248 three-hour region trials. The two baselines are intact and weak intact. The ordinary outage begins at minute 60 and ends at minute 90. A site can be lost while IP-backed or behind a radio relay. The paired stress case loses one of each at the same time. The normal case freezes voluntary mobility during this experiment, protecting a stable serving population. The new-site test is separate from the [visitor offload study](qk-mobility.md).

```sh
python3 -B tools/qk_infrastructure.py --study --workers 6 > /tmp/qk-infrastructure.csv
python3 -B tools/qk_infrastructure.py --case loss --rules rush signal signal8 six sixmiss --workers 4
python3 -B tools/qk_infrastructure.py --case join --rules rush gated six --workers 4
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
shasum -a 256 -c docs/qk-cell-v1.sha256
```

The CSV uses `rush` for unrestricted requests, `closed` for no spill and immediate fixed home groups, `gated` for no spill and fixed groups after probation, and `quota` for a simulation with one scheduled candidate every 30 seconds. The signed policies are `signal` for groups of three, `signal8` for three plus optional MR guest seats and `six` for groups of six. The `miss` and `sixmiss` variants additionally erase the first six admission beats after probation. Guest invitations in the signed policy stop at eight occupied or outstanding seats. The MR's backoff value controls attempts there independently of checking the SR. A reservation can only be used for one fresh request. A failed exchange retries on a subsequent eligible turn.

The `out` cohort contains conversations opened in the half-hour outage interval. The `early`, `mid` and `late` cohorts cover successive ten-minute intervals from restoration. Each conversation has six planned turns and an hour of follow-up, including replies that never become eligible after a miss. `sr` means at least one endpoint belongs to the affected venue, `mr` includes its healthy neighboring MR residents when neither endpoint belongs to the venue, and `other` is the remainder. A guest keeps its original attribution. Percentages pool the indicated counts across the listed seeds. Sensor denominators are generated readings in the outage interval. Group counts cover intended receptions for publications submitted in that interval. Admission counters cover each three-hour run. Empty percentages indicate no observations.

Assume 5% independent invitation losses, 10% isolated request loss, 6% response loss and additional grant outages for weak clients. The weak-anchor request loss is 25%. Collision loss is absolute. The model cancels obsolete work and discards samples while offline. No historical queue drains after reopening. No relay buffer or client source overflows occurred. The experiment assumes immediate route withdrawal and trusted health information, with no split-brain or partition resolution, delayed IP control, physical interference between cells, malicious participation or real RF calibration. It models a short admission transaction using previously provisioned credentials. The byte layout, transaction authentication and full-schedule headroom require separate implementation review. Local PPS, individual receipt verification, radio behavior and regulatory compliance are outside these results.
