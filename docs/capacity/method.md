# Reproducing the capacity tests

[Operator datasheet](../../DATASHEET.md) · [Simulator setup](../simulator.md) · [Verification limits](../loracell-simulator-verification.md)

Run from the repository root with Python 3.11 and assertions enabled.
Use a C++ compiler and SQLite for the native ATAK companion. The CSV
files contain simulation counts. No field observations enter these rates.
For paired sites, requests for the same missing message use the
[stable repair order](../../tools/loracell_repair_order.py) before transmission.
In the four-cell on-site trial at 4,800 nominal DMs/h, seed 61359,
reversing equal-serial repairs changed the confirmed count from 18,989 to
18,959 of 18,996. Both runs are above the load chosen for planning.
The published paper and historical controls keep their original ordering.

Output directories must be new. Increase `--workers` only if memory permits.

```sh
mkdir -p artifacts/local
r=$(mktemp -d artifacts/local/capacity.XXXXXXXX)
for suite in access cross meters links tuning spacing speed
do
  python3.11 -B tools/loracell_site_capacity.py "$r/$suite" "$suite"
done
for service in dm sensors atak
do
  python3.11 -B tools/loracell_dedicated.py "$r/$service" "$service"
done
for mode in full access
do
  python3.11 -B tools/loracell_dedicated.py "$r/$mode" sensors \
    --levels 2816 2816x4 --collector "$mode"
done
python3.11 -B tools/loracell_wake.py "$r/wake" --loads event eighth
python3.11 -B tools/loracell_capacity.py "$r/density" --fill \
  --loads light busy --graphs ring star line --seeds 61305 61319 61330 61342
```

## Engineering runs

The [engineering summary](engineering.csv) covers eight seeds per layout.
Each run scores two hours. The site tests divide by two sites, the
saturated links by two directions. The group sweep uses nominal rates
and counts every planned listener. The ATAK check applies 99.9% to
raw DM receipts in addition to the native tracking, map and time checks.
The reserved and unreserved peer controls share native traffic and RF
loss draws. Their published municipal subset is included once in the
control file too. Avoid counting those cases twice.

```sh
python3.11 -B tools/loracell_engineering.py "$r/engineering" --workers 4
python3.11 -B tools/loracell_engineering.py "$r/engineering" --summarize > "$r/summary.csv"
cmp docs/capacity/engineering.csv "$r/summary.csv"
```

Use `--panels backup` for the five current municipal settings or `--panels controls` for the earlier peer controls.
For the current opt-in feature and smaller queue reserves see
[municipal tests](qos-peering.md). The older sweeps above include
additional configurations and stress failures outside these panels.

## Check the datasheet

```sh
python3.11 -B tools/verify_datasheet.py
python3.11 -B tools/verify_datasheet.py --replay --workers 4
```

The [verifier](../../tools/verify_datasheet.py) validates the four pilot
profiles, two-site turn spacing, regional slots, mobile settings and
table sizes. It reconciles the [service split](qos-baseline.csv) and
[controller results](firmware-replay-current.json) against the original runs.
It recalculates the messaging, mobile, saturated-link,
regional sensor and dedicated ATAK rows from their denominators. The
second command reruns 21 selected cases on seed 61305 and checks the
fields against saved results, including trace IDs where present. It
requires a C++ compiler and SQLite. The checks are a sample of independent
workloads. Run the full sweeps above and the [mobile commands](highway.md#reproduce)
to regenerate the complete studies.

The [municipal profile](../../configs/pilot/municipal.json) uses 5 s
service, a 10 s authorization frame, 30 ms guards and idle-slot repair.
The outer uplink count is 16 sites × 720 frames × 2 turns = 23,040 in two
scored hours. The [compiled replay](firmware-replay.md) checks both
directions. Mobile experiments reuse the pilot calendar and add the
[authorized roaming sequence](highway.md). Access control, paired-site
and dedicated ATAK tests use their own fixtures. Test the [archived controls](../archive/ten-second/index.md)
separately.

Use the [fixed replay](../beat-stress.md#selecting-a-fixed-5-s-queue)
for [mixed service](service.csv). The two current arms,
`five_seconds` and `shared`, use priority and sparePlusAuto with idle repair.
Restrict pressure to the ring. [Per-cell counts](cells.csv) break down the standard and
full rosters by sender or sensor origin. The [admission](admission.md)
and [roaming](highway.md) tests have their own clocks and replay commands.

## Reliable messaging and group reach

[Service targets](targets.csv) contains 516 two-hour observations under
the [five-second calendar](../../tools/loracell_windows.py) with 416
clients on 24 sites and 28 radios. The network has four two-radio hubs
connected in a ring, star or line. Run the following after creating
`r` above. The first loop gives the initial 372 rows. The second adds 48
rows on four new seeds and 48 for longer recovery. Two more loads add 48.

```sh
for s in dm mixed group
do
  python3.11 -B tools/loracell_targets.py "$r/$s-goals" "$s"
done
seeds="61305 61319 61330 61342 61343 61353 61356 61359"
for s in dm mixed
do
  python3.11 -B tools/loracell_targets.py "$r/$s-extra" "$s" \
    --levels half --seeds 61343 61353 61356 61359
  python3.11 -B tools/loracell_targets.py "$r/$s-late" "$s" \
    --levels half --policies late --seeds $seeds
done
python3.11 -B tools/loracell_targets.py "$r/fine" dm --policies default \
  --levels three_eighths five_eighths --seeds $seeds
python3.11 -B tools/loracell_delivery_times.py "$r/times.csv"
```

Use a POSIX shell for these loops. Each output directory contains a
`trials.csv`. The combined table adds `panel` for initial, holdout and
followup runs. For the 2,771 DMs/h comparison select `level=half`,
all eight seeds, three graphs and one policy per service. Offered traffic
varies by seed. Compare `trace`, `group_trace` and denominators across
policies. Matching workload does not require identical channel outcomes
once the schedule changes.

The [driver](../../tools/loracell_targets.py) tests three policies.
Standard (`default`) reopens unresolved downlinks after 12, 36, 90 and
180 frames. Senders check for missing receipts after 18, 45 and 90 frames.
These offsets use 10 s frames. Earlier (`repair`) starts both at six
frames. Longer (`late`) retains standard offsets and adds checks at 150
and 240 frames and downlink attempts at 240 and 300. Both variants allow
a full-size inquiry to carry the original DM if the home tower never
accepted it. Each uses existing airtime, a 32-ID replay window per
sender and 192 recovery records per cell. This compares complete policies,
so the effect of retry timing alone is unknown.

- Count every planned DM, including blocked replies. Divide `dm10` and
  `proof60` by `all_planned` for first delivery within 10 s and receipt
  within 60 s of message readiness. The final test is
  `1000 × all_verified ≥ 999 × all_planned` before one hour from the
  six-turn conversation opener. Pass counts include each run once.
- The isolated group workload selects a random source and publication time
  for each post over four hours. Each post has 103 other members. Count
  unique post-listener pairs heard within one hour. The final test is
  `100 × regional_heard ≥ 99 × regional_wanted`. Divide `regional_wanted`
  by 103 and by scored hours to recover posts/h. No recipient sends a
  group receipt. Empty denominators have blank outcomes.
- In mixed tests, `all_planned` covers ordinary DMs. Score priority DMs,
  alarms, group reach and routine sensors separately. The earlier
  [mixed comparison](service.csv) retains its original acceptance criteria.
- The [timing replay](../../tools/loracell_delivery_times.py) checks all
  recorded counts and traffic signatures against each of 120 selected
  tests before writing [deadline counts](times.csv). Suffixes denote
  seconds. Its pooled latency percentiles use 0.1 s upper bounds and
  all planned turns. A percentile above the final success share is
  unreachable. A pooled percentile can hide a failing topology or seed.

## Client access under pressure

The [access experiment](../../tools/loracell_access_gate.py) gates ordinary
DM starts at the source cell. It models the client's decision to try
access, separate from enrollment or a new network join. The proposed
grant needs one authenticated permission bit. These runs assume it fits
the current grant and error model. Wire encoding remains open.

A cell starts with six credits. It spends one when it accepts the first
upload of a new conversation and earns one every 20 s in the reference
test. It publishes the next decision once per 10 s frame. Several clients
can act on the same permission. The cell carries any debt into future
frames. This is a rate limit over time, with no hard instantaneous cap.
It requires no advance knowledge of incoming requests. One credit buys
the opportunity to start a conversation. The test workload always plans
six turns, so 3,600 / 20 × 6 gives roughly 1,080 DMs/h per cell. Different
conversation lengths will change that rate.

A closed or missed grant keeps one pending opener on the client. It
listens again on the next frame. A second pending request or a wait past
30 s returns busy locally. The model does not automatically resubmit it.
Once admitted, the client uses the usual contention and retry logic.
Replies, receipts, priority traffic, group posts and sensor readings
bypass this gate. Extra listening by waiting clients is outside the
separate wake-time study. This test does not throttle incoming remote
traffic or reserve the destination cell.

```sh
python3.11 -B tools/loracell_access_gate.py "$r/cell" cell --intervals 0 16 17 18 19 20 25
python3.11 -B tools/loracell_access_gate.py "$r/larger" cell --intervals 16 18 20 --burst 20
python3.11 -B tools/loracell_access_gate.py "$r/extra" cell --intervals 0 19 20 \
  --seeds 61343 61353 61356 61359
python3.11 -B tools/loracell_access_gate.py "$r/margin" cell --intervals 21 22 --seeds $seeds
python3.11 -B tools/loracell_access_gate.py "$r/surge" cell --intervals 0 20 \
  --levels 3600 4800 --seeds $seeds
python3.11 -B tools/loracell_access_gate.py "$r/peer" peer
python3.11 -B tools/loracell_access_gate.py "$r/regional" mixed
python3.11 -B tools/loracell_access_gate.py "$r/towns" mixed --focus 4 5 --intervals 20 30
```

The [scope replay](qos-baseline.csv) splits all 60 mixed trials into
same-cell and cross-cell traffic using actual attachments only at scoring.
The [driver](../../tools/loracell_qos_baseline.py) requires an exact match
with each complete original trial and reconciles both populations back to
the recorded totals. Reproduce it with the following command.

```sh
python3.11 -B tools/loracell_qos_baseline.py "$r/scope.csv" --workers 4
cmp docs/capacity/qos-baseline.csv "$r/scope.csv"
```

The [308 runs](gates.csv) use distinct service, level, graph, seed,
interval, burst, wait and focus settings. Zero interval disables the
gate. Compare like seeds. The first three cell loads have eight seeds
at 0, 19, 20, 21 and 22 seconds with six credits. Other settings use
four. The two surge loads use eight seeds. Each cell test has two
independent 24-client SR cells. Each peer site has four 24-client SR
cells and two dedicated links at six pairs. Use four site-hours per
trial for these rates. In two repeats of the fully open, saturated peer control, the
same four seeds gave 6,076 and 6,085 confirmations/h per site. Trial
counts in the table use the final repeat. The cause of this small
variation is unresolved. Mixed rates cover all 24 sites over two hours.
Focus 4–5 enables the gate only at the two busiest towns.

`starts` counts requests. `allowed` and `denied` partition them.
`starters` counts distinct requesters in each trial and `served` counts
those admitted at least once. `delayed` counts admitted starts that
waited. Divide `delay_us` by that count and one million for their mean
wait in seconds. The wait is already charged against the original
message clock. `closed` counts closed cell-frames. Client waits can also
follow a missed grant. The ungated control uses the original client
wake policy.

Report both `verified / admitted` and `verified / planned`. Each
denominator includes all six planned turns of its conversations.
A busy result loses all six in the demand measure. Count `ten` per
hour as well as its share of admitted work. Dividing by fewer admitted
turns can raise the percentage while fewer people get timely service.

## Counting outcomes

For the regional and paired-site sweeps, score the middle two hours of
four per seed (61305, 61319, 61330, 61342). Select a complete configuration
before summing. Divide by the total scored hours and, for site rates, by
two sites. Divide total successes by total offers for the pooled share.
Apply the service threshold before pooling. Each two-site run pools
the two symmetric sites. A busy origin can fall short of its network average.

- [DMs](dm.csv) and [sensors](sensors.csv) use the 24-site calendar on
  ring, star and line. The busy-town traffic generator preserves the
  geographical skew and reply delays. Independent services retain the
  authorization and access schedules, priority reservations, retry logic
  and registered clients. Other applications make no transmissions.
  Salient fields are `all_planned`, `all_verified`, `proof60`, `samples`,
  `landed` and `fresh`. Exposure is 24 network-hours per level.
- Sensor readings are timestamped at 180, 90, 60 or 45 s intervals and
  offered in batches of one to four at the same scheduled appointment.
  Overwrites stay in the denominator. Default sends to the parent hub,
  full allows an eighth 24-byte reading on a new backhaul packet, and
  access keeps readings at their serving site. At a hub the default
  collector is already local. Headers, loss and retransmissions apply.
- [ATAK](atak.csv) uses two hours per seed and route condition, plus
  setup and drain. Six leaders each add `level` staggered updates per
  minute to the original 408 addressed plans/h. Every level still offers
  12,960 fixes and 18 team points/h. The original `joint` flag requires 95% addressed
  confirmation by 60 s and 99% by expiry, the [track and point tests](../../tools/loracell_packs.py)
  and the mobile site airtime budget. For the datasheet, require both
  `joint == 1` and `1000 × dm_ack ≥ 999 × dm_n` before pooling.
  An aborted submit counts as a failed run. Blank counters denote incomplete runs. No partial results are
  averaged into the completed rates.
- [Wake times](wake.csv) repeat the network totals on both cohort rows.
  Select one cohort for message results. For eligible clients sum
  `control_us + down_us` and divide by the sum of `clients × hours` and
  one million. Compare against the same clients in always mode.
  This budgets the carrier, grant and scheduled downlink windows at
  frame start. It excludes incidental listening, additional grant copies,
  oscillator startup, GNSS, processor and display. Actual TX attempts and
  TX airtime are separate. This is QK-TDMA wake scheduling, with no
  dependency on Wi-Fi Target Wake Time.

## One site and one peer

[Site runs](sites.csv) use the [SR venue fixture](../../tools/loracell_site.py)
with bounded receipt recovery, 30 ms guards, local Wi-Fi and dedicated
half-duplex SF9 backhaul. The five-second interval is between corresponding
opportunities. A pair has one slot each way. Choose two, four or six pairs
per 10 s authorization frame. The regional pilot separately schedules
town and outer cells. Its results cannot be extrapolated by multiplying the
paired-site rate by 24.

For each suite, append the suite name to the corresponding `trials.csv`
rows when pooling. `cells` and `lanes` are per site. `rate` sets DMs/h
per site, readings per appointment or bytes per link record. Conversation
start times vary. Use actual `planned` counts for the reported load.
`cell`, `lan` and `peer` partition the plans. `verified` counts returned
receipts. `proof60` counts early receipts and `ten` counts deliveries
within 10 s. Bus, queue and RF counters span the full four hours.
The site and link sweeps enforce the 1,800 s rolling transmit budget per
physical board. The regional replay retains its existing site accounting.

[Link runs](links.csv) supply queued records in both directions without
running applications. For the per-direction hourly average divide
`forward + reverse` by four per trial. `ceiling` is per direction over
two hours. The 9% independent erasure assumption is specific to these
peer links. Byte rates include record metadata. A local bus transaction
can stage a whole packet. Each site has a separate serialized bus.

The paired-site frequency check reserves distinct abstract carriers
for the two sites, accounting for packets spanning 400 ms boundaries.
The 4 + 4 layout uses all 32 choices in that conservative check.
This is a scheduling feasibility test. It does not prove isolation,
receiver selectivity, an installable channel plan or compliance in a
given region. The largest site tested has four client cells. The other
eight-radio splits increase the backhaul count.

```sh
# Four access radios and two backhaul radios per site
python3.11 -B tools/loracell_site_capacity.py "$r/custom" custom \
  --cells 4 --lanes 2 --pairs 6 --clients 96 --rates 4800 5400

# Four readings per appointment, test full backhaul packets
python3.11 -B tools/loracell_site_capacity.py "$r/batch" custom \
  --service sensors --clients 512 --cells 4 --lanes 4 \
  --pairs 4 --packing full --rates 4
```

The `--no-repair` comparison disables the extra DM recovery probes and
reopening. The ordinary receipt path and hop custody remain active.
Changing a sweep option does not change deployed firmware or pilot defaults.

© 2026 Jonathan Yantis. Code and documentation [MIT](../../LICENSE).
Original simulation data [CC BY 4.0](../../PROVENANCE.md).
