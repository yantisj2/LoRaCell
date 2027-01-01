# T096 startup sources

Adapted for the LoRaCell bench from Jonathan Yantis’s PToB T096 firmware at revision `d85ff4c4d08e52ea3808b8591dd6ddf0bf8e7eb1`. The bench builds from the files included here. It does not need a PToB checkout, device registry, private credentials or an enrollment image.

| Local file | PToB source under `firmware/t096/` | Changes |
| --- | --- | --- |
| `app.h` | `include/app.h`, `include/core.h` | Keep identity, platform, and console types. Use four 256-byte replies and four commands. |
| `board.c` | `src/board.c` | Select the T096 common-image pins and silicon ID. Keep the checked retained-memory request. Omit HT1 and power-off operations. |
| `console.c` | `src/console.c` | Keep CDC interrupts, worker, queue epochs and DTR handling. Enable the idle RX readiness check and clear the receive staging buffer after enqueueing a command. Omit enrollment, health reports and the second GNSS interface. |
| `usb_reference_interface.c` | `src/usb_reference_interface.c` | Order the zero-endpoint vendor interface after CDC as in the reference image. Omit timing and vendor requests. |
| `dc_platform.c` | `src/dc_platform.c` | Unchanged clock check with Bluetooth disabled. |
| `../main.c` | `src/main.c`, `src/gnss.c` | Keep the initialization order, PPS input, external rail and GNSS power sequence. New builds wait for host acknowledgement. A saved visit on the same build starts navigation to check fresh UTC after restart. |
| `../recovery.c` | `src/watchdog.c` | Adapt the retained one-shot handoff and 30-second watchdog. The reset hook checks the image ID, silicon ID, magic and complement before starting the kernel. It uses the Nordic registers directly. |
| `../prj.conf`, board device tree | `dc.conf`, `boards/heltec/t096_r2/t096_r2.dts` | Keep the synthesized clock and USB stack, reserve the lower 128 KiB of RAM, shorten the application region and enable the flash driver for the separate 4 KiB visit page. Use the terse assertions from the RC profile. The radio uses separate bench code. |
| `cmake/usb*` and `tools/usb*_recovery.py` | Same relative names | Include the Nordic power, EP0, DMA and CDC recovery changes in this USB-only target. Only the CMake condition for selecting the EP0 patch changes. |

The TFT setup sequence in `tft.c` is adapted from Jonathan Yantis’s PToB `firmware/t096/src/display.c` at revision `7837bbece76c6d243836ad2d81dac43b840b4717`, SHA-256 `e155a0e77395063d1750f3b77cb02c18b4ecc4e2c49ac0dd6ec0fc3369db7bd8`. The new transfer code uses a compact palette and a 60 ms display deadline. It retains the source's Apache-2.0 terms.

The checked-in patches target the Zephyr revision in each JSON manifest. The build verifies the original, patch and generated source hashes before compiling. It leaves the Zephyr tree untouched. The generated Zephyr sources and patches retain Apache-2.0.

The Apache-2.0 files retain their SPDX notices and the [Apache license](Apache-2.0.txt). The other source files retain their respective licenses. The console product name identifies a LoRaCell bench. Its status messages and USB functions differ from the PToB clock service.
