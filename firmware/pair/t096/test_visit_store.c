// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// cc -std=c11 -Wall -Wextra -Werror -I.. test_visit_store.c ../vendor/monocypher.c -o /tmp/test-visit
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define VISIT_STORE_TEST 1
static char source[65]="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
#define LC_SOURCE_ID source
static uint32_t device=3;
static uint8_t flash[4096],before[4096];
static int budget=-1,erase_limit=4096;
static unsigned writes,erases;
static bool fail_read;
static uint32_t silicon(unsigned i) {return device+i;}
static bool fetch(void *out) {
    if (fail_read) return false;
    memcpy(out,flash,sizeof flash);
    return true;
}
static bool erase_page(void) {
    ++erases;
    memset(flash,0xff,erase_limit);
    return erase_limit==4096;
}
static bool program(unsigned off,const void *src,unsigned n) {
    assert(off%4==0 && n%4==0 && off+n<=sizeof flash);
    ++writes;
    for (unsigned i=0;i<n;i++) {
        if (!budget) return false;
        if (budget>0) --budget;
        assert(flash[off+i]==0xff);
        flash[off+i]=((const uint8_t *)src)[i];
    }
    return true;
}
#include "visit_store.c"

static uint8_t args[38]={[0]=7,[32]=100,[36]=223,[37]=4};
static uint8_t other[38]={[0]=8,[32]=102,[37]=1};
static void refused(void) {
    unsigned n=writes+erases;
    assert(!visit_saved() && !visit_save(other) && !visit_forget() && !visit_mark(250,false));
    assert(writes+erases==n);
}
static void check(unsigned floor,unsigned count) {
    uint32_t f;
    unsigned used;
    uint8_t copy[38];
    memset(&page,0,sizeof page);
    assert(visit_saved() && visit_read(copy,&f,&used));
    assert(f==floor && used==count && !memcmp(copy,args,38));
    assert(!memcmp(&page,&(visit_page){0},sizeof page));
}
int main(void) {
    memset(flash,0xff,sizeof flash);
    assert(!visit_saved() && visit_forget() && !writes && !erases);
    uint8_t bad[38]={0};
    assert(!visit_save(bad));
    memcpy(bad,args,38);
    bad[36]|=32;
    assert(!visit_save(bad));
    bad[36]=0;
    bad[37]=3;
    assert(!visit_save(bad) && !writes);
    flash[4095]=0;
    refused();
    for (int i=1;i<(int)sizeof(visit_header);i++) {
        memset(flash,0xff,sizeof flash);
        budget=i;
        assert(!visit_save(args));
        budget=-1;
        refused();
    }
    memset(flash,0xff,sizeof flash);
    assert(visit_save(args) && !erases);
    check(100,0);
    assert(!visit_save(args) && !visit_mark(100,false) && !visit_mark(UINT32_MAX,true));
    assert(visit_mark(200,false));
    check(200,1);
    assert(!visit_mark(200,false) && !visit_mark(199,true));
    device++;
    refused();
    device--;
    source[0]++;
    refused();
    source[0]--;
    fail_read=true;
    refused();
    fail_read=false;
    memcpy(before,flash,sizeof flash);
    for (unsigned i=0;i<sizeof flash;i++) {
        flash[i]^=1;
        refused();
        flash[i]^=1;
    }
    for (int i=0;i<(int)sizeof(visit_record);i++) {
        for (int j=0;j<3;j++) {
            memcpy(flash,before,sizeof flash);
            budget=i;
            assert(!(j==2?visit_forget():visit_mark(300,j==1)));
            budget=-1;
            if (i) refused();
            else check(200,1); // No byte written, caller must not act on grant.
        }
    }
    for (erase_limit=0;erase_limit<4096;erase_limit++) {
        memcpy(flash,before,sizeof flash);
        assert(!visit_save(other) && !visit_saved());
    }
    memcpy(flash,before,sizeof flash);
    assert(visit_mark(300,true) && !visit_saved() && !visit_mark(400,false));
    unsigned n=writes+erases;
    assert(visit_forget() && !visit_save(args) && writes+erases==n);
    assert(visit_save(other) && visit_saved() && visit_forget() && !visit_saved());
    assert(visit_save(args));
    for (unsigned i=1;i<=128;i++) {
        assert(visit_mark(100+60*i,false));
        if (i<128) check(100+60*i,i);
    }
    assert(!visit_saved() && !visit_mark(9000,false));
    assert(visit_save(other) && visit_mark(3714,false) && !visit_saved());
    puts("PASS visit storage, replay, close, exhaustion, corruption, binding, prefix power cuts");
}
