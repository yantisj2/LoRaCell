// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Local USB bring-up for the A/B image only. No RF/IP update path.
// The host may try an identical copy, never choose an arbitrary image.
#include "trial.h"
#include "pair.h"
#include "radio.h"
#include "esp_ota_ops.h"
#include "esp_app_desc.h"
#include "esp_system.h"
#include <stdio.h>
#include <string.h>

#if !CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
#error "A/B trial requires pending-verify rollback"
#endif

static uint32_t boot_token;
static bool pending;
static int64_t expires;

static int state(const esp_partition_t *part) {
    esp_ota_img_states_t s;
    return part && esp_ota_get_state_partition(part,&s)==ESP_OK ? (int)s : -1;
}

static bool slot(const esp_partition_t *p) {
    return p && p->type==ESP_PARTITION_TYPE_APP && p->size==0x200000 &&
        ((p->address==0x410000 && p->subtype==ESP_PARTITION_SUBTYPE_APP_OTA_0) ||
         (p->address==0x610000 && p->subtype==ESP_PARTITION_SUBTYPE_APP_OTA_1));
}

void trial_open(uint32_t token) {
    const esp_partition_t *p=esp_ota_get_running_partition();
    const esp_partition_t *other=esp_ota_get_next_update_partition(NULL);
    int s=state(p);
    if (!slot(p) || !slot(other) || p==other ||
        (s!=ESP_OTA_IMG_PENDING_VERIFY && s!=ESP_OTA_IMG_VALID)) {
        emit("W12 SLOT INVALID");
        esp_restart();
    }
    boot_token=token;
    pending=s==ESP_OTA_IMG_PENDING_VERIFY;
    expires=micros_now()+120000000;
}

bool trial_pending(void) {
    if (pending && micros_now()>=expires) esp_restart();
    return pending;
}

bool trial_control(const char *cmd) {
    if (strncmp(cmd,"WU",2)) return false;
    const esp_partition_t *p=esp_ota_get_running_partition();
    const esp_partition_t *other=esp_ota_get_next_update_partition(NULL);
    char line[96];
    if (!strcmp(cmd,"WU?")) {
        snprintf(line,sizeof line,"W12 SLOT %s %d %s %d %08x",
                 p->label,state(p),other->label,state(other),(unsigned)boot_token);
        emit(line);
        return true;
    }
    // These are stale-boot checks for an exclusively owned USB connection.
    // They are not network authorization. Never accept these commands by radio.
    snprintf(line,sizeof line," %08x",(unsigned)boot_token);
    if (strlen(cmd)!=12 || strcmp(cmd+3,line) || !slot(p) || !slot(other) ||
        !park()) goto reject;
    if (trial_pending()) {
        if (cmd[2]=='R') esp_restart(); // deliberately do not confirm
        if (cmd[2]!='V' || state(p)!=ESP_OTA_IMG_PENDING_VERIFY ||
            esp_ota_mark_app_valid_cancel_rollback()!=ESP_OK || state(p)!=ESP_OTA_IMG_VALID)
            goto reject;
        pending=false;
        emit("W12 SLOT VALID");
        return true;
    }
    if (cmd[2]=='T' && state(p)==ESP_OTA_IMG_VALID) {
        uint8_t live[32],candidate[32];
        esp_app_desc_t desc;
        if (esp_ota_get_partition_description(other,&desc)!=ESP_OK ||
            memcmp(&desc,esp_app_get_description(),sizeof desc) ||
            esp_partition_get_sha256(p,live)!=ESP_OK ||
            esp_partition_get_sha256(other,candidate)!=ESP_OK || memcmp(live,candidate,sizeof live) ||
            esp_ota_set_boot_partition(other)!=ESP_OK) goto reject;
        esp_restart();
    }
reject:
    emit("W12 SLOT REFUSED");
    return true;
}
