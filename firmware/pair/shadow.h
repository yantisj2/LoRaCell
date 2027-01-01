// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// One 16 MHz capture domain. No transmit or authentication authority.
// Owner must reset on a context/boot change, capture gap or timer discontinuity.
// Supply monotonically extended ticks from an independent rollover owner.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <math.h>

typedef struct { uint64_t tick, ns; } lc_anchor;
typedef struct { lc_anchor last[4]; unsigned used; } lc_shadow;

static inline bool lc_observe(lc_shadow *s,uint64_t tick,uint64_t reference_ns) {
    // The caller binds a delayed report to its original header capture.
    // reference_ns includes the fixed calibrated header delay once.
    if (s->used) {
        lc_anchor p=s->last[s->used-1];
        if (tick<=p.tick || reference_ns<=p.ns) return false;
        if (tick-p.tick>=UINT64_C(62)*16000000 || reference_ns-p.ns>=UINT64_C(62000000000))
            s->used=0;
    }
    if (s->used==4) {
        for (unsigned n=1;n<4;n++) s->last[n-1]=s->last[n];
        s->used--;
    }
    s->last[s->used++]=(lc_anchor){tick,reference_ns};
    return true;
}

static inline bool lc_predict(const lc_shadow *s,uint64_t tick,uint64_t *ns) {
    if (s->used<3 || s->used>4) return false;
    lc_anchor a=s->last[s->used-1];
    if (tick<a.tick || tick-a.tick>=UINT64_C(62)*16000000) return false;
    double step=0,rate=0;
    for (unsigned pass=0;pass<3;pass++) {
        double w=0,x=0,y=0,xx=0,xy=0;
        for (unsigned n=0;n<s->used;n++) {
            const lc_anchor p=s->last[n];
            // Differences first. Absolute epochs must never round through double.
            const double age=(double)(a.tick-p.tick)/16000000.;
            const double t=-age;
            const double v=age*1e9-(double)(a.ns-p.ns);
            const double e=fabs(v-step-rate*t);
            const double weight=pass && e>500 ? 500/e : 1;
            w+=weight; x+=weight*t; y+=weight*v;
            xx+=weight*t*t; xy+=weight*t*v;
        }
        const double den=w*xx-x*x;
        if (den<=0) return false;
        rate=(w*xy-x*y)/den;
        step=(y-rate*x)/w;
    }
    if (fabs(rate)>50000) return false;
    const double dt=(double)(tick-a.tick)/16000000.;
    const int64_t correction=llround(step+dt*(1e9+rate));
    if (correction<0 || correction>=INT64_C(62000000000) ||
        UINT64_MAX-a.ns<(uint64_t)correction) return false;
    *ns=a.ns+(uint64_t)correction;
    return true;
}
