// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include <stdio.h>
#include <string.h>
#include "pair.h"
#include "clock.h"
#include "radio.h"
#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#endif
#ifdef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
#include "trial.h"
#endif
#include "w12_ui.h"
#include "site.h"

// Bind the same authenticated visit decoder used by the pair firmware.
// The observer never sets master or passes any USB text to the tower loader.
static plan job;
static navigation nav;
static int64_t now;
static bool master;
static follower follow;
static char line[180];
#include "diagnostic.h"
#include "field.h"

// Coding is attached to the recurring pilot format. Ordinary data may
// also be 108 bytes, but always uses 4/6. The first pilot of every
// 18-beat cycle uses 4/7, including recurrences during a passive watch.
static unsigned coding_rate(unsigned n) {
    return n%30==0 && qk_size(n)==108 ? 7 : 6;
}
static unsigned packet_us(unsigned n) {
    return coding_rate(n)==7 ? 112768 : airtime(slot_sf(n),phy_size(job.pattern,n));
}

static int64_t start;
static bool listen_once(ota_clock *clock) {
    job=(plan){.watch=true,.follow=true,.field_bytes=DIAG_LINK};
    job.channel[0]=field.center;
    start=micros_now();
    for (unsigned b=0;b<5;b++) {
        unsigned n=b*30, ch=job.channel[qk_channel(n,false)];
        uint8_t buf[LONGEST];
        uint32_t raw;
        int64_t at=start+b*INT64_C(10000000);
        // Only the acquisition packet can use SF8. Never combine
        // dissimilar waveforms in the precision clock.
        if (b && (slot_sf(n)!=7 || qk_size(n)!=76 || coding_rate(n)!=6)) return false;
        if (b && !pause_until(at+qk_offset(n)-100000)) return false;
        w12_ui_show(b?"TRAIN":"LISTEN",b,ch,slot_sf(n),0,INT_MAX);
        if (!receive(ch,slot_sf(n),coding_rate(n),buf,qk_size(n),at+(b?qk_offset(n)+200000:18000000),&raw))
            return false;
        now=micros_now();
        if (!field_open(buf,qk_size(n),n,false) || job.count!=2 || job.pattern || job.client_step) return false;
        if (!b) start=now-packet_us(0)-qk_offset(0); // coarse RX window only
        snprintf(line,sizeof line,"W12 COARSE %u %u %u",b,(unsigned)now,(unsigned)start);
        emit(line);
        site_observed(job.id,n,raw);
        bool ok=learn(clock,job.id,b,raw,follow.feedback[0],airtime(7,76));
        snprintf(line,sizeof line,"W12 RX %08x %u %u %u %u %u",job.id,b,ch,
                 (unsigned)raw,follow.feedback[0],clock->fit.used);
        emit(line);
        if (b==4) {
            snprintf(line,sizeof line,"W12 UPDATE %08x %d %d %d %u",job.id,
                     (int)clock->innovation_ns,(int)clock->fit_ppb,(int)clock->rate_ppb,ok);
            emit(line);
        }
        if (!ok) return false;
    }
    return clock->learned;
}

// No autonomous traffic. A local one-visit grant names one or four
// existing HTV4 data slots. Each reply also requires a fresh valid tag.
static bool measure(const ota_clock *clock,unsigned mode,unsigned lead) {
    static const unsigned turns[]={124,126,130,148};
    if (!clock->learned || clock->session!=job.id || clock->next!=5 ||
        !mode || mode>2 || lead>80000 || job.field_bytes!=DIAG_LINK) return false;
    unsigned pairs=0;
    for (unsigned i=0;i<4;i++) {
        unsigned n=turns[i], sf=slot_sf(n), ch=job.channel[qk_channel(n,false)];
        if (mode==1 && n!=126) continue;
        unsigned slot=(n/3)*1000000+qk_offset(n);
        int64_t coarse=start+slot;
        uint8_t buf[LONGEST],ack[RECEIPT]={0};
        uint32_t raw,done;
        uint64_t predicted,target;
        if (!pause_until(coarse-100000)) return false;
        w12_ui_show("RTT",4,ch,sf,pairs,clock->innovation_ns);
        if (!receive(ch,sf,6,buf,qk_size(n),coarse+airtime(sf,qk_size(n))+15000,&raw)) {
            emit("W12 NO DATA"); return false;
        }
        if (!field_open(buf,qk_size(n),n,false)) { emit("W12 BAD DATA"); return false; }
        uint64_t local=extend_near(clock->raw80,raw);
        uint64_t expected=(uint64_t)(slot+airtime(sf,qk_size(n)))*1000;
        if (!projected(clock,(local+2)/5,&predicted) ||
            predicted+2000000<expected || predicted>expected+2000000 ||
            !deadline16(clock,expected+30000000,&target)) {
            emit("W12 CLOCK"); return false;
        }
        field_seal(ack,RECEIPT,n,true);
        // Command lead in 80 MHz ticks. Logged timestamps are the actual
        // hardware IRQ edges. Never infer a TX timestamp from the deadline.
        if (!reply(job.channel[qk_channel(n,true)],sf,ack,(uint32_t)(target*5-lead),&done)) {
            emit("W12 SEND FAILED"); return false;
        }
        site_observed(job.id,n,done);
        uint64_t finish;
        if (!projected(clock,(extend_near(local,done)+2)/5,&finish)) return false;
        snprintf(line,sizeof line,"W12 RTT %08x %u %u %u %u %llu %llu %u",job.id,n,sf,
                 (unsigned)raw,(unsigned)done,(unsigned long long)predicted,
                 (unsigned long long)finish,lead);
        emit(line);
        w12_ui_show("FIT",4,ch,sf,++pairs,clock->innovation_ns);
    }
    return true;
}

// Passive field observer. No key. Only a public hop calendar goes over
// USB. CRC + visible header matches are never a MAC or a receipt.
static bool monitor(const char *cmd) {
    uint8_t args[38];
    if (strlen(cmd)!=80 || !field_hex(args,cmd+4,sizeof args)) return false;
    job=(plan){.count=args[4],.pattern=args[5]};
    memcpy(&job.id,args,4);
    if (!job.id || job.count<2 || job.count>60 || (job.pattern>2 && (job.pattern<PHY_SR || job.pattern>PHY_LR))) return false;
    uint32_t seen=0;
    for (unsigned i=0;i<32;i++) {
        unsigned x=args[6+i];
        if (x>=32 || (seen&(1u<<x))) return false;
        seen|=1u<<x;
        job.channel[i]=x;
    }
    int64_t zero=micros_now();
    unsigned hits=0;
    for (unsigned b=0;b<job.count+3;b++) {
        uint32_t mask=0;
        unsigned count=b<3?1:30;
        for (unsigned j=0;j<count;j++) {
            unsigned n=b*30+j,sf=slot_sf(n),ch=job.channel[qk_channel(n,false)];
            uint8_t data[LONGEST]={0};
            uint32_t raw=0;
            int64_t due=zero+(n/3)*INT64_C(1000000)+qk_offset(n);
            if (n && !pause_until(due-65000)) return false;
            bool ok=receive(ch,sf,coding_rate(n),data,phy_size(job.pattern,n),
                          n?due+packet_us(n)+15000:zero+18000000,&raw);
            if (ok && !memcmp(data,"LC\x0a\x00\x01",5) && data[5]==sf && data[6]==ch &&
                data[7]+256u*data[8]==n && !memcmp(data+9,&job.id,4)) {
                if (!n) zero=micros_now()-packet_us(n)-qk_offset(n);
                mask|=1u<<j;
                site_observed(job.id,n,raw);
                hits++;
            } else if (!n || !park()) return false;
            // Hold the pilot on the sidebar instead of flashing all data
            // channels. Once a second plus the final two turns at beat end.
            // UI shuffling and all display work stay off the receiver task.
            if (j%3==0 || j==29) {
                unsigned pilot=30*b;
                w12_ui_monitor(b,job.channel[qk_channel(pilot,false)],slot_sf(pilot),
                               hits,j+1,mask);
            }
        }
        snprintf(line,sizeof line,"W12 OBS %08x %u %08x %u",job.id,b,(unsigned)mask,hits);
        emit(line);
    }
    return true;
}

// Bench-only USB adapter for interface lora0. Disabling always drains
// first. Enabling permits a new visit, never autonomous tower service.
static bool lora_enabled=true;
void observe(void) {
    char cmd[88]={0};
    unsigned used=0;
    for (;;) {
#ifdef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
        trial_pending(); // expire silent and unconfirmed boots even without USB input
#endif
        int ch=input();
        if (ch<0) { sleep_tick(); continue; }
        if (!used && ch=='?') { identify(true); continue; }
        if (ch=='!') {
            crypto_wipe(cmd,sizeof cmd);
            emit(park()?"W12 DRAINED":"W12 FAULT");
            return;
        }
        if (ch=='\n' || ch=='\r') {
            if (!used) continue;
#ifdef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
            if (used<=86 && !strncmp(cmd,"WU",2)) {
                if (cmd[2]=='T' && (lora_enabled || !site_is_idle())) emit("W12 SLOT REFUSED");
                else trial_control(cmd);
                crypto_wipe(cmd,sizeof cmd);
                return;
            }
            if (trial_pending() && strcmp(cmd,"WL?")) {
                crypto_wipe(cmd,sizeof cmd);
                emit("W12 SLOT PENDING");
                return;
            }
#endif
            if (used==3 && (!strcmp(cmd,"WL?") || !strcmp(cmd,"WL0") || !strcmp(cmd,"WL1"))) {
                if (cmd[2]!='?') {
                    bool ok=park();
                    lora_enabled=ok && cmd[2]=='1';
                    w12_ui_show(lora_enabled?"IDLE":"DOWN",UINT_MAX,UINT_MAX,UINT_MAX,0,INT_MAX);
                    if (!ok) { emit("W12 FAULT");return; }
                }
                snprintf(line,sizeof line,"W12 LORA %u %u",w12_ui_cell(),lora_enabled);
                emit(line);
                return;
            }
            if (lora_enabled && used==80 && !strncmp(cmd,"QW1 ",4)) {
                bool ok=monitor(cmd);
                crypto_wipe(cmd,sizeof cmd);
                emit(park() && ok?"W12 OBS END":"W12 OBS STOP");
                w12_ui_show("IDLE",UINT_MAX,UINT_MAX,UINT_MAX,UINT_MAX,INT_MAX);
                return;
            }
            if (used<=86 && site_command(cmd)) {
                crypto_wipe(cmd,sizeof cmd);
                return;
            }
            if (!lora_enabled) {
                crypto_wipe(cmd,sizeof cmd);
                emit("W12 LORA DOWN");
                return;
            }
            now=micros_now();
            unsigned mode=0,lead=0;
            if (used==86 && (!strncmp(cmd,"QR1 ",4) || !strncmp(cmd,"QR2 ",4)) &&
                field_hex((uint8_t*)&lead,cmd+78,4) && lead<=80000) {
                mode=cmd[2]-'0';
                memcpy(cmd,"QL1 ",4);
                used=78;
                cmd[used]=0;
            }
            bool loaded=used==78 && !strncmp(cmd,"QL1 ",4) &&
                        field_load(cmd,false,now) && !field.max_step;
            crypto_wipe(cmd,sizeof cmd);
            ota_clock clock={0};
            bool ok=loaded && listen_once(&clock);
            if (ok) {
                snprintf(line,sizeof line,"W12 FIT %08x %d ns UNCALIBRATED %s %d %d",
                         job.id,(int)clock.innovation_ns,mode?"INVITED":"RX_ONLY",
                         (int)clock.rate_ppb,(int)clock.phase_ns);
                emit(line);
                w12_ui_show("FIT",4,job.channel[4],7,0,clock.innovation_ns);
                if (mode) ok=measure(&clock,mode,lead);
            }
            crypto_wipe(&field,sizeof field);
            if (!park() || !ok) {
                snprintf(line,sizeof line,"W12 REFUSED %u",clock.next);
                emit(line);
                w12_ui_show("STOP",clock.next,UINT_MAX,UINT_MAX,UINT_MAX,INT_MAX);
            } else emit("W12 COMPLETE");
            return;
        }
        if (used>=86 || ch<32 || ch>126) { used=87; continue; }
        cmd[used++]=(char)ch;
    }
}
