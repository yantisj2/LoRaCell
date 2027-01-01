// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Host only. Synthetic inputs, approximate OLED colors. Write a PPM to stdout.
#include "w12_ui.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int lit(const uint8_t *p,unsigned x,unsigned y) {
    return (p[128*(x/8)+127-y]>>(x%8))&1;
}

static unsigned lamp_pixels(const uint8_t *page,unsigned lamp) {
    unsigned k=lamp-6, width=lamp<6?5:4;
    unsigned x=lamp<6?19+15*(lamp/2)+7*(lamp%2):19+5*(k%8)+3*(k%8>=4);
    unsigned y=lamp<6?75:82+5*(k/8),total=0;
    for (unsigned row=0;row<width;row++)
        for (unsigned col=0;col<width;col++) total+=lit(page,x+col,y+row);
    return total;
}

static void check_matrix(void) {
    const unsigned fixed[]={0,1,7,12,22,27};
    uint8_t a[1024],b[1024];
    unsigned prev[30]={0};
    w12_face v={.state="PILOT",.channel=18,.sf=7,.monitor=true};
    for (v.beat=3;v.beat<63;v.beat++) {
        unsigned map[30]={0};
        for (unsigned slot=0;slot<30;slot++) {
            v.mask=1u<<slot;
            v.observed=30;
            v.cell=2;
            w12_render(&v,a);
            v.cell=4;
            v.observed=slot+1;
            w12_render(&v,b);
            unsigned hits=0;
            for (unsigned k=0;k<30;k++) {
                unsigned n=lamp_pixels(a,k),m=lamp_pixels(b,k);
                if (n==(k<6?21u:12u)) {
                    ++hits;
                    assert(!map[k] && n==m);
                    map[k]=slot+1;
                } else {
                    assert(n==(k<6?5u:4u) && (m==n || m==1));
                }
            }
            assert(hits==1);
        }
        for (unsigned k=0;k<6;k++) assert(map[k]==fixed[k]+1);
        assert(memcmp(map,prev,sizeof map));
        memcpy(prev,map,sizeof map);
    }
    for (v.beat=0;v.beat<3;v.beat++) {
        v.observed=1;
        v.mask=1;
        w12_render(&v,a);
        assert(lamp_pixels(a,0)==21);
        for (unsigned k=1;k<6;k++) assert(!lamp_pixels(a,k));
    }
}

int main(void) {
    check_matrix();
    const w12_face fixtures[]={
        {.state="PILOT",.beat=12,.channel=7,.sf=7,.cell=2,.heard=282,
         .monitor=true,.observed=13,.mask=0x1eff},
        {.state="PILOT",.beat=13,.channel=19,.sf=7,.cell=4,.heard=319,
         .monitor=true,.observed=22,.mask=0x3fffff},
        {.state="PILOT",.beat=14,.channel=23,.sf=7,.cell=2,.heard=358,
         .monitor=true,.observed=30,.mask=0x3ffffffe},
        {.state="PILOT",.beat=18,.channel=11,.sf=8,.cell=4,.heard=477,
         .monitor=true,.observed=30,.mask=0x3fffffff}
    };
    enum { N=sizeof fixtures/sizeof fixtures[0], SCALE=4 };
    uint8_t page[N][1024];
    for (unsigned i=0;i<N;i++) {
        w12_render(&fixtures[i],page[i]);
        assert(lit(page[i],1,6) && lit(page[i],15,125));
        assert(lit(page[i],17,18) && lit(page[i],62,30));
        for (unsigned y=0;y<128;y++) assert(!lit(page[i],16,y));
    }
    // Changing counters must never redraw the green side of the glass.
    uint8_t before[1024];
    w12_face v=fixtures[2];
    v.cell=4;
    w12_render(&v,before);
    assert(!memcmp(before,page[2],256) && memcmp(before,page[2],1024));
    v.cell=2;
    v.heard=234;
    w12_render(&v,before);
    assert(!memcmp(before,page[2],256) && memcmp(before,page[2],1024));
    printf("P6\n%d %d\n255\n",N*72*SCALE,136*SCALE);
    for (unsigned y=0;y<136*SCALE;y++)
        for (unsigned i=0;i<N;i++)
            for (unsigned x=0;x<72*SCALE;x++) {
                unsigned col=x/SCALE-4,row=y/SCALE-4;
                const uint8_t *color=(const uint8_t *)"\x1b\x22\x28";
                if (col<64 && row<128) {
                    color=(const uint8_t *)"\x05\x0a\x0d";
                    if (lit(page[i],col,row)) color=(const uint8_t *)(col<16?
                        "\x9e\xe6\x90":"\x4c\xc8\xff");
                }
                fwrite(color,1,3,stdout);
            }
    return ferror(stdout);
}
