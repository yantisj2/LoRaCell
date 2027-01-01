# QK-TDMA two-board bench

**Development only.** The HTV4 tower runs the isolated bench. A new T096 build starts over USB and returns to its resident bootloader on a missed host reply or an explicit idle request. A saved diagnostic visit can resume listening on battery after restart. [Startup and recovery](#nordic-startup-and-recovery) describes how to repeat those checks. See [bench results](two-node-results.md) for the measured scope.

For a quick check on the calibrated bench, use the [two-way timing procedure](#ten-second-timing-check-without-client-pps). See [QK5 carrier scheduling](#qk5-carrier-scheduling-on-the-nordic) for the 50% airtime experiment. This is a radio and scheduler experiment. It does not implement network admission, a subscriber directory, the full QK timing exchange, encrypted user traffic or routed DM delivery. Keep this separate from the [receive-only diagnostic](htv4-diagnostic.md) and the [modeled regional calendar](qk-regions.md).

For live client link counters and tower-only replay, use the [diagnostics CLI](loracell-core/diagnostics.md). The lab profile uses QKA for authenticated tower activation for a [battery-powered client](loracell-core/diagnostics.md#authenticated-field-visit) after local preparation. QK9 still requires both consoles. The extra records occupy synthetic payload padding on an explicitly armed pair. Client reporting is off on boot and on the ordinary QK5–QK8 calendars.

## Verify without hardware

From the repository root with Python 3.11 and a C11 compiler, run

```sh
python3.11 -B firmware/pair/test.py
```

The [replay](../firmware/pair/replay.c) runs the same [scheduler](../firmware/pair/pair.c) and [plan decoder](../firmware/pair/plan.c) as both targets. It captures bytes from the source, feeds them to the destination and passes the resulting receipts back through the source receiver. This works because each data packet has a fixed time regardless of receipt success. The virtual radio checks the programmed frequency word, packet format, receive window and spreading factor. Its clock, receive power and interrupt times are synthetic.

The clean case covers the full 6 × 32 matrix in both directions. Negative tests inject CRC failure, altered bytes, a lost receipt, a dropped log entry and interrupted PPS. The checks also compare airtime with [the simulator](../tools/qk_cell.py) and reject repeated channels or invalid start times.

## Read the original schedule

| Parameter | Bench setting |
| --- | --- |
| Radios | One SX1262 at each end, HTV4 V4.3 S3R2 and T096 HT-n5262G |
| Time | Each uses its own GNSS fix and rising PPS edge. The host selects a future UTC multiple of 10 seconds. |
| Half-second exchange | 40-byte test packet at +80 ms and 16-byte conditional receipt at +340 ms. Repeat at +580 and +840 ms. |
| PHY | SF5 through SF10, 500 kHz bandwidth, 12-symbol preamble, explicit length, CR 4/6, payload CRC, low data rate optimization off |
| Channel plan | 902.6 to 927.4 MHz in 800 kHz steps. The host ranks the 32 indices with HMAC-SHA256 and a fresh random key. Only the order and run ID go to the boards. |
| Occupancy | A transmitter revisits a center after 16 seconds. The longest modeled packet is 160.256 ms. Separate runs have a cooldown. |
| Power | SX1262 drive setting of −9 dBm. The external front end and antenna change radiated power. |
| Stop conditions | Bounded packet count, stale fix, missing or irregular PPS, late preparation, radio error or USB abort. No automatic retransmission. |

Each half-second has a data opportunity and a receipt opportunity, with the receipt 16 positions away in the permutation. The spreading factor advances an extra step after each 32-packet traversal. Each run uses a fresh ID and 192 planned exchanges for one full matrix. Empty slots still consume sequence positions. The receiver checks the complete expected test packet before replying. Only a matching return packet at the origin counts as a confirmation. This test receipt is a single-hop response to a synthetic packet. It supplies no identity authentication or human read indication.

## Tight turnaround and PPS checks

The three earlier calendars use local PPS on both devices. The host must select the same version for both radios. Use the keyword `version` in [capture.run](../firmware/pair/capture.py) with already verified exclusive ports. There is no device selector in this tool. The same frequency, power, duty, recovery and abort controls apply to all three calendars.

| Version | Data | Conditional return |
| --- | --- | --- |
| 1 | Original fixed 40-byte test sweep | +260 ms |
| 3 | 40 bytes, SF5–10 across all centers | Modeled data airtime +30 ms |
| 4 | HTV4 downlink. Every twentieth data packet uses a QK physical profile | Modeled data airtime +30 ms |

Version 4 sends the first carrier at +80 ms, repeated every ten seconds. Each 18-beat cycle starts with 108 bytes at SF8 4/7, uses 76 bytes at SF8 4/6 on beat nine and 76 bytes at SF7 4/6 otherwise. All are BW500. Synthetic contents test the timing of the three waveforms. Other turns continue to exercise the link. With a stride of 20 through a 32-center permutation, the carrier subset visits eight centers per run. Randomize the order again on subsequent runs. The full data and reply sweeps cover all 32 centers. The reduced channel set and synthetic packets do not implement QK authentication, encrypted timing reports or a client clock service.

A 30 ms guard here means time from nominal end of data to the next scheduled transmit command. Turnaround includes changes of channel, direction, modem parameters and variable receipt length on a warm radio. The sender goes into receive 15 ms before the scheduled reply. The actual gap after the radio signals completion is less than 30 ms because the model starts at the command. The test retains idle space between exchanges. It does not measure sustained regional occupancy.

### Timing records

Both boards record physical PPS and DIO1 on a shared local counter. The HTV4 uses 80 MHz MCPWM capture and the Nordic uses 16 MHz TIMER4 through GPIOTE and PPI. TIMER3 remains the Nordic coarse scheduler. The previous PPS interval scales deadlines. On the Nordic a hardware compare requests chip-select release and forks to a timer capture. The recorded 0–1 µs bracket describes the hardware task. No wire probe observes the pin. HTV4 brackets the GPIO command with software-triggered readings of the same counter as PPS. Ordinary logs use integer microseconds.

An additional `F` row follows each `E` row for versions 3 and 4. It contains run ID, sequence, raw PPS tick, previous period in ticks, data header and completion ticks, and receipt header and completion ticks. Only valid receptions with matching data use HeaderValid. TxDone and RxDone are measured separately. Take unsigned differences modulo 2³². Do not bridge missing evidence or use USB arrival times.

~~~sh
python3.11 -B firmware/pair/soak.py first.jsonl second.jsonl
python3.11 -B firmware/pair/phase.py calibration.jsonl holdout.jsonl
python3.11 -B firmware/pair/shadow.py calibration.jsonl holdout.jsonl
~~~

[Soak scoring](../firmware/pair/soak.py) takes completed traces in chronological order. It counts airtime once per transmission, including unconfirmed sends. Allow for pauses between runs. [Phase scoring](../firmware/pair/phase.py) freezes a median correction per direction and spreading factor in the first trace. It uses the transmitter's hardware TxDone minus modeled airtime as a launch proxy. Receiver HeaderValid and RxDone each have their own correction. The held-out phase residual includes transmitter and receiver timing, the RF path and both GNSS references.

Clock prediction is a separate offline test. The Nordic free-running header ticks and the corresponding corrected tower times enter a robust line fit over at most twelve confirmed samples. Each subsequent good packet releases the previous capture only if it is within three opportunities. The test assumes reports can be conveyed. No actual delayed report is authenticated. The output predicts the Nordic's clock at each PPS edge **before** applying that second's packets. Receiver PPS supplies the scoring point only. Report warm-up and unscored seconds separately. The dense fit can use the ordinary data traffic. The carrier-only fit uses the ten-second subset. Neither result measures RF onset or an independently probed output pin.

### Four-sample clock

The [second replay](../firmware/pair/shadow.py) compiles a [small C clock](../firmware/pair/shadow.h) for the host. The primary test uses the midpoint of the 5th and 95th percentiles on the calibration sweep to center the two observed receive modes. One constant covers each direction and spreading factor. The clock takes up to four confirmed header observations and fits a straight line, reweighting errors above 500 ns twice. It requires three anchors, rejects a rate error above 50 ppm and expires at 62 seconds. The caller is responsible for monotonic counter extension, authenticated confirmation, error bounds and clearing state on a context change. For versions 1, 3 and 4, only the replay supplies those synthetic reports. The QK5 trial below sends measurement reports over the air.

A unit test perturbs a single receiver PPS observation by ten microseconds. Both predictors must detect exactly one error outside the five-microsecond band. Use the Python model to compare windows and the C replay to verify the selected algorithm. Record all unscored seconds, including acquisition. A stable bench result does not qualify holdover in a moving or temperature-changing link.

## QK5 carrier scheduling on the Nordic

The [client clock](../firmware/pair/follower.h) runs on the T096. The HTV4 schedules from its own PPS. A host supplies a fresh run ID, a common hop permutation and a future tower start. For USB launch only, the host checks three consecutive tower edges against their UTC labels and requires less than 25 ms spread in host phase. It accepts a host phase offset under 375 ms and selects a start 7–9 seconds after the labeled edge. The tower independently checks its own PPS and command window. The client opens a bounded receive window immediately. Its first radio observation establishes the epoch. Neither a client UTC label nor the host USB arrival time participates in a deadline.

* The tower sends a carrier at +80 ms every ten seconds, using the version 4 waveform cycle. Each contains the preceding three measured launch offsets. Each offset is the tower's captured TxDone relative to the scheduled command, less modeled airtime. It becomes available **after** that transmission.
* The client pairs those reports once with saved HeaderValid ticks. The previous bench calibration contributes 6,328.037 µs at SF7 and 12,726.105 µs at SF8. At least three pairs establish the fit. The newest four pairs determine the inverse mapping from tower time to TIMER4 ticks. The current carrier must pass a 4.5 µs consistency check against the expected timing before transmission. On a stable fixed schedule the client can bridge [one missed carrier](#one-missed-carrier-on-a-fixed-schedule). A second consecutive miss silences it. Failure to acquire or a rejected report ends the run. There is no fallback to local PPS.
* After three receive-only beats, each of 1–60 active beats contains the carrier and 29 exchanges. The three scheduled positions per second are +80, +376 and +680 ms. The client originates 15 data packets and the tower 14. The receiver responds only to a validated packet, on a different center, at the nominal data airtime plus 30 ms. There are no retries. Both radios use SF5–10 for data. The [fixed mix](../firmware/pair/busy.inc) stresses the scheduler and differs from a routed service workload.
* The 50% budget combines both radios, data, carriers and returns. The [host audit](../firmware/pair/carrier.py) uses the simulator airtime model and checks each ten-second beat and each transmitter's rolling ten-second total on each center. Count only completed transmissions toward the observed workload estimate. These checks cannot measure radiated power or spectrum occupancy.

Use `carrier.arm(ports, path, beats)` with the same verified, exclusively held ports and a new private path. The default selects single-beat holdover and the [two-way timing check](#ten-second-timing-check-without-client-pps) for this HTV4/T096 fixture. For a different radio or an unvalidated path, collect with `timing_fixture=None` until a calibration can be qualified. Original Nordic firmware requires `client_mode=5`. Keep both GNSS receivers fixed for a scored run. The T096 observer samples the raw PPS latch after each expected second, before that second's radio traffic. It cannot correct the fit, gate transmission or change any radio deadline. The HTV4 still requires valid navigation and PPS. The QK5 bench packets use a run ID, known contents and radio CRC. They carry no authenticated time authority.

```sh
python3.11 -B firmware/pair/test_carrier.py
python3.11 -B firmware/pair/carrier.py path/to/qk5.jsonl
```

The [host test](../firmware/pair/test_carrier.py) is also part of `firmware/pair/test.py`. It runs a synthetic 2 ppm oscillator, moves the client reference by 80 µs, then removes it. All non-observer records must stay identical. Further cases exercise a lost carrier, invalid feedback, failed acquisition and damaged logs.

For a live capture, `C` records carrier observations and feedback, `P` records the client PPS observation and signed prediction error in ns, and `L` records both ends of each exchange. The scorer reconstructs the clock with the Python model using only reports available at the time. It checks the Nordic phase output and every scheduled client transmit target. Separately, it measures the hardware compare capture against the two bracketing client PPS edges. HTV4 data and receipt commands have separate software timing brackets against their tower targets. The responder margin is the interval from its own RxDone to its scheduled return command. It differs from the nominal 30 ms guard. Missing references remain unscored and missing receipts stay in the denominator. An incomplete run, unscored active timing, error beyond ±5 µs or any lost confirmation returns a nonzero status.

The optional comparison in the output, `offline_one_miss`, holds the last usable fit for one extra beat without accepting any new report. Each trial starts from the recorded state after an armed beat. It uses the next ten reference pulses only to score predictions. It never changes firmware behavior or awards delivery credit.

### One missed carrier on a fixed schedule

The [Nordic follower](../firmware/pair/follower.h) can use its existing fit for one additional 10-second beat. The default fixed-schedule policy requires four consecutive confirmed captures immediately before the latest valid carrier. That carrier must agree with the predicted time within 2.5 µs. That threshold checks recent consistency. It cannot guarantee a bound on future drift.

A missed receive window, radio timeout or RxDone with a CRC error consumes the single opportunity. A packet with valid CRC and unexpected contents gives no permission. A subsequent missed carrier silences the client. A good carrier can resume normal service after clock and report validation. Holdover becomes available again only after the history is stable. The client does not invent a launch offset, change the estimator, consult local PPS or extend the schedule beyond the run. The existing tower image and over-the-air QK5 frames stay unchanged.

Pass `client_mode` to `carrier.arm` on the verified pair. The USB mode applies only to the T096. Modes 7 and 8 deliberately disable selected receives for testing. Beat numbering starts at zero and includes three training beats.

| Mode | Nordic behavior |
|---|---|
| 5 | Original control. Skip the entire beat when its carrier is absent. |
| 6, default | Permit one missed carrier on a stable clock. |
| 7 | Same policy. Leave RX off for the carrier at beat 5 and every seventh beat thereafter. |
| 8 | Same policy. Leave RX off for carriers 5 and 6 to exercise the second-loss stop. |

The new `C` records append client mode, IRQ flags and an injected-loss flag. The score keeps deliberately muted exchanges in the denominator and reports holdover commands, PPS errors and receipts separately. The ordinary all-receipts check still fails on a deliberately muted beat.

```sh
python3.11 -B firmware/pair/carrier_options.py
python3.11 -B firmware/pair/carrier_options.py path/to/qk5.jsonl
```

The [comparison](../firmware/pair/carrier_options.py) audits a second carrier on another center at +224 ms, using the same waveform as the primary. With a capture, a [host probe](../firmware/pair/hold_probe.c) queries the compiled estimator before each new carrier. It predicts the 29 transmit targets independently for each eligible beat and uses bracketing PPS observations only to score them. Target predictions do not imply successful transmissions.

For service use, any carryover must be limited to a previously authenticated, unexpired allocation that cannot be reassigned during the extra beat. A changing plan, handoff, revoked context, reset or unresolved epoch must prevent reuse. The bench has a fixed, preloaded calendar and does not test those service controls.

### Ten-second timing check without client PPS

Use this host-side diagnostic to screen a calibrated HTV4 and T096 pair. Both USB logs are required. The tower needs PPS. The client needs a running timer and the carrier schedule. Its PPS and GNSS records are excluded from the decision. The client can keep recording PPS for a later audit.

1. Verify the same RF chains, capture edges, fixed schedule and close-range path as the selected calibration. Use the normal verified bench ports. For a quick check set `beats=1` after the normal three training beats. Longer runs give one result every ten seconds.
2. Call `carrier.arm(ports, path, beats)`. The plan records the selected client mode and calibration (`htv4-t096-done-v1` by default). Mode 7 exercises isolated losses. Each window prints a provisional status, the number of pairs and the largest absolute offset in µs. A clean end from both boards saves a sibling `.timing.json` file. A stopped run cannot qualify a session.
3. For replay, use `python3.11 -B firmware/pair/timing_check.py --fixture htv4-t096-done-v1 path/to/run.jsonl`. A nonzero exit means at least one window needed review or the capture was invalid. The ordinary [receipt and PPS scorer](../firmware/pair/carrier.py) is separate.

The [timing check](../firmware/pair/timing_check.py) uses four hardware timestamps already captured for a data packet and its receipt. It follows the two-way principle in PToB RC8. This bench uses TxDone and RxDone on both legs. PToB's preamble and header constants cannot be used for these events. No extra LoRa frames, response delay or client clock corrections are needed. Matching is by run, sequence, payload size, SF, data and receipt centers and successful IRQs on both boards.

Convert the two counters to elapsed µs from their local transmit reference for the same exchange. The tower supplies the timer period. The client rate comes from the separation of the first and last scheduled compare targets within this beat. Orient both legs by direction even when the client sends first. Subtract the fixed forward and reverse delays before computing the offset.

```text
F = client RxDone − tower TxDone − forward calibration
R = tower RxDone − client TxDone − reverse calibration
client lateness = (R − F) / 2
change in mean path delay = (R + F) / 2
```

Positive offset means the client trigger was late. A constant common propagation delay cancels in the offset. Unequal path delays or changed modem delays can look like clock error. The lookup table freezes forward and reverse medians from an earlier PPS-witnessed 600-second QK5 run, keyed by data origin, SF and payload size. Only classes with at least 30 calibration exchanges qualify. The two uncommon SF9 sizes (44 and 75 bytes) and 106-byte SF8 data remain unscored.

| Decision | Rule for this fixture |
|---|---|
| PASS | Every scored offset is within ±3 µs, leaving an empirical 2 µs reserve inside the ±5 µs target. |
| RECHECK | Insufficient evidence, a trigger discrepancy, change in mean path delay above 1.25 µs, or a peak above 3 µs and at most 7 µs. |
| FAIL | A valid window has an offset greater than 7 µs in magnitude. |

Evidence checks take precedence. A window needs a valid tower reference and client rate, full log coverage, at least five measured pairs spanning at least 21 schedule positions, and a transmit span of at least seven seconds. Unconfirmed and uncalibrated pairs are counted separately. A pass covers only the observed pairs and never carries over into a silent beat. A recheck withholds clearance. Repeat a fresh window and inspect the path if ambiguity persists. The reserve is a bench screening choice. A shifted bench placement produced a 1.79 µs discrepancy against PPS. The earlier 1 µs screen missed one synthetic fault in that trace. The radio limit remains ±5 µs. A new board family, RF chain or propagation environment requires independent validation. This checks relative command timing. Radiated RF onset, independent UTC accuracy and network-wide certification are outside its scope.

### Compare longer soaks and investigate loss

For a longer test, collect multiple 60-beat blocks. Close each with a clean end on both radios, verify idle and allow at least 13 seconds of cooldown before rearming. Use a new capture path and permutation for each block. The active denominator excludes training, cooldown and time between blocks. Report any stopped starts separately.

```sh
python3.11 -B firmware/pair/link_study.py block1.jsonl block2.jsonl block3.jsonl
```

The [link study](../firmware/pair/link_study.py) reads completed QK5 blocks, rejects duplicate run IDs and reproduces the diagnostic with client PPS records removed. If a live timing file exists, verify it under its recorded reserve. Original unversioned timing files used 1 µs. The study separately grades the same events using today’s 2 µs reserve. An old pass cannot override a new recheck. The held-out PPS then scores the estimates. Keep the original [strict scorer](../firmware/pair/carrier.py) for acceptance. The study command reports results even when a receipt is missing.

* `first_pct` counts returned receipts over **all scheduled exchanges**. A transmitted receipt by itself earns no credit. `links` groups actual transmissions by direction, data or receipt, channel and SF. The denominators exclude unsent traffic. Inspect `muted` before interpreting an absent IRQ. CRC, radio timeout and no completion by the software deadline are separate observations.
* `tx_done_minus_model_us` compares timing from the transmitter's target (tower) or compare capture (client) to TxDone against modeled packet time. It includes chip and front-end startup effects. There is no independent RF probe. `sent_model_pct` charges the simulator durations for the recorded transmissions.
* `offline_replacement` tests one retry in the next beat's same position and direction on a new center, only if SF and frame length match. It reuses the recorded outcome in that turn, displacing one new original. `eventual / originals` estimates confirmation among admitted originals. No retry carries over to a later capture. Payload dependence, retry signaling and duplicate suppression are untested.

For a before/after link check, the short version 3 sweep logs received power and SNR on successful packets. Use the same direction, count and board settings in both placements. Report RSSI at each receiver separately. The busy calendar has no RSSI field. Both boards use the SX1262 high-power PA's [minimum drive setting](https://cdn.sparkfun.com/assets/6/b/5/1/4/SX1262_datasheet.pdf#page=84) of −9 dBm. Their [external front ends](https://github.com/HelTecAutomation/HeltecWiKi/blob/main/news/lna/lna.md) affect the result. RX bypass changes receiver gain. To reduce received signal, increase separation or use appropriate attenuation with both radios idle. Never open the antenna path during operation.

## Evidence and timing

[Capture](../firmware/pair/capture.py) accepts already identified, exclusively held ports. It does not discover, flash or select devices. Preserve the planned start, direction, run identifier, order and timestamped events in a private JSONL file. Keep the raw serial logs and device identifiers outside Git. For versions 1, 3 and 4, analyze a complete two-board capture with

```sh
python3.11 -B firmware/pair/score.py path/to/capture.jsonl
```

The [scorer](../firmware/pair/score.py) checks both reports for each scheduled exchange. It separates packet completion at the transmitter, valid reception, receipt transmission and confirmation back at the sender. Missing evidence stays in the denominator. A missing end marker or any unconfirmed sequence produces a nonzero exit.

The [single-board audit](../firmware/pair/check_grid.py) accepts the tower control traces separately. These contain one line with the 64 hexadecimal characters of the channel order and the UTC start epoch, followed by timestamped USB events. Use `rx_empty` for a quiet receiver sweep and `tx` for a source sweep with the peer absent. The audit expects all 192 slots, the complete frequency matrix, the expected local IRQ flags, no return packets, and a clean stop. It never assigns a peer delivery rate.

Timing records bracket the SPI chip-select release and record the first software observation of DIO1. The measurement includes timer resolution, interrupt latency, polling and radio startup. An SPI timestamp cannot establish the RF leading edge or a 1 µs synchronization claim. Use an independent reference to capture PPS, chip select, DIO1 and RF onset on both boards before assessing the 5 µs limit. Register programming and channel labels alone cannot verify the signal frequency or regulatory compliance.

## Build boundaries

**These commands select the low-drive lab image.** Keep it out of release packages. For fixed-drive builds, first review [radio image profiles](loracell-core/radio-images.md), amplifier limits and the packaging checks. Every measurement in this guide uses the lab setup.

The [app-only builder](../firmware/pair/build.py) compiles in a disposable directory. It never accesses a port. Use a fresh output directory and an initialized ESP-IDF 5.5.5 environment for the HTV4. The Nordic test used Zephyr commit `8dbbc53ec6b89f7ebb151d07e6e8d49e2466f029`, Zephyr SDK 1.0.1 and the corresponding Python environment. Set `ZEPHYR_BASE`, `ZEPHYR_SDK_INSTALL_DIR` and `ZEPHYR_MODULES` (semicolon-separated paths to hal/cmsis, hal/cmsis_6 and hal/nordic from the matching west workspace).

```sh
python firmware/pair/build.py htv4 artifacts/local/pair-htv4-lab --profile lab
python firmware/pair/build.py t096 artifacts/local/pair-t096-lab --profile lab
```

## Nordic startup and recovery

The [T096 sources](../firmware/pair/t096/ptob/provenance.md) adapt the PToB board, clock, USB console and pinned Nordic driver fixes. Bluetooth stays disabled. The T096 can store one [durable field visit](loracell-core/diagnostics.md#reboot-recovery) in a dedicated 4 KiB flash page. Ordinary bench runs never write it. The builder checks ownership of both idle functions in Zephyr’s link map. A previous build supplied the application delay routine as the kernel idle thread. This prevented USB startup even with a valid application readback.

The boot sequence keeps GNSS, the SX1262 and its front end off until the host acknowledges a healthy startup or a validated visit page identifies this build on this board. The early reset hook arms the 30-second watchdog. On a matching watchdog reset it consumes the retained request and asks the resident UF2 bootloader to start. The request is bound to the silicon and the build and kept in upper SRAM. The handshake identifies this boot for the bench. It provides no client authentication.

1. Use the exact board identity and verified recovery image. Preserve the MBR, SoftDevice, bootloader, enrollment, fault records and every byte outside the new application. The application starts at `0x26000` and must end by `0x50000` (exclusive). The separate visit page spans `[0x50000, 0x51000)`. Check the page before first use. If it is occupied, stop until its provenance is verified and the exact initialization range is reviewed. Do not erase a broader region. The builder never writes a board.
2. On a fresh boot, open the identified application port exclusively with DTR asserted and bounded timeouts. The [startup helper](../firmware/pair/startup.py) accepts this port and the `startup_id` in the matching `build.json`. Call `admit(port, startup_id)` promptly. The board accepts `LC READY <boot-id>` followed by LF within 24 seconds and responds with `QK2 T BOOT`. It then enables VEXT, waits 10 ms, enables GNSS and starts the UART.
3. To test recovery, withhold the reply on a fresh boot **before saving the first visit**. An initialized, intact page for the same board and build allows autonomous startup after five seconds, including after logical closure. Closed pages start in USB setup. To request DFU after admission, send `LC DFU` followed by LF while idle and check for `DFU`. Both paths allow the watchdog to expire. Wait for the actual `HT-n5262G` volume and recheck its identity. A serial acknowledgement alone does not prove entry.
4. Before RF testing, verify both return paths, read back the installed application and compare the protected regions. If automatic entry fails, double-press RST on the T096 and verify the disk before proceeding. Keep the physical reset accessible.

For an optional CPU-level test, install `unicorn==2.1.4` in a separate Python environment and run

```sh
python firmware/pair/test_reset.py artifacts/local/pair-t096-lab/app.bin
```

This runs the compiled Thumb reset vector with simulated Nordic registers, reset causes and retained RAM. The watchdog, USB electrical attachment and RF measurements require hardware.

© 2026 Jonathan Yantis. MIT.
