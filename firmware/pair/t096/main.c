// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Heltec T096 HT-n5262G. One opt-in, bounded field visit per device.
#include "visit_store.h"
#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/hwinfo.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/ring_buffer.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/usb/usb_device.h>
#include <hal/nrf_gpio.h>
#include <zephyr/drivers/gpio/gpio_nrf.h>
#include <nrfx_gpiote.h>
#include <string.h>
#include "pair.h"

#include <stdio.h>
#include "ptob/app.h"
#include "recovery.h"
#include "lamps.h"

static const struct device *const gps=DEVICE_DT_GET(DT_NODELABEL(uart0));
static const struct gpio_dt_spec pps=GPIO_DT_SPEC_GET(DT_NODELABEL(pps),gpios);
static const struct gpio_dt_spec vext=GPIO_DT_SPEC_GET(DT_NODELABEL(vext_enable),gpios);
static const struct gpio_dt_spec enable=GPIO_DT_SPEC_GET(DT_NODELABEL(gnss_enable),gpios);
static const struct gpio_dt_spec irq_pin=GPIO_DT_SPEC_GET(DT_NODELABEL(lora_dio1),gpios);
static nrfx_gpiote_t *gpiote;
static bool cs_task;
RING_BUF_DECLARE(fixes,4096);

static struct r2_identity id;
static struct r2_command command;
static size_t cursor;
static bool pending;

int input(void) {
    if (!pending) {
        if (!r2_console_get(&command)) return -1;
        if (k_uptime_get()-command.arrival>1000) return -1;
        cursor=0;
        pending=true;
    }
    if (command.text[cursor]) return (unsigned char)command.text[cursor++];
    memset(command.text,0,sizeof command.text);
    pending=false;
    return '\n';
}

void emit(const char *line) {
    struct r2_io io;
    r2_console_snapshot(&io);
    if (!io.dtr || io.usb_rc) return;
    char buf[R2_REPLY_BYTES];
    size_t n=strlen(line);
    if (n>=sizeof buf) return;
    memcpy(buf,line,n);
    buf[n++]='\n';
    (void)r2_console_reply(buf,n,k_uptime_get()+R2_REPLY_MS);
}
void service(void) {
    uint8_t b[64];
    unsigned n=ring_buf_get(&fixes,b,sizeof b);
    for (unsigned i=0;i<n;i++) gnss(b[i]);
}
void display(const panel *s,bool active) {}
void pair_idle(void) {
    if (recovery_feed()) recovery_stop();
    k_sleep(K_MSEC(1));
}
uint32_t tick(void) {
    NRF_TIMER3->TASKS_CAPTURE[0]=1;
    return NRF_TIMER3->CC[0];
}
uint32_t edge(void) {return NRF_TIMER3->CC[1];}
uint32_t fine_pps(void) {return NRF_TIMER4->CC[0];}
uint32_t fine_local(void) {
    NRF_TIMER4->TASKS_CAPTURE[4]=1;
    return NRF_TIMER4->CC[4];
}
uint32_t fine_radio(void) {return NRF_TIMER4->CC[1];}

enum { SCK=40, MOSI=11, MISO=14, CS=5, RESET=16, BUSY=19, DIO1=21,
       CTX=41, CSD=12, VFEM=30 };
// Exclusive resources in this USB-only image. TIMER3 remains 1 MHz.
// TIMER4, 16 MHz, latches both physical inputs. No ISR latency in either.
BUILD_ASSERT(!DT_NODE_HAS_STATUS(DT_NODELABEL(timer4), okay));
BUILD_ASSERT(!IS_ENABLED(CONFIG_BT) && !IS_ENABLED(CONFIG_NRFX_GPPI));
enum { SYNC_CH=17, IRQ_CH=18, CS_CH=19 };
static bool capture_start(void) {
    gpiote=gpio_nrf_gpiote_by_port_get(pps.port);
    if (!gpiote || !nrfx_gpiote_init_check(gpiote)) return false;
    for (unsigned i=SYNC_CH;i<=CS_CH;i++)
        if ((NRF_PPI->CHEN&BIT(i)) || NRF_PPI->CH[i].EEP ||
            NRF_PPI->CH[i].TEP || NRF_PPI->FORK[i].TEP) return false;
    NRF_TIMER4->MODE=0;
    NRF_TIMER4->BITMODE=3;
    NRF_TIMER4->PRESCALER=0;
    NRF_TIMER4->TASKS_CLEAR=1;
    NRF_TIMER4->TASKS_START=1;
    const struct gpio_dt_spec *pins[]={&pps,&irq_pin};
    for (unsigned i=0;i<2;i++) {
        const struct gpio_dt_spec *pin=pins[i];
        unsigned n=i?DIO1:NRF_GPIO_PIN_MAP(1,11);
        if (gpio_pin_configure_dt(pin,GPIO_INPUT) ||
            gpio_pin_interrupt_configure_dt(pin,GPIO_INT_EDGE_TO_ACTIVE)) return false;
        nrfx_gpiote_trigger_enable(gpiote,n,false);
        uint32_t event=nrfx_gpiote_in_event_address_get(gpiote,n);
        if (event<(uint32_t)&NRF_GPIOTE->EVENTS_IN[0] ||
            event>(uint32_t)&NRF_GPIOTE->EVENTS_IN[7]) return false;
        NRF_PPI->CH[SYNC_CH+i].EEP=event;
        NRF_PPI->CH[SYNC_CH+i].TEP=(uint32_t)&NRF_TIMER4->TASKS_CAPTURE[i];
    }
    NRF_PPI->FORK[SYNC_CH].TEP=(uint32_t)&NRF_TIMER3->TASKS_CAPTURE[1];
    NRF_PPI->CHENSET=BIT(SYNC_CH)|BIT(IRQ_CH);
    uint8_t ch;
    if (nrfx_gpiote_channel_alloc(gpiote,&ch)) return false;
    nrfx_gpiote_output_config_t out={.drive=NRF_GPIO_PIN_S0S1,
        .input_connect=NRF_GPIO_PIN_INPUT_DISCONNECT,.pull=NRF_GPIO_PIN_NOPULL};
    nrfx_gpiote_task_config_t cfg={.task_ch=ch,.polarity=NRF_GPIOTE_POLARITY_TOGGLE,
                                   .init_val=NRF_GPIOTE_INITIAL_VALUE_HIGH};
    if (nrfx_gpiote_output_configure(gpiote,CS,&out,&cfg)) return false;
    nrfx_gpiote_out_task_enable(gpiote,CS);
    cs_task=true;
    NRF_PPI->CH[CS_CH].EEP=(uint32_t)&NRF_TIMER4->EVENTS_COMPARE[2];
    NRF_PPI->CH[CS_CH].TEP=nrfx_gpiote_set_task_address_get(gpiote,CS);
    NRF_PPI->FORK[CS_CH].TEP=(uint32_t)&NRF_TIMER4->TASKS_CAPTURE[3];
    return true;
}
static void cs_high(void) {
    if (cs_task) nrfx_gpiote_set_task_trigger(gpiote,CS);
    else nrf_gpio_pin_set(CS);
}
static void output(int pin,bool high) {
    nrf_gpio_pin_write(pin,high);
    nrf_gpio_cfg_output(pin);
}
bool dio(void) {return nrf_gpio_pin_read(DIO1);}
static bool ready(void) {
    uint32_t t=tick();
    while (nrf_gpio_pin_read(BUSY)) if (tick()-t>20000) return false;
    return true;
}
bool physical_init(void) {
    nrf_gpio_pin_set(VFEM);
    k_msleep(15);
    nrf_gpio_pin_set(RESET);
    k_msleep(12);
    return ready();
}
bool select_radio(bool tx) {
    nrf_gpio_pin_write(CTX,tx);
    nrf_gpio_pin_set(CSD);
    return true;
}
void radio_off(void) {
    nrf_gpio_pin_clear(CSD);
    nrf_gpio_pin_clear(CTX);
    nrf_gpio_pin_clear(RESET);
    cs_high();
    nrf_gpio_pin_clear(VFEM);
}

bool transfer(const uint8_t *data,uint8_t *rx,unsigned n,uint32_t when,sample *s) {
    if (!n || n>64 || !ready()) return false;
    nrfx_gpiote_clr_task_trigger(gpiote,CS);
    for (unsigned i=0;i<n;i++) {
        uint8_t b=0;
        for (unsigned mask=128;mask;mask>>=1) {
            nrf_gpio_pin_write(MOSI,(data[i]&mask)!=0);
            nrf_gpio_pin_set(SCK);
            b=(b<<1)|nrf_gpio_pin_read(MISO);
            nrf_gpio_pin_clear(SCK);
        }
        rx[i]=b;
    }
    if (s) {
        // Hardware release plus an independent counter capture on the same event.
        NRF_TIMER4->CC[2]=s->target_tick;
        NRF_TIMER4->EVENTS_COMPARE[2]=0;
        if ((int32_t)(when-tick())<50) {radio_off();return false;}
        NRF_PPI->CHENSET=BIT(CS_CH);
        while (!NRF_TIMER4->EVENTS_COMPARE[2] && (int32_t)(tick()-when)<100) {}
        NRF_PPI->CHENCLR=BIT(CS_CH);
        if (!NRF_TIMER4->EVENTS_COMPARE[2] || NRF_TIMER4->CC[3]-s->target_tick>4) {
            radio_off();return false;
        }
        s->fired=NRF_TIMER4->CC[3];
        s->open=0;
        s->close=1;
    } else cs_high();
    k_busy_wait(2);
    return ready();
}

void restore(void) {
    radio_off();
    emit("DFU");
    recovery_stop();
}

static uint8_t dma[2][128];
static unsigned next_dma;
static void gps_event(const struct device *dev,struct uart_event *e,void *unused) {
    if (e->type==UART_RX_BUF_REQUEST) {
        if (!uart_rx_buf_rsp(dev,dma[next_dma],sizeof dma[0])) next_dma^=1;
    } else if (e->type==UART_RX_RDY) {
        ring_buf_put(&fixes,e->data.rx.buf+e->data.rx.offset,e->data.rx.len);
    }
}

// Prove the USB path before enabling navigation or the radio. The
// acknowledgement is specific to this build and this boot. Without it,
// the unfed startup watchdog returns to the resident loader on new builds.
// A known journal proves wired setup already ran for this board and image.
// It never authorizes a transmission. Leave 5 s for manual recovery.
static void admission(int watchdog,int clock) {
    char status[152],accept[48];
    snprintf(status,sizeof status,"QK2 T USB %.16s %016llx %d %d %d %d",
        LC_SOURCE_ID,(unsigned long long)id.boot,id.result,r2_board_safe(),watchdog,clock);
    snprintf(accept,sizeof accept,"LC READY %016llx",(unsigned long long)id.boot);
    bool provisioned=!watchdog && !clock && visit_initialized();
    while (k_uptime_get()<24000) {
        if (provisioned && k_uptime_get()>=5000) {
            if (recovery_feed()) recovery_stop();
            emit("QK2 T RESUME");
            return;
        }
        emit(status);
        for (unsigned i=0;i<20;i++) {
            struct r2_command cmd;
            if (r2_console_get(&cmd) && k_uptime_get()-cmd.arrival<1000) {
                if (!strcmp(cmd.text,"LC DFU")) {
                    restore();
                }
                if (!watchdog && !clock && !strcmp(cmd.text,accept)) {
                    if (recovery_feed()) recovery_stop();
                    emit("QK2 T BOOT");
                    return;
                }
            }
            k_msleep(10);
        }
    }
    recovery_stop();
}

int main(void) {
    k_thread_priority_set(k_current_get(),7);
    r2_identify(&id);
    int rc=recovery_boot(&id);
    r2_platform_start();
    struct r2_platform platform;
    r2_platform_snapshot(&platform);
    r2_console_start();
    admission(rc,platform.clock_result?platform.clock_result:MIN(platform.clock_release,0));
    output(SCK,0);output(MOSI,0);
    nrf_gpio_cfg_input(MISO,NRF_GPIO_PIN_NOPULL);
    nrf_gpio_cfg_input(BUSY,NRF_GPIO_PIN_NOPULL);
    nrf_gpio_cfg_input(DIO1,NRF_GPIO_PIN_NOPULL);
    NRF_TIMER3->MODE=0;
    NRF_TIMER3->BITMODE=3;
    NRF_TIMER3->PRESCALER=4;
    NRF_TIMER3->TASKS_CLEAR=1;
    NRF_TIMER3->TASKS_START=1;
    // PToB T096 gnss.c starts the external rail first. GPS_EN alone
    // leaves the receiver unpowered. Defer EasyDMA until both are on.
    bool pins=gpio_is_ready_dt(&pps) && gpio_is_ready_dt(&vext) && gpio_is_ready_dt(&enable)
        && gpio_is_ready_dt(&irq_pin) && capture_start()
        && !gpio_pin_set_dt(&vext,1);
    k_msleep(10);
    if (!pins || gpio_pin_set_dt(&enable,1)) {
        emit("GPS POWER FAILED");
        recovery_stop();
    }
    k_msleep(120);
    next_dma=1;
    if (device_init(gps) || !device_is_ready(gps) || uart_callback_set(gps,gps_event,NULL) ||
        uart_rx_enable(gps,dma[0],sizeof dma[0],20000)) {
        emit("GPS INIT FAILED");
        recovery_stop();
    }
    lamps_start(id.unit);
    run_pair(false);
    return 0;
}
