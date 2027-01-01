// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Test the actual codecs with public, fixed test bytes. No board interfaces.
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pair.h"
#include "follower.h"
static bool master;
static int64_t now;
static plan job;
static navigation nav;
static follower follow;
static char line[180];
void emit(const char *text) {(void)text;}
#include "diagnostic.h"
#include "field.h"

int main(void) {
    const char *key="000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";
    uint8_t wire[108]={'L','C',10,0,1,8,0,0,0,3,2,1,0}, copy[108];
    char cmd[208];
    snprintf(cmd,sizeof cmd,"QKA D0000000a000200010203%s%s0a00000032000102030405060708090a0b0c0d0e0f",key,key);
    nav.utc=5;
    master=true;
    assert(field_load(cmd,true,0));
    field_seal(wire,108,0,false);
    master=false;
    snprintf(cmd,sizeof cmd,"QL1 %s0500000000",key);
    assert(field_load(cmd,false,5000000));
    job=(plan){.field_bytes=16};
    now=10200000;
    memcpy(copy,wire,108);
    field.key[0]^=1;
    assert(!field_open(copy,108,0,false) && field.used==0);
    field.key[0]^=1;
    for (unsigned i=0;i<108;i++) {
        memcpy(copy,wire,108);
        copy[i]^=1;
        assert(!field_open(copy,108,0,false));
        assert(!field.used && !job.id);
    }
    now=14000000;
    memcpy(copy,wire,108);
    assert(!field_open(copy,108,0,false));
    now=10200000;
    memcpy(copy,wire,108);
    assert(field_open(copy,108,0,false));
    assert(field.used==1 && job.count==2 && job.field_bytes==50 && job.id==0x10203);
    memcpy(copy,wire,108);
    assert(!field_open(copy,108,0,false));
    assert(!field_ready(71999999) && field_ready(72000000));
    memset(wire,0,16);
    field_seal(wire,16,94,true);
    memcpy(copy,wire,16);
    assert(!field_open(copy,16,94,true)); // reflected
    master=true;
    assert(!field_open(copy,16,96,true)); // wrong position
    assert(field_open(copy,16,94,true));
    copy[15]^=1;
    assert(!field_open(copy,16,94,true));
    assert(!field_ready(1805000000) && !field.listen);
    assert(crypto_verify32(field.key,(uint8_t[32]){0})==0);
    assert(!field_load("QL1 ",false,0));
    // A correctly authenticated +6 dB step is still outside a -6 dBm cap.
    // Rejection must neither spend a start nor change any radio setting.
    master=true;
    snprintf(cmd,sizeof cmd,"QKA D0000000a000200010203%s%s0a000000b2ff0102030405060708090a0b0c0d0e0f",key,key);
    assert(field_load(cmd,true,0) && job.client_step==2);
    uint8_t raised[108]={'L','C',10,0,1,8,0,0,0,3,2,1,0};
    field_seal(raised,108,0,false);
    master=false;
    snprintf(cmd,sizeof cmd,"QL1 %s0500000040",key);
    assert(field_load(cmd,false,5000000) && field.max_step==1);
    job=(plan){.field_bytes=16};
    memcpy(copy,raised,108);
    assert(!field_open(copy,108,0,false) && !field.used && !job.client_step);
    snprintf(cmd,sizeof cmd,"QL1 %s0500000080",key);
    assert(field_load(cmd,false,5000000));
    assert(field_open(raised,108,0,false) && job.client_step==2 && job.field_bytes==50);
    snprintf(cmd,sizeof cmd,"QL1 %s0500000020",key);
    assert(!field_load(cmd,false,5000000)); // reserved center bit
    // A new local authorization grants a time ceiling, never unlimited
    // waiting. A fresh request renews the original 30-minute idle window.
    snprintf(cmd,sizeof cmd,"QL1 %s050000008001",key);
    assert(field_load(cmd,false,5000000) && field.expires==1800 && field.hard_seconds==3600);
    assert(field_ready(1804999999) && !field_ready(1805000000));
    assert(field_load(cmd,false,5000000));
    visit listening=field;
    master=true;
    nav.utc=1795;
    snprintf(cmd,sizeof cmd,"QKA D00000708000b00010203%s%s0807000032010102030405060708090a0b0c0d0e0f02",key,key);
    assert(field_load(cmd,true,0));
    uint8_t renewal[108]={'L','C',10,0,1,8,0,0,0,3,2,1,0};
    field_seal(renewal,108,0,false);
    master=false;
    field=listening;
    job=(plan){.field_bytes=16};
    now=1800200000;
    assert(field_open(renewal,108,0,false));
    assert(field.used==1 && field.expires==3595 && job.pattern==2 && job.count==11);
    assert(field_ready(2000000000) && !field_ready(3600000000LL));
    puts("PASS visit expiry, replay, tamper, wrong key, position, direction and local power ceiling");
}
