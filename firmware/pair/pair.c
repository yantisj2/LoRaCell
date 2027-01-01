// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "pair.h"
#include "rf_profile.h"
#include "follower.h"
#include <stdio.h>
#include <string.h>

static plan job;
static navigation nav;
static panel screen;
static uint32_t last_edge, prev, epoch, period;
static int64_t now;
static bool master;
static unsigned slot;
static char line[180];
static follower follow;
static bool tracking;
static uint32_t due_tick;
static unsigned reports[3];

static void clock_update(void) {
    uint32_t t=tick();
    now+=(uint32_t)(t-prev);
    prev=t;
}

#ifdef __ZEPHYR__
#include "t096/visit_time.h"
#include "t096/recovery.h"
static bool awaiting_clock;
#endif
void gnss(char ch) {
#ifdef __ZEPHYR__
    if (awaiting_clock) visit_time_byte(ch,now);
#endif
    nmea_byte(&nav,ch,now);
}

static void pump(void) {
    clock_update();
    // In follower mode the two PPS inputs are read only by the observer.
    if (tracking && !master) { service(); return; }
    uint32_t p=edge();
    if (p && p!=last_edge && (int32_t)(prev-p)>=0) {
        uint32_t stamp=fine_pps();
        period=stamp-epoch;
        epoch=stamp;
        pulse_edge(&nav,now-(uint32_t)(prev-p));
        last_edge=p;
    }
    service();
}

#define CHECK(x) do { if (!(x)) return false; } while (0)
#define CMD(...) do { const uint8_t req[]={__VA_ARGS__}; \
    CHECK(transfer(req,rx,sizeof req,0,NULL)); } while (0)

static bool init_radio(void) {
    uint8_t rx[64];
    CHECK(physical_init());
    CMD(0x80,0);
    CMD(0x97,2,0,1,64);
    CMD(0x07,0,0);
    CMD(0x89,0x7f);
    CMD(0x98,0xe1,0xe9);
    CMD(0x96,1);
    CMD(0x8a,1);
    CMD(0x11,0,0);
    CHECK(rx[2]==1);
    CMD(0x9d,1);
    CMD(0x8f,0,0);
    CMD(0x95,4,7,0,1);
    CMD(0x8e,(uint8_t)LC_PAIR_DBM,2); // SX1262 drive, 40 us ramp. External gain unmeasured.
    CMD(0x1d,8,0xd8,0,0);
    CMD(0x0d,8,0xd8,rx[4]|0x1e);
    CMD(0x0d,7,0x40,0x14,0x24);
    CMD(0x08,2,0x63,2,0x63,0,0,0,0);
    CMD(0x17,0,0,0);
    CHECK(!(rx[2]|rx[3]));
    return true;
}

static void wait_for(uint32_t when) {
    while ((int32_t)(when-tick())>0) {
        int dt=(int32_t)(when-tick());
        if (dt>800) pump();
        if (dt>14500) pair_idle();
    }
}

// QK4 inserts one physical carrier fixture every ten seconds. No time
// authority or user payload. The other turns exercise normal bench data.
static bool carrier(unsigned seq) { return job.follow?seq%30==0:job.carrier && seq%20==0; }
#include "diagnostic.h"
static unsigned length(unsigned seq) {
    if (job.follow) return phy_size(job.pattern,seq);
    return !carrier(seq)?DATA:(seq/20%18?76:108);
}
static unsigned coding(unsigned seq) {
    return carrier(seq) && length(seq)==108?3:2;
}

#include "field.h"

#ifdef __ZEPHYR__
#include "t096/lamps.h"
static field_panel face;
static bool field_active;

static void screen_pilot(unsigned beat,bool got) {
    if (!job.field_bytes || (!beat && !got)) return;
    if (!beat) {
        face=(field_panel){.state=TRAINING,.beats=job.count,.step=job.client_step,
                           .listening=true};
        field_active=true;
    }
    if (!field_active) return;
    if (beat>=QK_TRAIN) {
        face.beat=beat-QK_TRAIN+1;
        face.pattern=job.pattern>=PHY_SR?job.pattern:(slot_sf(beat*30+7)==9);
        face.state=got?LOCK:follow.armed?COAST:MUTED;
        memset(face.lamp,0,sizeof face.lamp);
        face.lamp[0]=got?ICE:RED;
    }
    // More than 180 ms between the first pilot and next possible command.
    // Avoid SPI during tracking pilots. Busy refreshes use short slots below.
    if (!beat) lamps_show(&face);
}
static void screen_turn(unsigned n,const sample *data,const sample *receipt) {
    if (!field_active || !job.field_bytes || follow.armed!=n/30+1) return;
    unsigned pos=n%30;
    const sample *rx=slot_uplink(n)?receipt:data;
    face.lamp[pos]=rx->ok?(slot_uplink(n)?HONEY:MINT):RED;
    if (slot_uplink(n)) {
        face.sent+=data->ok;
        face.returned+=receipt->ok;
    } else {
        ++face.down;
        face.good+=data->ok;
    }
    if (rx->ok) {
        face.rssi=rx->rssi2/2;
        face.snr=rx->snr4/4;
        face.sf=slot_sf(n);
        face.center=job.channel[qk_channel(n,slot_uplink(n))];
    }
    // All four are short turns. Check real remaining slack before painting.
    bool paint=job.pattern>=PHY_SR ? (pos==3 || pos==9 || pos==15 || pos==24)
                                   : (pos==4 || pos==10 || pos==16 || pos==25);
    if (paint) {
        uint64_t next;
        uint64_t ns=(uint64_t)((n+1)/3)*1000000000+qk_offset(n+1)*1000;
        if (qk_inverse(&follow.fit,ns,&next) &&
            (int32_t)((uint32_t)next-fine_local())>160*16000) lamps_show(&face);
    }
}
#endif

static bool turn(bool tx, bool ack, unsigned seq, unsigned sf, unsigned ch,
                 uint32_t at, sample *s) {
    uint8_t rx[64], packet[LONGEST+2]={0x0e,0,'L','C',1,ack,job.down,sf,ch,seq,seq>>8};
    unsigned len=ack?RECEIPT:length(seq);
    memcpy(packet+11,&job.id,4);
    for (unsigned i=15;i<len+2;i++) packet[i]=(uint8_t)(seq*17+i*29+sf);
    bool pilot=job.follow && carrier(seq) && !ack;
    bool search=pilot && !seq && !tx;
    if (job.follow) packet[4]=job.field_bytes?LC_PACKET_VERSION:5;
    if (pilot) memcpy(packet+15,reports,sizeof reports);
    bool reply=!ack && diag_slot(seq);
    if (job.watch && pilot && seq/30==QK_TRAIN) {
        packet[27]=0xd1;
        packet[28]=job.count-1;
    }
    if (reply && tx) {
        if (!diag_requested) memset(diag_pending,0,sizeof diag_pending);
        memcpy(packet+15,diag_pending,job.field_bytes?job.field_bytes:DIAG_LEN);
    }
    if (job.field_bytes && tx) field_seal(packet+2,len,seq,ack);
    uint32_t hz=902600000u+800000u*ch;
    uint32_t pll=(((uint64_t)hz<<25)+16000000u)/32000000u;
    unsigned air=carrier(seq) && len==108?112768:airtime(sf,len);
    CHECK(air<185000);
    wait_for(at-38000);
    CHECK(select_radio(tx));
    CMD(0x80,1);
    CMD(0x86,pll>>24,pll>>16,pll>>8,pll);
    CMD(0x8b,sf,6,ack?2:coding(seq),0);
    // HeaderValid is the first receive edge. Clear it before RxDone.
    uint8_t irq_mask=job.tight && !tx?0x73:0x63;
    CMD(0x08,2,irq_mask,2,irq_mask,0,0,0,0);
    CMD(0x8c,0,12,0,len,1,0);
    CMD(0x1d,8,0x89,0,0);
    CMD(0x0d,8,0x89,rx[4]&~4u); // SX126x BW500 TX workaround
    CMD(0x1d,7,0x36,0,0);
    CMD(0x0d,7,0x36,rx[4]|4);
    CMD(0x02,0xff,0xff);
    if (tx) {
        for (unsigned i=0;i<len;i+=60) {
            unsigned take=len-i>60?60:len-i;
            uint8_t part[62]={0x0e,i};
            memcpy(part+2,packet+2+i,take);
            CHECK(transfer(part,rx,take+2,0,NULL));
        }
    }
    CHECK(!dio());
    uint32_t start=tx?at:at-15000;
    wait_for(start-1800);
    CHECK((int32_t)(start-tick())>100);
    if (!tracking || master) CHECK(edge()==last_edge && tick()-last_edge<940000);
    // Autonomous radio timeout before the next guard, also if firmware stalls.
    uint8_t op[]={tx?0x83:0x82,0,0x32,0}; // 200 ms
    // Scale this turn by the immediately preceding physical PPS interval.
    // Keep the coarse deadline and independent stale-PPS checks.
    if (tracking && !master) {
        if (search) {op[1]=0x13;op[2]=0;op[3]=0;} // bounded 19.46 s first listen
        s->target_tick=due_tick;
    } else {
    uint32_t rate=master?80000000:16000000;
    CHECK(period>=rate-rate/2000 && period<=rate+rate/2000 && fine_pps()==epoch);
    s->target_tick=epoch+(uint32_t)(((uint64_t)(start-last_edge)*period+500000)/1000000);
    }
    CHECK(transfer(op,rx,sizeof op,start,s));
    s->open+=(int32_t)(start-at);
    s->close+=(int32_t)(start-at);
    uint32_t deadline=search?start+field_search_us(now+(int32_t)(start-prev)):at+air+20000;
    while (!dio() && (int32_t)(deadline-tick())>0) {
        pump();
        if (search) {
            if (input()=='!') {field.listen=false;return false;}
            pair_idle();
        }
    }
    s->done=(int32_t)(tick()-at);
    CMD(0x12,0,0,0);
    uint32_t mark=fine_radio();
    if (job.tight && !tx && !rx[2] && rx[3]==0x10) {
        s->first_tick=mark;
        if (search) deadline=tick()+air+20000;
        CMD(0x02,0,0x10);
        while (!dio() && (int32_t)(deadline-tick())>0) pump();
        s->done=(int32_t)(tick()-at);
        CMD(0x12,0,0,0);
        mark=fine_radio();
    }
    if (rx[2] || rx[3]) s->done_tick=mark;
    s->irq=(rx[2]<<8)|rx[3];
    CMD(0x80,1);
    CHECK(select_radio(false));
    if (tx) {
        s->ok=s->irq==1;
        CHECK(s->ok);
    } else if (s->irq==2) {
        CMD(0x14,0,0,0,0);
        s->rssi2=-(int)rx[2];
        s->snr4=(int8_t)rx[3];
        CMD(0x13,0,0,0);
        if (rx[2]==len) {
            uint8_t offset=rx[3];
            s->ok=true;
            for (unsigned i=0;i<len;i+=60) {
                unsigned take=len-i>60?60:len-i;
                uint8_t req[64]={0x1e,(uint8_t)(offset+i),0};
                CHECK(transfer(req,rx,take+3,0,NULL));
                if (job.field_bytes) {
                    memcpy(packet+2+i,rx+3,take);
                    continue;
                }
                if (pilot && !i) {
                    memcpy(follow.feedback,rx+16,sizeof reports);
                    memcpy(packet+15,rx+16,sizeof reports);
                }
                if (reply) {
                    // Record spans the two 60-byte SPI reads. Only this
                    // region is dynamic. Verify header and all other bytes.
                    unsigned start=i?0:13, count=i?DIAG_LEN-47:47;
                    CHECK(start+count<=take);
                    memcpy(diag_pending+(i?47:0),rx+3+start,count);
                    memcpy(packet+2+i+start,rx+3+start,count);
                }
                if (memcmp(rx+3,packet+2+i,take)) s->ok=false;
            }
            if (job.field_bytes) s->ok=field_open(packet+2,len,seq,ack);
            // Only the T096 can open the first training carrier. Apply once
            // in standby, before any TX. init_radio restores -9 next run.
            if (!LC_FIELD_BUILD && search && s->ok && job.client_step) {
                CHECK(!master && field.listen && job.client_step<=field.max_step);
                CMD(0x8e,(uint8_t)LC_TX_DBM(job.client_step),2);
            }
        }
    }
    CMD(0x02,0xff,0xff);
    CMD(0x17,0,0,0);
    return !(rx[2]|rx[3]);
}

static bool exchange(uint32_t pps, unsigned utc) {
    unsigned n=slot++;
    unsigned sf=carrier(n)?(n/20%9?7:8):5+(n%32+n/32)%6;
    unsigned span=length(n)==108?112768:airtime(sf,length(n));
    unsigned delay=job.tight?span+30000:260000;
    unsigned a=job.channel[n%32], b=job.channel[(n+16)%32];
    uint32_t base=pps+80000+500000*(n%2);
    sample data={0}, receipt={0};
    bool first=master==job.down;
    bool ok=turn(first,false,n,sf,a,base,&data);
    if (ok && (first || data.ok)) ok=turn(!first,true,n,sf,b,base+delay,&receipt);
    snprintf(line,sizeof line,"E %08x %u %u %u %u %u %u %u %d %d %d %d %d %d %d %d %d %d %d %d %d",
        job.id,n,utc,sf,a,b,data.ok,receipt.ok,data.irq,data.open,data.close,data.done,
        receipt.irq,receipt.open,receipt.close,receipt.done,first?receipt.rssi2:data.rssi2,
        first?receipt.snr4:data.snr4,(int)(nav.edge-nav.last_rmc),nav.intervals,ok);
    emit(line);
    if (job.tight) {
        snprintf(line,sizeof line,"F %08x %u %u %u %u %u %u %u",
            job.id,n,(unsigned)epoch,(unsigned)period,(unsigned)data.first_tick,(unsigned)data.done_tick,
            (unsigned)receipt.first_tick,(unsigned)receipt.done_tick);
        emit(line);
    }
    return ok;
}

static bool locked(void) {
    snapshot(&nav,now,0,0,0,true,0,&screen);
    return screen.lock && now-nav.edge<1100000 && nav.active && nav.intervals==3;
}

static void finish(const char *why) {
    radio_off();
    snprintf(line,sizeof line,"END %08x %u %s",job.id,slot,why);
    emit(line);
    if (job.field_bytes && (master || !field.listen || field.used>=field.max_runs)) crypto_wipe(&field,sizeof field);
#ifdef __ZEPHYR__
    if (field_active) {
        face.listening=field.listen;
        face.state=strcmp(why,"OK")?STOPPED:COMPLETE;
        lamps_show(&face);
        field_active=false;
    }
#endif
    memset(&job,0,sizeof job);
}

#include "busy.inc"

static void execute(void) {
    if (job.follow) {
        tracking=true;
        busy_run();
        tracking=false;
        return;
    }
    unsigned elapsed=0;
    uint32_t pps=last_edge;
    unsigned gap=(job.start+86400-nav.utc)%86400;
    // At arming, require a completed current-second RMC/GGA interval.
    if (!init_radio()) { finish("RADIO"); return; }
    emit("ARMED");
    while (slot<job.count) {
        pump();
        int ch;
        while ((ch=input())>=0) if (ch=='!') {finish("ABORT"); return;}
        if (!locked()) { finish("LOCK"); return; }
        if (last_edge!=pps) {
            unsigned dt=last_edge-pps;
            if (dt<999500 || dt>1000500) {finish("PPS");return;}
            pps=last_edge;
            ++elapsed;
        }
        if (elapsed<gap) { pair_idle(); continue; }
        unsigned second=(job.start+elapsed-gap)%86400;
        unsigned lag=(second+86400-nav.utc)%86400;
        if (lag>1 || slot/2!=elapsed-gap) { finish("UTC"); return; }
        if (!exchange(pps,second)) { finish("SLOT"); return; }
        if (slot<job.count && !exchange(pps,second)) {finish("SLOT");return;}
        while (slot<job.count && edge()==pps && tick()-pps<1050000) { pump(); pair_idle(); }
        if (slot<job.count && edge()==pps) {finish("PPS");return;}
    }
    finish("OK");
}

void run_pair(bool tower) {
    master=tower;
    emit(LC_RF_MARKER);
    char command[208];
    unsigned used=0;
    bool drop=false;
    uint32_t report=0, last=0, cooldown=0;
#ifdef __ZEPHYR__
    awaiting_clock=visit_saved();
    if (awaiting_clock) {
        emit("QL2 WAIT UTC");
        face.state=UTC_WAIT;
        lamps_show(&face);
    }
#endif
    for (;;) {
        pump();
#ifdef __ZEPHYR__
        uint32_t utc;
        if (awaiting_clock && now>=120000000 && face.state==UTC_WAIT) {
            // Keep checking UTC while accepting a fresh wired provision.
            emit("QL2 SETUP UTC");
            face.state=WAIT;
            lamps_show(&face);
        }
        if (awaiting_clock && visit_time_now(now,&utc)) {
            awaiting_clock=false;
            bool restored=field_restore(utc,now);
            face=(field_panel){.state=restored?LISTEN:WAIT,.listening=restored};
            lamps_show(&face);
            emit(restored?"QL2 RESUMED":"QL2 SETUP");
        }
#endif
        if (!tower && field_ready(now)) {
#ifdef __ZEPHYR__
            if (face.state!=LISTEN) {
                face.state=LISTEN;
                face.listening=true;
                lamps_show(&face);
            }
#endif
            job=(plan){.follow=true,.tight=true,.down=true,.watch=true,.client_mode=6,
                       .field_bytes=DIAG_LINK,.count=7};
            job.channel[0]=field.center;
            slot=0;
            execute();
            pair_idle();
            continue;
        }
#ifdef __ZEPHYR__
        if (!field.listen && face.listening) {
            face.listening=false;
            face.state=WAIT;
            lamps_show(&face);
            emit("QL2 SETUP");
        }
#endif
        bool fix=locked();
        int ch;
        while ((ch=input())>=0) {
            if (used && tick()-last>1000000) drop=true;
            last=tick();
            if (ch=='\n' || ch=='\r') {
                command[used]=0;
                if (!drop && used) {
                    bool client_clock=!tower && !strncmp(command,"QK",2) &&
                                      command[2]>='5' && command[2]<='9' && command[3]==' ';
                    if (!strcmp(command,"LC PROFILE")) emit(LC_RF_MARKER);
                    else if (!strcmp(command,"LC DFU") && !tower) restore();
#ifdef __ZEPHYR__
                    else if (!tower && !field.listen && !strcmp(command,"LC REBOOT") && visit_saved()) {
                        radio_off();
                        emit("QL2 REBOOT");
                        recovery_restart();
                    } else if (!tower && !field.listen && !strcmp(command,"QL CLEAR")) {
                        awaiting_clock=false;
                        face=(field_panel){.state=WAIT};
                        lamps_show(&face);
                        emit(visit_forget()?"QL2 CLEARED":"REFUSED");
                    }
#endif
                    else if (!tower && !strcmp(command,"!")) {
#ifdef __ZEPHYR__
                        awaiting_clock=false;
                        face=(field_panel){.state=WAIT};
                        lamps_show(&face);
#endif
                        crypto_wipe(&field,sizeof field);
#ifdef __ZEPHYR__
                        emit(visit_saved()?"QL2 PAUSED":"CLOSED");
#else
                        emit("CLOSED");
#endif
                    } else if (!tower && (!strncmp(command,LC_PREPARE,4) || !strncmp(command,LC_SAVE,4))) {
                        bool loaded=!field.listen && field_load(command,false,now);
                        crypto_wipe(command,sizeof command);
                        emit(loaded?(field.durable?"QL2 LISTEN":"LISTEN"):"REFUSED");
#ifdef __ZEPHYR__
                        if (loaded) {
                            awaiting_clock=false;
                            face=(field_panel){.state=LISTEN,.listening=true};
                            lamps_show(&face);
                        }
#endif
                    } else if (!field.listen && (!cooldown || tick()-cooldown>12000000) &&
                            ((!LC_FIELD_BUILD && client_clock && decode(&job,command,86400)) ||
                            (!client_clock && fix &&
                             now-nav.edge>=300000 && now-nav.edge<900000 &&
                             nav.last_rmc>=nav.edge && nav.last_gga>=nav.edge &&
                             nav.gga_utc==nav.utc &&
                             ((tower && !strncmp(command,LC_ACTIVATE,4))?field_load(command,true,now):
                               (!LC_FIELD_BUILD && decode(&job,command,nav.utc)))))) {
                        crypto_wipe(command,sizeof command);
                        slot=0;
                        display(&screen,true);
                        execute();
                        cooldown=tick();
                        report=tick()-1000000;
                        used=0; drop=false;
                        break;
                    } else emit("REFUSED");
                }
                crypto_wipe(command,sizeof command);
                used=0;drop=false;
            } else if (ch<32 || ch>126 || used>=sizeof command-1) drop=true;
            else command[used++]=(char)ch;
        }
        if (tick()-report>=1000000) {
            report=tick();
            snprintf(line,sizeof line,"QK1 %c IDLE %u %u %u %d %d %u %u %u %u",
                tower?'H':'T',fix,nav.utc,(unsigned)(tick()-last_edge),(int)(nav.last_rmc-nav.edge),
                (int)(nav.last_gga-nav.edge),nav.sats,nav.edges,nav.valid,nav.bad);
            emit(line);
            display(&screen,false);
        }
        pair_idle();
    }
}
