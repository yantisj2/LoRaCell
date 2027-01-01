// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
// Standalone deterministic stress test. Never initializes a radio or BLE.
#ifdef NDEBUG
#error The hotspot stress test requires assertions
#endif
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "hotspot.h"

static uint32_t rnd(void) {
    static uint32_t x=8917;
    x^=x<<13; x^=x>>17; x^=x<<5;
    return x;
}
int main(void) {
    hs_gateway g;
    uint8_t packet[227], wire[49]={0};
    hs_item items[HS_MAX];
    hs_init(&g);
    unsigned next=0, msgs=0;
    for (unsigned i=0; i<200000; ++i) {
        unsigned now=i/16,conn=rnd()%12;
        if (!hs_tick(&g,now)) assert(hs_permit(&g,now,++next,1,1+rnd()%8,now+155));
        uint32_t r=rnd();
        switch (r%21) {
        case 0: hs_close(&g,conn); break;
        case 1: hs_stop(&g); break;
        default:
            wire[0]=1+rnd()%4;
            hs_write(&g,now,conn,(rnd()%19)!=0,wire,wire[0]==HS_SAMPLE?25:49);
        }
        unsigned cap=rnd()%220, limit=rnd()%9;
        unsigned n=hs_pack(&g,now,packet,cap,limit);
        assert(n<=cap && n<=192 && !(g.ready&~g.live));
        int num=hs_unpack(packet,n,items);
        assert(num>=0 && (unsigned)num<=limit);
        msgs+=num;
        for (int j=0;j<num;++j) {
            hs_item x=items[j];
            assert(x.offset+x.length<=n);
            if (rnd()%3) assert(hs_finish(&g,now,next,x.id,x.token,x.id,g.until));
        }
        // Also feed the tower arbitrary untrusted lengths and contents.
        unsigned len=rnd()%227;
        for (unsigned j=0;j<len;++j) packet[j]=(uint8_t)rnd();
        hs_unpack(packet,len,items);
    }
    assert(msgs>0);
    printf("%u records in 200000 scheduler steps\n",msgs);
}
