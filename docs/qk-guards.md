# How much guard time does QK data need?

Offline simulation · Jonathan Yantis · MIT · Generated CSV data CC BY 4.0

**Test a 30 ms data guard first with completion events and a warm oscillator during scheduled bursts.** Keep the 90 ms control allowance and the existing 10 s QK beat. A 30 ms data guard lets the short-range cell offer 24 express uplinks, eight of them protected. A 20 ms guard buys another eight opportunities. The smaller gain in timely deliveries makes that a second experiment. No board has been qualified at either setting.

The [conversation and capacity study](qk-conversations.md) uses this 30 ms guard and accounts separately for sensor, chat and control traffic.

## Where 90 ms came from

The [early cell sketch](qk-cell.md) budgeted 10 ms of TX overhead, 30 ms of turnaround and processing, and 1 ms of boundary uncertainty. The [v1 slot sizes](qk-v1.md) later left at least **93.728 ms** beyond the modeled RF burst. The [scale study](../tools/qk_scale.py#L55) used a round 90,000 µs minimum, retained by the [bridge](../tools/qk_bridge.py#L58), [profiles](../tools/qk_profiles.py#L72) and [beat](../tools/qk_beats.py#L53) models. This was scheduling slack chosen in the simulation. It has no measured SX1262 basis. Neither carrier launch allowances nor the 5 µs synchronization cutoff determine it.

### Chip and board evidence

[Semtech SX1261/2 Rev 2.2, pp. 55–56, Table 8-2](https://w2.electrodragon.com/Chip-dat/SemTech-dat/SX1262-dat/DS_SX1261_2%20V2-2.pdf#page=55) measures from the end of an SPI command at NSS rising to BUSY falling. RX is then ready or TX preamble starts after the ramp. These are typical values. The table gives no direct TX → RX bound. Leave IRQ handling, host scheduling, buffer copies and retuning outside these chip figures.

| Starting state | To RX | To TX |
|---|---:|---:|
| RX | — | 92 µs |
| Frequency synthesis | 41 µs | 76 µs |
| Crystal standby | 62 µs | 105 µs |
| RC standby, before external oscillator delay | 83 µs | 126 µs |

Both drivers program a DIO3 delay of 320 × 15.625 µs = **5 ms** and fallback 0x20 (RC standby). [Semtech p. 87](https://w2.electrodragon.com/Chip-dat/SemTech-dat/SX1262-dat/DS_SX1261_2%20V2-2.pdf#page=87) explains how to pay this on oscillator activation by entering crystal standby early. Staying warm across packets would require preserving that state through fallback and subsequent standby commands. A prewarmed client can still sleep between its scheduled windows. The Nordic TX ramp code 0x02 selects 40 µs. We did not add a second ramp to the table times.

- **Heltec WiFi LoRa 32 V4 (HV4).** The [passive driver](ptob-sources.md#radio-timing) uses queued 2 MHz SPI, one-tick sleeps on BUSY, a 30 ms fault deadline and 5 ms SPI waits. The [shared worker](ptob-sources.md#radio-timing) runs on core 1 and can wait two ticks between passes. [Defaults](../firmware/w12/sdkconfig.defaults) set 1 kHz ticks and pin the NimBLE host to core 0. The driver permits RX operations only. Its 128-byte local receive copy and current command allowlist cannot run this proposed tower workload.
- **Nordic T096 and HT1.** The [shared driver](ptob-sources.md#radio-timing) uses 8 MHz asynchronous SPI, a 1 ms sleep while BUSY is high, a 30 ms BUSY deadline and a 10 ms DMA timeout. [Selected TX preparations](ptob-sources.md#radio-timing) already allow early oscillator startup. HT1 uses DIO2 RF switching. T096 also controls a front end. The [Zephyr controller priorities](https://docs.zephyrproject.org/latest/services/connectivity/bluetooth/bluetooth-ctlr-arch.html#execution-priorities) motivate testing interruptions on the single CPU. The [ESP32-S3 priority guidance](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/performance/speed.html) also leaves room for interference on a dual-core host.

Fault timeouts, the maximum duration of a complete V4 worker pass, [Nordic preparation telemetry](ptob-sources.md#radio-timing) and [fixed500 packet event offsets](ptob-sources.md#radio-timing) measure different intervals. None supplies a distribution of packet-end to next-ready edges under a specified BLE load.

## Turn simulation

The [simulator](../tools/qk_guard.py) replays RX → TX, RX → RX, TX → RX and TX → TX from a completion indication through the next command and software confirmation of readiness. A usable guard must also cover the residual boundary allowance. Senders have sealed packets ready in host memory. Every turn changes frequency and reprograms the PHY. RX retirement includes a FIFO copy. TX includes the BW500 workaround and a FIFO write. RX → TX costs 14 SPI transactions. We leave the cold reset, calibration, durable storage and BLE parcel processing off this path.

- Stress sizes are 216 B each way on V4 and 160 B RX / 152 B TX on Nordic. These envelope the proposed data slots. Larger management packets retain their controls. Model wire time at the configured clock plus 26 µs per V4 transaction, conservatively using the [ESP-IDF interrupt/DMA example](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/spi_master.html#transaction-duration) as additional overhead. Assume 20 µs on Nordic, 10–25 µs BUSY for intermediate writes, 10 µs to observe completion, 20–100 µs dispatch, 100 µs bookkeeping and 50 µs front-end work (15 µs on HT1). Preserve 1 ms per turn for propagation and boundary uncertainty.
- **Polling** assumes every write exposes BUSY to the worker, including the final command. Use random tick phase and 0–2 ms initial wait on V4, and 1,031 µs per Nordic sleep. This deliberately stresses the polling loop. **Event RC** uses completion notifications, still paying the oscillator delay once. **Event warm** keeps the oscillator running. Both event paths are proposed designs.
- **Active BLE** makes the host unavailable for 250 µs on V4 or 600 µs on Nordic every 15 ms. **Heavy BLE** assumes 1 or 2 ms respectively every 7.5 ms. These are synthetic CPU interruptions. The [7.5 ms](ptob-sources.md#radio-timing) and [15 ms](ptob-sources.md#radio-timing) connection intervals have examples in this repository. Radio event duration and blocked CPU time can differ. SPI wire time and chip BUSY can advance during these interruptions.
- **Stall** adds a full 8 ms penalty if the modeled work intersects one 8 ms pause each second. Also test 2 ms extra CPU work, and separately extend the pause to 20 ms. This additive stress does not simulate individual timeout recoveries. A real DMA fault may lose an entire slot even with a long guard.

### Results with BLE enabled

Each board, workload, path and direction has 20,000 random phase trials with seed 1710. The table gives RX → TX, the slowest direction. All times include the 1 ms reserve. Active and heavy columns show p99.9. The last columns show **sampled maxima** with heavy BLE, the stated pause and 2 ms of extra work.

| Board | Path | Active ms | Heavy ms | 8 ms stall + work | 20 ms stall + work |
|---|---|---:|---:|---:|---:|
| V4 | Polling | 18.66 | 20.07 | 29.95 | 41.99 |
| T096 | Polling | 16.00 | 19.57 | 31.37 | 43.37 |
| HT1 | Polling | 15.96 | 19.52 | 31.34 | 43.34 |
| V4 | Event RC | 9.16 | 10.89 | 20.90 | 32.91 |
| T096 | Event RC | 7.83 | 11.20 | 21.17 | 33.19 |
| HT1 | Event RC | 7.79 | 11.16 | 21.17 | 33.17 |
| V4 | Event warm | 4.14 | 4.89 | 14.90 | 26.90 |
| T096 | Event warm | 2.81 | 4.21 | 14.21 | 26.21 |
| HT1 | Event warm | 2.77 | 4.17 | 14.17 | 26.17 |

With the 8 ms pause and extra work, pooling three boards and four directions gives 240,000 turns per path. Polling missed **213** deadlines at 30 ms and zero at 35 ms. Event RC missed **377** at 20 ms and zero at 25 ms. Warm missed **2,874** at 10 ms and zero at 15 ms. The latter leaves only 105 µs beyond the largest sample. Increasing the pause to 20 ms produced 5,610 warm misses at a 20 ms guard and zero at 30 ms. Event RC missed 3,629 at 30 ms and zero at 35 ms. These counts weight directions equally and do not estimate packet loss in a deployed cell.

A stable slot can repeat a bad phase. Hold each slot at the same offset for three 10 s beats. A 7.5 ms BLE period visits three phases while a one-second host pause stays aligned. With the 8 ms pause, extra work and warm radio, **2,722 of 240,000** sequences missed all three 10 ms deadlines. None missed all three at 15 ms. Move stalled clients to a different time within the beat before interpreting repeated local deadline failures as a weak RF link. Record missed preparation separately from failed decodes.

## What to do with the saved time

The [network sweep](../tools/qk_guard_runs.py) uses the [24-site workload](qk-airtime-options.md) with BLE extensions, MR/IP core, 1,728 clients and zero extra link margin. The 13 layouts each ran two workloads, four seeds and four hours per seed, totaling **416 simulated network-hours**. Each row saw 9,598 venue offers per workload. One spreads them over 128 seats. The other selects four repeat speakers. Keep the 10 s beat, PPS, 90 ms grant and management allowances, 400 B/s BLE with two 560 ms staging windows, sensor primaries and 1,800 s rolling site ceiling. The largest planned burst is 369.152 ms and the minimum channel reuse separation exceeds 10 s.

These results assume the radio meets each deadline. They isolate scheduling gains. Synthetic late-turn counts above are **not** injected as independent packet losses. The sites, clients and links have different turn patterns and correlated stalls. Fractions within 60 s count every offer. The p95 range covers delivered posts per seed. The sensor column measures readings reaching the core across the spread workload, out of 141,312.

| Guard | SR uplinks / protected | Frame ends | Spread ≤60 s | Spread p95 | Four speakers ≤60 s | Sensors at core |
|---:|---:|---:|---:|---:|---:|---:|
| 60 ms | 12 / 4 | 9.612 s | 84.93% | 88–135 s | 95.03% | 99.20% |
| 30 ms | 12 / 4 | 8.172 s | 85.13% | 94–123 s | 95.00% | 99.18% |
| 40 ms | 20 / 6 | 9.578 s | 91.72% | 71–84 s | 94.79% | 99.14% |
| 35 ms | 22 / 8 | 9.632 s | 92.43% | 66–75 s | 94.63% | 99.21% |
| **30 ms** | **24 / 8** | **9.516 s** | **92.73%** | **64–76 s** | **94.91%** | **99.18%** |
| 25 ms | 28 / 8 | 9.549 s | 93.44% | 64–72 s | 94.31% | 99.18% |
| 20 ms | 32 / 8 | 9.556 s | 93.53% | 59–80 s | 94.73% | 99.24% |
| 15 ms | 32 / 12 | 9.537 s | 93.38% | 63–71 s | 94.39% | 99.20% |
| 5 ms | 24 / 8 | 8.113 s | 92.22% | 66–80 s | 95.16% | 99.19% |

Going from 60 to 30 ms with unchanged counts frees **1.440 s per beat**. Doubling uplinks uses 1.344 s of it. The 30 ms, 24-uplink plan delivered 8,900 venue messages in a minute versus 8,152 initially. It delivered 9,581 eventually versus 9,586 initially. Network collision attempts fell from 18,231 to 13,382. The busiest site transmitted 433.063 s in a rolling hour. Additional uplinks use client airtime. They leave the tower TX count unchanged.

Weak regional listener delivery moved from 96.00% to 96.05%, weak private delivery from 95.01% to 95.02%, and weak sensor delivery from 97.14% to 97.07%. The four-speaker case still had a 383 s p95 in its worst population. With only four populations and no added link margin, there is no evidence of a general weak-link improvement. The clear benefit is less contention among many senders. A 20 ms plan with 32 uplinks adds only 77 more timely messages over 30 ms with 24.

### Trial policy

Keep 60 ms as the comparison for polling. Test 35 ms if using completion events with RC fallback. Test 30 ms with event-driven warm bursts. Only try 20 ms after quantifying host stalls. A 15 ms warm guard was close to the modeled limit with extra CPU work. A 5 ms guard is a capacity sensitivity only. Keep the guard common within a published plan, prepare encrypted payloads early, return to sleep outside scheduled client blocks and skip a late launch. Never take time from the next owner. Do not change RF profiles solely because a local deadline expired.

A future authorized bench test should timestamp DIO1 RxDone or TxDone, worker wake, each NSS and BUSY, DIO3, RF switch and the next ready edge against the same counter. Check RF onset independently and verify RX capture with an arriving preamble. Exercise all four directions at maximum payload, frequency and SF changes, both cold and warm, with BLE disabled, connected, scanning or reconnecting, and carrying backhaul. Sweep the phase against PPS. Include overruns, skipped slots, timeouts, BLE delivery and clustered losses. Report per-board sample counts, tails and worst runs before setting a hardware guard. No firmware targets or hardware were changed in this study.

## Reproduce

Run from the repository root with Python 3. The defaults use 20,000 phases per row and network seeds 1710, 1711, 83171 and 83172. The locked report scores the minimum duration across each triplet, so a late count requires all three turns to exceed the guard. Use `--ble-us INTERVAL BLOCK` to substitute measured CPU blocking times in microseconds.

```sh
python3 -B tools/qk_guard.py > /tmp/qk-guards.csv
python3 -B tools/qk_guard.py --loads heavy stalls --extra-us 2000 > /tmp/qk-guards-extra.csv
python3 -B tools/qk_guard.py --loads stalls --pause-us 20000 --extra-us 2000 > /tmp/qk-guards-long.csv
python3 -B tools/qk_guard.py --loads stalls --extra-us 2000 --locked > /tmp/qk-locked.csv
python3 -B tools/qk_guard.py --geometry > /tmp/qk-frames.csv
python3 -B tools/qk_guard_runs.py wide > /tmp/qk-wide.csv
python3 -B tools/qk_guard_runs.py hot > /tmp/qk-hot.csv
python3 -B tools/qk_guard_runs.py wide --case 30 24 8 --seeds 1710
python3 -B tools/qk_beats.py --air-plan shield60 --guard-case 30 24 8 --elastic quiet --paired-shadow --hours 4 --start-hour 17 --talkers 0 --seed 1710
python3 -B -m unittest discover -s tools -p 'test_qk*.py'
node tools/test_qk_envelope.mjs
```
