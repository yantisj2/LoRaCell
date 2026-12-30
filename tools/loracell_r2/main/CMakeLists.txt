# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
idf_component_register(SRCS "probe.c" "../controller.c" INCLUDE_DIRS ".."
    PRIV_REQUIRES esp_wifi esp_netif nvs_flash esp_psram esp_timer esp_driver_spi
                  esp_driver_gptimer esp_driver_gpio esp_driver_uart lwip mbedtls)
target_compile_options(${COMPONENT_LIB} PRIVATE -fstack-usage)
