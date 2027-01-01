/* SPDX-License-Identifier: Apache-2.0
 * Adapted from PToB T096 display.c. See provenance.md.
 * Bounded, synchronous, radio-owner-only writes on the separate SPIM0 bus. */
#include "../lamps.h"
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/drivers/pwm.h>
#include <errno.h>
#include <string.h>
static const struct device *spi=DEVICE_DT_GET(DT_NODELABEL(spi0));
#define PIN(name) GPIO_DT_SPEC_GET(DT_NODELABEL(name),gpios)
static const struct gpio_dt_spec cs=PIN(tft_cs),dc=PIN(tft_dc),reset=PIN(tft_reset);
static const struct pwm_dt_spec backlight=PWM_DT_SPEC_GET(DT_NODELABEL(ui_backlight));
static const struct spi_config config={.frequency=8000000,.operation=SPI_OP_MODE_CONTROLLER|SPI_WORD_SET(8)|SPI_TRANSFER_MSB};
static int64_t transaction_deadline;
static uint8_t pixels[6400];
_Alignas(4) static uint8_t dma[1280];
static const char *unit;
static bool enabled;

static bool send_bytes(size_t len) {
    if (k_uptime_get()+11+(len+999)/1000>=transaction_deadline) return false;
    struct spi_buf tx={.buf=dma,.len=len};
    struct spi_buf_set set={.buffers=&tx,.count=1};
    return !spi_write(spi,&config,&set);
}
static bool command(uint8_t op,const uint8_t *data,size_t len) {
    dma[0]=op;
    bool ok=!gpio_pin_set_dt(&cs,1) && !gpio_pin_set_dt(&dc,0) && send_bytes(1);
    if (ok && len) {
        memcpy(dma,data,len);
        ok=!gpio_pin_set_dt(&dc,1) && send_bytes(len);
    }
    return !gpio_pin_set_dt(&cs,0) && ok;
}
static int init_screen(void) {
    transaction_deadline=k_uptime_get()+500;
    if (!device_is_ready(spi) || !pwm_is_ready_dt(&backlight) ||
        !gpio_is_ready_dt(&cs) || !gpio_is_ready_dt(&dc) || !gpio_is_ready_dt(&reset))
        return -ENODEV;
    if (gpio_pin_configure_dt(&cs,GPIO_OUTPUT_INACTIVE) ||
        gpio_pin_configure_dt(&dc,GPIO_OUTPUT_INACTIVE) ||
        gpio_pin_configure_dt(&reset,GPIO_OUTPUT_INACTIVE)) return -EIO;
    int rc;
 rc=gpio_pin_set_dt(&reset,1);if(rc)return rc;k_msleep(10);
 rc=gpio_pin_set_dt(&reset,0);if(rc)return rc;k_msleep(10);
 bool okay=command(0x01,0,0);k_msleep(150);okay&=command(0x11,0,0);k_msleep(120);
    const uint8_t frame_rate[] = {0x01u, 0x2Cu, 0x2Du};
    const uint8_t frame_partial[] = {0x01u, 0x2Cu, 0x2Du, 0x01u, 0x2Cu, 0x2Du};
    const uint8_t power1[] = {0xA2u, 0x02u, 0x84u};
    const uint8_t power3[] = {0x0Au, 0x00u};
    const uint8_t power4[] = {0x8Au, 0x2Au};
    const uint8_t power5[] = {0x8Au, 0xEEu};
    const uint8_t gamma_pos[] = {
        0x02u,0x1Cu,0x07u,0x12u,0x37u,0x32u,0x29u,0x2Du,
        0x29u,0x25u,0x2Bu,0x39u,0x00u,0x01u,0x03u,0x10u
    };
    const uint8_t gamma_neg[] = {
        0x03u,0x1Du,0x07u,0x06u,0x2Eu,0x2Cu,0x29u,0x2Du,
        0x2Eu,0x2Eu,0x37u,0x3Fu,0x00u,0x00u,0x02u,0x10u
    };
    const uint8_t colmod = 0x05u;
    const uint8_t madctl=0x08u;
    const uint8_t inversion = 0x07u;
    const uint8_t power2 = 0xC5u;
    const uint8_t vcom = 0x0Eu;
    okay &= command(0xB1u, frame_rate, sizeof frame_rate);
    okay &= command(0xB2u, frame_rate, sizeof frame_rate);
    okay &= command(0xB3u, frame_partial, sizeof frame_partial);
    okay &= command(0xB4u, &inversion, 1);
    okay &= command(0xC0u, power1, sizeof power1);
    okay &= command(0xC1u, &power2, 1);
    okay &= command(0xC2u, power3, sizeof power3);
    okay &= command(0xC3u, power4, sizeof power4);
    okay &= command(0xC4u, power5, sizeof power5);
    okay &= command(0xC5u, &vcom, 1);
    okay &= command(0x20u, 0, 0); /* INVOFF */
    okay &= command(0x36u, &madctl, 1);
    okay &= command(0x3Au, &colmod, 1); /* RGB565 */
    okay &= command(0xE0u, gamma_pos, sizeof gamma_pos);
    okay &= command(0xE1u, gamma_neg, sizeof gamma_neg);
    okay &= command(0x13u, 0, 0); /* NORON */
    k_msleep(10);
    okay &= command(0x29u, 0, 0); /* DISPON */
    k_msleep(20);

 return k_uptime_get()>=transaction_deadline?-ETIMEDOUT:okay?0:-EIO;
}

static bool paint(const field_panel *s) {
    transaction_deadline=k_uptime_get()+60;
    lamps_paint(s,unit,pixels);
    const uint8_t col[]={0,24,0,103},row[]={0,0,0,159};
    if (!command(0x2a,col,4) || !command(0x2b,row,4) || !command(0x2c,NULL,0)) return false;
    bool ok=!gpio_pin_set_dt(&cs,1) && !gpio_pin_set_dt(&dc,1);
    for (unsigned start=0;ok && start<12800;start+=640) {
        for (unsigned i=0;i<640;i++) {
            unsigned color=(pixels[(start+i)/2]>>(4*(i&1)))&15;
            uint16_t rgb=lamp_palette[color];
            dma[2*i]=rgb>>8;
            dma[2*i+1]=rgb;
        }
        ok=send_bytes(sizeof dma);
    }
    return !gpio_pin_set_dt(&cs,0) && ok;
}
void lamps_show(const field_panel *s) {
    if (!enabled) return;
    if (!paint(s)) {
        enabled=false;
        (void)pwm_set_pulse_dt(&backlight,0);
    }
}
void lamps_start(const char *id) {
    unit=id;
    enabled=init_screen()==0;
    lamps_show(&(field_panel){0});
    if (enabled && pwm_set_pulse_dt(&backlight,backlight.period/5)) enabled=false;
}
