# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
set(lib "$ENV{RADIOLIB}/src")
file(GLOB lr "${lib}/modules/LR2021/*.cpp")
if(CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE)
    set(trial "trial.c")
endif()
idf_component_register(SRCS ${trial} "site.c" "w12_ui.c" "w12_display.c" "radio.cpp" "observer.c" "../../plan.c" "../../vendor/monocypher.c"
    "${lib}/Module.cpp" "${lib}/Hal.cpp" "${lib}/protocols/PhysicalLayer/PhysicalLayer.cpp"
    "${lib}/modules/LR11x0/LR_common.cpp" ${lr}
    INCLUDE_DIRS "../../" "../../../htv4/main" "${lib}"
    PRIV_REQUIRES app_update esp_wifi esp_event esp_netif lwip esp_app_format esp_hw_support esp_driver_i2c esp_driver_mcpwm esp_timer esp_driver_gpio esp_driver_spi esp_driver_usb_serial_jtag)
