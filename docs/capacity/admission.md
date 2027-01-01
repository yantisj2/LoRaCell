# How many clients can join one site?

**Book the first request for a large migration.** With 500 clients ready
together and 5% modeled loss, one site completed 322–331 booked registrations
in an hour. Open registration completed 39–45. All 500 knew the site before
the clock started. A join counts when the client decodes its final grant.

These are isolated Python simulations. Each run has one workload and one
access scheduler. Application traffic, roaming and other management demand
are absent. Results describe the [onboarding proposal](../loracell-onboarding/findings.md)
under simplified link conditions. Radio performance and pilot integration
remain unverified.

## First hour of a 500-client burst

Counts pool four runs per policy per site type, **2,000 clients seeking to register
or renew** in each column. Rates divide completions by 14,400 site-seconds.
Contention remains active even at zero erasures. Pending clients stay in
the denominator. Neither loss setting cleared a full burst within an hour.

| One workload at a time | Done at 0% | Per second | Done at 5% | Per second |
|---|---:|---:|---:|---:|
| Open claim | 220 | 0.01528 | 166 | 0.01153 |
| Pre-issued credential, shared request | 451 | 0.03132 | 396 | 0.02750 |
| Pre-issued credential, booked first request | 1,440 | 0.10000 | 1,307 | 0.09076 |
| Existing clients renewing together | 437 | 0.03035 | 381 | 0.02646 |

The single-radio SR town uses a dedicated, unloaded path to its parent.
The two-radio MR hub verifies locally. Both have the same completion counts
here because the modeled feeder returns ordinary decisions before the next
admission frame. Keep the two panels separate. The extra hub radio carries
backhaul and creates no second admission window. Independent access sectors
and interference between radios at a site remain untested.

### Smaller arrivals at 5% loss

| Mode | 24 clients, done by 1 h | Run p95 | 48 clients, done by 1 h | Run p95 |
|---|---:|---:|---:|---:|
| Open | 96/96 | 1,810–2,100 s | 155/192 | Unreached |
| Pre-issued credential, shared request | 96/96 | 670–830 s | 192/192 | 1,480–1,800 s |
| Booked request | 96/96 | 370–470 s | 192/192 | 590–780 s |

Each p95 range spans four nearest-rank results for the entire offered cohort.
For example, a 48-client run must reach 46 completions to report p95.
One loss-free booked client needs 20 s from a frame boundary. With a full
booked queue, two 48-byte requests fit one frame and a combined 96-byte
reply fits the next. This gives two completions every 20 s in the clean run.

## Maintenance and idle registrations

- **Stagger renewals.** Each client starts uniformly on days 24 through
  27 (end exclusive) of a 30-day lease. With 5% loss, all 4,096/4,096 across
  four runs of 1,024 clients renewed by expiry per role. The run p95 was
  90–100 s from each start. At 4,096 per run, 16,384/16,384 renewed,
  p95 rose to 200–230 s and the slowest took 1,190 s. The larger roster
  used 1,665–1,744 s of combined client and infrastructure management TX
  per month at SR, including the feeder, and 1,320–1,399 s at MR.
- **Recover a preserved roster.** The clock includes a 30 s outage and
  five 10 s frames reserved for compact proofs and grants. At 5% loss,
  96/96 SR residents (24 per run) and 191/192 MR residents (48 per run)
  could return at 80 s. One MR client waited until 100 s. Recovery assumes
  retained state and clients listening for the restart. The temporary
  recovery windows consume ordinary service time.
- **Size the directory separately.** An idle identity uses no recurring
  application turn here. The [configuration validator](../../tools/loracell_config.py)
  accepts up to 32,767 registered identities per home network. Both
  [directory copies](../loracell-core/configuration.md#directory-and-sd)
  need SD above 1,024. The [dormant sensor map](../loracell-pools.md)
  has its own 2,048 assignments per access radio. This experiment allocates
  no ongoing client appointments and tests staggered renewal up to 4,096.
  Directory limits alone say nothing about simultaneously active users.

## What the model charges

The [driver](../../tools/loracell_admission_capacity.py) uses the existing
[admission scheduler](../../tools/loracell_onboarding/admission.py) and
[restart logic](../../tools/loracell_onboarding/restore.py). Its ordinary
window borrows 332.288 ms of **unused LR grant time every ten seconds**.
The [five-second service interval](../five-second/README.md) gives no
extra authorization window. A site using LR must find a separate reservation.

- Each busy frame charges 30 ms of extra signaling and reserves 30 ms of
  guard per packet. Open claims alternate six SF9 transmissions of 48, 112,
  128, 64, 48 and 48 bytes. Invitations and renewals use a 48-byte proof
  and 48-byte reply before batching. Public admission allows eight live
  exchanges. Waiting applicants reside on clients.
- New applicants start with a 1/16 public gate. Booked clients receive
  individual first polls. Renewal starts with the gate fully open.
  Contention adapts to idle and failed turns. Collisions lose every request.
  The loss setting independently erases each client's page per frame and
  individual request or reply decodes. Shared fades and correlated losses
  within a batch are omitted.
- SR uses two ideal SF7 packets in each direction per ten-second frame,
  alternating at 4, 4.5, 5 and 5.5 s. Each carries a 24-byte header plus
  up to four 48-byte records. Both directions require all fragments.
  This assumed feeder budget avoids the protected restart blocks.
  The study omits full calendar placement, compiled queue scheduling,
  competing feeder traffic, discovery, key exchange, storage delay and
  RF measurements. See [model limits](../loracell-simulator-verification.md).

## Replay and inspect

From the repository root with Python 3.11 and assertions enabled, run

```sh
python3.11 -B tools/test_loracell_admission_capacity.py
mkdir -p artifacts/local
run=$(mktemp -d artifacts/local/admission.XXXXXXXX)
python3.11 -B tools/loracell_admission_capacity.py > "$run/admission.csv"
cmp "$run/admission.csv" docs/capacity/admission.csv
python3.11 -B tools/loracell_admission_capacity.py --roles SR --modes booked open \
  --clients 125 --seconds 900 --seeds 61305 --loss 0.05
```

The [368 rows](admission.csv) use seeds 61305, 61319, 61330 and 61342.
Burst sizes are 1, 24, 48, 125 and 500 for each ordinary workload. The
restart panel uses the resident counts above. Staggered trials always
run to day 30. The column `committed` includes home decisions still
awaiting client receipt. `done` counts completed authorizations and
`pending` counts everyone else. `completed_per_s` averages over the full
observation period, including idle time. `by80`, `by900` and latency
columns use each renewal start for staggered runs and the incident start
otherwise. Blank percentiles and blank `all_s` mean the target was missed.
`attempts` counts client transmissions including retries and collisions.
TX totals sum client, signal, reply and feeder microseconds across radios,
excluding guards and routine baseline broadcasts.

Copyright © 2026 Jonathan Yantis. Code and documentation MIT. Original simulation data CC BY 4.0.
