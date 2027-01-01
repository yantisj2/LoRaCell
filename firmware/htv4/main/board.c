// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// V4.3 S3R2 only. KCT8103L mode stays low for the whole session.
#include "radio.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_timer.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static spi_device_handle_t spi;
static bool bus;
int64_t board_now(void) {return esp_timer_get_time();}
void board_wait(void) { vTaskDelay(1); }
bool board_radio_irq(void) {return gpio_get_level(GPIO_NUM_14)!=0;}

static bool idle(void) {
    int64_t limit=board_now()+30000;
    while (gpio_get_level(GPIO_NUM_13)) {
        if (board_now()>=limit) return false;
        esp_rom_delay_us(50);
    }
    return true;
}

bool board_radio_init(void) {
    if (bus || spi) return false;
    const gpio_config_t out={.mode=GPIO_MODE_OUTPUT,
        .pin_bit_mask=(1ULL<<2)|(1ULL<<5)|(1ULL<<7)|(1ULL<<12)};
    const gpio_config_t in={.mode=GPIO_MODE_INPUT,.pin_bit_mask=(1ULL<<13)|(1ULL<<14)};
    if (gpio_set_level(2,0) || gpio_set_level(5,0) || gpio_set_level(7,0) ||
        gpio_set_level(12,0) || gpio_config(&out) || gpio_config(&in)) return false;
    spi_bus_config_t pins={.mosi_io_num=10,.miso_io_num=11,.sclk_io_num=9,.quadwp_io_num=-1,
                           .quadhd_io_num=-1,.max_transfer_sz=64};
    spi_device_interface_config_t d={.clock_speed_hz=2000000,.spics_io_num=8,.queue_size=1};
    if (spi_bus_initialize(SPI2_HOST,&pins,SPI_DMA_DISABLED)!=ESP_OK) return false;
    bus=true;
    if (spi_bus_add_device(SPI2_HOST,&d,&spi)!=ESP_OK || gpio_set_level(7,1)) return false;
    vTaskDelay(pdMS_TO_TICKS(20));
    if (gpio_set_level(12,1)) return false;
    vTaskDelay(pdMS_TO_TICKS(20));
    return idle() && gpio_set_level(2,1)==ESP_OK;
}

bool board_radio_spi(const uint8_t *tx,uint8_t *rx,unsigned n) {
    spi_transaction_t t={.length=n*8,.tx_buffer=tx,.rx_buffer=rx};
    return spi && n && n<=64 && idle() && spi_device_transmit(spi,&t)==ESP_OK && idle();
}

bool board_radio_off(void) {
    bool ok=gpio_set_level(2,0)==ESP_OK;
    if (gpio_set_level(5,0) || gpio_set_level(12,0)) ok=false;
    if (spi && spi_bus_remove_device(spi)==ESP_OK) spi=NULL;
    if (!spi && bus && spi_bus_free(SPI2_HOST)==ESP_OK) bus=false;
    if (gpio_set_level(7,0)!=ESP_OK) ok=false;
    return ok && !spi && !bus;
}
