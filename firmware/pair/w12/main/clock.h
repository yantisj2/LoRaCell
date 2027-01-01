// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include "follower.h"
#include "esp_sk_fit.h"
#include <limits.h>

// A two-busy-beat field visit has five pilots. Skip the first (SF8)
// in the fit. Pilots 2..4 report the actual TX lag for SF7 pilots 1..3.
// All fitted packets have identical PHY, length and nominal airtime.
typedef struct {
    lc_shadow fit;
    // The last reported pilot bounds expiry. The working anchor is newer.
    lc_anchor anchor;
    uint64_t raw80, previous16;
    unsigned next, session;
    int64_t innovation_ns;
    int32_t rate_ppb,phase_ns,fit_ppb;
    bool learned;
} ota_clock;

// PToB W12 SK fit. All anchors are the same modulation and length.
// Only the virtual QK clock is disciplined. Raw captures stay immutable.
static inline bool discipline(ota_clock *c) {
    if (c->fit.used!=3) return false;
    struct esp_sk_fit sk={0};
    lc_anchor end=c->fit.last[2];
    for (unsigned i=0;i<3;i++) {
        lc_anchor a=c->fit.last[i];
        esp_sk_add(&sk,end.tick-a.tick,end.ns-a.ns);
    }
    c->rate_ppb=INT32_MIN;
    c->phase_ns=esp_sk_estimate(&sk,3,&c->rate_ppb);
    if (c->rate_ppb==INT32_MIN) return false;
    for (unsigned i=0;i<3;i++) {
        lc_anchor a=c->fit.last[i];
        int64_t dt=(end.tick-a.tick)*125/2;
        int64_t error=(int64_t)(end.ns-a.ns)+c->phase_ns-dt-dt*c->rate_ppb/1000000000;
        if (error>3000 || error< -3000) return false;
    }
    c->fit_ppb=c->rate_ppb;
    c->anchor=(lc_anchor){end.tick,end.ns+c->phase_ns};
    return true;
}
static inline bool projected(const ota_clock *c,uint64_t tick,uint64_t *ns) {
    if (c->fit.used!=3 || c->rate_ppb==INT32_MIN) return false;
    lc_anchor a=c->anchor;
    if (tick<a.tick || tick-c->fit.last[2].tick>=62000000u*16) return false;
    int64_t nominal=(tick-a.tick)*125/2;
    *ns=a.ns+nominal+nominal*c->rate_ppb/1000000000;
    return true;
}
static inline bool deadline16(const ota_clock *c,uint64_t ns,uint64_t *tick) {
    if (!c->learned || c->fit.used!=3) return false;
    lc_anchor a=c->anchor;
    uint64_t base=a.ns;
    if (ns<base || ns-c->fit.last[2].ns>=UINT64_C(62000000000)) return false;
    int64_t dt=ns-base;
    *tick=a.tick+qk_ticks(dt-dt*c->rate_ppb/(1000000000+c->rate_ppb));
    uint64_t check;
    return projected(c,*tick,&check) && check<=ns+64 && check+64>=ns;
}

static inline bool learn(ota_clock *c,unsigned session,unsigned b,uint32_t raw,
                         unsigned lag,unsigned air_us) {
    c->learned=false;
    if (air_us!=41536 || !session || b!=c->next || b>4 || (b && session!=c->session)) return false;
    if (!b) {
        c->raw80=raw;
        c->session=session;
    } else {
        uint32_t elapsed=raw-(uint32_t)c->raw80;
        // The SF8 activation is longer than the following SF7 pilot.
        unsigned tol=b==1?10000000:80000;
        if (elapsed<800000000-tol || elapsed>800000000+tol) return false;
        c->raw80+=elapsed;
    }
    if (b>=2) {
        if (lag<190000 || lag>230000 ||
            !lc_observe(&c->fit,c->previous16,qk_ns(b-1)+air_us*1000u+lag)) return false;
    }
    c->previous16=(c->raw80+2)/5; // extend 80 MHz before converting
    ++c->next;
    if (b==4) {
        uint64_t predicted;
        if (!discipline(c) || !projected(c,c->previous16,&predicted)) return false;
        // Innovation relative to the allowed HTV4 launch interval midpoint.
        // Common LR2021 receive bias is unknown and cancels here.
        c->innovation_ns=(int64_t)predicted-(int64_t)qk_ns(b)-air_us*1000-210000;
        // The current pilot has no sender follow-up until the next beat.
        // Keep the pre-update residual. Correct phase at its raw RxDone
        // tick and adjust rate by the residual divided by the 20 s baseline.
        // Never feed this nominal reference back as a reported anchor.
        if (c->innovation_ns < -5000 || c->innovation_ns > 5000) return false;
        int32_t step=(c->innovation_ns+(c->innovation_ns<0?-10:10))/20;
        int32_t rate=c->fit_ppb-step;
        if (rate < -50000 || rate > 50000) return false;
        c->anchor=(lc_anchor){c->previous16,qk_ns(b)+air_us*1000u+210000};
        c->rate_ppb=rate;
        c->learned=true;
    }
    return true;
}
