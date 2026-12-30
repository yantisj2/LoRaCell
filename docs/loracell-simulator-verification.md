# LoRaCell simulator verification

**Two checks block a clean result.** The selective receipt experiment sometimes
reused the previous channel. In mixed operation the simulation could issue a
legacy ACK status even with the gateway's 64 notice slots occupied. The native
message and receipt events we traced agreed with the reported confirmations.
These checks cover offline model behavior only.

## Reproduce

Run from the LoRaCell root with Python 3.11 and a C11 compiler. The
[test suite](../tools/test_loracell_e2e.py) builds R2 in a temporary directory.
The first command is also included in normal unittest discovery.

```sh
python3.11 -B -m unittest discover -s tools -p 'test_loracell_e2e.py' -v
python3.11 -B tools/test_loracell_e2e.py --audit native
python3.11 -B tools/test_loracell_e2e.py --audit capacity
python3.11 -B tools/test_loracell_e2e.py --audit mixed
```

The two optional policies below need the local receipt study's six scripts.
They stage temporary copies and run the study's generators. Use
`--overlay PATH` to select a compatible study directory.

```sh
python3.11 -B tools/test_loracell_e2e.py --audit guard
python3.11 -B tools/test_loracell_e2e.py --audit lean
python3.11 -B tools/test_loracell_e2e.py --audit lean --seed 61353
```

Each audit prints JSON. A policy violation returns exit code 1. Run commands
individually to see all failures. Capacity is a five-second synthetic fixture
per occupancy level. The other audits each simulate four hours at `plus` load
with 24 sites, 28 native radios and a 15-minute 0–3 outage. Default seed is
61305. Mixed replaces half the chat clients with legacy users. Guard adds
shared backup and timed routing. Lean adds selective receipt repeats.

## Evidence from the runs

The observer freezes the participants and reply delays before traffic begins.
It follows each native DM and receipt by object identity through accepted
uplinks, received relay hops and first endpoint decodes. It checks staging
cutoffs, outage isolation, destination, proof creation, expiry, causal replies
and the simulator's per-serial timestamps. It reconstructs confirmations from
decodes, including blocked turns in the denominator. Each conversation has
one hour from its opener. The first two result columns count planned turns.
The last counts individual submissions during the cut, which vary by policy.

| Policy and seed | Native confirmed | Confirmed for conversations opened in cut | Confirmed for submissions during cut | Audit |
|---|---:|---:|---:|---|
| Native 61305 | 16,515/16,692 | 2,597/2,628 | 2,506/2,531 | Pass |
| Mixed 61305 | 3,727/3,780 | 613/618 | 611/611 | Missing gateway tickets |
| Guard 61305 | 16,528/16,692 | 2,592/2,628 | 2,524/2,543 | Pass |
| Lean 61305 | 16,566/16,692 | 2,607/2,628 | 2,539/2,547 | Channel reuse |
| Lean 61353 | 16,856/16,908 | 2,611/2,634 | 2,612/2,619 | Channel reuse |

Four short compiled tests passed. Changing a recorded proof time by one
microsecond triggered the observer even with unchanged counts. Rejecting
every native DM downlink eliminated replies and proofs. Rejecting every
proof preserved data delivery and replies with zero confirmations. Losing
every native record after relay custody left only local service working.

### Selective repeats

Across both four-hour lean runs, 123/18,758 and 77/17,962 optional copies
used the immediately preceding center for that proof. Five were first
successful decodes. Later attempts might have succeeded. For example, serial
174 at site 4 used center 10 in beats 6133 and 6134 on seed 61305. In
`access.py`, ordinary and optional repeats can leave the channel in
`proof_retry` stale.

Update the latest center on every actual transmission of the same proof,
including ordinary, reopened and optional copies. In a temporary comparison
we recorded `p.latest_proof_center = center` for native proofs on entry to
`Proof.receive_down` and checked that field instead of the cached channel
in `pack_proofs`. Reuse fell to 0/18,844 and 0/18,021. Native confirmations
changed to 16,557/16,692 and 16,847/16,908. Planned outage confirmations
changed to 2,592/2,628 and 2,608/2,634. Sequential access draws and later
traffic change with the schedule. Rerun the full paired panel before using
the corrected rates. The archived scripts and results remain unchanged.

### Gateway notice capacity

In [the transition model](../tools/loracell_transition.py), `Air.down`
admits an outbound or paired DM without reserving a notice. `Air.hear_ack`
consults the workload's request set. During the mixed run, 1,875 outbound
and 563 paired ACKs qualified for a status with no matching egress ticket.
The scored outbound cohort included 913 decoded notices without such a
ticket. A separate fixture observed one status handoff with 0, 63 and 64
occupied slots. The last should have been zero under the
[gateway's bounded pending table](../tools/loracell_gateway.py).

Reserve egress state at admission for each requested report. Bind it to
the destination, original event and deadline. Consume it once on a matching
ACK and count capacity refusals separately. If stateless return metadata
is intended, specify and charge its wire budget and validate it on return.
The discrepancy concerns gateway status capacity. No legacy status counts
as native proof.

A temporary subclass passed the request flag into `admit` for outbound
and paired DMs, then required the egress ticket before forwarding the ACK
to the status handler. Status handoffs became 1, 1 and 0 in the occupancy
fixture. On the same mixed seed, peak pending notices rose from 10 to 14,
with zero refusals and unchanged native confirmations (3,727/3,780).
Keep this as a separate comparison until reviewed. Preserve the original
study and site results when rerunning either proposed change.

## Next gates before a field claim

1. **Every change.** Require all four short tests and the capacity check.
   Include both lean seeds after repair. Keep a replay record with
   seed, exact source revision, configuration, message ID, hop and local
   times for each failure. Preserve failed and missing observations.
2. **Nightly.** Run the full paired panel plus held-out seeds. Inject burst
   loss, asymmetric links, stalled Wi-Fi, queue exhaustion, clock drift
   across the guard, reboot during custody and delayed duplicates across
   session changes. Require zero wrong-recipient, premature, duplicate or
   stale confirmations. Report worst seed, weak clients, alarms, group
   listeners and both outage denominators separately.
3. **Before deployment.** Replay the same event IDs through the actual
   encoder, controller and receiver. On an authorized bench compare
   transmitter logs, independent RF captures and receiver logs for airtime,
   channel, half-duplex conflicts and proof provenance. Measure loss bursts,
   clock error and queue and heap peaks. Reserve unseen sites and weather
   for validation against predeclared service thresholds.

The observer shares simulated packet and RF events with the implementation.
It cannot detect every common modeling error. The [R2 controller](loracell-r2.md)
covers queues and Wi-Fi reservations. These runs did not execute real codecs,
authenticate packets, operate radios or establish a field failure rate.

Copyright © 2026 Jonathan Yantis. Code and documentation MIT. Original
simulation results CC BY 4.0.
