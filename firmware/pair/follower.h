// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// QK5 bench only. Three receive-only training beats then 1..60 busy beats.
// The clock has no local PPS or GNSS input. Units are relative to beat zero.
#pragma once
#include "shadow.h"
#include <string.h>
enum { QK_TRAIN=3, QK_LIMIT=60, QK_TURNS=30 };
typedef struct {
    lc_shadow fit;
    uint64_t coarse, recent, history[4];
    unsigned tags[4], feedback[3], armed;
    unsigned coast; // Only an accepted carrier can authorize the next beat.
    bool have;
} follower;

static inline uint64_t qk_ns(unsigned beat) {return UINT64_C(10000000000)*beat+80000000;}
static inline unsigned qk_sf(unsigned n) {
    static const unsigned char sf[30]={
        0,8,10, 9,7,10, 5,8,10, 9,7,10, 8,9,10,
        7,6,10, 9,8,10, 7,9,10, 8,5,10, 9,7,10};
    return n%30?sf[n%30]:((n/30)%9?7:8);
}
static inline unsigned qk_size(unsigned n) {
    unsigned pos=n%30, b=n/30%18;
    if (pos==0) return b?76:108;
    if (pos==1) return b==9?106:108;
    if (pos==3) return b==0?44:(b==9?75:98);
    return qk_sf(n)==10?40:104;
}
static inline unsigned qk_channel(unsigned n,bool ack) {
    return (n%30+n/30+(ack?16:0))%32;
}
static inline unsigned qk_offset(unsigned n) {
    static const unsigned us[3]={80000,376000,680000};
    return us[n%3];
}
static inline uint32_t qk_path(unsigned b) {return b%9?6328037u:12726105u;}

// Extend hardware captures without using the one-second reference. The
// observer is called at least every ten seconds, including warm-up.
static inline uint64_t extend_near(uint64_t recent,uint32_t raw) {
    return recent+(int32_t)(raw-(uint32_t)recent);
}
static inline uint64_t qk_ticks(uint64_t ns) {return (ns*2+62)/125;}
static inline bool qk_inverse(const lc_shadow *s,uint64_t ns,uint64_t *tick) {
    if (s->used<3) return false;
    lc_anchor a=s->last[s->used-1];
    if (ns<a.ns || ns-a.ns>=UINT64_C(62000000000)) return false;
    uint64_t guess=a.tick+qk_ticks(ns-a.ns),value;
    if (!lc_predict(s,guess,&value)) return false;
    int64_t d=(int64_t)ns-(int64_t)value;
    guess+=(d*2+(d>=0?62:-62))/125;
    if (!lc_predict(s,guess,&value) || value>ns+64 || value+64<ns) return false;
    *tick=guess;
    return true;
}

// A report is a measured TxDone-minus-airtime offset in ns. Its position
// identifies the earlier beat. The CRC, run ID and synthetic packet must
// already match. No authenticated application authority is issued here.
static inline bool qk_anchor(follower *f,unsigned b,uint32_t raw,const unsigned lag[3]) {
    uint64_t t=f->have?extend_near(f->recent,raw):UINT64_C(0x100000000)+raw;
    uint64_t projected=t-qk_ticks(qk_path(b)+209600);
    if (!f->have) {
        if (b) return false;
        f->coarse=projected;
        f->have=true;
    } else {
        if (t<=f->recent || t-f->recent>UINT64_C(500000000)) return false;
        uint64_t expected=f->coarse+b*UINT64_C(160000000);
        if (projected+100000<expected || projected>expected+100000) return false;
    }
    f->recent=t;
    for (unsigned i=3;i>0;i--) {
        if (b<i) continue;
        unsigned old=b-i,k=old%4;
        if (f->tags[k]!=old+1) continue;
        unsigned offset=lag[i-1];
        if (offset<190000 || offset>230000) return false;
        uint64_t ref=qk_ns(old)+offset+qk_path(old);
        if (!lc_observe(&f->fit,f->history[k],ref)) return false;
        f->tags[k]=0;
    }
    f->history[b%4]=t;
    f->tags[b%4]=b+1;
    f->armed=0;
    f->coast=0;
    if (f->fit.used>=3) {
        uint64_t expected;
        if (!lc_predict(&f->fit,t,&expected)) return false;
        uint64_t actual=qk_ns(b)+qk_path(b)+209600;
        if (expected+4500<actual || expected>actual+4500) return false;
        f->armed=b+1;
        // Reserve only the next identical calendar. Require four consecutive
        // confirmed anchors immediately before this carrier and a tighter
        // innovation check. No nominal timestamp enters the fit.
        bool stable=b>=4 && f->fit.used==4 && expected+2500>=actual && expected<=actual+2500;
        for (unsigned k=0;stable && k<4;k++)
            stable=f->fit.last[k].ns/UINT64_C(10000000000)==b-4+k;
        if (stable) f->coast=b+1;
    }
    return true;
}
