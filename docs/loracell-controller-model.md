# LoraCell 1G · ESP32-S3 router feasibility

**Decision: keep the controller at the modeling stage.** Regional routes fit
in the proposed Heltec V4 R2 memory budget. The combined radio plan missed
the 99% DM goal in individual runs. The existing internal RAM estimate also
falls below the reserve under pressure. No controller or firmware was built.

[Per-run evidence](loracell-controller-model.csv) · [Idle scheduling](loracell-idle.md)
· [Core memory model](loracell-memory.md) · [Regional identities](loracell-interregion.md)
· [Operator and roaming study](loracell-operator.md)

## Which ESP32 boards have PSRAM?

These are vendor capacities and repository build settings. The columns
describe different things. A device's free heap after initialization needs
a runtime measurement. Flash capacity also differs from application slot size.

| Target | PSRAM | Flash | Current configuration | Relevance to LoraCell |
|---|---:|---:|---|---|
| [Heltec V4 R2](https://wiki.heltec.org/docs/devices/open-source-hardware/esp32-series/lora-32/wifi-lora-32-v4/) | 2 MiB quad | 16 MiB | [HV4 uses W12 defaults](ptob-sources.md#boards), PSRAM disabled | First SX1262 tower candidate with independent PPS |
| [Heltec V4 R8](https://heltec.org/project/wifi-lora-32-v4/) | 8 MiB octal | 16 MiB | Separate variant outside the [R2 profile](ptob-sources.md#boards) | Candidate for a larger SX1262 border tower after pin and PPS review |
| [Meshnology W12 LR2021](https://meshnology.com/blogs/meshnology-blog-1/meshcore-on-meshnology-hardware) | 8 MiB octal | 16 MiB | [PSRAM disabled](../firmware/w12/sdkconfig.defaults) | Memory candidate only. The LR2021 radio is outside these trials |
| [Meshnology N30 / Heltec V3](https://heltec.org/project/wifi-lora-32-v3/) | None | 8 MiB | [PSRAM disabled](ptob-sources.md#boards) | No bulk router pool or onboard GNSS in this target |
| [M5Stack StickS3 K150](https://docs.m5stack.com/en/core/StickS3) | 8 MiB octal | 8 MiB | [Enabled](ptob-sources.md#boards) | Memory available for client and display work. No integrated tower radio |
| [M5Stack CoreS3-SE](https://docs.m5stack.com/en/core/CoreS3-SE) | 8 MiB quad | 16 MiB | [Enabled](ptob-sources.md#boards) | Display and holdover use PSRAM. No integrated LoRa radio |
| [LILYGO T-Watch Ultra V1](https://wiki.lilygo.cc/products/t-watch-series/t-watch-ultra/) | 8 MiB quad | 16 MiB | [Enabled](ptob-sources.md#boards) | SX1262 wearable with other PSRAM consumers |

The [ESP32-S3 ordering table](https://documentation.espressif.com/esp32-s3_datasheet_en.pdf#page=13)
distinguishes the FN8, R2 and R8 parts. The HV4 R2 profile uses GPIO36 for
display power and GPIO37 for the battery divider. [Octal PSRAM occupies
GPIO33–37](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/peripherals/gpio.html).
An R8 requires its own wiring review. A firmware setting alone cannot make
an R2 into an R8. The current W12 and HV4 configurations leave external
memory inactive even on boards with the chips installed.

## Regional scaling per primary board

The [address model](../tools/loracell_interregion.py) has 8 region bits,
9 network bits and 15 client bits. Keep a home client's permanent identity
independent of the serving cell. An extender needs only its sponsor. An
ordinary core can default to the border. A border looks up the region,
then the destination network inside its own region. Foreign client records
remain with their home operators. Route selection never grants admission.

| Incremental state | Bytes |
|---|---:|
| 511 remote networks within the home region, 16 B route + 64 B policy each | 40,880 |
| 255 other regions at the border, same 80 B each | 20,400 |
| 128 active forwarding contexts at 32 B | 4,096 |
| **Total for these three pools** | **65,376** |
| Flat 131,071 remote networks with policy, for comparison | 10,485,680 |

Moving from 64 to 512 networks in the [planning model](../tools/loracell_memory.py)
adds only 35 KiB. The border adds another 23.92 KiB above the 512-network
model, including the contexts. One additional direct neighbor with its own
queue and custody windows costs 25 KiB at the original record size. Keep at
most eight per primary. Radios on a second board have their own RAM.

### Model the growth items together

The starting point is 32 routed local cells, 2,048 registered home clients,
128 visitor bindings, one access scheduler, eight neighbors and 512 networks
including self. The estimates below include the border. The initial
controller planning thresholds are 96 KiB internal RAM unused, at least
40% PSRAM unused and 25% flash unused. These are engineering targets.

| Modeled allocation | PSRAM used | Free on R2 | At least 40% free? |
|---|---:|---:|---|
| Existing pools and hierarchical border | 1,098.09 KiB | 949.91 KiB | Yes |
| Also reserve eight history and eight pending slots each for 24 roamers | 1,128.09 KiB | 919.91 KiB | Yes |
| 96 B records, larger proof cache and diagnostic space | 1,243.09 KiB | 804.91 KiB | No |
| Same pressure with 192 outgoing records per neighbor | 1,195.09 KiB | 852.91 KiB | Yes |

The pressure row uses 16 more bytes per stored object throughout the
calculator, 384 additional roaming records at 96 B, 256 additional proof
records at 96 B and 4 KiB for cold diagnostics. It allows 768 proofs because
[earlier hub observations](loracell-memory.md) saw up to 677 simultaneously
valid proofs. The 24-roamer allowance is separate from the binding table.
Provisioning a full history and pending queue for all 128 bindings would
add 156 KiB at 96 B per record. Keep admission and storage limits coupled.
On an 8 MiB board even the 1,243.09 KiB pressure row uses only 15.2% of
installed PSRAM, before unrelated applications.

**Candidate R2 adjustment.** Cap each outgoing queue at 192 and stop
admitting routine sensors at 184, preserving the eight-object reserve.
This saves 48 KiB across eight links. The largest observed queue was 86
in the peak-load outage replay, below both proposed limits. Current runs
use 256/248. This is a sizing check, with no new queue policy implemented.
The 4,096-entry duplicate table reached its pruning threshold. Keep it
intact. The [older queue observer](../tools/loracell_memory_probe.py)
covers additional pools under roaming. Those peaks were not remeasured
for the combined home profile.

**Internal RAM is the tighter constraint.** The 408 KiB baseline leaves
104 KiB of 512 KiB. The existing 32 KiB pressure case leaves 72 KiB.
Adding the old BLE allowance alone would leave 56 KiB. A proposed budget
of 40 KiB for local Wi-Fi/IP instead of 64 and 4 KiB for diagnostics instead
of 8 would leave 100 KiB under the same 32 KiB pressure. That needs a
real driver and stack measurement. A possible test uses six static RX
buffers and four static TX buffers, roughly 15.6 KiB, with the balance
covering other internal IP and driver work. Check burst loss and bounded
dynamic buffers against [ESP-IDF's Wi-Fi requirements](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/wifi.html).
Keep PPS and critical radio state, DMA descriptors, keys and stacks in
internal RAM. Prepare the next turn there before the deadline. [External RAM
can become inaccessible during flash operations](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-guides/external-ram.html).

The 512-network model reserves 7,816 KiB of flash. Allow another 64 KiB
if each remote region also needs a 128 B record in two rounded banks.
The resulting 7,880 KiB fits a 16 MiB board's reserve. It fails the
25% reserve on 8 MiB. The model assumes two 2.5 MiB app slots. The
[current HV4 table](../firmware/common/provisioning/esp/hv4.csv) provides
1.25 MiB per slot. Image fit, heap fragmentation, CPU time, radio turnaround
and durable state through power loss remain unverified.

## Combined service check

The [existing simulator](../tools/loracell_idle.py) ran the recommended
adaptive SF10 rescue schedule and 24-byte standalone backhaul status
together. It retained ten-second access, a 90-second activity hold,
ten-second rescue for negative estimated margins, minute full schedules,
two-bit home selectors, four custody report opportunities and actual
endpoint proofs. The 24-site ring uses four dual-radio MR hubs, four
single-radio SR towns and 16 single-radio home extenders with independent
PPS and local Wi-Fi only. There are no visitors in these runs. Do not
apply the four-position selector to a home admitting additional users.

Each row below covers 16 matched seeds each with three and four devices
per extender. The 99% test uses unrounded counts in each run. A home DM
has at least one endpoint in the extender tier. Local delivery counts
DMs within the same home. Six-message conversations include blocked
replies. Only return of the endpoint receipt by one hour after the opener
confirms a message. Priority messages, alarms, routine sensors and groups
consume additional capacity.

| Ordinary DMs/h | Case | Network confirmed | Network ≥99% | Home ≥99% | Worst home run | Local within 10 s |
|---:|---|---:|---:|---:|---:|---:|
| 5,606 | Light | 99.80% | 32/32 | 30/32 | 96.50% | 84.03% |
| 7,002 | Medium | 99.69% | 32/32 | 30/32 | 95.47% | 83.14% |
| 7,002 | Medium with cut | 99.68% | 32/32 | 30/32 | 95.12% | 83.07% |
| 7,264 | Busy towns, quiet homes | 99.42% | 30/32 | 31/32 | 96.77% | 84.19% |
| 8,439 | Busy | 99.39% | 29/32 | 29/32 | 94.80% | 82.07% |
| 8,439 | Busy with cut | 99.37% | 28/32 | 28/32 | 94.18% | 82.29% |

The cut disables the direct 0–3 link for 15 minutes with a preauthorized
alternate after six beats. The busy healthy case confirmed 536,857 of
540,126 DMs and 85,825 of 86,184 home DMs. In the worst home run
(four devices, seed 61378), all 142 home misses involved a weak endpoint.
Weak reporters missed four of 2,568 alarms within 180 seconds across the
busy healthy runs, giving 99.84%. The 99.9% target remains open.
The built-in sender resend option also passed 29/32 busy network runs,
with a worse minimum of 98.62% network and 93.52% home. Keep it off.

Against the corresponding original baselines, combined settings saved
499.88 aggregate tower TX seconds/h busy and 567.16 quiet. All delivery
counts agreed with the adaptive rescue runs alone for all 64 matched
comparisons. Shorter status packets keep the same turn boundaries. No new
throughput is credited. The low-demand result still contains two home
failures, so a network traffic cap alone cannot establish the service goal.

A second seed set (91301–91316, four devices) passed network-wide in
16/16 light runs, 16/16 busy runs and 15/16 medium runs with a cut.
Home traffic passed in 16/16, 15/16 and 16/16 respectively. These seeds
are separate from the matched set and were used in prior operator work.

### Evidence and replay parameters

[Model results](loracell-controller-model.csv) contain 304 distinct four-hour
runs. The middle two hours score offers. TX times cover the entire run
in microseconds. Another 64 repeat runs collected the operator counters,
matching every common field. Missing counters are blank. The 48 second-set
runs also use the operator counters. The full 256/248 per-link admission
limits and fixed eight-frame custody window apply throughout.

* Use Python 3.11 and the [idle model](../tools/loracell_idle.py) with
  the existing schedule named by the plan column, setting its
  `short_status` field to true. Use the home's [operator case](../tools/loracell_operator.py)
  with the recorded level, scenario as mode, and replay enabled only for
  `resend`. Invoke the existing simulator with home, plan and seed.
  For the additional counters select the operator measurement function
  exposed as `baseline` in the idle model. Its `status_us` is the same
  network status counter. The combined selection was made in memory.
  No presets or simulator logic changed.
* The original 16 seeds use each home size with levels `event`, `ten`
  and `plus` on healthy links, `ten` and `plus` with repair, and
  `quiet-guard10` at `plus` healthy. Separate resend trials cover
  `ten` and `plus` healthy. Peak-load operator replays cover both
  healthy and repair. Quiet thins only home conversations.
* Check the existing [memory calculator](../tools/loracell_memory.py)
  with `size --networks 512`, then add `--padding 16 --runtime-kib 32`
  for pressure. The [region calculator](../tools/loracell_interregion.py)
  gives the additional border allowance. Roaming slots, expanded proofs,
  diagnostics and the proposed queue reduction are arithmetic sensitivities
  shown above. The code has no new allocations or enforcement.

Copyright © 2026 Jonathan Yantis. Documentation MIT. Derived CSV CC BY 4.0.
