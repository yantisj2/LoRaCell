# QK cell v1 experiment

Design and host simulation only · Jonathan Yantis · MIT

**Start with a single independently PPS-backed Heltec V4 tower, SX1262 Nordic clients and the sensor frame.** Use 64 as a simulation limit. Begin eventual bench work with a few devices. Keep BLE, replace the existing LoRa workload as a unit in a future trial image and avoid dynamic plan changes during early qualification. No target has been prepared or qualified by this work.

[Compare frames and public workloads](qk-scenarios.md) · [Regional backhaul and dwell](qk-regions.md) · [Shared fallback and transport](qk-sharing.md) · [Client receipts and groups](qk-delivery.md) · [Dedicated baseline](qk-cell.md)

## Scope for the first implementation

- One half-duplex radio per tower. One qualified local PPS and a valid associated seconds source per tower, including future towers. Inhibit timed transmission when timing is unknown or invalid. No time transfer between towers. Keep the 1 µs target and 5 µs gate. This study does not qualify a clock.
- Discover locally, authenticate admission with a unique device PSK, assign a tower-local eight-bit ID, a lease generation and at most four lanes. Keep the [original renewal and restart rules](qk-cell.md#registration-and-renewal). Limit the trial to 64 authorizations including parked clients. Reserve four for movement or late arrivals in an operating trial. Simulations deliberately fill all 64. Never pin a production mesh or resume with a new tower on old credentials.
- Encrypt and authenticate application traffic with ChaCha20-Poly1305, full 16 B tag and 8 B protected link control. Direct sensor data can terminate at a trusted tower. Keep a distinct endpoint envelope for private messages and verified receipts. Use separate keyed frequency schedules for control, primary, fallback and parked opportunities. See [confidentiality and airtime](qk-sharing.md#confidentiality-and-airtime).
- Default sensor success means durable custody via the signed alternating-bit page. No per-reading return message. Default live streams use no individual ACK. For an important one-time packet, request [a verified receipt from the destination](qk-delivery.md#what-the-sender-learns). Keep a stable ID through retries. A timeout means unknown delivery. In v1 admit verified peer traffic only when both ends can carry the unfragmented request and response. Never downgrade silently.
- The first transport experiment can run with one tower and local delivery. IP forwarding, external receivers, multi-cell handover and dual radios are independent later tests. Simulating a feature does not make it a firmware prerequisite.

## The first frame

Retain 18 ten-second beats. QK uses the start of each beat. Beat 0 contains feedback and downlink. Beat 9 contains admission. Use the other 16 for the following rows, each opening at +1.2 s and closing before +8.8 s. One epoch is 180 s.

| Segment | Sensor frame | Rule |
|---|---|---|
| Primary | 9 × 180 ms per row | 4/2/2 slots for three near-to-medium groups of 16 clients each, then one slot alternating between eight SF8 and eight SF9 clients |
| Shared fallback | 2 × 260 ms per row | Pair members alternate ownership by absolute epoch. One attempt per client per epoch in this set. |
| Expansion | 2 × 260 ms per row | Signed current-page bit enables only complementary owners. Four accepted alternates open it for three epochs, renewable. |
| Timed wait | 8 × 220 ms per epoch for 16 parked seats | Distribute one per selected row after both banks. Use SF9 with up to 64 B total in this distinct slot. Expand with parked population. |

The primary index is `9 × row + offset`. Spread one client's extra primaries across rows. In row r the first set serves pairs r and r+16 among 32 pairs. Each pair stays within one PHY and payload class. Even epochs give the ordinary opportunity to the even member. Missing expansion permission never displaces that member. Authenticate the original lane under the current owner. The parked schedule is separate. A device uses one mode at a time.

The longest row with one parked position takes **2.880 s of 7.6 s**. Per epoch 144 primaries reserve 25.92 s. Paired fallback reserves 8.32 s normally and 16.64 s expanded, versus 37.44 s for one 260 ms backup per lane. Eight parked positions cost 1.76 s. Preserve room for missed deadlines, coexistence and alternate frame experiments. Reclaim idle allocations only after the signed transition described in [timed wait](qk-scenarios.md#timed-wait).

Start an access study with eight SF7 requests of 150 ms and eight SF9 requests of 200 ms at beat 9 +2.0 s. Keep [bounded randomized backoff](qk-cell.md#join-storms) and carry the slot request in registration. Those original join results used twice as many opportunities. Do not assume those acquisition times for this smaller option. Parked clients do not rejoin after ordinary silence.

| Plan | Primary SF by cohort | Fallback SF | App bytes by cohort | Maximum app B / epoch | Primary RF at full payload |
|---|---|---|---|---:|---:|
| Start | 7/7/7/8/9 | 9/9/9/9/10 | 64/64/64/32/16 | 8,576 | 7.065 s |
| Fast experiment | 5/6/7/8/9 | 7/8/9/9/10 | 128/96/64/32/16 | 13,696 | 5.381 s |

The faster plan offers 59.7% more application bytes with 23.8% less modeled primary RF at the respective maxima. Both leave at least 93.728 ms beyond modeled RF in primary and alternate slots. The parked slot leaves 103.008 ms at 64 B. These are scheduling allowances. They do not bound firmware or radio latency.

Use 500 kHz, 4/6, LDRO off, explicit header, CRC and 12 symbols of preamble for cell data. Preserve QK's distinct timing packets. Begin on SF7 where measured bidirectional margin supports it. Use weaker-link profiles only with an adequate control path. Enable SF5/6 in a reviewed fast plan after measuring losses under load. Weight calibrated lower-tail uplink RSSI, SNR, missing packets and successful return pages. The provisional 12 dB margin is a test point. Stay on the current allocation through short fluctuations. Never change a slot's profile locally.

The bare page for 144 lanes uses 114 B. Add 8 B for 64 parked receipt bits even if few are active. The 122 B page costs 117.648 ms including the original 10 ms reserve, or 107.648 ms of RF. The 154 B page with multicast commitment adds 24.576 ms. Debit the increment from the same 240 ms optional allowance as grants and messages. With the original reserve, 21 full control groups cost **7.510608 s of cell service**. The timing carrier has a separate ledger. See [configurable budgets and scaling](qk-airtime.md).

## What the stress model says

These rows use [the 64-client layout model](../tools/qk_v1.py), without parking, at full grant count and a 114 B page. For each seed, 24 trials use the [shared-cell loss assumptions](qk-sharing.md#reproduce), two explicitly negative primaries, then the shared alternate and 2/4/8 backoff after the fourth attempt. Fractions below include losses and superseded samples. The hour-long fade affects the whole cell. Seed 1710 is shown.

| Scenario | Start | Fast |
|---|---:|---:|
| Normal, staggered nine-minute per-lane samples | 55,259 / 55,296 | 55,254 / 55,296 |
| All 64 fail two primaries together, delivered by +18 min | 94.92% | 93.55% |
| One sample per client every nine minutes, born in fade | 9,696 / 10,259 | 9,520 / 10,259 |
| One per lane, born in fade | 21,834 / 23,056 (94.70%) | 19,080 / 23,056 (82.76%) |
| Same, plus five lost receipt pages | 84.95% | 71.03% |
| Same fade, head rescues half the non-common failures | 99.31% | 98.07% |

For the start plan the sustained per-lane case fell to 83.30% with no expansion. Permanent per-device fallback reached 95.19%. The second seed gave 94.48% and 82.22% for the two expanding plans. Fast carried 1,772,752 B versus 1,310,576 B during the primary-seed fade because the offers were larger. Choose which metric matters before promoting a plan. Do not infer a field range from these inputs.

## Compatibility and memory gates

The repo identifies HTV4 as [HV4](ptob-sources.md#boards). The board and radio profile need separate verification.

| Point to check | Consequence for the eventual trial |
|---|---|
| V4 front end | [Heltec's revision log](https://wiki.heltec.org/docs/devices/open-source-hardware/esp32-series/lora-32/wifi-lora-32-v4/hardware-update-log) identifies the KCT8103L and GPIO5 change. The repo distinguishes GC1109/GPIO46 from KCT8103L/GPIO5. Confirm exact assembly, GNSS and PPS continuity before selecting any front-end behavior. The documented passive path does not establish safe tower TX. |
| Nordic clients | Treat [T096](ptob-sources.md#boards) and [HT1](ptob-sources.md#boards) as examples pending selection. T096 has a separate FEM and uncorrected post-amplifier RSSI. HT1 uses DIO2 RF switching and its own reset cutoff. Do not copy pin control, gain correction, drive or cutoff logic between them. |
| LoRa interoperability | [SX1261/2 §6.1](https://uelectronics.com/wp-content/uploads/2022/12/Datasheet-LoRa-SX1262.pdf#page=38) recommends 12 preamble symbols for SF5/6. Legacy SX1276 SF6 is incompatible with SX1262 SF6. Check the exact sync word, header, payload limit, IQ polarity, SF, coding, bandwidth, CRC and LDRO on each end. Test 40/48/56/64/88 B, active control sizes and maximum grants in both directions. |
| Modulation and retune | Apply the [500 kHz TX workaround, §15.1](https://uelectronics.com/wp-content/uploads/2022/12/Datasheet-LoRa-SX1262.pdf#page=105) before each TX, including after reset. Compare [the existing Nordic reference](ptob-sources.md#radio-timing) and [Semtech driver](https://raw.githubusercontent.com/Lora-net/sx126x_driver/master/src/sx126x.c). Verify TCXO readiness, calibration, BUSY and DIO1 transitions, stale IRQ clearance, front-end switching, RX timeout, CRC failures and late-slot aborts. Keep independent TX cutoffs. |
| BLE and memory | Retain BLE for measurement. Measure retune tails, stack high-water marks, crypto latency, flash stalls, missed PPS and RX drops with BLE active. The repo S3R2 has 2 MB PSRAM. Keep time-critical state in internal memory given [cache-disabled restrictions](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/external-ram.html#restrictions). The [nRF52840](https://www.nordicsemi.com/Products/nRF52840) has 256 KB RAM total. The T096 build guide has a 1 KiB minimum unallocated floor. Neither number gives available cell memory. |
| Regional RF | The assumed grid uses 400 kHz spacing for 500 kHz settings. Adjacent nominal bandwidths overlap. Measure filters, edge channels, near/far blocking, power and spectral occupancy, including the actual FEM and antenna. Validate the applicable grant and [47 CFR §15.247](https://www.law.cornell.edu/cfr/text/47/15.247) or local equivalent. A keyed permutation and the modeled budget cannot establish compliance. |

For the future client RAM exercise, start with fixed pools. Two 256 B radio buffers, four 152 B immutable pending frames, four 128 B waiting samples, three 64 B group records, four 64 B receipt/duplicate records and 512 B of schedule state sum to **2,592 B**. This is a sizing sketch. It excludes stacks, key storage, crypto workspaces, driver, BLE, durable journal and RTOS costs. A tower ledger sketch of 64 × 128 B lease rows, 144 × 32 B lane rows, 64 × 128 B queued jobs and four 256 B buffers is 22,016 B before similar exclusions. Do not retain a whole-cell map on a Nordic client. Bound outstanding jobs and admit only space-backed custody. Use durable deduplication, counter range reservation and a reviewed wear budget. Never erase protected data to obtain room.

After separate authorization, measure packet error and timing of transitions with each revision, PHY, payload, power and direction. Include quiet, busy BLE, missed pages, lost PPS, reset during custody and weak-page / strong-uplink asymmetry. Retain all attempted, suppressed and failed events. For an initial statistical screen, zero failures in 300 independent attempts gives a one-sided 95% binomial upper failure bound of about 1%. Correlated failures require multiple sites, times and load conditions. The [historical fixed500 observations](ptob-sources.md#radio-timing) used SF11 and 4/8. They do not qualify this profile.

Run `python3 -B tools/qk_v1.py` and `python3 -B tools/qk_v1.py --seed 83171` with NumPy 1.22+. Each emits 111 records. The service cases separately use the [two-cell delivery model](qk-delivery.md#experiment-boundaries), also comparing SF7-only private downlinks with the fast mix. The [scenario runner](qk-scenarios.md) needs only the Python standard library. Code and documentation are MIT. Model output and derived datasets are CC BY 4.0, Jonathan Yantis.
