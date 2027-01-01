// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Meshnology W12 only. Display faults never stop the radio owner.
#include "w12_ui.h"
#include "driver/gpio.h"
#include "esp_mac.h"
#include "vendor/monocypher.h"
#include "driver/i2c_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include <string.h>

static unsigned cell=UINT_MAX;

unsigned w12_ui_cell(void) { return cell; }

static unsigned local_cell(void) {
    // Local display lookup only. This cannot authorize a cell or a radio.
    static const struct { uint8_t tag[8]; unsigned cell; } labels[]={
#if __has_include("display_cells.inc")
#include "display_cells.inc"
#endif
        {{0},UINT_MAX}
    };
    uint8_t mac[6],tag[8];
    if (esp_efuse_mac_get_default(mac)!=ESP_OK) return UINT_MAX;
    crypto_blake2b(tag,sizeof tag,mac,sizeof mac);
    for (unsigned i=0;labels[i].cell!=UINT_MAX;i++)
        if (!memcmp(tag,labels[i].tag,sizeof tag)) return labels[i].cell;
    return UINT_MAX;
}

static QueueHandle_t frames;
static i2c_master_dev_handle_t oled;

static bool write_bytes(const uint8_t *p,size_t n) {
    return i2c_master_transmit(oled,p,n,30)==ESP_OK;
}

static bool start_panel(void) {
    gpio_config_t pins={.mode=GPIO_MODE_OUTPUT,.pin_bit_mask=(1ULL<<45)|(1ULL<<47)};
    if (gpio_set_level(GPIO_NUM_45,0) || gpio_set_level(GPIO_NUM_47,0) ||
        gpio_config(&pins)) return false;
    vTaskDelay(pdMS_TO_TICKS(60));
    if (gpio_set_level(GPIO_NUM_47,1)) return false;
    vTaskDelay(pdMS_TO_TICKS(100));
    i2c_master_bus_handle_t bus;
    i2c_master_bus_config_t cfg={.i2c_port=I2C_NUM_0,.sda_io_num=GPIO_NUM_17,
        .scl_io_num=GPIO_NUM_18,.clk_source=I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt=7,.flags.enable_internal_pullup=true};
    i2c_device_config_t dev={.dev_addr_length=I2C_ADDR_BIT_LEN_7,
        .device_address=0x3c,.scl_speed_hz=400000};
    if (i2c_new_master_bus(&cfg,&bus)) return false;
    if (i2c_master_probe(bus,dev.device_address,30)) {
        dev.device_address=0x3d;
        if (i2c_master_probe(bus,dev.device_address,30)) return false;
    }
    if (i2c_master_bus_add_device(bus,&dev,&oled)) return false;
    static const uint8_t init[]={0,0xae,0xd5,0xf0,0xa8,63,0xd3,0,0x40,0x8d,0x14,
        0x20,2,0xa1,0xc8,0xda,0x12,0x81,0x60,0xd9,0xf1,0xdb,0x40,0xa4,0xa6,0x2e};
    return write_bytes(init,sizeof init);
}

static bool refresh(const w12_face *v) {
    static uint8_t page[1024],previous[1024];
    static bool valid;
    uint8_t data[129]={0x40};
    w12_render(v,page);
    for (unsigned i=0;i<8;i++) {
        uint8_t *src=page+128*i;
        if (valid && !memcmp(src,previous+128*i,128)) continue;
        uint8_t row[]={0,(uint8_t)(0xb0+i),0,0x10};
        memcpy(data+1,src,128);
        if (!write_bytes(row,sizeof row) || !write_bytes(data,sizeof data)) return false;
    }
    static const uint8_t on[]={0,0xaf};
    if (!valid && !write_bytes(on,sizeof on)) return false;
    memcpy(previous,page,sizeof page);
    valid=true;
    return true;
}

static void worker(void *unused) {
    (void)unused;
    w12_face v;
    if (start_panel()) {
        while (xQueueReceive(frames,&v,portMAX_DELAY)==pdTRUE && refresh(&v))
            vTaskDelay(pdMS_TO_TICKS(200));
    }
    // Remove stale status on a failed write. The one-item queue remains
    // safe to overwrite even if this task has retired.
    gpio_set_level(GPIO_NUM_47,0);
    gpio_set_level(GPIO_NUM_45,1);
    vTaskDelete(NULL);
}

void w12_ui_start(void) {
    if (frames) return;
    cell=local_cell();
    frames=xQueueCreate(1,sizeof(w12_face));
    if (!frames) return;
    w12_ui_show("BOOT",UINT_MAX,UINT_MAX,UINT_MAX,UINT_MAX,INT_MAX);
    if (xTaskCreatePinnedToCore(worker,"w12-oled",4096,NULL,1,NULL,1)!=pdPASS) {
        vQueueDelete(frames);
        frames=NULL;
    }
}

void w12_ui_show(const char *state,unsigned beat,unsigned channel,
                 unsigned sf,unsigned pairs,int residual_ns) {
    if (!frames || !state) return;
    w12_face v={.cell=cell,.beat=beat,.channel=channel,.sf=sf,.pairs=pairs,.residual_ns=residual_ns};
    size_t n=strnlen(state,sizeof v.state);
    if (n && n<sizeof v.state) memcpy(v.state,state,n);
    else strcpy(v.state,"UNKNOWN");
    xQueueOverwrite(frames,&v);
}

void w12_ui_monitor(unsigned beat,unsigned channel,unsigned sf,unsigned heard,
                    unsigned observed,uint32_t mask) {
    if (!frames) return;
    w12_face v={.state="PILOT",.cell=cell,.beat=beat,.channel=channel,.sf=sf,
                .monitor=true,.mask=mask,.heard=heard,.observed=observed};
    xQueueOverwrite(frames,&v);
}
