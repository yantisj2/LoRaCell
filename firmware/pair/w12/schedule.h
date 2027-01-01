// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Offline scheduling candidate. Never included by the physical radio owner.
// All times below are relative to the HTV4 field start, never PPS or UTC.
#pragma once
#include "main/clock.h"
#include "pair.h"

typedef enum { SILENT, RTT_RESPONDER, ACCESS_TOWER } assignment;
typedef struct {
    assignment role;
    unsigned source, visit;
    uint64_t expires_us;
    bool authorized, calibrated, rtt_reviewed;
    int32_t rx_bias_ns;
} permission;

typedef struct {
    uint64_t at_us, target16;
    unsigned n,sf,channel,bytes;
    bool tx,ack;
} appointment;

static bool permit(const ota_clock *clock,const permission *p,uint64_t at) {
    return clock->learned && clock->next==5 && p->source==clock->session &&
           p->authorized && p->calibrated && at<p->expires_us &&
           p->rx_bias_ns>=-2000000 && p->rx_bias_ns<=2000000;
}

// One explicit lab invitation covers only the return of a verified
// HTV4-originated SF5 data packet in turn 126. The same lease cannot
// originate a data packet. Caller consumes the grant even on a miss.
static bool invite(const ota_clock *c,permission *p,const plan *source,
                   unsigned n,bool verified,appointment *a) {
    if (p->role!=RTT_RESPONDER) return false;
    p->role=SILENT;
    if (!verified || source->id!=c->session || n!=126 || source->count!=2 ||
        p->visit!=source->id || !source->field_bytes) return false;
    uint64_t at=n/3*1000000u+qk_offset(n)+airtime(qk_sf(n),qk_size(n))+30000;
    if (!permit(c,p,at)) return false;
    uint64_t target;
    if (!deadline16(c,at*1000-p->rx_bias_ns,&target)) return false;
    *a=(appointment){at,target,n,qk_sf(n),source->channel[qk_channel(n,true)],RECEIPT,true,true};
    return true;
}

// Four matched hardware Done captures. Each radio measures only its own
// interval. Includes both transceiver delays. No one-way phase verdict.
static bool rtt_us(uint32_t h_tx,uint32_t w_rx,uint32_t w_tx,uint32_t h_rx,
                   double h_hz,double w_hz,double *value) {
    uint32_t round=h_rx-h_tx,reply=w_tx-w_rx;
    if (!isfinite(h_hz) || !isfinite(w_hz) || fabs(h_hz-80000000)>40000 ||
        fabs(w_hz-80000000)>40000 || reply<2000000 || round>5000000) return false;
    double r=1e6*(round/h_hz-reply/w_hz);
    if (r<0 || r>5000) return false;
    *value=r;
    return true;
}

typedef struct {
    uint64_t start16, duration16;
    unsigned cursor;
    bool valid;
} calendar;

// A separate, sequential two-beat access visit. Freeze a projection at
// handoff. The 60 s horizon from the latest received pilot is a simulation
// assumption and requires separate holdover evidence on the intended board.
static bool handoff(calendar *cal,const ota_clock *c,const permission *p,
                    const plan *access,unsigned source_epoch,unsigned access_epoch) {
    *cal=(calendar){0};
    if (p->role!=ACCESS_TOWER || !p->rtt_reviewed || !permit(c,p,99999999) ||
        !access->id || access->id==c->session || access->id!=p->visit ||
        !access->watch || !access->field_bytes || access->count!=2 ||
        (uint64_t)source_epoch+50!=access_epoch || access->start!=access_epoch%86400)
        return false;
    uint64_t end;
    if (!deadline16(c,INT64_C(50000000000)-p->rx_bias_ns,&cal->start16) ||
        !deadline16(c,INT64_C(60000000000)-p->rx_bias_ns,&end)) return false;
    cal->duration16=end-cal->start16;
    cal->valid=true;
    return true;
}

// Call in wire order, including skipped receipts. Stale or out-of-order
// work closes the calendar. Never generate a reply for unauthenticated data.
static bool advance(calendar *cal,const ota_clock *c,const permission *p,
                    const plan *access,unsigned n,unsigned sf,bool ack,
                    bool data_ok,uint64_t now_us,appointment *a) {
    if (!cal->valid) return false;
    cal->valid=false;
    if (n>=150 || n*2+ack!=cal->cursor || access->id!=p->visit ||
        p->role!=ACCESS_TOWER || !p->rtt_reviewed) return false;
    bool pilot=n%30==0;
    uint64_t at=50000000+n/3*1000000+qk_offset(n);
    if (ack) at+=airtime(sf,qk_size(n))+30000;
    if (now_us>=at || !permit(c,p,at) || at+(pilot && !n?112768:airtime(sf,ack?RECEIPT:qk_size(n)))+20000>=p->expires_us) return false;
    uint64_t target=cal->start16+((at-50000000)*cal->duration16+5000000)/10000000;
    bool tx=ack?(n%2 && data_ok):!(n%2);
    *a=(appointment){at,target,n,sf,access->channel[qk_channel(n,ack)],
                     ack?RECEIPT:qk_size(n),tx,ack};
    cal->cursor=pilot && n<90?(n+30)*2:pilot || ack?(n+1)*2:n*2+1;
    cal->valid=cal->cursor<300;
    return true;
}
