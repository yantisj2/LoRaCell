// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Meshnology W12 V0.2. Only RxDone or invited TxDone reaches the capture pad. HeaderValid
// stays sticky in the radio for RadioLib's explicit-header integrity check.
#include "radio.h"
#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#endif
#ifdef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
#include "trial.h"
#endif
#include "w12_ui.h"
#include "esp_mac.h"
#include "esp_app_desc.h"
#include "esp_random.h"
#include "hal/mcpwm_ll.h"
#include <cstdio>
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "driver/mcpwm_cap.h"
#include "driver/usb_serial_jtag.h"
#include "esp_timer.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <modules/LR2021/LR2021.h>
#include <cstring>
#include <initializer_list>

namespace {
constexpr auto reset=GPIO_NUM_12, cs=GPIO_NUM_8, busy=GPIO_NUM_13, irq=GPIO_NUM_14;
constexpr auto sub=GPIO_NUM_4, high=GPIO_NUM_3;
spi_device_handle_t device;
void off() {
    gpio_set_level(reset,0);
    gpio_set_level(sub,0);
    gpio_set_level(high,0);
}

// Same fine counter and command-release method as the HTV4. Reserve
// group 1 channel 2 for software reads. The LR2021 executes SetTx on
// NSS rising (LR20xx Rev 2.2, 5.4.1.4). Do the SPI work early.
portMUX_TYPE lock=portMUX_INITIALIZER_UNLOCKED;
uint32_t command_target,edge_before,edge_after;
static inline bool IRAM_ATTR fine_now(uint32_t *v) {
    mcpwm_dev_t *d=MCPWM_LL_GET_HW(1);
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
static bool IRAM_ATTR release_command() {
    uint32_t value;
    // Only the last few us and the rising edge disable preemption.
    for (unsigned n=0;;n++) {
        if (n>=16000 || !fine_now(&value)) return false;
        int32_t left=(int32_t)(command_target-value);
        if (left>160000 || left<0) return false;
        if (left<=1440) break;
    }
    portENTER_CRITICAL(&lock);
    bool ok=true;
    for (unsigned n=0;n<128;n++) {
        ok=fine_now(&edge_before);
        if (!ok || (int32_t)(edge_before-command_target)>=0) break;
    }
    int32_t late=(int32_t)(edge_before-command_target);
    if (!ok || late<0 || late>240) {
        gpio_set_level(reset,0);
        gpio_set_level(cs,1);
        ok=false;
    } else {
        ok=gpio_set_level(cs,1)==ESP_OK && fine_now(&edge_after);
    }
    portEXIT_CRITICAL(&lock);
    return ok;
}

class Bus final : public RadioLibHal {
public:
    bool ok=true;
    bool fifo=false,fire=false;
    Bus():RadioLibHal(GPIO_MODE_INPUT,GPIO_MODE_INPUT_OUTPUT,0,1,
                      GPIO_INTR_POSEDGE,GPIO_INTR_NEGEDGE) {}
    void pinMode(uint32_t p,uint32_t mode) override {
        if (p!=RADIOLIB_NC && gpio_set_direction(gpio_num_t(p),gpio_mode_t(mode))) ok=false;
    }
    void digitalWrite(uint32_t p,uint32_t v) override {
        if (p!=RADIOLIB_NC && gpio_set_level(gpio_num_t(p),v)) ok=false;
    }
    uint32_t digitalRead(uint32_t p) override {
        return p==RADIOLIB_NC?0:gpio_get_level(gpio_num_t(p));
    }
    void attachInterrupt(uint32_t,void(*)(void),uint32_t) override {}
    void detachInterrupt(uint32_t) override {}
    void delay(RadioLibTime_t ms) override { vTaskDelay(pdMS_TO_TICKS(ms)); }
    void delayMicroseconds(RadioLibTime_t us) override { esp_rom_delay_us(us); }
    RadioLibTime_t millis() override { return micros_now()/1000; }
    RadioLibTime_t micros() override { return micros_now(); }
    long pulseIn(uint32_t,uint32_t,RadioLibTime_t) override { return 0; }
    void yield() override { esp_rom_delay_us(8); } // bounded BUSY polling
    void spiBegin() override {}
    void spiEnd() override {}
    void spiBeginTransaction() override {}
    void spiEndTransaction() override {}
    void spiTransfer(uint8_t *in,size_t n,uint8_t *out) override {
        static uint8_t tx[512],rx[512];
        static spi_transaction_t t;
        if (out) memset(out,0,n);
        if (!ok || n>sizeof tx || !n) { ok=false; return; }
        if (in) memcpy(tx,in,n);
        else memset(tx,0,n);
        // Single-use FIFO and finite Tx gates. No auto modes or continuous TX.
        if (n>=2) switch (tx[0]*256+tx[1]) {
            case RADIOLIB_LR2021_CMD_WRITE_TX_FIFO:
                if (fifo && n==18) { fifo=false; break; }
                ok=false; off(); return;
            case RADIOLIB_LR2021_CMD_SET_TX:
                if (fire && n==5 && !tx[2] && tx[3]==2 && !tx[4]) { fire=false; break; }
                ok=false; off(); return;
            case RADIOLIB_LR2021_CMD_SET_TX_TEST_MODE:
            case RADIOLIB_LR2021_CMD_SET_AUTO_RX_TX:
            case RADIOLIB_LR2021_CMD_SET_BLE_TX:
                ok=false; off(); return;
        }
        t={}; t.length=n*8; t.tx_buffer=tx; t.rx_buffer=rx;
        spi_transaction_t *done=nullptr;
        if (n==5 && tx[0]*256+tx[1]==RADIOLIB_LR2021_CMD_SET_TX) {
            if (spi_device_polling_transmit(device,&t) || !release_command()) {
                ok=false; off(); return;
            }
        } else if (spi_device_queue_trans(device,&t,10) ||
                   spi_device_get_trans_result(device,&done,10) || done!=&t) {
            ok=false; off(); return; // permanently retire on DMA uncertainty
        }
        if (out) memcpy(out,rx,n);
    }
};
Bus bus;
Module module(&bus,cs,irq,reset,busy);
LR2021 radio(&module);
uint32_t edges,stamp;
uint32_t boot;
bool cancelled;
bool latch(mcpwm_cap_channel_handle_t,const mcpwm_capture_event_data_t *e,void *) {
    portENTER_CRITICAL_ISR(&lock);
    ++edges;
    stamp=e->cap_value;
    portEXIT_CRITICAL_ISR(&lock);
    return false;
}

bool start() {
    gpio_config_t pins{};
    pins.mode=GPIO_MODE_INPUT_OUTPUT;
    pins.pin_bit_mask=(1ULL<<cs)|(1ULL<<reset)|(1ULL<<sub)|(1ULL<<high);
    if (gpio_set_level(cs,1) || gpio_set_level(reset,0) || gpio_set_level(sub,0) ||
        gpio_set_level(high,0) || gpio_config(&pins)) return false;
    pins.mode=GPIO_MODE_INPUT;
    pins.pin_bit_mask=(1ULL<<busy)|(1ULL<<irq);
    if (gpio_config(&pins)) return false;
    spi_bus_config_t wires{};
    wires.mosi_io_num=10; wires.miso_io_num=11; wires.sclk_io_num=9;
    wires.quadwp_io_num=wires.quadhd_io_num=-1; wires.max_transfer_sz=512;
    spi_device_interface_config_t dev{};
    dev.clock_speed_hz=2000000; dev.spics_io_num=-1; dev.queue_size=1;
    if (spi_bus_initialize(SPI2_HOST,&wires,SPI_DMA_CH_AUTO) ||
        spi_bus_add_device(SPI2_HOST,&dev,&device) || gpio_set_level(sub,1)) return false;
    vTaskDelay(pdMS_TO_TICKS(100));
    module.spiConfig.timeout=30;
    radio.irqDioNum=8;
    if (radio.begin(902.6f,500.f,8,7,0x12,-9,12,0.f)) return false;
    // GC1109 CSD in LF RX/TX. CTX in LF TX only. CPS and 2.4 GHz stay low.
    constexpr uint8_t rx=1u<<(LR2021::MODE_RX-1), tx=1u<<(LR2021::MODE_TX-1);
    for (uint8_t dio : {5,6,9,10,11}) {
        uint8_t fn[]={dio,uint8_t(RADIOLIB_LR2021_DIO_FUNCTION_RF_SWITCH |
            (dio==5?RADIOLIB_LR2021_DIO_SLEEP_PULL_UP:RADIOLIB_LR2021_DIO_SLEEP_PULL_AUTO))};
        uint8_t mode[]={dio,uint8_t(dio==11?rx|tx:dio==9?tx:0)};
        if (module.SPIwriteStream(RADIOLIB_LR2021_CMD_SET_DIO_FUNCTION,fn,2) ||
            module.SPIwriteStream(RADIOLIB_LR2021_CMD_SET_DIO_RF_SWITCH_CONFIG,mode,2)) return false;
    }
    if (radio.setCRC(2) || radio.explicitHeader() || !bus.ok) return false;
    mcpwm_cap_timer_handle_t timer;
    mcpwm_capture_timer_config_t cfg{};
    cfg.group_id=1; cfg.clk_src=MCPWM_CAPTURE_CLK_SRC_DEFAULT;
    mcpwm_cap_channel_handle_t channel;
    mcpwm_capture_channel_config_t pin{};
    pin.gpio_num=irq; pin.prescale=1; pin.flags.pos_edge=1;
    mcpwm_capture_event_callbacks_t cb{};
    cb.on_cap=latch;
    uint32_t hz;
    bool initialized=!mcpwm_new_capture_timer(&cfg,&timer) &&
        !mcpwm_capture_timer_get_resolution(timer,&hz) && hz==80000000 &&
        !mcpwm_new_capture_channel(timer,&pin,&channel) &&
        !mcpwm_capture_channel_register_event_callbacks(channel,&cb,nullptr) &&
        !mcpwm_capture_channel_enable(channel) &&
        !mcpwm_capture_timer_enable(timer) && !mcpwm_capture_timer_start(timer);
    if (initialized) mcpwm_ll_capture_enable_channel(MCPWM_LL_GET_HW(1),2,true);
    return initialized;
}
}

int64_t micros_now() { return esp_timer_get_time(); }
extern "C" void emit(const char *s) {
    usb_serial_jtag_write_bytes(s,strlen(s),10);
    usb_serial_jtag_write_bytes("\n",1,10);
}
extern "C" int input() {
    uint8_t c;
    return usb_serial_jtag_read_bytes(&c,1,0)==1?c:-1;
}
void sleep_tick() { vTaskDelay(1); }
bool pause_until(int64_t due) {
    while (micros_now()<due) {
        if (cancelled || input()=='!') { cancelled=true; return false; }
        vTaskDelay(1);
    }
    return true;
}
bool receive(unsigned channel,unsigned sf,unsigned cr,uint8_t *data,
             unsigned len,int64_t deadline,uint32_t *capture) {
    int64_t before=micros_now();
    if (channel>=32 || !bus.ok || radio.standby() ||
        radio.setFrequency(902.6f+0.8f*channel) || radio.setSpreadingFactor(sf) ||
        radio.setCodingRate(cr) ||
        module.SPIwriteStream(RADIOLIB_LR2021_CMD_CLEAR_RX_FIFO,nullptr,0) ||
        radio.clearIrqFlags(RADIOLIB_LR2021_IRQ_ALL) || gpio_get_level(irq)) return false;
    portENTER_CRITICAL(&lock);
    edges=0;
    portEXIT_CRITICAL(&lock);
    int64_t left=deadline-micros_now();
    if (left<=0 || left>20000000 ||
        radio.startReceive((left*32768+999999)/1000000,
                           RADIOLIB_IRQ_RX_DEFAULT_FLAGS,RADIOLIB_IRQ_RX_DEFAULT_MASK)) return false;
    int64_t armed=micros_now();
    while (micros_now()<deadline) {
        if (cancelled || input()=='!') { cancelled=true; return false; }
        portENTER_CRITICAL(&lock);
        unsigned n=edges;
        *capture=stamp;
        portEXIT_CRITICAL(&lock);
        if (n) {
            uint32_t f=radio.getIrqFlags();
            // The LR2021 accumulates IRQ bits during a search. A failed
            // header may precede a valid one. Require RxDone, HeaderValid,
            // exact length, clean payload CRC and RadioLib's explicit
            // header check. Authenticated modes also verify the full tag.
            if (f&RADIOLIB_LR2021_IRQ_LORA_HDR_CRC_ERROR) emit("W12 HEADER EVENT");
            if (n!=1 || !(f&RADIOLIB_LR2021_IRQ_RX_DONE) ||
                !(f&RADIOLIB_LR2021_IRQ_LORA_HEADER_VALID) ||
                f&(RADIOLIB_LR2021_IRQ_CRC_ERROR|RADIOLIB_LR2021_IRQ_LEN_ERROR|
                   RADIOLIB_LR2021_IRQ_TIMEOUT) || radio.getPacketLength()!=len ||
                radio.readData(data,len) || radio.standby()) {
                char msg[80];
                snprintf(msg,sizeof msg,"W12 REJECT %u %u %u %08x %u %u",channel,sf,n,(unsigned)f,
                         (unsigned)radio.getPacketLength(),len);
                emit(msg);
                return false;
            }
            portENTER_CRITICAL(&lock);
            n=edges;
            portEXIT_CRITICAL(&lock);
            return bus.ok && n==1;
        }
        vTaskDelay(1);
    }
    char row[132];
    snprintf(row,sizeof row,"W12 TIMEOUT %u %u %08x %u %u %u",channel,sf,
             (unsigned)radio.getIrqFlags(),(unsigned)before,(unsigned)armed,(unsigned)deadline);
    emit(row);
    return false;
}
bool park() {
    bus.fifo=bus.fire=false;
    if (bus.ok && !radio.standby() && !radio.clearIrqFlags(RADIOLIB_LR2021_IRQ_ALL)
        && bus.ok && !gpio_get_level(irq)) return true;
    off();
    bus.ok=false;
    return false;
}
void identify(bool ready) {
    uint8_t mac[6]={};
    if (esp_efuse_mac_get_default(mac)) return;
    char line[160],hex[65];
    auto sha=esp_app_get_description()->app_elf_sha256;
    for (int i=0;i<32;i++) snprintf(hex+2*i,3,"%02x",sha[i]);
    snprintf(line,sizeof line,"W12 %s %02x%02x%02x%02x%02x%02x %08x %s",
             ready && bus.ok?"IDLE":"FAULT",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5],
             (unsigned)boot,hex);
    emit(line);
}
// A missed pre-stage leaves the radio silent. Reset before releasing
// NSS if an already shifted command cannot meet its deadline.
static bool due(uint32_t target) {
    int64_t limit=micros_now()+32000;
    while (micros_now()<limit) {
        if (input()>=0) return false;
        uint32_t tick;
        if (!fine_now(&tick)) return false;
        int32_t left=(int32_t)(target-tick);
        if (left<24000 || left>2500000) return false;
        if (left>240000) { sleep_tick(); continue; }
        if (left>80000) continue;
        command_target=target;
        return true;
    }
    return false;
}
bool reply(unsigned ch,unsigned sf,const uint8_t *data,uint32_t target,uint32_t *done) {
    if (!bus.ok || ch>=32 || (sf!=5 && sf!=7) || radio.standby() ||
        radio.setFrequency(902.6f+0.8f*ch) || radio.setOutputPower(-9) ||
        module.SPIwriteStream(RADIOLIB_LR2021_CMD_CLEAR_TX_FIFO,nullptr,0)) return false;
    RadioModeConfig_t cfg{};
    cfg.transmit.data=const_cast<uint8_t*>(data);
    cfg.transmit.len=16;
    bus.fifo=true;
    int rc=radio.stageMode(RADIOLIB_RADIO_MODE_TX,&cfg);
    bool staged=bus.ok && !rc && !bus.fifo && !gpio_get_level(irq);
    bus.fifo=false;
    if (!staged) { emit("W12 STAGE"); return false; }
    portENTER_CRITICAL(&lock);
    edges=0;
    portEXIT_CRITICAL(&lock);
    uint8_t timeout[]={0,2,0}; // 512 RTC ticks, 15.625 ms
    if (!due(target)) { emit("W12 LATE"); return false; }
    bus.fire=true;
    rc=module.SPIwriteStream(RADIOLIB_LR2021_CMD_SET_TX,timeout,3);
    bool sent=bus.ok && !rc && !bus.fire;
    bus.fire=false;
    if (!sent) { emit("W12 FIRE"); return false; }
    int64_t limit=micros_now()+18000;
    while (micros_now()<limit) {
        portENTER_CRITICAL(&lock);
        unsigned n=edges;
        *done=stamp;
        portEXIT_CRITICAL(&lock);
        if (n) {
            uint32_t flags=radio.getIrqFlags();
            if (n!=1 || (flags&~(RADIOLIB_LR2021_IRQ_TX_TIMESTAMP|RADIOLIB_LR2021_IRQ_TX_FIFO))!=RADIOLIB_LR2021_IRQ_TX_DONE) {
                char row[72];
                snprintf(row,sizeof row,"W12 TXIRQ %u %08x %u",n,(unsigned)flags,(unsigned)*done);
                emit(row);
                return false;
            }
            char event[96];
            snprintf(event,sizeof event,"W12 EDGE %u %u %u",(unsigned)target,
                     (unsigned)edge_before,(unsigned)edge_after);
            emit(event);
            return park();
        }
        sleep_tick();
    }
    emit("W12 TX TIMEOUT");
    return false;
}
extern "C" void app_main() {
    usb_serial_jtag_driver_config_t usb{};
    usb.rx_buffer_size=512; usb.tx_buffer_size=4096;
    if (usb_serial_jtag_driver_install(&usb)) return;
    boot=esp_random();
#ifdef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
    trial_open(boot);
#endif
    vTaskPrioritySet(nullptr,10);
    w12_ui_start();
    if (start()) {
        w12_ui_show("IDLE",UINT_MAX,UINT_MAX,UINT_MAX,0,INT_MAX);
        for (;;) { cancelled=false; observe(); }
    }
    w12_ui_show("ERROR",UINT_MAX,UINT_MAX,UINT_MAX,0,INT_MAX);
    emit("W12 RADIO ERROR");
    off();
    emit("W12 STOP");
    for (;;) {
#ifdef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
        trial_pending();
#endif
        if (input()=='?') identify(false);
        sleep_tick();
    }
}
