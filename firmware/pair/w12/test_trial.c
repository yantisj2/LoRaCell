// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Compile the actual USB trial gate against a host fixture. No flash or radio.
#include <assert.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE 1
enum {
    ESP_OK=0, ESP_OTA_IMG_PENDING_VERIFY=1, ESP_OTA_IMG_VALID=2,
    ESP_PARTITION_TYPE_APP=0, ESP_PARTITION_SUBTYPE_APP_OTA_0=16,
    ESP_PARTITION_SUBTYPE_APP_OTA_1=17
};
typedef int esp_ota_img_states_t;
typedef struct {
    unsigned type, size, address, subtype;
    const char *label;
    int state;
    unsigned version;
} esp_partition_t;
typedef struct {unsigned value;} esp_app_desc_t;

static esp_partition_t slots[]={
    {0,0x200000,0x410000,16,"ota_0",1,10},
    {0,0x200000,0x610000,17,"ota_1",-1,10}
};
static unsigned active;
static char last[128];
static int64_t now;
static bool idle=true, altered;
static jmp_buf restarted;
void emit(const char *v) {snprintf(last,sizeof last,"%s",v);}
bool park(void) {return idle;}
int64_t micros_now(void) {return now;}
const esp_partition_t *esp_ota_get_running_partition(void) {return &slots[active];}
const esp_partition_t *esp_ota_get_next_update_partition(const void *ignored) {
    (void)ignored;
    return &slots[active^1];
}
int esp_ota_get_state_partition(const esp_partition_t *p,int *s) {
    *s=p->state;
    return *s==-1 ? -1 : ESP_OK;
}
void esp_restart(void) {longjmp(restarted,1);}
int esp_ota_mark_app_valid_cancel_rollback(void) {
    slots[active].state=2;
    return ESP_OK;
}
int esp_ota_get_partition_description(const esp_partition_t *p,esp_app_desc_t *d) {
    d->value=p->version;
    return ESP_OK;
}
const esp_app_desc_t *esp_app_get_description(void) {
    static const esp_app_desc_t d={10};
    return &d;
}
int esp_partition_get_sha256(const esp_partition_t *p,uint8_t *b) {
    memset(b,p->version+(altered && p==slots+1),32);
    return ESP_OK;
}
int esp_ota_set_boot_partition(const esp_partition_t *p) {
    assert(p==slots+(active^1));
    active^=1;
    slots[active].state=1;
    return ESP_OK;
}
#include "trial.c"

static void refused(const char *cmd) {
    last[0]=0;
    assert(trial_control(cmd) && !strcmp(last,"W12 SLOT REFUSED"));
}

int main(void) {
    trial_open(0x11223344);
    assert(trial_pending());
    assert(!trial_control("WS?"));
    assert(trial_control("WU?") && !strcmp(last,"W12 SLOT ota_0 1 ota_1 -1 11223344"));
    refused("WUV 11223345");
    refused("WUT 11223344");
    idle=false;
    refused("WUV 11223344");
    idle=true;
    assert(trial_pending() && slots[0].state==1);
    assert(trial_control("WUV 11223344") && !trial_pending() && slots[0].state==2);
    refused("WUR 11223344");
    slots[1].version=12;
    refused("WUT 11223344");
    slots[1].version=10;
    altered=true;
    refused("WUT 11223344");
    altered=false;
    idle=false;
    refused("WUT 11223344");
    idle=true;
    assert(active==0);
    if (!setjmp(restarted)) {
        trial_control("WUT 11223344");
        assert(false);
    }
    assert(active==1 && slots[1].state==1);
    trial_open(0xaabbccdd);
    refused("WUV 11223344");
    if (!setjmp(restarted)) {
        trial_control("WUR aabbccdd");
        assert(false);
    }
    assert(slots[1].state==1 && slots[0].state==2);
    now=119999999;
    assert(trial_pending());
    now=120000000;
    if (!setjmp(restarted)) {
        trial_pending();
        assert(false);
    }
    puts("PASS USB trial gate, stale token, idle, wrong image, restart and expiry");
    return 0;
}
