// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// One SSD1315 framebuffer shared by the board and the host preview.
#include "status.h"
#include <stdio.h>
#include <string.h>

static const uint8_t glyphs[][5]={
    {0x3e,0x51,0x49,0x45,0x3e},{0,0x42,0x7f,0x40,0},{0x62,0x51,0x49,0x49,0x46},
    {0x22,0x41,0x49,0x49,0x36},{0x18,0x14,0x12,0x7f,0x10},{0x27,0x45,0x45,0x45,0x39},
    {0x3e,0x49,0x49,0x49,0x32},{1,1,0x71,9,7},{0x36,0x49,0x49,0x49,0x36},{0x26,0x49,0x49,0x49,0x3e},
    {0x7e,9,9,9,0x7e},{0x7f,0x49,0x49,0x49,0x36},{0x3e,0x41,0x41,0x41,0x22},
    {0x7f,0x41,0x41,0x22,0x1c},{0x7f,0x49,0x49,0x49,0x41},{0x7f,9,9,9,1},
    {0x3e,0x41,0x49,0x49,0x7a},{0x7f,8,8,8,0x7f},{0,0x41,0x7f,0x41,0},
    {0x20,0x40,0x41,0x3f,1},{0x7f,8,0x14,0x22,0x41},{0x7f,0x40,0x40,0x40,0x40},
    {0x7f,2,0xc,2,0x7f},{0x7f,2,4,8,0x7f},{0x3e,0x41,0x41,0x41,0x3e},
    {0x7f,9,9,9,6},{0x3e,0x41,0x51,0x21,0x5e},{0x7f,9,0x19,0x29,0x46},
    {0x26,0x49,0x49,0x49,0x32},{1,1,0x7f,1,1},{0x3f,0x40,0x40,0x40,0x3f},
    {0x1f,0x20,0x40,0x20,0x1f},{0x7f,0x20,0x18,0x20,0x7f},{0x63,0x14,8,0x14,0x63},
    {3,4,0x78,4,3},{0x61,0x51,0x49,0x45,0x43},{0,0x36,0x36,0,0},
    {8,8,8,8,8},{0x60,0x10,8,4,3},{0x38,0x44,0x44,0x44,0x38},
    {0x20,0x54,0x54,0x54,0x78},{0x38,0x54,0x54,0x54,0x18},{0,0x41,0x7f,0x40,0},
};
static const char letters[]="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ:-/oael";
_Static_assert(sizeof glyphs/sizeof glyphs[0]==sizeof letters-1,"font table");

static void dot(uint8_t *p,unsigned x,unsigned y) {
    if (x<128 && y<64) p[(y>>3)*128+x]|=(uint8_t)(1u<<(y&7));
}

static void text(uint8_t *p,unsigned x,unsigned y,const char *s,unsigned scale) {
    for (;*s;++s,x+=6*scale) {
        const char *f=strchr(letters,*s);
        if (!f) continue;
        const uint8_t *g=glyphs[f-letters];
        for (unsigned i=0;i<5*scale;++i)
            for (unsigned j=0;j<7*scale;++j)
                if ((g[i/scale]>>(j/scale))&1) dot(p,x+i,y+j);
    }
}

static void row(uint8_t *p,unsigned y,const char *label,const char *value) {
    text(p,1,y,label,1);
    text(p,128-6*strlen(value),y,value,1);
}

void render(const panel *s,unsigned page,uint8_t p[1024]) {
    char line[24];
    memset(p,0,1024);
    // Twin arcs above three overlapping peaks.
    static const unsigned arc[]={3,2,1,1,0,0,0,0,0,1,1,2,3};
    for (unsigned x=0;x<13;++x) {
        dot(p,x+1,arc[x]);
        if(x>=2 && x<=10) dot(p,x+1,arc[x]+3);
    }
    for (unsigned i=0;i<3;++i)
        for (unsigned x=0;x<7;++x) dot(p,1+3*i+x,x<3?10-x:x+4);
    text(p,19,2,page==2?"BENCH":page?"CONTROLLER":"LoRaCell",1);
    text(p,86,2,s->busy?"RX TEST":"RF OFF",1);
    for (unsigned y=0;y<11;++y)
        for (unsigned x=82;x<125;++x) p[(y>>3)*128+x]^=1u<<(y&7);
    if (!page) {
        text(p,1,16,s->time,2);
        text(p,108,20,"UTC",1);
        row(p,36,"GNSS",s->gnss);
        row(p,46,"PPS",s->pps);
        if (s->pulse) for (unsigned x=23;x<28;++x) for(unsigned y=47;y<52;++y) dot(p,x,y);
        row(p,56,"CELL",s->cell);
    } else if (page==1) {
        row(p,16,"SELF TEST",s->test?"PASS":"FAIL");
        snprintf(line,sizeof line,"%u/2048",s->used);
        row(p,26,"ASSIGNED",line);
        snprintf(line,sizeof line,"%u K",s->free_k);
        row(p,36,"RAM FREE",line);
        snprintf(line,sizeof line,"%u K",s->low_k);
        row(p,46,"RAM MIN",line);
        snprintf(line,sizeof line,"%u K",s->external_k);
        row(p,56,"PSRAM FREE",line);
    } else {
        snprintf(line,sizeof line,"%u/64",s->rf_rounds);
        row(p,16,"SX1262",s->radio_fault?s->radio_fault:line);
        snprintf(line,sizeof line,"%u/64",s->rounds);
        row(p,26,"CORE",s->core_fault?s->core_fault:line);
        row(p,36,"CLOCK",s->lock?"FIX PPS":s->pps);
        snprintf(line,sizeof line,"%u K",s->low_k);
        row(p,46,"RAM MIN",line);
        const char *hint=!s->test?"BOOT TEST FAILED":s->busy?"TEST RUNNING":
            !s->attempted?"HOLD USER 2S":!s->ok?"FAIL  CHECK USB":
            !s->guard?"RAM BELOW FLOOR":s->lock?"PASS  HOLD TO RETEST":"PASS  CLOCK PENDING";
        text(p,(128-6*strlen(hint))/2,56,hint,1);
    }
}
