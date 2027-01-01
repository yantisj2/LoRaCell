# Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
if(LC_DORMANT)
    set(controller "../regional.c" "../dormant.c")
else()
    set(controller "../controller.c")
endif()
if(LC_POOLS)
    list(APPEND controller "../pools.c")
endif()
idf_component_register(SRCS "probe.c" ${controller} INCLUDE_DIRS ".."
    PRIV_REQUIRES esp_wifi esp_netif nvs_flash esp_psram esp_timer esp_driver_spi
                  esp_driver_gptimer esp_driver_gpio esp_driver_uart lwip mbedtls)
target_compile_options(${COMPONENT_LIB} PRIVATE -fstack-usage)
if(LC_DORMANT)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE LC_DORMANT=1)
endif()
if(LC_POOLS)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE LC_POOLS=1)
endif()
