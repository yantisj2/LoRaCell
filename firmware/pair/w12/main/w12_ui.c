// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "w12_ui.h"
// Same bitmap alphabet as the HTV4 field display.
#include "render.c"

// SSD1315 page addressing after segment remap and reverse COM scan.
// Physical glass emits green at x=0..15 and blue at x=16..63.
static void pixel(uint8_t *p,unsigned x,unsigned y) {
    if (x<64 && y<128) p[128*(x/8)+127-y]|=1u<<(x%8);
}

static void label(uint8_t *p,unsigned x,unsigned y,const char *s,unsigned scale) {
    unsigned step=strlen(s)>8?5:6;
    for (;*s;s++,x+=step*scale) {
        const char *g=strchr(letters,*s);
        if (!g) continue;
        for (unsigned i=0;i<5*scale;i++)
            for (unsigned j=0;j<7*scale;j++)
                if (glyphs[g-letters][i/scale]&(1u<<(j/scale))) pixel(p,x+i,y+j);
    }
}

static void center(uint8_t *p,unsigned y,const char *s,unsigned scale) {
    size_t n=strlen(s);
    if (!n || n>9) return;
    unsigned width=(n>8?n*5:n*6-1)*scale;
    if (width<=48) label(p,16+(49-width)/2,y,s,scale);
}

static void number(char *s,unsigned value) {
    if (value<=99) snprintf(s,4,"%02u",value);
    else strcpy(s,"--");
}

void w12_render(const w12_face *v,uint8_t p[1024]) {
    char s[16];
    memset(p,0,1024);
    // Twin arcs and three peaks mirror the HTV4 header.
    static const unsigned arc[]={3,2,1,1,0,0,0,0,0,1,1,2,3};
    for (unsigned i=0;i<13;i++) {
        pixel(p,i+1,arc[i]+3);
        if (i>=2 && i<=10) pixel(p,i+1,arc[i]+6);
        for (unsigned j=0;j<3;j++)
            if (i>=3*j && i<=3*j+6) {
                unsigned d=i-3*j;
                pixel(p,i+1,d<3?13-d:d+7);
            }
    }
    center(p,5,"LoRaCell",1);
    center(p,21,v->state,1);
    for (unsigned y=18;y<=30;y++)
        for (unsigned x=17;x<63;x++) p[128*(x/8)+127-y]^=1u<<(x%8);

    for (unsigned y=19;y<126;y++) pixel(p,15,y);
    label(p,2,39,"CH",1);
    number(s,v->channel);
    label(p,2,50,s,1);
    label(p,2,71,"SF",1);
    number(s,v->sf);
    label(p,2,82,s,1);
    label(p,5,106,"W",1);
    label(p,2,117,"12",1);

    if (v->cell<=255) snprintf(s,sizeof s,"C-%u",v->cell);
    else strcpy(s,"C--");
    center(p,36,s,v->cell>99 && v->cell<=255?1:2);
    char beat[4];
    number(beat,v->beat);
    snprintf(s,sizeof s,"BEAT %s",beat);
    center(p,55,s,1);
    center(p,71,"PAIRS",1);
    number(s,v->pairs);
    center(p,82,s,2);
    for (unsigned x=20;x<60;x++) pixel(p,x,101);
    center(p,106,"FIT NS",1);
    if (v->residual_ns==INT_MAX) strcpy(s,"--");
    else if (v->residual_ns < -9999999 || v->residual_ns > 99999999) strcpy(s,"RANGE");
    else snprintf(s,sizeof s,"%d",v->residual_ns);
    center(p,117,s,1);
}
