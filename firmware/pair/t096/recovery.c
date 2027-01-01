// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// PToB-style retained intent, consumed after a physical watchdog reset.
// This bench owns WDT0 exclusively. No dependencies on drivers, .data,
// initialized BSS or scheduler until recovery_boot().
#include "ptob/app.h"
#include "recovery.h"
#include <errno.h>
#include <hal/nrf_power.h>
#include <hal/nrf_wdt.h>
#include <zephyr/drivers/hwinfo.h>
#include <zephyr/init.h>

#define MAGIC 0x4c435535u
#define RELOAD (30u*32768u-1u)
#define UF2 0x57u
static volatile struct {
    uint32_t magic, silicon[2], inverse;
    char build[64];
} request __noinit;

BUILD_ASSERT(!IS_ENABLED(CONFIG_WATCHDOG));
BUILD_ASSERT(IS_ENABLED(CONFIG_SOC_EARLY_RESET_HOOK));
BUILD_ASSERT(CONFIG_SRAM_BASE_ADDRESS >= 0x20020000);
BUILD_ASSERT(sizeof LC_SOURCE_ID==65);

static inline bool bound(void) {
    if (request.magic!=MAGIC || request.inverse!=~MAGIC ||
        request.silicon[0]!=NRF_FICR->DEVICEID[0] ||
        request.silicon[1]!=NRF_FICR->DEVICEID[1]) return false;
    for (unsigned i=0;i<64;i++) if (request.build[i]!=LC_SOURCE_ID[i]) return false;
    return true;
}

void soc_early_reset_hook(void) {
    bool resume=(NRF_POWER->RESETREAS & POWER_RESETREAS_DOG_Msk) && bound();
    request.magic=0;
    __DSB();
    if (NRF_POWER->GPREGRET || NRF_WDT->RUNSTATUS) return;
    if (resume) {
        // Same one-shot value as r2_bootloader_request(), before WDT starts.
        NRF_POWER->RESETREAS=POWER_RESETREAS_DOG_Msk;
        NRF_POWER->GPREGRET=UF2;
        __DSB();
        if (NRF_POWER->GPREGRET==UF2) NVIC_SystemReset();
        return;
    }
    request.silicon[0]=NRF_FICR->DEVICEID[0];
    request.silicon[1]=NRF_FICR->DEVICEID[1];
    for (unsigned i=0;i<64;i++) request.build[i]=LC_SOURCE_ID[i];
    request.inverse=~MAGIC;
    __DMB();
    request.magic=MAGIC;
    __DSB();
    NRF_WDT->CONFIG=WDT_CONFIG_SLEEP_Run << WDT_CONFIG_SLEEP_Pos;
    NRF_WDT->CRV=RELOAD;
    NRF_WDT->RREN=1;
    NRF_WDT->TASKS_START=1;
    __DSB();
}

int recovery_boot(const struct r2_identity *id) {
    if (id->result || r2_board_safe() || !bound() || NRF_POWER->GPREGRET ||
        !NRF_WDT->RUNSTATUS || NRF_WDT->CRV!=RELOAD || NRF_WDT->RREN!=1) return -EACCES;
    return hwinfo_clear_reset_cause();
}

int recovery_feed(void) {
    if (!NRF_WDT->RUNSTATUS || request.magic!=MAGIC) return -EIO;
    NRF_WDT->RR[0]=WDT_RR_RR_Reload;
    return 0;
}

void recovery_stop(void) {
    if (!NRF_WDT->RUNSTATUS) (void)r2_bootloader_request();
    for (;;) k_sleep(K_MSEC(100));
}

// A deliberate idle restart consumes only this boot's DFU ticket. Let the
// hardware watchdog expire: a software reset can leave it running. The
// next reset hook installs the ordinary fail-to-loader ticket again.
void recovery_restart(void) {
    if (!bound() || !NRF_WDT->RUNSTATUS) recovery_stop();
    request.magic=0;
    __DSB();
    recovery_stop();
}
