// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Heltec WiFi LoRa 32 V4.3 S3R2, L76K. Offline diagnostic with optional RX bench.
#include <stdio.h>
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include <string.h>
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/uart.h"
#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_psram.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pools.h"
#include "status.h"
#include "bench.h"
#include "radio.h"

_Static_assert(CONFIG_ESP_WIFI_STATIC_RX_BUFFER_NUM==6 && CONFIG_ESP_WIFI_STATIC_TX_BUFFER_NUM==5,
               "field Wi-Fi profile mismatch");

static lc_pools pools;
static navigation nav;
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
    uint8_t packet[129]={0x40};
    for (unsigned i=0;i<8;++i) {
        const uint8_t row[]={0,(uint8_t)(0xb0+i),0,0x10};
        memcpy(packet+1,pixels+128*i,128);
        if (i2c_master_transmit(screen,row,sizeof row,30)!=ESP_OK ||
            i2c_master_transmit(screen,packet,sizeof packet,30)!=ESP_OK) return false;
    }
    return true;
}

static void pps_isr(void *unused) {
    (void)unused;
    const int64_t now=esp_timer_get_time();
    portENTER_CRITICAL_ISR(&edge_lock);
    latest=now;
    portEXIT_CRITICAL_ISR(&edge_lock);
}

static bool gnss_start(void) {
    gpio_config_t passive={.pin_bit_mask=(1ULL<<38)|(1ULL<<39)|(1ULL<<40)|(1ULL<<42),
                           .mode=GPIO_MODE_INPUT};
    gpio_config_t pps={.pin_bit_mask=1ULL<<41,.mode=GPIO_MODE_INPUT,
                       .pull_down_en=GPIO_PULLDOWN_ENABLE,.intr_type=GPIO_INTR_POSEDGE};
    uart_config_t uart={.baud_rate=9600,.data_bits=UART_DATA_8_BITS,.parity=UART_PARITY_DISABLE,
        .stop_bits=UART_STOP_BITS_1,.flow_ctrl=UART_HW_FLOWCTRL_DISABLE,.source_clk=UART_SCLK_DEFAULT};
    return gpio_config(&passive)==ESP_OK && gpio_config(&pps)==ESP_OK
        && gpio_install_isr_service(0)==ESP_OK && gpio_isr_handler_add(GPIO_NUM_41,pps_isr,NULL)==ESP_OK
        && uart_driver_install(UART_NUM_1,1024,0,0,NULL,0)==ESP_OK
        && uart_param_config(UART_NUM_1,&uart)==ESP_OK
        && uart_set_pin(UART_NUM_1,UART_PIN_NO_CHANGE,39,UART_PIN_NO_CHANGE,UART_PIN_NO_CHANGE)==ESP_OK
        && output(GPIO_NUM_34,0);
}

static bool wifi_buffers(void) {
    wifi_init_config_t cfg=WIFI_INIT_CONFIG_DEFAULT();
    cfg.nvs_enable=0;
    // Reserve the driver state. No STA, AP, scan, NVS, or network credentials.
    return esp_event_loop_create_default()==ESP_OK && esp_wifi_init(&cfg)==ESP_OK;
}

static bench trial;
static radio chip;
static bool running,attempted,radio_ok,core_ok,clean,acquired;
static unsigned cycle;
static int64_t start_us;
static unsigned min_ram,min_ext,free_before,ext_before,stack_min;

static unsigned internal_free(void) {return heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);}
static unsigned external_free(void) {return heap_caps_get_free_size(MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);}

// Synthetic reserves for driver and network features absent from this image.
// Exercise data integrity and release under pressure without starting Wi-Fi.
enum { INT_CHUNKS=36, EXT_CHUNKS=45, INT_BYTES=4096, EXT_BYTES=16384 };
static uint32_t *pads[INT_CHUNKS+EXT_CHUNKS];
static unsigned pad_count;
static unsigned pad_words(unsigned i) {
    return (i<INT_CHUNKS?INT_BYTES:EXT_BYTES)/sizeof(uint32_t);
}
static uint32_t pattern(unsigned i,unsigned j) {
    return (i*0x01010101u)^(j*0x9e3779b9u)^cycle;
}
static bool pressure_open(void) {
    if (pad_count || internal_free()<LC_INTERNAL_FLOOR+INT_CHUNKS*INT_BYTES+8192 ||
        external_free()<LC_EXTERNAL_FLOOR+EXT_CHUNKS*EXT_BYTES+8192) return false;
    while (pad_count<INT_CHUNKS+EXT_CHUNKS) {
        unsigned i=pad_count;
        unsigned cap=i<INT_CHUNKS?MALLOC_CAP_INTERNAL:MALLOC_CAP_SPIRAM;
        pads[i]=heap_caps_malloc(pad_words(i)*sizeof(uint32_t),cap|MALLOC_CAP_8BIT);
        if (!pads[i]) return false;
        ++pad_count;
        for (unsigned j=0;j<pad_words(i);++j) pads[i][j]=pattern(i,j);
    }
    return true;
}
static bool pressure_close(void) {
    bool ok=true;
    while (pad_count) {
        unsigned i=--pad_count;
        for (unsigned j=0;j<pad_words(i);++j)
            if (pads[i][j]!=pattern(i,j)) ok=false;
        heap_caps_free(pads[i]);
        pads[i]=NULL;
    }
    return ok;
}

static void bench_start(void) {
    if (running || (attempted && !clean)) return;
    attempted=true;
    ++cycle;
    start_us=esp_timer_get_time();
    free_before=internal_free();
    ext_before=external_free();
    min_ram=free_before;
    min_ext=ext_before;
    stack_min=uxTaskGetStackHighWaterMark(NULL);
    clean=false;
    core_ok=bench_open(&trial,&pools);
    chip=(radio){0};
    acquired=core_ok;
    radio_ok=acquired && rx_open(&chip);
    if (radio_ok && !pressure_open()) {
        trial.fault="RAM LOAD";
        core_ok=false;
    }
    running=true;
}

static void bench_step(void) {
    if (!running) return;
    if (core_ok && radio_ok) radio_ok=rx_step(&chip);
    if (core_ok && radio_ok) core_ok=bench_round(&trial,&pools);
    unsigned a=internal_free(),b=external_free(),c=uxTaskGetStackHighWaterMark(NULL);
    if (a<min_ram) min_ram=a;
    if (b<min_ext) min_ext=b;
    if (c<stack_min) stack_min=c;
    if (a<LC_INTERNAL_FLOOR || b<LC_EXTERNAL_FLOOR || c<1024) {
        if (!trial.fault) trial.fault="HEADROOM";
        core_ok=false;
    }
    if (core_ok && radio_ok && trial.rounds<ROUNDS) return;
    unsigned loaded=pad_count;
    if (!pressure_close()) {
        trial.fault="RAM DATA";
        core_ok=false;
    }
    if (pools.enabled==LC_POOL_ALL) {
        if (acquired && !rx_close(&chip)) radio_ok=false;
        if (!bench_close(&trial,&pools)) core_ok=false;
    }
    running=false;
    unsigned low=heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT);
    unsigned ext_low=heap_caps_get_minimum_free_size(MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    if (low<min_ram) min_ram=low;
    if (ext_low<min_ext) min_ext=ext_low;
    c=uxTaskGetStackHighWaterMark(NULL);
    if (c<stack_min) stack_min=c;
    if (!trial.fault && (min_ram<LC_INTERNAL_FLOOR || min_ext<LC_EXTERNAL_FLOOR || stack_min<1024 ||
            !heap_caps_check_integrity_all(false))) {
        trial.fault="HEAP CHECK";
        core_ok=false;
    }
    if (!trial.fault && (internal_free()+1024<free_before || external_free()+1024<ext_before ||
            internal_free()<LC_INTERNAL_FLOOR || external_free()<LC_EXTERNAL_FLOOR)) {
        trial.fault="RAM RETURN";
        core_ok=false;
    }
    clean=core_ok && radio_ok && loaded==INT_CHUNKS+EXT_CHUNKS && trial.rounds==ROUNDS && chip.round==ROUNDS &&
        chip.irq==ROUNDS && chip.fifo==ROUNDS*256 &&
        chip.timeouts+chip.packets+chip.crc==ROUNDS;
    printf("LC BENCH %s core=%s radio=%s rounds=%u first=%u duplicates=%u packed=%u "
           "fifo_bytes=%u irq=%u err=%04x worst_spi_us=%u last_rssi_half_dbm=%d "
           "cycle=%u timeouts=%u packets=%u crc=%u min_wait_us=%u max_wait_us=%u "
           "loaded=%u rssi_n=%u early_floor=%u late_floor=%u weak_half=%d strong_half=%d "
           "ram_before=%u ram_min=%u ram_after=%u psram_before=%u psram_min=%u psram_after=%u "
           "stack_min=%u elapsed_us=%lld\n",clean?"PASS":"FAIL",
           trial.fault?trial.fault:core_ok?"PASS":"SKIP",
           chip.fault?chip.fault:radio_ok?"PASS":"SKIP",trial.rounds,trial.first,trial.repeats,
           trial.packed,chip.fifo,chip.irq,chip.errors,chip.worst_us,chip.rssi_half,
           cycle,chip.timeouts,chip.packets,chip.crc,chip.timeouts?chip.min_wait:0,chip.max_wait,
           loaded,chip.samples,chip.initial_floor,chip.settled_floor,chip.weakest,chip.strongest,
           free_before,min_ram,internal_free(),ext_before,min_ext,external_free(),stack_min,
           (long long)(esp_timer_get_time()-start_us));
}

static void identify(bool oled,bool gnss,bool wifi,bool test) {
    printf("LC HTV4 diag4 rf=off oled=%u uart=%u wifi_init=%u controller=%u\n",
           oled,gnss,wifi,test);
}

void app_main(void) {
    if (esp_psram_get_size()!=2*1024*1024) {
        printf("LC STOP expected S3R2 2 MiB PSRAM, GPIO untouched\n");
        return;
    }
    bool oled=oled_start();
    uint8_t *pixels=heap_caps_calloc(1,1024,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);
    gpio_config_t key={.pin_bit_mask=1ULL<<0,.mode=GPIO_MODE_INPUT,.pull_up_en=GPIO_PULLUP_ENABLE};
    bool button=gpio_config(&key)==ESP_OK;
    bool gnss=gnss_start(),wifi=wifi_buffers(),test=field_check(&pools);
    console_line line={0};
    usb_serial_jtag_driver_config_t usb_config={.rx_buffer_size=512,.tx_buffer_size=4096};
    bool usb=usb_serial_jtag_driver_install(&usb_config)==ESP_OK;
    if (usb) usb_serial_jtag_vfs_use_driver();
    else printf("LC STOP USB DRIVER\n");
    identify(oled && pixels,gnss,wifi,test);
    unsigned page=0,failures=0;
    int64_t press=0;
    bool held=false;
    int64_t redraw=0,report=0;
    const unsigned caps=MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT;
    for (;;) {
        char data[128];
        int n=gnss?uart_read_bytes(UART_NUM_1,data,sizeof data,0):0;
        const int64_t now=esp_timer_get_time();
        for (int i=0;i<n;++i) nmea_byte(&nav,data[i],now);
        portENTER_CRITICAL(&edge_lock);
        int64_t edge=latest;
        portEXIT_CRITICAL(&edge_lock);
        if (edge!=nav.edge && edge<=now) pulse_edge(&nav,edge);
        char input[32];
        int bytes=usb?usb_serial_jtag_read_bytes(input,sizeof input,0):0;
        for (int i=0;i<bytes;++i) {
            int command=console_byte(&line,input[i],now);
            if (running) continue;
            if (command==USB_INFO) identify(oled && pixels && !failures,gnss,wifi,test);
            if (command==USB_BENCH && test && wifi && !press && !held) {
                page=2;
                bench_start();
                redraw=report=0;
            }
        }
        if (button && !gpio_get_level(GPIO_NUM_0)) {
            if (!press) press=now;
            if (!held && now-press>=2000000 && page==2 && test && wifi && !running) {
                held=true;
                bench_start();
                redraw=report=0;
            }
        } else if (press) {
            if (!held && now-press>50000 && !running) page=(page+1)%3;
            press=0;
            held=false;
            redraw=0;
        }
        bench_step();
        if (now>=redraw) {
            panel s;
            unsigned used=0; // Synthetic owners are never subscribers.
            snapshot(&nav,now,heap_caps_get_free_size(caps),heap_caps_get_minimum_free_size(caps),
                     heap_caps_get_free_size(MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT),test && wifi,used,&s);
            if (!gnss) strcpy(s.gnss,"UART ERROR");
            s.busy=running;
            s.attempted=attempted;
            s.ok=clean;
            s.rounds=trial.rounds;
            s.rf_rounds=chip.round;
            s.radio_fault=chip.fault;
            s.core_fault=trial.fault;
            if (running) strcpy(s.cell,"BENCH");
            if (attempted && !running && !clean) strcpy(s.cell,"TEST FAILED");
            if (oled && pixels) {
                render(&s,page,pixels);
                if (!show(pixels)) ++failures;
            }
            if (now>=report) {
                printf("LC %s gnss=%s pps=%s cell=%s rf=%s nmea=%u bad=%u other=%u tag=%s reject=%s checksum=%u overflow=%u edges=%u "
                       "ram_k=%u low_k=%u psram_k=%u screen_err=%u\n",s.time,s.gnss,s.pps,s.cell,
                       running?"rx-test":"off",nav.valid,nav.bad,nav.other,
                       nav.other_tag[0]?nav.other_tag:"NONE",nav.bad_tag[0]?nav.bad_tag:"NONE",
                       nav.checksum,nav.overflow,nav.edges,s.free_k,s.low_k,s.external_k,failures);
                report=now+2000000;
            }
            redraw=now+200000;
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
