// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "lamps.h"
#include "../rf_profile.h"
#include <string.h>
#include <stdio.h>

// Hand-set 5x7 capitals. Portrait T096, 4 bits per pixel.
const uint16_t lamp_palette[12]={
    0x0862,0x1904,0x31c6,0x9534,0xf756,0xfccb,0xfae2,0x572f,0xf964,0x7e7f,0x2246,0xff9d};
static const char alpha[]="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-+/:.";
static const uint8_t face[][5]={
 {62,81,73,69,62},{0,66,127,64,0},{98,81,73,73,70},{34,65,73,73,54},{24,20,18,127,16},
 {39,69,69,69,57},{62,73,73,73,48},{1,113,9,5,3},{54,73,73,73,54},{6,73,73,73,62},
 {126,9,9,9,126},{127,73,73,73,54},{62,65,65,65,34},{127,65,65,34,28},{127,73,73,73,65},
 {127,9,9,9,1},{62,65,73,73,122},{127,8,8,8,127},{0,65,127,65,0},{32,64,65,63,1},
 {127,8,20,34,65},{127,64,64,64,64},{127,2,12,2,127},{127,4,8,16,127},{62,65,65,65,62},
 {127,9,9,9,6},{62,65,81,33,94},{127,9,25,41,70},{38,73,73,73,50},{1,1,127,1,1},
 {63,64,64,64,63},{31,32,64,32,31},{63,64,56,64,63},{99,20,8,20,99},{7,8,112,8,7},
 {97,81,73,69,67},{8,8,8,8,8},{8,8,62,8,8},{64,48,8,6,1},{0,0,54,0,0},{0,96,96,0,0}};
static void block(uint8_t *p,int x,int y,int w,int h,unsigned color) {
    for (int j=y;j<y+h;j++) for (int i=x;i<x+w;i++) {
        if ((unsigned)i>=80 || (unsigned)j>=160) continue;
        unsigned shift=(i&1)*4;
        uint8_t *d=&p[40*j+i/2];
        *d=(*d & ~(15u<<shift)) | (color<<shift);
    }
}
static void label(uint8_t *p,int x,int y,int z,unsigned color,const char *s) {
    for (;*s;s++,x+=6*z) {
        char c=*s>='a' && *s<='z'?*s-32:*s;
        const char *f=strchr(alpha,c);
        if (!f) continue;
        for (int col=0;col<5;col++) for (int row=0;row<7;row++)
            if (face[f-alpha][col]&(1<<row)) block(p,x+col*z,y+row*z,z,z,color);
    }
}
void lamps_paint(const field_panel *s,const char *id,uint8_t p[6400]) {
    char buf[24];
    static const char *const mode[]={"SETUP","LISTEN","SYNC","LOCK","HOLD","MUTE","LAST","STOP","UTC WAIT"};
    unsigned status=s->state;
    unsigned ink=status==LOCK?MINT:status==MUTED || status==STOPPED?RED:status==COAST?HONEY:ICE;
    memset(p,0,6400);
    block(p,0,0,80,14,HONEY);
    label(p,4,3,1,DARK,"LC2G");
    label(p,47,3,1,DARK,id);
    label(p,4,19,1,ink,mode[status]);
    if (s->beats) {
        snprintf(buf,sizeof buf,"%02u/%02u",s->beat,s->beats);
        label(p,47,19,1,IVORY,buf);
    }
    if (s->sf) snprintf(buf,sizeof buf,"%d",s->rssi);
    else strcpy(buf,"---");
    label(p,4,32,2,IVORY,buf);
    label(p,58,39,1,LABEL,"DBM");
    if (s->sf) snprintf(buf,sizeof buf,"SF%u SNR %+d",s->sf,s->snr);
    else strcpy(buf,"SF-- SNR --");
    label(p,4,51,1,LABEL,buf);
    block(p,0,63,80,50,STEEL);
    for (int i=0;i<30;i++) {
        int x=5+12*(i%6)+(i%6>=3?3:0),y=66+9*(i/6);
        unsigned on=s->lamp[i], tint=on?on:EDGE;
        block(p,x,y,7,7,DARK);
        block(p,x+1,y,5,7,tint);
        block(p,x,y+1,7,5,tint);
        if (on) block(p,x+1,y+1,3,1,LIT);
    }
    for (unsigned i=0;i<2;i++) {
        label(p,4,118+11*i,1,i?HONEY:MINT,i?"ACK":"RX");
        snprintf(buf,sizeof buf,"%03u/%03u",i?s->returned:s->good,i?s->sent:s->down);
        label(p,34,118+11*i,1,IVORY,buf);
    }
    block(p,0,141,80,1,EDGE);
    if (s->beats) {
        const char *name=s->pattern==5?"SR":s->pattern==6?"MR":s->pattern==7?"LR":s->pattern?"B":"A";
        snprintf(buf,sizeof buf,"%s %dDBM",name,LC_TX_DBM(s->step));
        label(p,4,147,1,HONEY,buf);
    } else label(p,4,147,1,HONEY,"QK-TDMA");
    label(p,59,147,1,s->listening?MINT:LABEL,s->listening?"OTA":"USB");
}
