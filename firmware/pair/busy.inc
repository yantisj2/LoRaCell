// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Included in pair.c so both lab calendars share the SPI and radio owner.
static bool alive(void) {
    int ch;
    while ((ch=input())>=0) if (ch=='!') {field.listen=false;return false;}
    return true;
}

// During a follower run this is the only function allowed to read PPS.
// No writes to the estimator, command deadlines or transmission policy.
static void monitor_pulse(unsigned second) {
    uint32_t raw=fine_pps();
    uint64_t at=extend_near(follow.recent,raw), ns=0;
    static uint32_t previous;
    uint32_t dt=raw-previous;
    previous=raw;
    bool valid=second>1 && dt>=15992000 && dt<=16008000 && lc_predict(&follow.fit,at,&ns);
    int64_t err=(int64_t)ns-second*INT64_C(1000000000);
    valid=valid && err>-2000000000 && err<2000000000;
    int value=valid?(int)err:0;
    snprintf(line,sizeof line,"P %08x %u %u %u %d",job.id,second,
             (unsigned)raw,valid,value);
    emit(line);
}

// TIMER3 is used for coarse sleeps only. TIMER4's capture/compare unit
// executes the command independently of the USB, navigation and PPS paths.
static uint32_t local_time(uint32_t raw) {
    uint32_t t=tick();
    return t+(int32_t)(raw-fine_local())/16;
}

static bool radio_time(uint64_t ns,bool committed,uint64_t *stamp) {
    if (follow.fit.used>=3 && qk_inverse(&follow.fit,ns,stamp)) return true;
    if (committed || !follow.have) return false;
    *stamp=follow.coarse-1280000+qk_ticks(ns);
    return true;
}

static bool scheduled(bool tx,bool ack,unsigned n,unsigned offset,sample *s) {
    uint32_t command;
    if (master) {
        CHECK(locked());
        command=last_edge+offset;
    } else if (n==0) {
        CHECK(!tx);
        due_tick=fine_local()+1040000;
        command=local_time(due_tick)+15000;
    } else {
        uint64_t moment=(uint64_t)(n/3)*1000000000+offset*1000-(tx?0:15000000);
        uint64_t exact;
        if (tx) CHECK(follow.armed==n/30+1);
        CHECK(radio_time(moment,tx,&exact));
        due_tick=exact;
        command=local_time(due_tick)+(tx?0:15000);
        int left=(int32_t)(due_tick-fine_local());
        CHECK(left>16000 && left<16000000);
    }
    unsigned ch=job.channel[qk_channel(n,ack)];
    return turn(tx,ack,n,slot_sf(n),ch,command,s);
}

static bool pilot_turn(unsigned n) {
    sample p={0};
    unsigned b=n/30;
    follow.armed=0;
    // Bench fault injection: actually leave RX off for this carrier. Do
    // not accept its header, launch reports, IRQ, or any new clock sample.
    bool erase=!master && ((job.client_mode==7 && b>=5 && (b-5)%7==0) ||
                          (job.client_mode==8 && (b==5 || b==6)));
    if (erase) {
        unsigned air=length(n)==108?112768:airtime(slot_sf(n),length(n));
        uint64_t end;
        CHECK(radio_time(qk_ns(b)+(air+20000)*1000,false,&end));
        wait_for(local_time(end));
    } else {
        CHECK(scheduled(master,false,n,80000,&p));
    }
    if (job.field_bytes && !master && b==QK_TRAIN) CHECK(p.ok);
    if (master) {
        unsigned air=length(n)==108?112768:airtime(slot_sf(n),length(n));
        uint32_t elapsed=p.done_tick-epoch;
        uint64_t ns=((uint64_t)elapsed*1000000000+period/2)/period;
        int delta=(int)(ns-(80000+air)*1000ULL);
        CHECK(p.ok && delta>=190000 && delta<=230000);
        reports[2]=reports[1];reports[1]=reports[0];reports[0]=delta;
    } else if (p.ok) {
        CHECK(qk_anchor(&follow,b,p.first_tick,follow.feedback));
    } else {
        CHECK(b);
        // A good CRC with unexpected contents is not a loss. Never use a
        // previous permission across an unexpected packet or a second miss.
        bool absent=p.irq==0 || p.irq==0x200 || p.irq==0x42;
        if (job.client_mode && absent && follow.coast==b) {
            uint64_t last;
            CHECK(qk_inverse(&follow.fit,(b+1)*UINT64_C(10000000000),&last));
            follow.armed=b+1;
        }
        follow.coast=0;
    }
    if (job.watch && !master && b>=QK_TRAIN)
        diag_begin(b,p.ok,follow.armed==b+1);
#ifdef __ZEPHYR__
    screen_pilot(b,p.ok);
#endif
    unsigned *values=master?reports:follow.feedback;
    snprintf(line,sizeof line,"C %08x %u %u %u %u %u %u %u %u %u %u %u %u",
        job.id,b,p.ok,(unsigned)p.first_tick,(unsigned)p.done_tick,
        (unsigned)(master?epoch:0),(unsigned)(master?period:0),
        values[0],values[1],values[2],follow.fit.used,follow.armed,
        (unsigned)p.target_tick);
    if (job.client_mode) {
        size_t pos=strlen(line);
        snprintf(line+pos,sizeof line-pos," %u %d %u",job.client_mode,p.irq,erase);
    }
    emit(line);
    return true;
}

#ifdef ESP_PLATFORM
static unsigned watch_rx;
#endif
static bool busy_turn(unsigned n) {
    unsigned off=qk_offset(n),delay=airtime(slot_sf(n),length(n))+30000;
    bool first=master!=slot_uplink(n);
    sample d={0},r={0};
    if (master || follow.armed==n/30+1) {
        CHECK(scheduled(first,false,n,off,&d));
        if (first || d.ok) CHECK(scheduled(!first,true,n,off+delay,&r));
    }
    if (job.watch) {
        if (!master) {
            diag_sample(n,&d,&r);
            if (slot_uplink(n) && r.ok) ++five_acks[n%30];
        }
        if (diag_slot(n)) diag_log(n,&d);
    }
#ifdef __ZEPHYR__
    screen_turn(n,&d,&r);
#endif
    snprintf(line,sizeof line,"L %08x %u %u %u %u %u %u %u %u %u %u %u %u %u %d %d %d %d",
        job.id,n,slot_sf(n),length(n),job.channel[qk_channel(n,false)],job.channel[qk_channel(n,true)],
        d.ok,r.ok,d.irq,r.irq,(unsigned)d.done_tick,(unsigned)r.done_tick,
        (unsigned)(first?d.target_tick:r.target_tick),(unsigned)(first?d.fired:r.fired),
        first?d.open:r.open,first?d.close:r.close,d.done,r.done);
    emit(line);
#ifdef ESP_PLATFORM
    if (master && (first?r.ok:d.ok)) ++watch_rx;
#endif
    if (master && d.ok && five_slot(n) && !first) five_log(n);
    // Tower-local radio measurements only. Never reuse an old packet
    // status on CRC errors or missing frames. No new LoRa frames.
    if (master && job.field_bytes) {
        const sample *got=first?&r:&d;
        if (got->ok) {
            snprintf(line,sizeof line,"R %08x %u %d %d",job.id,n,got->rssi2,got->snr4);
            emit(line);
        }
    }
    return true;
}

static bool tower_edge(unsigned second) {
    uint32_t before=last_edge;
    while (last_edge==before) {
        pump();
        CHECK(alive() && locked());
        if (last_edge==before) pair_idle();
    }
    unsigned diff=last_edge-before;
    CHECK(diff>=999500 && diff<=1000500);
    CHECK((second+86400-nav.utc)%86400<=1);
    return true;
}

static void busy_run(void) {
    five_reset();
#ifdef ESP_PLATFORM
    watch_rx=0;
#endif
    follow=(follower){0};
    memset(reports,0,sizeof reports);
    uint32_t gap=master?(job.start+86400-nav.utc)%86400:0;
    if (!init_radio()) {finish("RADIO");return;}
    emit("ARMED");
    if (master) {
        if (!gap || gap>20) {finish("ARM");return;}
        for (unsigned k=0;k<gap;k++) {
            if (!tower_edge((job.start+86401-gap+k)%86400)) {finish("PPS");return;}
#ifdef ESP_PLATFORM
            display_watch(&screen,job.pattern,0,(job.count+QK_TRAIN)*10,0,0,nav.sats);
#endif
        }
    }
    unsigned seconds=(job.count+QK_TRAIN)*10;
    for (unsigned i=0;i<=seconds;i++) {
        if (master) {
            if (i && !tower_edge((job.start+i)%86400)) {finish("PPS");return;}
#ifdef ESP_PLATFORM
            display_watch(&screen,job.pattern,i,seconds,slot,watch_rx,nav.sats);
#endif
        } else if (i) {
            uint64_t check;
            if (!radio_time((uint64_t)i*1000000000+35000000,false,&check)) {
                finish("CLOCK");return;
            }
            wait_for(local_time(check));
            monitor_pulse(i);
        }
        if (i==seconds) break;
        if (!alive()) {finish("ABORT");return;}
        for (unsigned j=0;j<3;j++) {
            unsigned n=i*3+j;
            if (!(n%30)) {
                if (!pilot_turn(n)) {finish("CARRIER");return;}
                if (!n && job.field_bytes) seconds=(job.count+QK_TRAIN)*10;
            } else if (i>=QK_TRAIN*10) {
                if (!busy_turn(n)) {finish("SLOT");return;}
                ++slot;
            }
        }
    }
    if (!master && job.field_bytes && job.pattern>=3 && !job.last_visit) {
        field.previous=job.id;
        memcpy(field.returned,five_acks,sizeof five_acks);
    }
#ifdef ESP_PLATFORM
    if (master && job.field_bytes) display_result(job.id);
#endif
    finish("OK");
}
