// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Host only. Synthetic inputs, approximate OLED colors. Write a PPM to stdout.
#include "w12_ui.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int lit(const uint8_t *p,unsigned x,unsigned y) {
    return (p[128*(x/8)+127-y]>>(x%8))&1;
}

int main(void) {
    const w12_face fixtures[]={
        {"LISTEN",UINT_MAX,7,8,0,INT_MAX,2},
        {"TRAIN",2,19,7,1,INT_MAX,4},
        {"FIT",4,23,7,3,-1670,2},
        {"STOP",UINT_MAX,UINT_MAX,UINT_MAX,UINT_MAX,INT_MAX,4}
    };
    enum { N=sizeof fixtures/sizeof fixtures[0], SCALE=4 };
    uint8_t page[N][1024];
    for (unsigned i=0;i<N;i++) {
        w12_render(&fixtures[i],page[i]);
        assert(lit(page[i],1,6) && lit(page[i],15,125));
        assert(lit(page[i],17,18) && lit(page[i],62,30));
        for (unsigned y=0;y<128;y++) assert(!lit(page[i],16,y));
    }
    // Changing the residual must never redraw the green side of the glass.
    uint8_t before[1024];
    w12_face v=fixtures[2];
    v.cell=4;
    w12_render(&v,before);
    assert(!memcmp(before,page[2],256) && memcmp(before,page[2],1024));
    v.cell=2;
    v.residual_ns=INT_MAX;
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
