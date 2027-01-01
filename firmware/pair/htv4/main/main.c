// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Heltec WiFi LoRa 32 V4.3 S3R2, L76K. PPS-gated two-board test.
#include <stdio.h>
#include "driver/usb_serial_jtag.h"
#include <string.h>
#include "driver/gpio.h"
#include "driver/mcpwm_cap.h"
#include "hal/mcpwm_ll.h"
#include "esp_attr.h"
#include "hal/gpio_ll.h"
#include "driver/i2c_master.h"
#include "driver/uart.h"
#include "esp_timer.h"
#include "esp_psram.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/spi_master.h"
#include "esp_rom_sys.h"
#include "pair.h"
// Share the SSD1315 bitmap font with the receive-only diagnostic.
#include "render.c"
#include "freertos/queue.h"
#include "watch_display.h"
#include <stdatomic.h>
static QueueHandle_t frames;
static atomic_uint frame_ok,frame_error;
static unsigned start_ok,start_error;
static char radio_capture;
static i2c_master_dev_handle_t screen;
static portMUX_TYPE edge_lock=portMUX_INITIALIZER_UNLOCKED;
static int64_t latest;
static bool output(gpio_num_t pin,int value) {
    return gpio_set_level(pin,value)==ESP_OK && gpio_set_direction(pin,GPIO_MODE_OUTPUT)==ESP_OK;
}

static bool oled_start(void) {
    if (!output(GPIO_NUM_36,0) || !output(GPIO_NUM_21,0)) return false;
    vTaskDelay(pdMS_TO_TICKS(70));
    if (gpio_set_level(GPIO_NUM_21,1)!=ESP_OK) return false;
    vTaskDelay(pdMS_TO_TICKS(100));
    i2c_master_bus_config_t bus={.i2c_port=I2C_NUM_0,.sda_io_num=GPIO_NUM_17,
        .scl_io_num=GPIO_NUM_18,.clk_source=I2C_CLK_SRC_DEFAULT,.glitch_ignore_cnt=7,
        .flags.enable_internal_pullup=true};
    i2c_device_config_t dev={.dev_addr_length=I2C_ADDR_BIT_LEN_7,.device_address=0x3c,.scl_speed_hz=400000};
    i2c_master_bus_handle_t h;
    static const uint8_t init[]={0,0xae,0xd5,0x80,0xa8,63,0xd3,0,0x40,0x8d,0x14,
        0x20,2,0xa1,0xc8,0xda,0x12,0x81,0x7f,0xd9,0xf1,0xdb,0x40,0xa4,0xa6,0x2e,0xaf};
    return i2c_new_master_bus(&bus,&h)==ESP_OK && i2c_master_bus_add_device(h,&dev,&screen)==ESP_OK
        && i2c_master_transmit(screen,init,sizeof init,50)==ESP_OK;
}

static bool show(const uint8_t *pixels) {
    static bool complete;
    static uint8_t prior[1024];
    bool dirty=!complete;
    complete=false;
    uint8_t packet[129]={0x40};
    for (unsigned i=0;i<8;++i) {
        if (!dirty && !memcmp(prior+128*i,pixels+128*i,128)) continue;
        const uint8_t row[]={0,(uint8_t)(0xb0+i),0,0x10};
        memcpy(packet+1,pixels+128*i,128);
        if (i2c_master_transmit(screen,row,sizeof row,30)!=ESP_OK ||
            i2c_master_transmit(screen,packet,sizeof packet,30)!=ESP_OK) return false;
    }
    memcpy(prior,pixels,sizeof prior);
    complete=true;
    return true;
}

// Capture PPS and DIO1 on the same APB clock. esp_timer is only
// the coarse clock for scheduling. No USB timestamps enter the fit.
static volatile uint32_t fine_edge, fine_irq;
uint32_t fine_pps(void) {return fine_edge;}
uint32_t fine_local(void) {return 0;} // Follower only
uint32_t fine_radio(void) {return fine_irq;}
static bool latch(mcpwm_cap_channel_handle_t ch,
                  const mcpwm_capture_event_data_t *event,void *radio) {
    if (radio) { fine_irq=event->cap_value; return false; }
    fine_edge=event->cap_value;
    const int64_t now=esp_timer_get_time();
    portENTER_CRITICAL_ISR(&edge_lock);
    latest=now;
    portEXIT_CRITICAL_ISR(&edge_lock);
    return false;
}
static bool captures(void) {
    mcpwm_cap_timer_handle_t timer;
    mcpwm_capture_timer_config_t cfg={.group_id=0,.clk_src=MCPWM_CAPTURE_CLK_SRC_DEFAULT};
    uint32_t rate;
    if (mcpwm_new_capture_timer(&cfg,&timer)!=ESP_OK ||
        mcpwm_capture_timer_get_resolution(timer,&rate)!=ESP_OK || rate!=80000000) return false;
    for (unsigned i=0;i<2;i++) {
        mcpwm_cap_channel_handle_t channel;
        mcpwm_capture_channel_config_t pin={.gpio_num=i?14:41,.prescale=1,.flags.pos_edge=1};
        mcpwm_capture_event_callbacks_t cb={.on_cap=latch};
        if (mcpwm_new_capture_channel(timer,&pin,&channel)!=ESP_OK ||
            mcpwm_capture_channel_register_event_callbacks(channel,&cb,i?&radio_capture:NULL)!=ESP_OK ||
            mcpwm_capture_channel_enable(channel)!=ESP_OK) return false;
    }
    // Exclusive timing bench. Third capture channel is software-only.
    mcpwm_ll_capture_enable_channel(MCPWM_LL_GET_HW(0),2,true);
    return mcpwm_capture_timer_enable(timer)==ESP_OK && mcpwm_capture_timer_start(timer)==ESP_OK;
}

static bool gnss_start(void) {
    gpio_config_t passive={.pin_bit_mask=(1ULL<<38)|(1ULL<<39)|(1ULL<<40)|(1ULL<<42),
                           .mode=GPIO_MODE_INPUT};
    gpio_config_t pps={.pin_bit_mask=1ULL<<41,.mode=GPIO_MODE_INPUT,
                       .pull_down_en=GPIO_PULLDOWN_ENABLE};
    uart_config_t uart={.baud_rate=9600,.data_bits=UART_DATA_8_BITS,.parity=UART_PARITY_DISABLE,
        .stop_bits=UART_STOP_BITS_1,.flow_ctrl=UART_HW_FLOWCTRL_DISABLE,.source_clk=UART_SCLK_DEFAULT};
    return gpio_config(&passive)==ESP_OK && gpio_config(&pps)==ESP_OK
        && captures()
        && uart_driver_install(UART_NUM_1,1024,0,0,NULL,0)==ESP_OK
        && uart_param_config(UART_NUM_1,&uart)==ESP_OK
        && uart_set_pin(UART_NUM_1,UART_PIN_NO_CHANGE,39,UART_PIN_NO_CHANGE,UART_PIN_NO_CHANGE)==ESP_OK
        && output(GPIO_NUM_34,0);
}

static spi_device_handle_t spi;
static bool bus;
uint32_t tick(void) {return esp_timer_get_time();}
uint32_t edge(void) {
    portENTER_CRITICAL(&edge_lock);
    uint32_t p=latest;
    portEXIT_CRITICAL(&edge_lock);
    return p;
}
void pair_idle(void) {vTaskDelay(1);}
void restore(void) {}
bool dio(void) {return gpio_get_level(GPIO_NUM_14);}
// The radio publishes one snapshot per second. Slow I2C or a missing
// display can never hold the radio task waiting for a frame to finish.
static void display_worker(void *arg) {
    bool online=oled_start();
    static uint8_t pixels[1024];
    watch_view v;
    for (;;) {
        if (xQueueReceive(frames,&v,portMAX_DELAY)!=pdTRUE) continue;
        watch_frame(&v,pixels);
        // A failed write invalidates the page cache. The next snapshot
        // redraws every page. Never reset shared power rails during a run.
        if (online && show(pixels)) ++frame_ok;
        else ++frame_error;
    }
}
void display(const panel *s,bool active) {
    if (active) {
        start_ok=frame_ok;
        start_error=frame_error;
        return;
    }
    watch_view v={.state=*s};
    if (frames) xQueueOverwrite(frames,&v);
}
void display_watch(const panel *s,unsigned pattern,unsigned second,unsigned duration,
                   unsigned turns,unsigned received,unsigned sats) {
    watch_view v={*s,pattern,second,duration,turns,received,sats,true};
    if (frames) xQueueOverwrite(frames,&v);
}
void display_result(unsigned id) {
    char status[72];
    snprintf(status,sizeof status,"U %08x %u %u %u",id,(unsigned)frame_ok-start_ok,
             (unsigned)frame_error-start_error,frames!=NULL);
    emit(status);
}

void emit(const char *s) {
    usb_serial_jtag_write_bytes(s,strlen(s),10);
    usb_serial_jtag_write_bytes("\n",1,10);
}
int input(void) {
    uint8_t c;
    return usb_serial_jtag_read_bytes(&c,1,0)==1?c:-1;
}
void service(void) {
    uint8_t b[128];
    int n=uart_read_bytes(UART_NUM_1,b,sizeof b,0);
    for (int i=0;i<n;i++) gnss(b[i]);
}

static bool ready(void) {
    uint32_t t=tick();
    while (gpio_get_level(GPIO_NUM_13)) if (tick()-t>20000) return false;
    return true;
}
static bool safe_pins(void) {
    gpio_config_t in={.mode=GPIO_MODE_INPUT,.pin_bit_mask=(1ULL<<13)|(1ULL<<14)};
    return output(2,0) && output(5,0) && output(7,0) && output(12,0) &&
           output(8,1) && gpio_config(&in)==ESP_OK;
}
bool physical_init(void) {
    if (spi || bus || !safe_pins()) return false;
    spi_bus_config_t pins={.mosi_io_num=10,.miso_io_num=11,.sclk_io_num=9,
        .quadwp_io_num=-1,.quadhd_io_num=-1,.max_transfer_sz=64};
    spi_device_interface_config_t d={.clock_speed_hz=2000000,.spics_io_num=-1,.queue_size=1};
    if (spi_bus_initialize(SPI2_HOST,&pins,SPI_DMA_DISABLED)!=ESP_OK) return false;
    bus=true;
    if (spi_bus_add_device(SPI2_HOST,&d,&spi)!=ESP_OK || gpio_set_level(7,1)) return false;
    vTaskDelay(pdMS_TO_TICKS(20));
    if (gpio_set_level(12,1)) return false;
    vTaskDelay(pdMS_TO_TICKS(20));
    return ready();
}
bool select_radio(bool tx) {
    return gpio_set_level(5,tx)==ESP_OK && gpio_set_level(2,1)==ESP_OK;
}
void radio_off(void) {
    safe_pins();
    if (spi && spi_bus_remove_device(spi)==ESP_OK) spi=NULL;
    if (bus && !spi && spi_bus_free(SPI2_HOST)==ESP_OK) bus=false;
}
// Read the hardware counter through the PToB fine-clock capture path.
// Channel 2 has no interrupt and is used only inside edge_lock.
static inline __attribute__((always_inline)) bool fine_now(uint32_t *v) {
    mcpwm_dev_t *d=MCPWM_LL_GET_HW(0);
    const uint32_t mask=1u<<29;
    d->int_clr.val=mask;
    unsigned n=0;
    for (;n<128 && (d->int_raw.val&mask);n++) {}
    if (n==128) return false;
    mcpwm_ll_trigger_soft_capture(d,2);
    for (n=0;n<128;n++) if (d->int_raw.val&mask) {
        *v=mcpwm_ll_capture_get_value(d,2);
        return true;
    }
    return false;
}
// Keep both captures and the scheduled NSS edge in instruction RAM.
// Only the final short wait masks interrupts. Retain both conservative
// bracket endpoints and the original failure cutoff, even on a late entry.
static bool IRAM_ATTR __attribute__((noinline)) release_at(sample *s) {
    portENTER_CRITICAL(&edge_lock);
    bool ok=false;
    uint32_t lo=0,hi=0;
    for (unsigned n=0;n<512;n++) {
        ok=fine_now(&lo);
        if (!ok || (int32_t)(lo-s->target_tick)>=0) break;
    }
    int early=(int32_t)(lo-s->target_tick);
    if (!ok || early<0 || early>4000) {
        gpio_ll_set_level(&GPIO,12,0);
        gpio_ll_set_level(&GPIO,8,1);
        ok=false;
    } else {
        gpio_ll_set_level(&GPIO,8,1);
        ok=fine_now(&hi);
        s->open=early/80;
        s->close=((int32_t)(hi-s->target_tick)+79)/80;
    }
    portEXIT_CRITICAL(&edge_lock);
    return ok;
}
bool transfer(const uint8_t *tx,uint8_t *rx,unsigned n,uint32_t when,sample *s) {
    spi_transaction_t t={.length=n*8,.tx_buffer=tx,.rx_buffer=rx};
    if (!spi || !n || n>64 || !ready() || gpio_set_level(8,0)) return false;
    bool ok=spi_device_polling_transmit(spi,&t)==ESP_OK;
    if (s && ok) {
        while ((int32_t)(when-tick())>32) {}
        ok=release_at(s);
    } else if (gpio_set_level(8,1)) ok=false;
    esp_rom_delay_us(2);
    return ok && ready();
}
void app_main(void) {
    if (esp_psram_get_size()!=2*1024*1024) return;
    usb_serial_jtag_driver_config_t usb={.rx_buffer_size=512,.tx_buffer_size=4096};
    if (!safe_pins() || usb_serial_jtag_driver_install(&usb)!=ESP_OK || !gnss_start()) return;
    frames=xQueueCreate(1,sizeof(watch_view));
    if (frames && xTaskCreatePinnedToCore(display_worker,"oled",4096,NULL,1,NULL,
            1-xPortGetCoreID())!=pdPASS) {
        vQueueDelete(frames);
        frames=NULL;
    }
    run_pair(true);
}
