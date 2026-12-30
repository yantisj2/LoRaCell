# LoraCell 1G · R2 queue and Wi-Fi outage test

**Use 192 records per outbound neighbor, six static Wi-Fi RX buffers and
five static TX buffers for the next HTV4 R2 trial.** This configuration
leaves an estimated 98 KiB of internal RAM under the stated pressure, just
2 KiB above the 96 KiB planning threshold. It preserved the original DM
and alarm outcomes in all 64 matched outage runs, even with a deliberately
long 500 ms buffer hold. Physical free heap remains unverified.

[Compiled controller](../tools/loracell_r2/controller.c) · [Simulator adapter](../tools/loracell_r2.py)
· [Results](loracell-r2.csv) · [Per-run data](loracell-r2-seeds.csv)
· [R2 size checks](../tools/loracell_r2/size.py) · [Earlier sizing assumptions](loracell-controller-model.md)

## What was compiled

The host builds the C11 [module](../tools/loracell_r2/controller.h) as a
shared library. Its fixed pool, free list and five lanes control admission,
expiration, expedited selection, parcel packing and rerouting removals.
The queue holds 192 records of 96 bytes. Routine sensors stop at 184.
The remaining eight positions are shared by other eligible work. At most
eight expedited objects are queued in the fast lane. A fresh parcel takes
at most one of them. Existing custody retries go first.

The same C module schedules each local Wi-Fi exchange against finite
buffer counts, including requests for earlier transfers that arrive after
a future booking. Python retains application objects by slot index and
owns topology, routing policy, link loss, the eight-frame custody window,
radio timing and endpoint receipts. Sealed payload space is priced but
payload encryption, encoding and real packet I/O do not run here.
The trial preserves 24-byte status, four custody report opportunities,
ten-second access, adaptive rescue, and a full schedule every minute.

An independent ESP-IDF v5.5.5 link probe cross-compiles this C file with
Xtensa GCC 14.2.0. Its inert entry point retains Wi-Fi AP/STA, UDP, NVS,
SPI, GPIO, UART, timer, CCM and HMAC functions without calling them. No
Bluetooth component, real SX1262 driver, operational PPS service or
complete tower application is included. The two probes differ in static
TX buffer count. Their [four TX](loracell-r2-link-4.json) and
[five TX](loracell-r2-link-5.json) link reports agree on the following.

| Cross-compiled measurement | Result |
|---|---:|
| Application image | 736,896 B |
| Space below the existing 1.25 MiB HV4 app ceiling | 573,824 B |
| Linked instruction RAM span, including alignment | 98,304 B |
| Static data span to heap start | 36,296 B |
| Largest compiler-reported frame among controller functions | 64 B |

The frames are individual function costs. They do not measure whole task
stacks. The image fits the current slot as a probe. The final image size
and runtime driver allocations cannot be inferred from the probe alone.

## Memory under pressure

All figures below are **planning allowances per primary board**.
The model keeps the larger of the linked spans and the earlier 112 KiB
instruction and 64 KiB static data allowances. It retains a further 64 KiB
for cache/system, 56 KiB for tasks, 24 KiB for radio/PPS/DMA, 16 KiB for
keys and crypto, 4 KiB for diagnostics and 32 KiB of extra runtime demand.
Wi-Fi/IP is budgeted at 40 KiB for four TX or 42 KiB for five. These figures
include the small booking calendar. Adding the fifth buffer costs a
conservative 2 KiB. Both configs also set eight dynamic RX buffers and
two cached TX entries, with PSRAM preferred for eligible allocations.
Only the static buffer counts constrain the simulated LAN transfers.

| Profile | Internal free at +32 KiB | Maximum extra runtime above nominal while retaining 96 KiB |
|---|---:|---:|
| Previous 64 KiB Wi-Fi/IP and 8 KiB diagnostics | 72 KiB | 8 KiB |
| Six RX, four TX and 4 KiB diagnostics | 100 KiB | 36 KiB |
| Six RX, five TX and 4 KiB diagnostics | 98 KiB | 34 KiB |

The linker reports 223,797 B of unused static DIRAM. The [ESP-IDF S3
memory layout](https://github.com/espressif/esp-idf/blob/v5.5.5/components/heap/port/esp32s3/memory_layout.c)
and [startup stack reclamation](https://github.com/espressif/esp-idf/blob/v5.5.5/components/heap/heap_caps_init.c)
also expose memory beyond the static segment. With a 32 KiB data cache,
no trace reservation and heap start 0x3fca4dc8, the gross post-start
span is 0x3fcf0000 minus heap start plus 32 KiB, or 340,536 B. The
[calculator](../tools/loracell_r2_report.py) limits its result by this
span after dynamic allowances. The lower planning estimate governs.
Do not add that span to the linker remainder. The 32 KiB IDF internal
allocation reserve is a heap allocation policy. It is separate from
the modeled extra 32 KiB stress demand.

Reducing eight queues by 64 records saves 48 KiB of **PSRAM**.
The 2 MiB R2 retains 852.91 KiB (41.65%) under the earlier larger-record
border scenario with all 512 network prefixes, 255 remote regions, 128
active forwarding contexts, 24 roaming histories plus staging, 768 proof
slots and 4 KiB of cold logs. Queue headers fit the existing link metadata
allowance. This is a budget for the eventual router. The compiled module
covers the queue and transfer scheduler only.

For hardware acceptance, measure minimum free internal 8-bit heap, the
largest DMA-capable free block, PSRAM low water and task stack high water
through start, retries, flash activity and outages. [ESP-IDF heap
diagnostics](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32s3/api-reference/system/heap_debug.html)
describe the runtime measurements. A 2 KiB excess over the target warrants
measurement before committing to a full feature set.

## Paired outage results

The 24-site, 28-radio ring loses the direct 0–3 backbone link for 15
minutes, with repair after 60 seconds. A trial lasts four hours with
two scored hours. Each load has 16 seeds for three-device homes and
the same 16 for four-device homes. Hold traffic, link loss and start
conditions fixed between profiles. In total 448 runs cover 64 distinct
traffic and topology cases. Repeated treatments are paired observations.

The outage subset counts all six planned DMs in each conversation
**opened during the cut**, including replies blocked or issued later.
The sender must receive a real endpoint proof within an hour of opening.
This permits recovery after restoration. Proof within 180 seconds is
measured per DM. A weak DM involves either endpoint classified weak.
The alarm subset uses reports born during the cut and the existing
three-minute deadline.

| Metric | Medium, 7,002 DMs/h | Busy, 8,439 DMs/h |
|---|---:|---:|
| Network confirmations, full scoring period | 99.68% | 99.37% |
| Network runs ≥99% | 32/32 | 28/32 |
| Confirmations for outage conversations | 68,497 / 68,802 (99.56%) | 83,019 / 83,682 (99.21%) |
| Weak DM confirmations for outage conversations | 25,884 / 26,160 (98.94%) | 31,016 / 31,572 (98.24%) |
| Weak DM proof within 180 s for outage conversations | 92.19% | 88.45% |
| Weak alarms during outage | 413 / 413 | 412 / 413 |
| Largest outbound queue | 66 / 192 | 86 / 192 |
| Queue admission drops | 0 | 0 |

These results are identical for the original Python controller, four TX
through 100 ms of buffer hold, and five TX at 500 ms. The audit checks
the matched input hash, outcome hash covering individual scored DM
deliveries, proofs and alarm times, sensor and group counts, RF time,
retries, outage forwarding and backhaul counts. Aggregate equivalence
does not guarantee 99% to weak clients. The busy weak group still
missed 556 proofs in outage conversations.

### Where the smaller buffer pool breaks

The original model serializes LAN exchanges at 3 ms each including a
reply, 0.1% loss per attempt and up to three attempts. The compiled
model occupies one TX and one RX buffer per attempt through completion
plus a fixed release delay. Waiting for buffers must fit the existing
staging or delivery deadline. The delay is a synthetic pressure test.
It does not change the propagation delay or add Wi-Fi background clients.

| LAN profile across 64 cases | Peak paired buffers | Missed LAN transfers | Runs matching original outcome times |
|---|---:|---:|---:|
| Four TX, six RX, immediate release | 1 | 0 | 64/64 |
| Four TX, six RX, 40 ms hold | 4 | 0 | 64/64 |
| Four TX, six RX, 100 ms hold | 4 | 0 | 64/64 |
| Sixteen TX, ten RX, 500 ms hold | 5 | 0 | 64/64 |
| Four TX, six RX, 500 ms hold | 4 | 3 | 63/64 |
| Five TX, six RX, 500 ms hold | 5 | 0 | 64/64 |

At 500 ms, four TX lost 13 net busy confirmations over the full scoring
period relative to the wide-buffer control. The outage cohort gained
six confirmations while its three-minute proof count fell by 35.
The service order changed after a missed transfer. This sensitivity
does not estimate the frequency of such stalls in real drivers.

## Reproduce

Use Python 3.11, a C11 host compiler and the repository's existing
simulator modules. The shared object is built in a temporary directory.

```sh
python3.11 -B tools/loracell_r2.py --workers 12 > /tmp/r2-seeds.csv
cmp /tmp/r2-seeds.csv docs/loracell-r2-seeds.csv
python3.11 -B tools/loracell_r2_report.py > /tmp/r2.csv
cmp /tmp/r2.csv docs/loracell-r2.csv
python3.11 -B -m unittest discover -s tools -p 'test_loracell_r2.py'
```

The report reads the retained seed file and the two link reports.
The [tests](../tools/test_loracell_r2.py) exercise saturation, expired
record reuse, differential packing, out-of-order scheduling, buffer
deadlines and live integration. For the link checks use the activated
[ESP-IDF v5.5.5 environment](ptob-sources.md#boards) with the ESP32-S3 toolchain.

```sh
python -B tools/loracell_r2/size.py --tx 4 > /tmp/r2-link-4.json
python -B tools/loracell_r2/size.py --tx 5 > /tmp/r2-link-5.json
```

No operational image, signing key or hardware access is required.
The probe discards temporary compiler output and retains a size report.
No frozen v1 files, target defaults or partition tables changed.

Copyright © 2026 Jonathan Yantis. Code and documentation MIT. Derived
[trial data](loracell-r2-seeds.csv), [summary](loracell-r2.csv) and both
link reports CC BY 4.0.
