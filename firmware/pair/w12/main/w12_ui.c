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

// A dot is pending, a horizontal bar missed and a lit lamp received.
// Only the screen worker runs this code. The RF plan is never shuffled.
static void lamp(const w12_face *v,uint8_t *p,unsigned slot,unsigned x,unsigned y,
                 unsigned size) {
    if (slot>=v->observed) {
        pixel(p,x+size/2,y+size/2);
        return;
    }
    if (!(v->mask&(1u<<slot))) {
        for (unsigned col=0;col<size;col++) pixel(p,x+col,y+size/2);
        return;
    }
    for (unsigned col=0;col<size;col++)
        for (unsigned row=0;row<size;row++)
            if ((row && row+1<size) || (col && col+1<size))
                pixel(p,x+col,y+row);
}

static void activity(const w12_face *v,uint8_t *p) {
    // Pilot, report, then snapshot and echo for each five-second half.
    // Older calendars share the physical indices, not the packet roles.
    static const uint8_t fixed[]={0,1, 7,12, 22,27};
    for (unsigned i=0;i<6;i++) {
        if (i && v->beat<3) break;
        lamp(v,p,fixed[i],19+15*(i/2)+7*(i%2),75,5);
    }
    if (v->beat<3) {
        center(p,86,"TRAIN",1);
        return;
    }
    // Both observers use the same mapping for the whole beat.
    uint8_t data[24]={2,3,4,5,6,8,9,10,11,13,14,15,16,17,18,19,20,21,23,24,25,26,28,29};
    uint32_t seed=0x9e3779b9u*(v->beat+1);
    for (unsigned i=23;i;i--) {
        seed^=seed<<13;
        seed^=seed>>17;
        seed^=seed<<5;
        unsigned j=seed%(i+1);
        uint8_t old=data[i];
        data[i]=data[j];
        data[j]=old;
    }
    for (unsigned i=0;i<24;i++) {
        unsigned col=i%8;
        lamp(v,p,data[i],19+5*col+3*(col>=4),82+5*(i/8),4);
    }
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
    if (v->monitor) {
        snprintf(s,sizeof s,"RX %u",v->heard);
        center(p,66,s,1);
        activity(v,p);
        unsigned second=v->observed?(v->observed-1)/3:0;
        for (unsigned i=0;i<10;i++) for (unsigned j=0;j<3;j++) {
            pixel(p,20+4*i+j,101);
            if (second==i) for (unsigned y=97;y<101;y++) pixel(p,20+4*i+j,y);
        }
        center(p,106,"CARRIER",1);
        center(p,117,(v->mask&1u)?"OK":"MISSED",1);
        return;
    }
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
