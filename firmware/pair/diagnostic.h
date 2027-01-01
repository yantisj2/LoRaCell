// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// QK9 bench only. One short lease under a locally armed session. The pilot
// request and reply replace synthetic padding. No new transmit permissions.
#pragma once
#include "phy.h"
#include "rf_profile.h"
enum { DIAG_LINK=16, DIAG_MAPS=8, DIAG_TIMING=26, DIAG_LEN=50 };
static uint8_t diag_current[DIAG_LEN], diag_pending[DIAG_LEN];
static bool diag_requested;
// Only 104-byte data positions 7 and 9 move. Keep channel, role and length.
// On alternating watches the first measured beat keeps the original map.
static unsigned slot_sf(unsigned n) {
    return phy_sf(job.pattern,n);
}
// Keep the ten-second timing pilot. Under the authenticated five-second
// calendar the same offset in each half now serves the same direction.
static bool slot_uplink(unsigned n) {
    unsigned j=n%30;
    bool reverse=(job.pattern>=3 && (j==22 || j==27)) ||
                 (job.pattern==4 && (j==3 || j==18));
    return (n%2!=0) != reverse;
}
static uint8_t field_type(void) {
    return (LC_FIELD_BUILD?32:0)+(job.pattern>=4?0x13+job.pattern-4:0x11);
}
static unsigned field_pattern(void) {
    return job.pattern>=3?3:job.pattern;
}
static uint8_t field_echo(void) {
    return (job.client_step<<6) | (field_pattern()<<4) | (job.last_visit?8:0);
}
static uint32_t diag_first_target;
static bool diag_slot(unsigned n) {
    return job.watch && n%30==1 && n/30>QK_TRAIN;
}

static void diag_begin(unsigned b,bool pilot,bool armed) {
    if (b==QK_TRAIN) diag_requested=pilot;
    memcpy(diag_pending,diag_current,sizeof diag_pending);
    memset(diag_current,0,sizeof diag_current);
    diag_current[0]=field_type();
    diag_current[1]=job.id;
    diag_current[2]=b;
    diag_current[3]=(armed?(pilot?1:2):4) | field_echo();
    diag_current[15]=!pilot;
    diag_current[24]=0x12;
    diag_current[25]=job.id;
    diag_current[26]=b;
}

static bool diag_short(unsigned pos,int32_t v) {
    if (v<INT16_MIN || v>INT16_MAX) return false;
    diag_current[pos]=v;
    diag_current[pos+1]=(uint32_t)v>>8;
    return true;
}

static void diag_sample(unsigned n,const sample *d,const sample *r) {
    if (diag_current[3]&4) return; // intentionally muted, no expected receives
    unsigned j=n%30, sf=slot_sf(n);
    const sample *rx=slot_uplink(n)?r:d, *tx=slot_uplink(n)?d:r;
    if (slot_uplink(n)) {
        diag_current[12]+=d->ok;
        diag_current[13]+=d->ok;
        diag_current[14]+=r->ok;
    } else {
        ++diag_current[8];
        diag_current[9]+=d->ok;
        if (!d->ok) ++diag_current[d->irq&64?10:11];
        if (d->ok) diag_current[16+j/8]|=1u<<(j%8);
        if (r->ok) diag_current[20+j/8]|=1u<<(j%8);
    }
    if (rx->ok) {
        diag_current[4]=j;
        diag_current[5]=((sf-5)<<5)|job.channel[qk_channel(n,slot_uplink(n))];
        diag_current[6]=-rx->rssi2;
        diag_current[7]=rx->snr4;
    }
    // Keep both Done events, in ticks relative to the actual TX compare.
    // Estimating TxDone from nominal airtime would hide launch variation.
    static const unsigned positions[]={4,6,13,19,29};
    for (unsigned k=0;k<5;k++) {
        if (j!=positions[k] || !rx->ok || !tx->ok || tx->fired-tx->target_tick>4) continue;
        unsigned data=airtime(sf,phy_size(job.pattern,n)),ack=airtime(sf,RECEIPT);
        unsigned gap=data+30000;
        if (k==0) diag_first_target=tx->target_tick;
        if (k==4 && (diag_current[27]&1)) {
            unsigned span=8000000+qk_offset(29)-qk_offset(4)-airtime(slot_sf(4),phy_size(job.pattern,4))-30000;
            if (!diag_short(28,(int32_t)(tx->target_tick-diag_first_target-span*16))) continue;
        }
        unsigned tx_us=slot_uplink(n)?data:ack,rx_us=slot_uplink(n)?gap+ack:data-gap;
        if (diag_short(30+4*k,(int32_t)(rx->done_tick-tx->fired-rx_us*16)) &&
            diag_short(32+4*k,(int32_t)(tx->done_tick-tx->fired-tx_us*16)))
            diag_current[27]|=1u<<k;
    }
}

static void diag_log(unsigned n,const sample *d) {
    static const char hex[]="0123456789abcdef";
    if (!d->ok || !diag_pending[0]) return;
    unsigned p=snprintf(line,sizeof line,"D %08x %u %d %d ",job.id,n,d->rssi2,d->snr4);
    unsigned bytes=job.field_bytes?job.field_bytes:DIAG_LEN;
    for (unsigned i=0;i<bytes;i++) {
        line[p++]=hex[diag_pending[i]>>4];
        line[p++]=hex[diag_pending[i]&15];
    }
    line[p]=0;
    emit(line);
}
