// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
// Whole copies go to the screen worker, never references to the radio plan.
#pragma once
typedef struct {
    panel state;
    unsigned pattern,elapsed,duration,turns,rx,sats;
    bool active;
} watch_view;

static void watch_frame(const watch_view *view,uint8_t *p) {
    panel v=view->state;
    strcpy(v.cell,"UNASSIGNED");
    render(&v,0,p);
    if (!view->active) return;
    // Preserve the logo, UTC and PPS rows. Replace the static RF OFF badge.
    static const char *const names[]={"BASE","SWAP","ALT","5S","3/18","SR","MR","LR"};
    for (unsigned x=82;x<128;x++) {
        p[x]=0;
        p[128+x]=0;
    }
    const char *name=view->pattern<8?names[view->pattern]:"TEST";
    text(p,86,2,name,1);
    for (unsigned x=82;x<126;x++)
        for (unsigned y=0;y<11;y++) p[(y>>3)*128+x]^=1u<<(y&7);
    memset(p+512,0,512);
    char right[22];
    snprintf(right,sizeof right,"%u/%u S",view->elapsed,view->duration);
    row(p,33,view->elapsed<30?"TRAIN":"WATCH",right);
    snprintf(right,sizeof right,"%u/%u",view->rx,view->turns);
    row(p,43,"RX OK",right);
    snprintf(right,sizeof right,"%u SAT",view->sats);
    row(p,53,v.lock?"PPS LOCK":"PPS WAIT",right);
    if (view->duration) for (unsigned x=0;x<view->elapsed*128/view->duration && x<128;x++)
        dot(p,x,63);
}
