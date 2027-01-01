# T096 and HTV4 bench evidence

31 December 2026 · [Test procedure and scope](two-node-test.md)

One Heltec HT-n5262G T096 and one HTV4 exchanged synthetic LoRa packets and conditional receipts on the bench. The early runs used local GNSS and PPS on both boards. In the [carrier-scheduled run](#live-carrier-scheduling-at-50-planned-airtime), only the tower took its scheduling reference from GNSS. This is a close-range test of two radios. It does not measure coverage, capacity, user authentication or the reliability of a routed network.

## USB and bootloader

The first Nordic images had valid application readbacks and no usable USB console. Porting the PToB console by itself and delaying attach by 1.2 seconds did not restore service. An early watchdog path returned the board to the resident loader before USB worked. Inspection of the failed image showed the bench delay routine at the symbol Zephyr uses for its kernel idle thread. Renaming the helper and checking both owners in the link map restored USB on the PToB-derived build. Enabling the external supply before GNSS fixed the missing navigation stream.

The final image used 66,304 bytes of flash and 39,216 bytes of linked RAM. Builds in separate workspaces matched. Three fresh boots reported healthy startup over CDC within 1.06–1.08 seconds of the host completing its UF2 write. The first boot returned to DFU when the host withheld acknowledgement. The second returned on an explicit idle request. Both checks included the actual application bytes, partial-sector tail and protected prefix and suffix, with all 16 fault slots free. The third boot started the radio bench. No SWD was used. This is a short recovery check, with no power-interruption or endurance test.

## Initial radio results

An initial wait for two fixes expired before arming. There were no scheduled packets in that attempt. After moving the T096 to a clearer location, a 12-exchange uplink check confirmed all 12. The full matrix results below exclude that preliminary run.

| Run | Data sent | Data received | Receipts sent | Receipts returned |
|---|---:|---:|---:|---:|
| T096 → HTV4 | 192 | 192 | 192 | 192 |
| HTV4 → T096 | 192 | 191 | 191 | 190 |
| HTV4 → T096, fresh channel order | 192 | 192 | 192 | 191 |
| All three sweeps | 576 | 575 | 575 | 573 |

Every run scheduled 32 packets at each of SF5 through SF10. Every spreading factor used all 32 data centers and all 32 assigned receipt centers. Both boards logged every exchange. Overall, 99.83% of planned data packets arrived and 99.48% returned a valid receipt. The extra downlink run followed observed losses, so the total weights downlink twice. These are observed proportions for the trial. The runs had no retries.

| SF | Data sent | Data received | Receipts sent | Receipts returned |
|---|---:|---:|---:|---:|
| SF5 | 96 | 96 | 96 | 95 |
| SF6 | 96 | 96 | 96 | 96 |
| SF7 | 96 | 96 | 96 | 96 |
| SF8 | 96 | 96 | 96 | 96 |
| SF9 | 96 | 95 | 95 | 95 |
| SF10 | 96 | 96 | 96 | 95 |

On the first downlink sweep, sequence 54 used SF10. The T096 decoded the data and logged receipt transmission, but the HTV4 saw no valid response. Sequence 90 used SF9. The T096 reported a CRC error and withheld the receipt. These logs do not identify the RF cause.

On the repeat, sequence 74 at SF5 also reached the T096. The T096 logged a receipt transmission and the HTV4 observed no receipt IRQ before its deadline. The three failures used different data and reply positions. Received signal reports across the runs ranged from −47 to −17 dBm. This was a strong link.

## Command timing

The 576 data packets and 575 receipts produced 1,151 transmit records. Both devices had a 2 µs 95th percentile for the first software sample after releasing chip select. Of those records, 1,150 were bracketed between 0 and 2 µs after their scheduled time. The T096’s SF6 data send at sequence 32 in the uplink run was bracketed at **42–43 µs late**. That packet was confirmed. The smallest interval from observed transmit completion to the next scheduled command, calculated across both local timelines, was 99,521 µs.

The current implementation protects only the last 18 µs of the wait. A delay before entering this critical section could explain a missed deadline. The traces do not establish the cause. Repeat with hardware-timed chip select and independent capture before increasing the interrupt mask interval.

### Timing boundary

Each event brackets release of SPI chip select for the SX1262 transmit command against that board’s own PPS interrupt timestamp. The [scorer](../firmware/pair/score.py) records brackets crossing either side of the ±5 µs band in `cs_5us_exceptions`. An exception is definitively outside only when both samples are outside on the same side. The event remains in the delivery counts.

This checks the software schedule. Both PPS interrupt latency and radio startup remain in the path. The two GNSS receivers have no independently measured common time reference in this experiment. The radio’s reported completion follows the end of modulation. None of those readings directly locates the first transmitted symbol. Qualifying a 1 µs target or a hard 5 µs bound requires independent, simultaneous measurement of both PPS edges, SPI release and RF onset.

### Reproducibility

The [bench guide](two-node-test.md) records the waveform, register settings, host command and scoring procedure. Radio logs, factory identifiers, full images and recovery material stay local. The HTV4 retained the previously verified bench image. The corresponding source now calls the delay function `pair_idle` on both targets to prevent a future link collision.

## Link soak and hardware PPS capture

31 December 2026 · One HTV4 tower and one T096 client. Each used its own rising GNSS PPS. All sweeps used 32 centers, BW500, SF5–10, the same low-power setting and no retries. These are fresh sweeps on the same strong bench link. The earlier runs above remain separate.

| Calendar | Scheduled data | Received | Receipt sent | Confirmed |
|---|---:|---:|---:|---:|
| Original, two sweeps each way | 1,536 | 1,534 | 1,534 | 1,532 |
| 30 ms, first carrier sweep | 384 | 384 | 384 | 382 |
| 30 ms, new channel order | 384 | 384 | 384 | 384 |
| 30 ms, reverse sweep | 192 | 191 | 191 | 191 |

The original schedule ran for 768 active seconds and prescribed 139.167488 s of packet airtime across both devices. Eleven of 3,070 transmit commands were definitely later than +5 µs and one more bracket crossed that boundary. All twelve were T096 transmissions. Maximum observed upper bracket was 42 µs. Software saw TX completion 210–350 µs after the model's nominal packet end. The minimum observed gap to the next command was 99.493 ms.

The second images timestamped both PPS and the SX1262 DIO1 signal using one hardware counter on each board. The T096 used a hardware compare to release chip select. The HTV4 read its MCPWM counter near the target. Both used the previous physical second to correct the next schedule. The 12-exchange startup check returned every receipt and is excluded from the table.

The three tighter sweeps ran for 480 active seconds across 536 elapsed seconds. The model assigns 49.778880 s of RF to HTV4 and 36.401856 s to T096, or 17.95% combined during active periods. These totals use actual sends and nominal packet durations. The shortest scheduled revisit to a center by the same transmitter was 15.848 s. The smallest gap from observed completion to the next scheduled command was 29.581 ms. The model charges the guard after nominal packet airtime. A requirement for 30 ms clear after actual completion would need additional margin.

There were **959/960 data deliveries and 957/960 confirmations**. Calibration sequences 277 and 363 were missing receipts. On reverse sequence 172 at SF10, the tower saw no valid data and withheld its receipt. The 1,919 logged transmissions had zero command brackets outside or crossing ±5 µs. The highest HTV4 command upper bound was 2 µs. The Nordic's compare and forked timer capture agreed within its 1 µs reporting bracket. Neither measurement proves the physical leading edge. This tests the 30 ms link turnaround within a half-second exchange, leaving spare time before the next exchange. It is not a test of a saturated access and backhaul calendar.

The tower's second image passed application readback and protected-region comparison. A host serialization mismatch stopped a maintenance check before the Nordic bootloader request. A subsequent early volume check stopped before the application write. After the identified drive mounted, the T096 passed automatic recovery, explicit return to DFU, byte comparison and final startup. The last verified diagnostic images had 16 free Nordic records and five preserved tower records with the remaining space erased. The bench firmware provides no live fault-journal readback.

### Calibrating the 10-second carrier

The first tight downlink sweep supplied 766 valid physical pairs. Measurements covered all 32 centers for each SF in both directions. The carrier subset uses only eight centers per permutation. The tower sent twenty carrier fixtures in each sweep, including both sizes and coding rates of SF8. The rest of the 384 opportunities used ordinary test packets.

For each direction and SF, subtract the transmitter's measured TxDone time minus modeled airtime from the receiver's HeaderValid time. Both times are relative to each board's PPS. Freeze the midpoint of the 5th and 95th percentiles from calibration. Two clusters approximately one microsecond apart on the Nordic receiver made that midpoint useful. With no independent RF onset capture these are **relative path offsets**. Changing the timing edge, board pair, RF chain, propagation time or PHY requires another check.

| SF at BW500 | HTV4 → T096, µs | T096 → HTV4, µs |
|---|---:|---:|
| 5 | 1,674.005 | 1,673.456 |
| 6 | 3,394.168 | 3,393.542 |
| 7 | 6,328.037 | 6,327.406 |
| 8 | 12,726.105 | 12,725.478 |
| 9 | 25,554.150 | 25,553.553 |
| 10 | 51,274.195 | 51,273.599 |

For the HTV4 receiving SF8–10, the three differences from PToB's corresponding symbol and receiver delay estimates were −90.22, −90.24 and −90.45 µs. The reference event differs between the benches. Directly importing earlier absolute constants would have introduced a large bias. Refit all six spreading factors for this path.

The second downlink sweep used a fresh hop order. Header corrections centered by SF and direction put all **768/768** phase residuals within 1 µs, with 0.590 µs p95 and 0.702 µs maximum. A median alone gave 0.396 µs RMS. Adding a median by center to that baseline changed RMS to 0.383 µs. The centered SF correction reached 0.363 µs RMS with no per-center table. A median correction of RxDone instead of HeaderValid left 17 observations outside 5 µs, with a 30.05 µs maximum.

Reversing the data and receipt roles without refitting put 381 of 382 additional header observations within ±1 µs. A tower SF9 receipt on center index 27 at sequence 128 had a −1.485 µs residual. Across the two held-out sweeps, **1,149/1,150** observed pairs met ±1 µs. All met ±5 µs. The missing SF10 reception has no timestamp and is counted in delivery losses.

### Predicting receiver PPS

The [clock replay](two-node-test.md#four-sample-clock) uses captured counters and assumes each subsequent good carrier reports the preceding launch. The receiver's PPS is queried as an unknown clock reading before that second's packets. Its label is withheld for scoring. The transmitter still requires PPS. In this earlier run the receiver used PPS to schedule RF. The following live trial separates scheduling from the client PPS observer.

| Clock fit on the second sweep | Seconds scored | Within 1 µs | RMS, µs | p95 absolute, µs | Maximum absolute, µs |
|---|---:|---:|---:|---:|---:|
| Four confirmed carriers, selected before verification | 161/192 | 127 | 0.760 | 1.460 | 1.629 |
| Six carriers, exploratory | 161/192 | 141 | 0.677 | 1.099 | 1.197 |
| Eight carriers, exploratory | 161/192 | 137 | 0.661 | 1.175 | 1.409 |
| Twelve carriers, exploratory | 161/192 | 127 | 0.692 | 1.300 | 1.441 |
| Twelve observations including ordinary data | 190/192 | 189 | 0.441 | 0.741 | 1.314 |

The four-sample C replay on the host and an emulated Cortex-M4 agreed. The first 31 seconds had insufficient confirmed carrier observations. The denser fit needed two seconds for acquisition. No scored second exceeded ±5 µs. A sub-microsecond RMS still leaves 34/161 four-sample predictions outside ±1 µs. This short held-out trace cannot establish a hard bound across operating conditions. Temperature changes, propagation delay, weak links, lost timing reports, a PPS-free client, on-device clock discipline and the full regional scheduler were outside this replay.

## Live carrier scheduling at 50% planned airtime

On 31 December 2026 the T096 ran the [QK5 estimator](two-node-test.md#qk5-carrier-scheduling-on-the-nordic) on its free-running timer. The HTV4 transmitted a carrier every ten seconds. The T096 used the prior SF7 and SF8 calibration without refitting. Its GNSS receiver stayed connected to observe PPS. Only the received carrier edges and their delayed timing reports disciplined the client clock. Each run started with 30 seconds of training. The first scored edge was second 31. A separate 10-second load check confirmed 29/29 exchanges. Its maximum clock and trigger errors were 2.182 and 2.237 µs.

The 600-second load run covered 60 active beats. Both devices reported normal completion, with all event rows present. The Nordic timer rolled over twice during the scored interval. RMS, p95 and worst error are in µs. Percentiles use absolute errors.

| Observation | Scored | Within ±1 | Outside ±5 | RMS | p95 | Worst |
|---|---:|---:|---:|---:|---:|---:|
| Nordic clock at PPS | 600 | 511 | 0 | 0.673 | 1.313 | 1.938 |
| Nordic TX compare against bracketing PPS | 1,708 | 1,445 | 0 | 0.682 | 1.370 | 1.992 |

The Python replay recovered all 1,708 client transmit targets to within 31.5 ns of the fitted schedule. The phase reports agreed within rounding to a nanosecond. This is an arithmetic cross-check. The physical comparison uses the client timer's hardware capture fork, with no pin or RF probe. HTV4 software brackets for 1,724 data and receipt commands ended within 4 µs of their targets. A nominal 30 ms turnaround left at least 28.148 ms between the responder's RxDone capture and scheduled command.

| Data origin or SF | Planned | Sent | Delivered | Receipts sent | Confirmed |
|---|---:|---:|---:|---:|---:|
| T096 | 900 | 885 | 884 | 884 | 884 |
| HTV4 | 840 | 840 | 823 | 823 | 822 |
| SF5 | 120 | 119 | 117 | 117 | 117 |
| SF6 | 60 | 60 | 59 | 59 | 59 |
| SF7 | 300 | 298 | 295 | 295 | 295 |
| SF8 | 300 | 297 | 294 | 294 | 294 |
| SF9 | 360 | 356 | 352 | 352 | 351 |
| SF10 | 600 | 595 | 590 | 590 | 590 |
| Total | 1,740 | 1,725 | 1,707 | 1,707 | 1,706 |

**98.05% of scheduled exchanges confirmed.** 62/63 carriers validated, including acquisition. The strict all-receipts check failed. One lost carrier explains 29 of the 34 unconfirmed exchanges.

* At beat 14, the T096 saw a header but did not validate the carrier. It skipped all 15 uplinks and ignored 14 tower downlinks (sequences 421–449). During that beat the largest absolute PPS error was 1.037 µs. The next carrier restored scheduling. The logs cannot identify why the carrier failed validation.
* Outside that beat, 1,706/1,711 scheduled exchanges confirmed (99.71%). Data sequences 1509, 1524 and 1566 failed CRC. The receiver timed out on 1788. For sequence 1582, the Nordic transmitted a receipt but the tower recorded no return. For all delivered data, 1,706/1,707 receipts reached the origin (99.94%). No retries were scheduled.
* The median interval from scheduled data command to receipt RxDone was 252.69 ms among confirmed exchanges, with a 290.94 ms p95. These measurements exclude waiting for a slot.

The active calendar budgeted 299.988096 s (49.998%). The modeled duration of the recorded transmissions was 296.445536 s (49.408%), including 2.803 s of carriers, 204.207 s of data and 89.435 s of receipts. Each transmitter visited 32 centers. The calendar's largest scheduled total on one center per transmitter in any rolling ten seconds was 271.104 ms. Airtime here uses the same per-packet model as the simulator and is not an RF power measurement.

**Offline loss experiment.** Starting from each armed beat with a following beat in the trace, the replay withheld the next carrier in isolation. The 58 windows yielded 580 scored PPS predictions, 0 outside ±5 µs, with 1.979 µs p95 and 2.718 µs maximum. The device never transmitted under this proposed holdover rule. No simulated recovery is credited above.

The receipt is a single-hop response to a known synthetic packet. The result covers one close-range pair and one duty profile. It does not qualify absolute UTC, RF onset, sustained ±1 µs accuracy, longer outages, temperature extremes, authentication, multi-client scheduling or routed delivery.

## One missed carrier versus a second transmission

The [holdover experiment](two-node-test.md#one-missed-carrier-on-a-fixed-schedule) reuses a stable fit for one missed beat. In the compiled host scheduler, nine isolated carrier erasures left **261/261** exchanges confirmed in the affected beats under otherwise ideal reception. A pair of consecutive erasures preserved the first beat and muted all 29 exchanges in the second. The next valid carrier restored service. A conflicting packet and an early erasure without sufficient history both prevented reuse. Moving the simulated client PPS by 80 µs or removing it left the non-observer records identical.

**Replay of the previous radio capture.** Withholding each carrier separately from the recorded clock history, 53 of 60 active beats met the holdover criteria. All 1,537 predicted targets in those beats were within ±5 µs of the client reference. The p95 error was 1.865 µs and the worst was 2.680 µs. The actual lost carrier at beat 14 qualified. Its 29 predicted deadlines were within 1.033 µs. The original 29 missed exchanges remain losses. The replay predicts scheduling accuracy only.

**Airtime model.** A different-frequency copy at +224 ms fits the 30 ms guards but adds 2.803 s to the 600-second active calendar. Keeping all frame lengths would use 50.465% aggregate airtime. One alternative shortens the SF9 uplink in position 9 from 104 bytes to 75, 53 or 26 bytes depending on the carrier waveform. That preserves all 1,740 opportunities at 49.986% occupancy while giving up 1,953 of 142,203 data-frame bytes (1.37%). It would require the receiver to account for the later arrival of the copy when timestamping it.

At an illustrative 2% primary loss rate, independent between beats, the probability of a usable opportunity is 98.00% with the original rule and 99.81% with single-beat holdover if the clock is healthy. A second copy alone reaches 99.96% if its loss probability after a primary loss is 2%, or 99.50% if that conditional probability is 25%. The crossover is 9.61%. These are steady-state opportunity estimates. They omit acquisition, timing rejection, data loss and receipt loss. One close-range capture cannot establish the correlation between frequencies.

## Live carrier loss and two-way timing

The [holdover build](two-node-test.md#one-missed-carrier-on-a-fixed-schedule) ran on the T096 with the existing HTV4 tower image on 31 December 2026. Each run used a fresh randomized order across 32 centers, SF5–10, 30 ms nominal turnaround and no retries. Each started with three receive-only beats. The client deliberately left its receiver off for the selected carriers. The tower continued transmitting on schedule. These tests isolate missed timing packets from wider interference that might also disrupt data.

| Live run | Active seconds | Injected losses | Confirmations / scheduled | Confirmed in holdover | Modeled airtime |
|---|---:|---:|---:|---:|---:|
| Consecutive misses | 50 | 2 | 116/145 | 29/29 | 43.178% |
| Isolated misses | 600 | 9 | 1,735/1,740 | 261/261 | 49.932% |
| Isolated misses with live diagnostic | 600 | 9 | 1,734/1,740 | 261/261 | 49.966% |

In the consecutive test, the first missed carrier preserved 29/29 exchanges. The T096 sent nothing during the second, which left all 29 opportunities unconfirmed. The first valid carrier restored 29/29. The strict receipt check counts the intentional silence. Recovery produced the largest trigger error in that test.

Across the two ten-minute runs, 3,469/3,480 scheduled exchanges confirmed (99.68%). The receivers delivered 3,471 data packets and sent 3,471 receipts. The two trials used the same timing policy. Only the second ran the new host diagnostic during capture. All 522 exchanges in the 18 isolated holdover windows confirmed. Nine data packets failed outside those windows. Six had CRC errors, one timed out and two had no valid arrival. Two receipts failed on the return path, one with a CRC error and one with no return recorded. The strict all-receipts check flagged both runs.

| Observation | PPS samples | Worst clock | TX triggers | Trigger RMS | Trigger p95 | Worst trigger | Outside ±5 µs |
|---|---:|---:|---:|---:|---:|---:|---:|
| Consecutive | 50 | 3.095 | 116 | 1.346 | 2.857 | 3.112 | 0 |
| Isolated | 600 | 2.064 | 1,739 | 0.816 | 1.647 | 2.092 | 0 |
| Live diagnostic | 600 | 1.690 | 1,740 | 0.650 | 1.373 | 1.770 | 0 |
| Holdover only, live diagnostic | 90 | 1.618 | 261 | 0.837 | 1.532 | 1.640 | 0 |

Timing errors are in µs. The last row is a subset. The client clock was scored against the Nordic PPS witness throughout the active periods, including the quiet beat. The transmit measure is the T096 hardware compare capture relative to bracketing PPS edges. There was no RF onset or physical pin probe. The smallest measured RxDone to scheduled return interval across runs was 28.147 ms. Airtime uses modeled durations of completed transmissions.

### Estimating offset without feeding client PPS to the check

The [four-timestamp check](two-node-test.md#ten-second-timing-check-without-client-pps) was calibrated once on 1,697 complete pairs from the earlier 600-second strict run. The first two captures below were processed afterward. The last run emitted a decision each beat. Withholding all client PPS records and replaying the radio events reproduced the live decisions and estimates. Only then were they compared with the separate PPS witness. The errors below are absolute differences between the estimate and the witnessed trigger offset, in µs.

| Capture | Pass | Recheck | Fail | Pairs compared | Median | p95 | Worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| Consecutive replay | 4 | 1 | 0 | 116 | 0.108 | 0.460 | 0.540 |
| Isolated replay | 60 | 0 | 0 | 1,726 | 0.079 | 0.431 | 0.598 |
| Live diagnostic | 60 | 0 | 0 | 1,725 | 0.137 | 0.461 | 0.719 |

The quiet beat correctly produced no timing clearance. In the live diagnostic, 6 incomplete exchanges and 9 uncommon frame sizes supplied no offset estimate. The number of planned exchanges and confirmation rate still include these slots.

**Offline fault checks.** On each of the 1,725 scored pairs in the final run, a copy of the capture was perturbed one exchange at a time. The PPS witness defined the synthetic target error, while the diagnostic saw only the modified radio timestamps. In both directions, a 3 µs error passed, a 5.125 µs error required rechecking and an 8 µs error failed in all 1,725 cases. A separate simulated 3 µs delay on both legs caused all 60 windows to request another check. These injected errors were not transmitted over the air.

**Startup and limits.** The application readback, untouched flash regions, bootloader recovery and final startup were checked before RF testing. Two earlier starts produced no usable traffic. One stopped at the USB launcher's host-time check. Another ended during initial reception before the first scheduled carrier. The host now validates three consecutive tower edges and opens a shorter initial receive window. These bench observations apply to this calibrated pair and path. They cannot establish a general hard bound or distinguish all radio-path asymmetry from clock error.

## Locating the missing receipts

The [link audit](two-node-test.md#compare-longer-soaks-and-investigate-loss) replays the two previous isolated-loss tests. **Ten of the eleven failed legs went from T096 to HTV4.** Counting by the board that originated the data would hide the two failed returns.

| RF direction | Data received / sent | Receipts received / sent | Misses / transmissions |
|---|---:|---:|---:|
| T096 → HTV4 | 1,792/1,800 | 1,677/1,679 | 10/3,479 |
| HTV4 → T096 | 1,679/1,680 | 1,792/1,792 | 1/3,472 |

Seven failed receives reported CRC errors, one reported a timeout and three had no IRQ at the software deadline. The failures spanned eight centers. Five used SF10, three SF9, one SF8 and two SF7. The workload gives SF10 more airtime and attempts than any other profile. This sample gives little reason to blacklist a particular frequency or drop a spreading factor.

All eleven senders recorded TxDone. The ten Nordic compare captures were within 0.96 µs of their targets and the tower bracket was 0–1 µs. The time from transmit command to TxDone exceeded the simulator packet duration by 209.1–209.4 µs on those eleven sends. This agrees with the ordinary command and ramp delay on this pair. The traces show no late launch. They cannot distinguish a transmit-chain issue from local interference or a receive-chain issue.

**Retry sensitivity.** In an offline replay, one retry could replace the next beat's matching turn in ten of the eleven cases. All ten replacement turns succeeded in the recording. The last failure was too close to the end of its block. At the same offered load that would defer ten new messages, leaving 3,469 confirmations for 3,470 admitted originals. There were still only 3,469 confirmed turns out of 3,480. The bench sent no retries.

### Which part of the simulator matches the bench?

The [compiled scheduler replay](../firmware/pair/test_carrier.py) with ideal reception expects 1,740 complete exchanges and 299.988096 modeled seconds per ten-minute block. The [airtime calculation](../tools/qk_cell.py) is common to the model and bench scorer. Independent evidence comes from radio completion events, receive validation, PPS captures and returned receipts. The 30 ms guard starts at the modeled end of the data packet. A measured response margin near 28 ms includes the effect of receive processing.

The [regional access model](../tools/qk_beats.py) includes a 10% residual uplink loss and 6% residual downlink loss before the [link margin check](../tools/qk_coverage.py). For an isolated sensitivity test we ran the two gates once per scheduled exchange, using the bench SF mix, a fixed strong −60 dBm input, zero slow shadow, ordinary fast fading and notches. Across 200 blocks of 1,740 turns this gave 84.56% success on both legs, close to 0.90 × 0.94. The configuration came from the pair2 ring event case with seed 61305. This deliberately omits scheduling contention, grants, backhaul, sleep, common outages and service retries. These stress assumptions should stay separate from a close-range packet error estimate and from eventual DM confirmation.

### Control with natural carrier reception

On 31 December 2026 the verified HTV4 and T096 ran a fresh ten-minute block at −9 dBm chip drive with the existing 32-center schedule, 30 ms guard and no forced loss. The host selected mode 6 and the calibrated diagnostic explicitly. Those settings are now the bench defaults. Both firmware images were unchanged.

| Active block | Data delivered | Confirmed / scheduled | First attempt | Modeled airtime | Timing windows | Worst trigger |
|---|---:|---:|---:|---:|---:|---:|
| Original placement | 1,738/1,740 | 1,737/1,740 | 99.828% | 49.982% | 60/60 passed | 1.598 µs |

The original placement missed the strict 99.9% target. The HTV4 missed one receipt at 920.2 MHz and two data frames at 917.0 and 903.4 MHz. Two had no IRQ by the deadline and one reported a CRC error. Every T096 reception succeeded. The separate client PPS witness put all 1,740 observed triggers inside ±5 µs. Across 1,728 matched exchanges the diagnostic's absolute error was 0.461 µs at p95 and 0.713 µs at worst. An offline replay recovered all three at a cost of three displaced originals. The real block had no retry traffic.

After the block, both radios returned to idle. Automatic rearming was stopped for a separate 64-exchange version 3 uplink sweep. At this placement all 64 confirmed. The median indicated signal strength was −16 dBm at both receivers. These packet reports include front-end gain and are separate from the busy block. Both radios returned to idle for the planned change in placement.

Across the two earlier injected-loss blocks and this control there were **5,206/5,220** first-attempt confirmations (99.732%). The HTV4 missed 13 of 5,219 incident transmissions and the T096 missed one of 5,210. All 180 diagnostic windows passed. An offline substitution at the next matching slot could give 5,206/5,207 admitted originals a receipt (99.981%) by displacing 13 turns. These are three separate ten-minute blocks under two carrier conditions. A sustained 99.9% on-air confirmation rate has yet to be demonstrated.

## Thirty minutes at greater separation

Moving the T096 lowered median reported RSSI at **both** receivers from −16 to −32 dBm. The two separate 64-exchange signal sweeps confirmed 64/64 each. All 32 centers showed a decrease when comparing per-center means. Distance and wall losses were not surveyed. The SX1262 high-power PA drive stayed at its minimum documented −9 dBm. Even after the move this was a strong indoor link. The busy blocks have no per-frame signal readings.

The ten-minute firmware limit requires separate blocks. On 31 December 2026, each completed block used three training beats, 60 active beats, mode 6 with no induced carrier erasures, a fresh 32-center permutation, SF5–10, BW500, 30 ms nominal guards and no retries. The last column measures the T096 timer compare against bracketing PPS edges.

| Completed block | Data delivered | Confirmed | First attempt | Modeled airtime | Passing windows | Peak trigger error, µs |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 1,736/1,740 | 1,734/1,740 | 99.655% | 49.972% | 60/60 | 1.680 |
| 2 | 1,737/1,740 | 1,736/1,740 | 99.770% | 49.971% | 60/60 | 1.481 |
| 3 | 1,734/1,740 | 1,732/1,740 | 99.540% | 49.948% | 60/60 | 1.580 |
| Combined | 5,207/5,220 | 5,202/5,220 | 99.655% | 49.964% | 180/180 | 1.680 |

**The live confirmation rate was below 99.9%.** At this sample size the target permits at most five misses. The 18 unconfirmed turns include 13 data failures and 5 failed returns. The HTV4 missed 16 of 5,219 transmissions and the T096 missed 2 of 5,208. Together the receivers logged 11 CRC errors, one radio timeout and six missing IRQs. The first two blocks alone exceeded the permitted loss count. Moving the boards did not remove the directional imbalance. The experiment cannot isolate its cause.

**Acquisition.** One additional start between completed blocks 1 and 2 ended on the T096 with a carrier error before any exchanges. The host stopped the run and rechecked both boards before restarting. The records count this as a failed start, separate from the 5,220 active exchanges. Training, rearming and cooldown are excluded from the 1,800 active seconds. All 189 scheduled carriers in the three completed blocks arrived, including training. No beats were muted.

**Model comparison.** The scheduled airtime was 49.998%. The actual set of transmitted packets used 49.964% by the same airtime formula. Across 10,601 timestamped data, return and active carrier transmissions with a valid rate reference, the [compiled replay](../firmware/pair/carrier_replay.c) predicts TxDone at nominal duration plus 210 µs. Comparing tower targets and T096 trigger captures to TxDone gave an absolute discrepancy of 0.873 µs at p95 and 0.925 µs maximum. This includes device delay and cannot measure radiated occupancy. The smallest RxDone-to-reply margin was 28.148 ms.

**One retry in replay.** Replacing 17 new turns with retries at the corresponding position in the next beat recovered 16 originals. The result was 5,202/5,203 (99.981%) among admitted originals. The failed turn at sequence 1,303 and its replacement at 1,333 both had CRC errors, on channels 18 and 23. A channel change alone cannot guarantee recovery. This is a counterfactual substitution. It provides no extra confirmations per hour and did not exercise duplicate suppression, changed payloads or actual retry signaling.

### Two-way diagnostic at the new placement

With the original calibration held fixed, 5,169 complete calibrated pairs had a client PPS witness. The absolute estimation error was 0.200 µs median, 0.551 µs p95 and 1.788 µs maximum. All 1,798 valid PPS checks and 5,213 scored triggers remained inside ±5 µs. The last block failed the complete-witness check after both boards finished and reported idle. Client PPS intervals ending at seconds 137 and 138 measured 16,390,626 and 15,609,383 ticks at nominal 16 MHz. Both were invalid. Six active client triggers had no independent timing score. All six exchanges confirmed. The analysis leaves the gap unscored.

One SF5 exchange in the second completed block illustrates the screening risk. The predicted offset was +0.671 µs and the independent witness was −1.117 µs.

**Adopted screen.** Four of the 5,169 paired estimates differed from the independent witness by more than 1 µs. All four used SF5, on distinct data and return centers. The 2 µs reserve changes the host's confidence decision only. The bench sent no extra frames, retained the original calibration and kept its ±5 µs limit. A fresh replay without client PPS passed all 180 windows using the new screen and separately reproduced all original live decisions under the previous screen.

For each pair, the replay changed two receive timestamps in a copy of the trace to represent a single timing fault at a known signed offset. It left all other exchanges unchanged. The PPS witness sets the synthetic target and stays out of the decision. Each row below combines both signs. Recheck withholds clearance. These errors were injected offline.

| Injected magnitude | Cases | Prior 1 µs reserve, pass | New 2 µs reserve, pass | New recheck | New fail |
|---|---:|---:|---:|---:|---:|
| 3 µs | 10,338 | 10,334 | 5,169 | 5,169 | 0 |
| 5.125 µs | 10,338 | 3 | 0 | 10,338 | 0 |
| 8 µs | 10,338 | 0 | 0 | 4 | 10,334 |

The wider reserve avoids three false passes in this replay at the cost of more rechecks near the new screening threshold. Choose a fresh window for a borderline reading. Never discard ambiguous samples to claim a pass. These data informed the reserve, so they do not independently establish a bound for future paths.

### What to investigate next

Across the six completed ten-minute blocks at both placements, including the two earlier single-loss exercises, the HTV4 missed 29 of 10,438 transmissions directed to it. The T096 missed 3 of 10,418. The 10,408/10,440 confirmed exchanges include no real retries. These are different sessions with separate acquisition and long gaps. The link warrants a direction-by-direction RF check at controlled attenuation and a live one-retry trial with duplicate suppression. Keep spreading factors and radio roles visible. Avoid generalizing this indoor result to a coverage edge or reducing the regional model's loss assumptions.

## On-air client diagnostics

31 December 2026 · [CLI and data format](loracell-core/diagnostics.md) · [Operations design](loracell-core/in-band-review.md)

One HTV4 and one T096 exchanged SF5–SF10 test data and 16-byte receipts on the existing 32-center, 30 ms guard calendar at −9 dBm chip drive. A snapshot and two independent watches each used a fresh channel order, three training beats and a locally bounded lease. Only the SF8 uplink at position 1 carried a diagnostic record. The client reported the previous beat. Each run ends with one additional busy beat, so 13 reported intervals cover 377 of 464 planned exchanges. Both logs cover the full 464.

| Run | Reports decoded | Confirmed / planned | Valid client PPS intervals | Scorable client TX checks | Worst absolute client TX error |
|---|---:|---:|---:|---:|---:|
| Snapshot | 1/1 | 58/58 | 16/20 | 47/58 | 0.885 µs |
| Watch A | 6/6 | 202/203 | 70/70 | 203/203 | 2.650 µs |
| Watch B | 6/6 | 203/203 | 70/70 | 203/203 | 1.742 µs |

**One missed uplink.** In watch A, beat 4 position 9, the client sent SF9 on center 25. The tower logged IRQ 0x20 and sent no receipt. Its subsequent observation showed 15 client sends and 14 returned receipts. The 13 reports matched their client USB witnesses byte for byte. The client reported −33 to −27 dBm on the last received samples. These are strong indoor signals. This exercise cannot establish long-range reliability, a DM delivery rate or a 99.9% guarantee.

**Timing.** The first five-position screen passed a window that the full USB screen flagged. At watch B turn 215 the tower bracketed its transmission between +4 and +9 µs. Position 5 was outside the selected set. The bracket leaves the actual launch time uncertain. After adding the check of all available tower triggers, replay returned 12 passes and one recheck, matching the full screen for all 13 reported intervals. This correction was tested on the same evidence. The 65 reconstructed estimates differed by at most 0.001402 µs from the corresponding USB estimates. Both estimates use the same events. Independent client PPS checks found no offset over 5 µs among the 453 measurable client triggers. Four invalid PPS intervals left 11 unscored.

**Airtime and replay.** Scheduled busy airtime was 79.997056 seconds in 160 seconds. The test used 50 bytes of synthetic padding per report. The first 16 bytes carry link data, eight carry bitmaps and 26 carry timing. The tower USB report arrived about 0.46 seconds after each reported interval closed according to host UTC. A watch takes about 100 seconds from the first training beat through its final return beat. A separate request and six full reports under the direct envelope assumption would need 861.952 ms at SF9, before guard time. No extra standalone report fits the five-second busy-beat budget of these runs.

**Earlier losses, offline only.** Replaying the client encoder over the first 59 completed intervals of each earlier 60-beat isolated-loss run covered 3,422 exchanges. Joining the generated counters and maps to the recorded tower events located eight lost uplinks, two lost client receipts and one lost downlink. One of 118 proposed report opportunities was itself a failed uplink. That missing report would have described an interval with no failed exchanges. Neither final interval had a following carrier in its capture. No diagnostics were actually transmitted in these historical runs.

**Maintenance and acquisition.** Both applications passed readback and protected-region checks. One Nordic restart missed USB admission and the watchdog returned it to DFU. A verified restart of the identical image succeeded. A partial idle line interrupted one preflight before arming. We then drained to a complete idle line and required fresh GNSS evidence on both radios. All three armed sessions ended and returned to idle. No autonomous radio rearming or network configuration writes were enabled.

## Authenticated activation on battery

31 December 2026 · [Field procedure and replay](loracell-core/diagnostics.md#authenticated-field-visit)

We installed the QKA diagnostic build on one HTV4 and one T096. Two Nordic builds matched, both boards passed application readback and protected-region checks, and the Nordic passed watchdog and explicit DFU return. The apps occupied 262,768 bytes on the HTV4 and 81,756 on the Nordic. The Nordic linked 39,600 bytes of RAM. A local visit provisioned a temporary key. All three runs used the tower console alone, a fresh session and hop order, the −9 dBm chip setting, 30 ms guards and the same near-50% synthetic airtime calendar. No client USB log or independent client PPS evidence was used.

First we requested a single summary at the closer position with USB still supplying power. The operator then disconnected the T096, kept it on battery and moved it three rooms away, corner to corner in the same house. The tower initiated two more sessions over the air. One incomplete USB idle line interrupted preflight before transmission. We reconciled the error event prefix with the idle parser and required fresh status before starting.

Each measurement describes one finished 10-second interval. The next interval carries the report. The final return interval in each session therefore has no client evidence of its own. The table counts only exchanges with both ends represented. The final 29 scheduled turns of each run remain in the tower totals.

| Position and activation | Reports | Downlink data | Uplink data | Confirmed exchanges |
|---|---:|---:|---:|---:|
| Closer, 16-byte snapshot | 1/1 | 14/14 | 15/15 | 29/29 |
| Across house, 50-byte watch | 6/6 | 84/84 | 90/90 | 170/174 |
| Across house, 16-byte watch | 6/6 | 84/84 | 83/90 | 166/174 |

**Battery results.** Of 348 matched turns, 341 data packets arrived (97.99%) and 336 receipts reached their senders (96.55%). The client received 168/168 downlinks and 172/173 receipts for successful uplinks. The tower received 173/180 uplinks and 164 returns for 168 successful downlinks. The extended maps show three specific downlink receipts that were sent but never validated at the tower, at SF5, SF9 and SF10. One missing uplink receipt was visible only in aggregate. On the second watch the tower logged six uplink CRC errors and one missed uplink with no IRQ by its deadline. It also missed one downlink receipt. No retries were attempted. Including the final return beats, the tower saw 203/210 uplinks and 192/196 downlink receipts across both watches.

**Timing.** The extended report reconstructed five complete timing windows with a maximum absolute estimated offset of 0.690 µs. The remaining window required a recheck because the SF5 receipt at turn 96 was missing. No local tower trigger bracket exceeded the limit. These are sparse two-way estimates on the existing calibration. There was no independent comparison with client PPS. The 16-byte watch contains no timing samples.

**Interpretation.** The tower received the SF8 reports at a median of −47 dBm on the first watch and −43 dBm on the second. The client reported last-received SF10 medians of −52.5 and −46 dBm. These are six successful signal samples per direction per watch. A single nearby snapshot gave −33 and −32 dBm respectively. Individual reports reached the tower console about 0.45 seconds after the interval closed, after the initial training delay. Both report sizes use the same packet length in this test. Channel orders and RF conditions differed. We cannot attribute delivery differences to report size or infer outdoor range. Replay preserves missed returns, separates directions and leaves the network model's coverage assumptions unchanged.

The [digital twin guide](loracell-core/diagnostics.md#compare-two-positions) explains how to compare captures without a visit credential. Host tests covered wrong keys, packet changes, stale starts, replay, reflected receipts and expiry. An independent libsodium implementation opened the compiled codec's test activation and tag-only receipt. These tests do not qualify a network admission protocol or unattended deployment.

## Five battery watches across three rooms

31 December 2026 · HTV4 tower with PPS, T096 client on battery in the same corner-to-corner indoor position. Both used −9 dBm chip drive, 32 hopping centers, BW500 and 30 ms guards. No retries, forced erasures, power changes or firmware updates. The five remaining starts of the same diagnostic visit each had three training beats, seven busy beats and a new hop order. The 35 busy beats scheduled approximately 175 seconds of radio use in 350 seconds. The pauses for cooldown and clock checks separate these runs. The two preceding field watches remain separate.

| Watch | Uplinks received at tower, all beats | Reports returned | Confirmed in client-reported beats | Timing pass / recheck |
| --- | ---: | ---: | ---: | ---: |
| 1 | 101/105 | 6/6 | 167/174 | 3 / 3 |
| 2 | 99/105 | 6/6 | 169/174 | 6 / 0 |
| 3 | 102/105 | 6/6 | 170/174 | 5 / 1 |
| 4 | 105/105 | 6/6 | 174/174 | 6 / 0 |
| 5 | 101/105 | 6/6 | 170/174 | 5 / 1 |

The tower received **508/525 (96.76%)** scheduled uplinks. The [SX126x interrupt flags](https://github.com/Lora-net/sx126x_driver/blob/master/src/sx126x.h) identified 14 CRC failures, one header error and two slots with no interrupt by the deadline. A CRC failure occurs before the diagnostic authentication check. The missing data opportunities spanned 15 centers.

| SF | Missed / planned uplinks | Data start after the second boundary |
| --- | ---: | --- |
| 5 | 0/35 | 376 ms |
| 6 | No uplinks | Downlink and response only |
| 7 | 2/70 | 80 ms |
| 8 | 2/105 | 376 ms |
| 9 | 8/140 | 80 or 376 ms |
| 10 | 5/175 | 680 ms |

**Time and SF.** At SF9 the +80 ms slots lost 8/105, compared with 0/35 at +376 ms. The first two watches drew attention to this pattern with 8/42 losses at SF9 and +80 ms, versus 2/168 elsewhere. The last three watches saw 0/63 versus 7/252. SF, time and length vary together. Uplinks lasting at least 150 ms lost 13/310. Shorter ones lost 4/215.

**Position within the beat.** SF10 provides a useful comparison because all five positions have the same SF, length (40 bytes) and phase (+680 ms). Position 17 at 5.68 seconds lost 4/35 across watches 2, 3 and 5, on centers 21, 7, 19 and 29. The other four positions together lost 1/140. Check this on fresh watches. These are exploratory comparisons across many slots. We have no per-frame interference measurement or independent evidence for a periodic noise source.

**Channel.** Center 12 (912.2 MHz) lost 3/7 scheduled uplinks across the earlier two field watches and 0/18 in this follow-up. No center lost more than two uplinks. In 19,763 of 20,000 offline shuffles, at least one center reached that count. Each shuffle reassigned the 31 non-rendezvous center labels independently per watch, preserving slot failures and hop-index repeats (seed 310126). This tests repeated failures on one frequency only.

**Timing.** In 14 failed uplinks with comparable RxDone captures, the median absolute completion residual was 0.246 µs and the largest was 1.489 µs. For 508 successful uplinks those values were 0.194 and 2.001 µs. The [analysis](loracell-core/diagnostics.md#investigate-losses-across-watches) uses the same-second tower clock and subtracts typical delay by SF and payload size. All 30 reported intervals had carrier lock. The two-way screen passed 25/30 intervals. Four rechecks had missing or incomplete samples. In watch 1 the tower bracketed its reply for turn 143 between 0 and 6 µs, which straddles the 5 µs limit. That uplink arrived and the interval's receipt counts reconcile. The largest estimated offset magnitude across 26 windows with all pairs was 1.754 µs. There was no independent client PPS witness. A normal completion time cannot identify interference or rule out all timing errors.

**Receipts.** For the 870 turns with a following client report, 435/450 uplinks and 417/420 downlinks arrived. The client received 435/435 returns and the tower received 415/417. Data delivery was 852/870 (97.93%) and confirmation 850/870 (97.70%). The other 145 scheduled turns lack a following client report. Counting all turns, the tower received 484/490 planned downlink returns. Three of the six absent returns followed failed downlinks. Two were confirmed sent by the client. The remaining slot had a CRC error without a client report.

## Alternating slots and client power

Both T096s used the same 80 × 160 field display build. The station check confirmed 58/58 reported turns on each. The subsequent indoor trials were battery-powered, one client at a time, with the HTV4 on PPS. The second client’s short field trial confirmed 174/174 turns with six reports. Its median decoded uplink level was −47 dBm.

The first client stayed in the requested three-room test position for the following series. The tower requested drive settings over the authenticated diagnostic channel. Its own drive remained at −9 dBm. Every run retained the same 30 ms guard and used a fresh hop permutation. Eight reported intervals alternated between A and B. A placed SF8 at position 7 and SF9 at position 9. B exchanged them. Both carried 104 bytes. The final ninth busy beat contributed tower data only. There were no retries.

| Client chip setting | Median decoded UL | All tower uplinks | A confirmed | B confirmed | Two-ended total |
|---|---:|---:|---:|---:|---:|
| −9 dBm | −38 dBm | 134/135 | 115/116 | 115/116 | 230/232 |
| −6 dBm | −34 dBm | 133/135 | 114/116 | 115/116 | 229/232 |
| −3 dBm | −31 dBm | 135/135 | 116/116 | 115/116 | 231/232 |
| 0 dBm | −28 dBm | 135/135 | 115/116 | 116/116 | 231/232 |
| −9 dBm again | −37 dBm | 132/135 | 116/116 | 114/116 | 230/232 |

The tower received 669/675 scheduled uplinks. Confirmation was 576/580 for A and 575/580 for B, or 1,151/1,160 combined. All 40 reports arrived. The last 145 turns outside reported coverage stay separate. Neither exchanged position missed an uplink in those 40 reported beats. Unchanged SF10 position 17 missed once. The two −9 dBm controls confirmed 460/464 compared with 462/464 at −3 and 0 dBm combined. Two turns are too few to distinguish a power benefit from changing channels and indoor conditions. These are chip settings and receiver estimates. Neither antenna output nor path loss was independently measured.

The two-way screen passed 38/40 reported intervals with a largest paired estimate of 1.860 µs. Two intervals needed rechecking. A further wide tower trigger bracket occurred in an unreported final beat. No battery trial had independent client PPS evidence. These comparisons use the [field series command](loracell-core/diagnostics.md#compare-field-runs).

## Maximum-length watches with the field panel

Two consecutive clients each ran 60 busy ten-second beats after three training beats. At −9 dBm chip drive each watch scheduled 900 uplinks, 840 tower downlinks with conditional returns and 60 busy carriers. The alternating calendar planned 299.988096 RF seconds in 600 busy seconds per link, with a 30 ms guard. Missing frames could suppress returns. These figures do not count training or inter-run gaps as busy time.

| Field path | Median UL | Tower UL | DL returns | Reports | Confirmed in reported intervals | Pass / recheck / fail |
|---|---:|---:|---:|---:|---:|---:|
| Second client | -48 dBm | 887/900 | 831/840 | 56/59 | 1,601/1,624 | 49 / 7 / 0 |
| First client | -41 dBm | 895/900 | 835/840 | 59/59 | 1,696/1,711 | 49 / 10 / 0 |

The tower received 1,782/1,800 uplinks. The reports covered 3,335 of 3,480 scheduled exchanges, with 3,297 confirmed and 145 outside coverage. Each watch has a final beat with no subsequent report. Missing reports remove additional intervals and can bias a receipt rate. These are conditional link returns, separate from user DM receipts. The second client used the original client's timing coefficients. There was no independent PPS witness at either client.

In the second client's watch, position 7 received 30/30 at SF8 and 30/30 at SF9. Position 9 received 28/30 at each SF. The losses followed position in this sample. That does not identify the cause. A display refresh was allowed only after positions 4, 10, 16 and 25, with over 160 ms of remaining slack. A separate offline replay charged 60 ms for every refresh. Neither physical watch disabled the screen for an isolated comparison.

## Virtual clients driven by the two traces

The [host exercise](loracell-core/virtual-clients.md) joined the 120 busy beats in time order, omitting training and the idle gap. It used the observed uplink and downlink-return masks. The physical firmware did not process simulated joins. Live log processing and a replay against the completed tower observations produced identical counters.

| Input | Offered | Forwarded | Rejected | Expired | Reset loss | Pending | Urgent rejected within total |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1× | 1,577 | 1,190 | 184 | 173 | 15 | 15 | 5 |
| 4× | 6,308 | 1,421 | 3,988 | 515 | 192 | 192 | 96 |
| 16× | 25,232 | 1,421 | 22,908 | 519 | 192 | 192 | 601 |

At 1×, 125 admissions include returning aliases. There were 50 handoffs, 5 missed grants and 100 active aliases at the end. The queue delivered 5 echo attempts via changed bindings and suppressed 9 for stale sessions. Of 42 urgent records, 5 could not enter. The last eight entries block ordinary sensors. Other classes can fill them before an urgent arrival. Rejections are host queue outcomes in an exercise that includes an intentional outage. They do not measure over-the-air packet loss or the maximum user count of an HTV4.

In a control run without the outage or restart, moves and rejoining alone peaked at 15 records, with no rejections or expiry. With the same five-minute outage, increasing capacity from four to six parcels per beat left 184 rejected and reduced expiry from 173 to 170. Increasing capacity after the outage cannot recover previously rejected traffic. A separate cold start with 2,048 aliases admitted 117, 352 and 706 over 120 busy beats at one, three and six grant pairs per beat. These represent one synthetic exchange per grant, excluding credentials and directory processing.

© 2026 Jonathan Yantis. Text MIT. Original hardware measurement tables CC BY 4.0.
