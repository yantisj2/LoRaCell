// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Link roots only. No device operations, configuration, identities or secrets.
#include "controller.h"
#ifdef LC_DORMANT
#include "regional.h"
#include "dormant.h"
#endif
#ifdef LC_POOLS
#include "pools.h"
#endif
#include "esp_wifi.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_psram.h"
#include "nvs_flash.h"
#include "driver/spi_master.h"
#include "driver/gptimer.h"
#include "driver/gpio.h"
#include "driver/uart.h"
#include "lwip/sockets.h"
#include "mbedtls/ccm.h"
#include "mbedtls/md.h"

_Static_assert(CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM == LC_RX, "RX mismatch");
_Static_assert(CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM == LC_TX ||
               CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM == LC_TX + 1, "TX mismatch");
_Static_assert(CONFIG_ESP_WIFI_DYNAMIC_RX_BUFFER_NUM == 8, "dynamic RX mismatch");
_Static_assert(CONFIG_ESP_WIFI_CACHE_TX_BUFFER_NUM == 2, "cached TX mismatch");
_Static_assert(CONFIG_SPIRAM_MODE_QUAD && CONFIG_SPIRAM_SPEED_80M, "R2 PSRAM");

// Force the linker to price the controller and representative SDK dependencies.
// The large data pools are an explicit budget outside this ELF.
static const void *volatile root;
void app_main(void) {
    root = lc_init; root = lc_put; root = lc_pack; root = lc_take;
#ifdef LC_DORMANT
    root = lc_put_copy; root = lc_pack_limit;
    root = lc_map_bytes; root = lc_map_init; root = lc_map_add;
    root = lc_map_seal; root = lc_turn_at; root = lc_accept;
    root = lc_map_reserve;
#endif
#ifdef LC_POOLS
    root = lc_apply; root = lc_pool_bytes;
#endif
    root = lc_wifi_init; root = lc_reserve;
    root = nvs_flash_init; root = esp_psram_get_size; root = esp_timer_get_time;
    root = esp_netif_init; root = esp_netif_create_default_wifi_ap;
    root = esp_netif_create_default_wifi_sta; root = esp_event_loop_create_default;
    root = esp_wifi_init; root = esp_wifi_set_mode; root = esp_wifi_set_config;
    root = esp_wifi_start; root = esp_wifi_connect;
    root = lwip_socket; root = lwip_bind; root = lwip_sendto; root = lwip_recvfrom;
    root = gpio_install_isr_service; root = gpio_isr_handler_add;
    root = spi_bus_initialize; root = spi_bus_add_device; root = spi_device_transmit;
    root = uart_driver_install; root = uart_read_bytes;
    root = gptimer_new_timer; root = gptimer_register_event_callbacks;
    root = gptimer_enable; root = gptimer_start; root = gptimer_get_raw_count;
    root = mbedtls_ccm_setkey; root = mbedtls_ccm_encrypt_and_tag;
    root = mbedtls_ccm_auth_decrypt; root = mbedtls_md_hmac;
}
