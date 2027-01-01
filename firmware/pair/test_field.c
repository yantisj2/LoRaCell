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
// The real visit journal on a disposable NOR page. Only the flash calls
// and the fixed device/build identity are substituted.
#ifdef TEST_DURABLE
#define VISIT_STORE_TEST 1
#define LC_SOURCE_ID "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
static uint8_t nor[4096];
static bool read_error,write_error;
static unsigned writes;
static uint32_t silicon(unsigned n) {return n+7;}
static bool fetch(void *out) {
    if (read_error) return false;
    memcpy(out,nor,sizeof nor);
    return true;
}
static bool erase_page(void) {
    memset(nor,0xff,sizeof nor);
    return true;
}
static bool program(unsigned off,const void *src,unsigned n) {
    ++writes;
    if (write_error) return false;
    assert(off+n<=sizeof nor && off%4==0 && n%4==0);
    for (unsigned i=0;i<n;i++) assert(nor[off+i]==0xff);
    memcpy(nor+off,src,n);
    return true;
}
#include "t096/visit_store.c"
#endif
#include "field.h"

#ifdef TEST_DURABLE
static void durable_test(const char *key,const uint8_t wire[108]) {
    char cmd[208];
    uint8_t packet[108];
    memset(nor,0xff,sizeof nor);
    assert(!writes && !visit_saved()); // All preceding QL1 tests stayed volatile.
    field=(visit){0};
    job=(plan){.field_bytes=16};
    master=false;
    for (unsigned i=0;i<4;i++) {
        const char *suffix[]={"00","0000","0003","2001"};
        snprintf(cmd,sizeof cmd,"QL2 %s05000000%s",key,suffix[i]);
        assert(!field_load(cmd,false,5000000) && !field.listen && !writes);
    }
    snprintf(cmd,sizeof cmd,"QL2 %s050000008001",key);
    write_error=true;
    assert(!field_load(cmd,false,5000000) && !field.listen);
    write_error=false;
    assert(field_load(cmd,false,5000000) && field.listen && field.durable);
    assert(field.max_step==2 && field.max_runs==128 && field.expires==3600);
    field=(visit){0};
    read_error=true;
    assert(!field_restore(10,0) && !field.listen);
    read_error=false;
    assert(!field_restore(4,0) && !field_restore(3605,0) && !field.listen);
    assert(field_restore(10,200000) && field.since==-4800000);
    // With a new local clock origin, the gap still starts four seconds
    // into every UTC invitation cycle. Exercise both sides of each edge.
    for (int64_t phase=0;phase<10000000;phase+=1000000) {
        for (int skew=-1;skew<=1;skew++) {
            int64_t t=phase+skew;
            uint32_t span=field_search_us(200000+t);
            assert(span>=2000000 && span<12000000 && (t+span)%10000000==4000000);
        }
    }
    now=200000;
    unsigned initial=writes;
    memcpy(packet,wire,108);
    packet[107]^=1;
    assert(!field_open(packet,108,0,false) && writes==initial && !field.used);
    memcpy(packet,wire,108);
    write_error=true;
    assert(!field_open(packet,108,0,false) && !field.listen && !job.id);
    assert(writes==initial+1 && !crypto_verify32(field.key,(uint8_t[32]){0}));
    write_error=false;
    assert(field_restore(10,now) && !field.used);
    memcpy(packet,wire,108);
    assert(field_open(packet,108,0,false) && field.used==1 && field.earliest==72);
    assert(field.expires==3600 && job.id==0x10203);
    // Reset before training. Even a replay inside the skew window is refused.
    field=(visit){0};
    job=(plan){.field_bytes=16};
    initial=writes;
    assert(field_restore(10,now) && field.used==1 && field.earliest==72);
    assert(field.max_step==2 && !field.previous && !field.returned[0]);
    memcpy(packet,wire,108);
    assert(!field_open(packet,108,0,false) && !job.id && writes==initial);
    assert(!field_ready(now+61999999) && field_ready(now+62000000));
    assert(field_ready(now+3594999999LL) && !field_ready(now+3595000000LL));
    assert(!field.listen && !field_restore(3605,0) && writes==initial);
    assert(!field_load(cmd,false,0) && writes==initial);
    assert(field_restore(3604,0) && field_ready(999999) && !field_ready(1000000));
    // Alternate reboot timeline. A new authenticated invitation after the
    // reserved watch may run once, with the closing flag durable before TX.
    master=true;
    nav.utc=75;
    snprintf(cmd,sizeof cmd,"QKA D00000050000200010204%s%s5000000032ff0102030405060708090a0b0c0d0e0f04",key,key);
    assert(field_load(cmd,true,0));
    uint8_t last[108]={'L','C',10,0,1,8,0,0,0,4,2,1,0};
    field_seal(last,sizeof last,0,false);
    master=false;
    job=(plan){.field_bytes=16};
    field=(visit){0};
    assert(field_restore(80,now) && field.used==1 && field_ready(now));
    assert(field_open(last,sizeof last,0,false) && job.last_visit && field.used==2);
    assert(!visit_saved() && !field_ready(now) && !field_restore(81,0));
    assert(visit_forget());
    puts("PASS QL2 setup, storage failures, reset replay, receive gaps and absolute expiry");
}

#endif

int main(void) {
    const char *key="000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";
    uint8_t wire[108]={'L','C',10,0,1,8,0,0,0,3,2,1,0}, copy[108];
    char cmd[208];
    snprintf(cmd,sizeof cmd,"QKA D0000000a000200010203%s%s0a00000032000102030405060708090a0b0c0d0e0f",key,key);
    nav.utc=5;
    master=true;
    assert(field_load(cmd,true,0));
    field_seal(wire,108,0,false);
#ifdef TEST_DURABLE
    uint8_t invitation[108];
    memcpy(invitation,wire,108);
#endif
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
    // The closing summary rides inside the authenticated first snapshot.
    // Loading a new local lease must erase all previous client counters.
    master=true;
    cmd[strlen(cmd)-1]='b';
    assert(field_load(cmd,true,0) && job.pattern==4);
    master=false;
    uint8_t summary[104]={'L','C',10,0,1,8,10,97,0,3,2,1,0};
    summary[6]=job.channel[qk_channel(97,false)];
    five_reset();
    diag_begin(3,true,true);
    field.previous=0x10203040;
    field.returned[18]=59;
    field_seal(summary,sizeof summary,97,false);
    field.returned[18]=0;
    field.previous=0;
    master=true;
    assert(field_open(summary,sizeof summary,97,false));
    assert(field.previous==0x10203040 && field.returned[18]==59);
    snprintf(cmd,sizeof cmd,"QL1 %s050000008001",key);
    assert(field_load(cmd,false,0) && !field.previous && !field.returned[18]);
    // Unsupported USB options fail before arming. Older clients reject
    // the encrypted size even after removing the stop and five3 bits.
    nav.utc=5;
    for (unsigned option=0;option<256;option++) {
        snprintf(cmd,sizeof cmd,"QKA D0000000a000200010203%s%s0a00000032000102030405060708090a0b0c0d0e0f%02x",key,key,option);
        unsigned code=option&~4u;
        bool allowed=code<4 || code==11 || code==19 || code==35 || code==51;
        assert(field_load(cmd,true,0)==allowed);
        if (!allowed || code<19) continue;
        assert(job.pattern==4+(code>>4));
        master=true;
        uint8_t test[108]={'L','C',10,0,1,8,0,0,0,3,2,1,0};
        field_seal(test,108,0,false);
        uint8_t nonce[24];
        field_nonce(nonce,field.salt,job.id,0,false,true);
        assert(!crypto_aead_unlock(test+29,test+92,field.key,nonce,test,29,test+29,63));
        assert(!field_length(test[34]&~5u));
        assert(test[67]==job.pattern);
        // Even an authenticated unsupported selector cannot spend a visit.
        test[67]=8;
        crypto_aead_lock(test+29,test+92,field.key,nonce,test,29,test+29,63);
        master=false;
        field=listening;
        job=(plan){.field_bytes=16};
        now=10200000;
        assert(!field_open(test,108,0,false) && !field.used && !job.id);
    }
#ifdef TEST_DURABLE
    durable_test(key,invitation);
#else
    snprintf(cmd,sizeof cmd,"QL2 %s050000008001",key);
    assert(!field_load(cmd,false,0));
#endif
    puts("PASS visit expiry, replay, tamper, wrong key, position, direction and local power ceiling");
}
