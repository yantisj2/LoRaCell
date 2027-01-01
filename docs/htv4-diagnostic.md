# LoRaCell 2G (TDMA) · HTV4 field diagnostic 4

This app exercises the GNSS receiver, PPS input, SSD1315 display, memory guards and compiled controller on the Heltec WiFi LoRa 32 V4.3 **ESP32-S3R2**, KCT8103L front end, with an L76K module. It is an offline diagnostic. It has no provisioning data, transmit path, active Wi-Fi connection or live cell. The Wi-Fi driver initializes without starting a station or AP. The SX1262 stays untouched until the operator starts the receive-only test.

Use the [Heltec V4 pin map](https://s.heltec.cn/download/WiFi_LoRa_32_V4/datasheet/WiFi_LoRa_32_V4.3.1_Datasheet.pdf) and check the specific assembly. This profile assumes 16 MiB flash and 2 MiB quad PSRAM. Verify that GNSS enable on GPIO34 and Vext on GPIO36 are active low. Do not use on V4.2, R8, or a board with an unidentified front end. The RX test is for the 902–928 MHz variant. A PSRAM check alone cannot establish wiring or device identity.

| Interface | S3R2 connection |
|---|---|
| L76K | UART1 MCU RX39 at 9600 8N1, rising PPS41, enable34 low. TX38, wake40 and reset42 remain inputs. |
| SSD1315 | 128 × 64, I²C 0x3C, SDA17, SCL18, reset21, Vext36 low |
| SX1262 | NSS8 / SCK9 / MOSI10 / MISO11, reset12, BUSY13, DIO1 on 14. Front-end power7, enable2, mode5 held low. |
| USER | Tap GPIO0 after boot to switch pages. |
| Diagnostics | USB Serial/JTAG prints a status line every two seconds. No coordinates are logged. |

## What to look for

The first page shows UTC, GNSS fix and satellites used, a PPS indicator and the reason the cell is idle. A square flashes on the last observed edge. A 1 Hz indication requires three consecutive intervals within 50 ms of a second. Data age limits are 2.5 s for NMEA and 1.5 s for PPS. A valid RMC, a GGA fix within one UTC second of RMC, advancing RMC time and current pulses allow **UNASSIGNED**. This is the intended end state. The GPIO interrupt estimates freshness only. It cannot qualify microsecond timing or prove the association between a PPS edge and a UTC second.

The second page shows the local self-test result, assigned dormant meters, internal free and minimum RAM, and free PSRAM in KiB. At boot the controller allocates one temporary link, resolves a synthetic assignment, rejects its duplicate, packs a reading, checks a local Wi-Fi reservation and frees the test state. The remaining calendar starts empty. Check the serial log for individual Wi-Fi and controller results if the combined test fails. Investigate **LOW MEMORY** if the current or minimum internal heap drops below 96 KiB or current PSRAM falls below 40%. Idle diagnostics cannot establish full-load free RAM.

## One-node bench suite

With the V4.3 wiring verified, tap USER twice from the home screen to reach BENCH. Hold for two seconds, then release. The boot test and Wi-Fi initialization must both have passed. Capture plain USB text from boot or the identification line through the idle status lines after the final **LC BENCH** result. A failed test latches until reboot. Investigate the indicated stage before retrying.

The USB console offers two line commands. After connecting, wait for a full status line, then send `LC INFO` once to identify the board firmware. Each `LC BENCH RX` starts one test when idle. End commands with a newline. Commands are local to USB, and the app has no radio configuration, transmission or storage controls. If the console connected late, start the log at the identification reply. A new identification line in the middle of a run is treated as a restart.

- The radio initializes at 2 MHz SPI with a 30 ms BUSY limit, sets 1.8 V TCXO control and checks calibration status and reads back LoRa packet mode. In each of 64 rounds it writes and verifies 256 bytes, retunes among eight receive-only centers at 903, 906, …, 924 MHz, selects SF5–10 at 500 kHz, samples RSSI and checks DIO1 and the interrupt status. A 32 ms receiver timeout can complete the test in silence. The host polls DIO1 and requires timeout events between 24 and 120 ms including setup and polling. An accepted header may extend the receive window. The host wait is bounded at 900 ms. An actual RX or CRC event can also end a window. No packet contents are collected. Reset and front-end power return low after the run.
- The controller fills 2,048 synthetic assignments, rejects excess admission and verifies 64 accelerated rotations, 131,072 first acceptances and 438,272 duplicates. All eight 192-entry queues fill at once with 184 routine and eight priority records each. The test refuses a live queue release, checks overflow and drains one priority record first per batch alongside routine records. All 98,304 payloads must match. The Wi-Fi calendar exercises all five TX reservations and recovery after the buffer hold.
- Hold 144 KiB of internal RAM and 720 KiB of PSRAM in temporary blocks during the full test. Check the contents of all 81 blocks at release, then verify heap integrity and the SDK low-water marks. These synthetic allocations reproduce memory pressure. They do not exercise live routing, SD, Wi-Fi or cryptographic workloads. The Wi-Fi driver is initialized and never started.
- A complete run expects 16,384 FIFO bytes read back and 64 radio interrupts. Check the recorded timing, minimum memory, 1 KiB task-stack floor and return to the empty access role. A loss of more than 1 KiB in either heap after cleanup fails the test. Small changes can reflect one-time driver initialization. Record repeated runs to detect drift.
- **CLOCK PENDING** separates radio and controller success from GNSS availability. Verify FIX PPS outdoors and check that the PPS indicator expires on loss. The timing check observes the latest edge and can miss narrow disturbances. The suite cannot establish sensitivity, frequency error, packet error rate, live Wi-Fi performance, synchronization accuracy or two-node reliability.

The [Semtech SX126x driver](https://github.com/Lora-net/sx126x_driver/tree/master/src) and [V4 hardware references](ptob-sources.md) inform the board path. The host mock tests the command sequence and deliberately injects FIFO corruption, missing and stuck DIO1, device errors, invalid status, a bad IRQ, a failed SPI transfer, incorrect packet mode, short and late timeouts and contradictory IRQ bits. It also checks reception extended by a header and a CRC event.

## Check a saved USB transcript

Run the bench three times on a single boot. Wait for two status lines after each run. Capture plain serial text with no timestamp prefix. From the extracted bundle run the following command against the saved file.

~~~sh
python3.11 verify_log.py bench.log
~~~

The checker requires the identification line, consecutive cycle numbers, an active RX status during each run, all counters, heap and stack thresholds, no more than 1 KiB of cumulative loss in either heap and a return to idle. A malformed line, reboot, missing result, display error or failed check returns 1. Exit 2 means the bench passed but the final two status lines did not show advancing UTC, NMEA and pulses with a fix. Exit 0 means both checks passed. Use `--runs 1` for a first look. The checker validates what the app logged. A saved transcript cannot establish device identity, catch every transient or certify the link.

## Interpret the run

- `timeouts`, `packets` and `crc` must sum to 64. A clean run with 64 timeouts verifies switching, buffer access and timeout interrupts. It establishes no over-the-air packet delivery.
- `rssi_n` counts samples after allowing the receiver at least 6 ms to settle. `early_floor` and `late_floor` count readings of 255 immediately after entry and after settling. Divide signed `weak_half` and `strong_half` by two for dBm. Treat these as observations of the receive path. A flat endpoint value needs investigation.
- `nmea` counts valid sentences, including auxiliary ones. `other` counts checksummed auxiliary talkers outside the G family. `tag` and `reject` describe the last auxiliary or rejected sentence. `checksum` and `overflow` are subsets of `bad`. Only G-family GGA and RMC contribute to a fix. No coordinates or sentence bodies are logged.
- `ram_min` and `psram_min` include the SDK minimum since boot. `stack_min` is the main task minimum. These are bytes. Repeated cycles on one boot share historical minima.

## Offline build and checks

Use the ESP-IDF 5.5.5 environment for ESP32-S3 and a host C11 compiler. Run from the repository root and use a fresh destination.

~~~sh
out=$(mktemp -d)
python3.11 -B firmware/htv4/tests/check.py
python3.11 -B firmware/htv4/tests/test_verify_log.py
python3.11 -B firmware/htv4/tests/preview.py "$out/screens.png"
python firmware/htv4/build.py "$out/app"
python -m esptool --chip esp32s3 image_info --version 2 "$out/app/loracell-htv4-r2-diag4.bin"
~~~

The renderer preview uses synthetic readings. The builder retains an app-only binary and a build record with source digests, compiler versions, slot check and link sizes. It never opens a device. The 0x140000-byte reference slot is a sizing check. Before any installation, confirm the exact board and wiring, installed partition layout, boot selection and recovery image. There is no generic flash address for this artifact.

© 2026 Jonathan Yantis. MIT.
