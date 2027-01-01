# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
set(ctrl "${CMAKE_CURRENT_LIST_DIR}/../../../tools/loracell_r2")
idf_component_register(SRCS "main.c" "status.c" "render.c" "check.c" "radio.c" "bench.c" "board.c"
    "${ctrl}/regional.c" "${ctrl}/pools.c" "${ctrl}/dormant.c"
    INCLUDE_DIRS "." "${ctrl}"
    PRIV_REQUIRES esp_wifi esp_event esp_timer esp_psram esp_driver_i2c esp_driver_gpio esp_driver_uart esp_driver_spi esp_driver_usb_serial_jtag)
target_compile_options(${COMPONENT_LIB} PRIVATE -fstack-usage)
