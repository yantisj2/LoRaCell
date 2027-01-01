// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Single-process field codec replay. No USB, SDK, radio or production keys.
#include <assert.h>
#include "main/observer.c"
#include "schedule.h"

static const char hex[]="000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";
static uint8_t pilots[5][108];
static unsigned index_rx, fault, fits, updates;
static bool passive;
static int64_t wall;
static char listen_line[88];
static uint8_t invites[4][104];
static const unsigned turns[]={124,126,130,148};
static unsigned replied;
static unsigned pos;
static const uint32_t origin=UINT32_MAX-100000000;

int input(void) { return listen_line[pos++]; }
void sleep_tick(void) { assert(false); }
int64_t micros_now(void) { return wall; }
bool pause_until(int64_t t) { assert(t>wall); wall=t; return true; }
void emit(const char *s) { fits+=!strncmp(s,"W12 FIT ",8); }

bool receive(unsigned ch,unsigned sf,unsigned cr,uint8_t *buf,unsigned size,
             int64_t deadline,uint32_t *raw) {
    unsigned b=index_rx++;
    if (passive) {
        unsigned n=b<3 ? 30*b : b+87;
        unsigned cycle=(n/30)%18;
        bool pilot=n%30==0, large=pilot && cycle==0;
        unsigned span=airtime(sf,size);
        assert(ch==qk_channel(n,false) && cr==(large?7u:6u));
        if (pilot) {
            assert(sf==(cycle%9?7u:8u) && size==(large?108u:76u));
            span=large?112768:cycle%9?41536:73856;
        } else if (job.pattern>=PHY_SR) {
            unsigned j=n%30;
            if (j==1 || j%15==7 || j%15==12)
                assert(sf==8 && size==qk_size(n));
            else
                assert(sf==phy_sf(job.pattern,n) && size==phy_size(job.pattern,n));
        }
        int64_t due=10000000+(n/3)*INT64_C(1000000)+qk_offset(n);
        if (n) assert(deadline==due+span+15000);
        assert(wall<due);
        wall=due+span;
        *raw=(uint32_t)(wall*80);
        uint8_t head[]={'L','C',10,0,1,sf,ch,n,n>>8};
        memcpy(buf,head,sizeof head);
        memcpy(buf+9,&job.id,4);
        return true;
    }
    if (b>=5) {
        unsigned k=b-5;
        assert(k<4);
        unsigned n=turns[k];
        assert(ch==qk_channel(n,false) && sf==qk_sf(n) && cr==6 && size==104);
        int64_t tx=10000000+1000000*(n/3)+qk_offset(n);
        assert(wall<tx-15000 && tx+airtime(sf,size)<deadline);
        wall=tx+airtime(sf,size)+310;
        *raw=origin+(wall-10000000)*80;
        memcpy(buf,invites[k],size);
        if (fault==8 && !k) buf[14]^=1;
        return true;
    }
    assert(b<5 && ch==b && sf==(b?7:8) && cr==(b?6:7) && size==qk_size(30*b));
    if (b==fault) return false;
    int64_t at=b*INT64_C(10000000)+80000+(b?airtime(7,76):112768)+210+100;
    assert(10000000+at>wall && 10000000+at<deadline);
    wall=10000000+at;
    *raw=origin+at*80;
    if (fault==6 && b==4) *raw+=8000;
    memcpy(buf,pilots[b],size);
    if (fault==5 && b==3) buf[32]^=1;
    return true;
}

static void load_master(unsigned epoch,unsigned id) {
    char qka[208];
    nav.utc=epoch-5;
    master=true;
    snprintf(qka,sizeof qka,"QKA D%08x0002%08x%s%s%02x00000032000102030405060708090a0b0c0d0e0f",
             epoch,id,hex,hex,epoch);
    assert(field_load(qka,true,wall));
}

static void packet(uint8_t *buf,unsigned n,bool ack) {
    unsigned len=ack?RECEIPT:qk_size(n);
    uint8_t head[]={'L','C',10,0,1,slot_sf(n),job.channel[qk_channel(n,false)],n,n>>8};
    memset(buf,0,len);
    memcpy(buf,head,sizeof head);
    memcpy(buf+9,&job.id,4);
    if (!ack && n%30==0) {
        uint32_t report=210000;
        memcpy(buf+13,&report,4);
        if (n==90) { buf[25]=0xd1; buf[26]=1; }
    }
    if (!ack && diag_slot(n)) {
        diag_begin(n/30-1,true,true);
        memcpy(buf+13,diag_current,job.field_bytes);
    }
    field_seal(buf,len,n,ack);
}

static void reset_fixture(unsigned error) {
    master=false;
    pos=index_rx=fits=0;
    wall=5000000;
    fault=error;
    job=(plan){0};
    follow=(follower){0};
}

int main(void) {
    // Rejoining a still-running peer must work in both directions.
    site_cursor posn={0};
    unsigned gaps=0;
    assert(site_advance(&posn,1,4800,&gaps) && gaps==0); // AP returns mid-stream
    assert(!site_advance(&posn,1,4800,&gaps));
    assert(!site_advance(&posn,1,1,&gaps));              // no restart on an old packet
    assert(site_advance(&posn,1,4803,&gaps) && gaps==2);
    assert(site_advance(&posn,2,1,&gaps) && gaps==2);    // station restarts alone
    assert(!site_advance(&posn,2,1,&gaps));
    assert(site_advance(&posn,2,2,&gaps) && gaps==2);
    puts("PASS one-sided Wi-Fi restart, retained losses, duplicate suppression");
    for (int i=0;i<4;i++) {
        reset_fixture(7);
        snprintf(listen_line,sizeof listen_line,"WL%u\n",i/2);
        observe();
        assert(lora_enabled==(i>=2));
        if (!lora_enabled) {
            reset_fixture(7);
            snprintf(listen_line,sizeof listen_line,"QW1 2a0000003c02%s\n",hex);
            observe();
            assert(!index_rx && !replied);
        }
    }
    // Inject a fast crystal and verify that oscillator discipline, including
    // inversion to a future radio deadline, actually controls the clock.
    ota_clock fast={0};
    for (unsigned b=0;b<5;b++) {
        uint64_t t=(uint64_t)b*10000000+80000+(b?airtime(7,76):112768)+310;
        assert(learn(&fast,42,b,origin+t*80+t/1250,210000,airtime(7,76)));
    }
    assert(fast.rate_ppb>=-10005 && fast.rate_ppb<=-9995);
    uint64_t future,ns;
    assert(deadline16(&fast,UINT64_C(49500000000),&future));
    assert(projected(&fast,future,&ns) && ns>=UINT64_C(49499999936) && ns<=UINT64_C(49500000064));
    assert(!deadline16(&fast,UINT64_C(94000000000),&future));
    assert(!learn(&fast,42,4,0,0,0) && !deadline16(&fast,UINT64_C(49500000000),&future));
    // The last SF7 RxDone is 2 us late or early. Rate must change
    // with the opposite sign and the next deadline must use both terms.
    for (int sign=-1;sign<=1;sign+=2) {
        ota_clock shifted={0};
        for (unsigned b=0;b<5;b++) {
            uint64_t t=(uint64_t)b*10000000+80000+(b?41536:112768)+310;
            assert(learn(&shifted,42,b,origin+t*80+(b==4?sign*160:0),210000,41536));
        }
        assert(shifted.fit_ppb==0 && shifted.innovation_ns==sign*2000);
        assert(shifted.rate_ppb==-sign*100);
        uint64_t end=shifted.anchor.ns+UINT64_C(9000000000);
        assert(deadline16(&shifted,end,&future));
        assert((int64_t)(future-shifted.anchor.tick)-144000000==sign*14);
        assert(projected(&shifted,future,&ns) && ns>=end-64 && ns<=end+64);
    }
    ota_clock mixed={0};
    assert(!learn(&mixed,42,0,origin,0,73856));
    load_master(10,42);
    job.field_bytes=16;
    for (unsigned b=0;b<5;b++) packet(pilots[b],30*b,false);
    for (unsigned k=0;k<4;k++) packet(invites[k],turns[k],false);
    snprintf(listen_line,sizeof listen_line,"QR2 %s0500000000803e0000\n",hex);
    reset_fixture(8);
    observe();
    assert(fits==1 && replied==0);
    reset_fixture(7);
    observe();
    assert(fits==1 && replied==4);
    snprintf(listen_line,sizeof listen_line,"QL1 %s0500000000\n",hex);
    for (unsigned i=0;i<=7;i++) {
        reset_fixture(i);
        observe();
        assert(fits==(i==7) && !field.listen && field.used==0);
    }
    reset_fixture(7);
    listen_line[78]=0;
    assert(field_load(listen_line,false,wall));
    ota_clock c={0};
    assert(listen_once(&c) && c.fit.used==3 && c.innovation_ns==0);
    assert(c.raw80>UINT32_MAX);
    permission grant={RTT_RESPONDER,42,42,43000000,true,true,false,100000};
    appointment a;
    for (unsigned i=0;i<6;i++) {
        permission bad=grant;
        if (!i) bad.calibrated=false;
        if (i==1) bad.authorized=false;
        if (i==2) bad.source++;
        if (i==3) bad.expires_us=42000000;
        assert(!invite(&c,&bad,&job,i==4?127:126,i!=5,&a));
        assert(!invite(&c,&bad,&job,126,true,&a));
    }
    assert(invite(&c,&grant,&job,126,true,&a) && a.tx && a.ack && a.sf==5);
    assert(!invite(&c,&grant,&job,126,true,&a));
    uint8_t buf[108];
    packet(buf,126,true);
    master=true;
    assert(field_open(buf,16,126,true));
    double rtt;
    uint32_t t=UINT32_MAX-1500000;
    assert(rtt_us(t,t+8000,t+3208000,t+3216000,8e7,8e7,&rtt) && fabs(rtt-200)<1e-6);
    assert(!rtt_us(t,t+8000,t+3208000,t+3100000,8e7,8e7,&rtt));
    load_master(60,43);
    calendar cal;
    assert(!handoff(&cal,&c,&grant,&job,10,60));
    permission access={ACCESS_TOWER,42,43,100000000,true,true,false,100000};
    assert(!handoff(&cal,&c,&access,&job,10,60));
    access.rtt_reviewed=true;
    assert(handoff(&cal,&c,&access,&job,10,60));
    assert(!advance(&cal,&c,&access,&job,0,8,false,false,50080000,&a));
    assert(!cal.valid);
    assert(handoff(&cal,&c,&access,&job,10,60));
    unsigned count=0,tx=0;
    uint64_t previous=50000000;
    while (cal.valid) {
        unsigned n=cal.cursor/2;
        bool ack=cal.cursor%2;
        assert(advance(&cal,&c,&access,&job,n,slot_sf(n),ack,n!=93,previous,&a));
        assert(a.at_us>previous && a.target16==(origin+80*a.at_us+2)/5);
        previous=a.at_us;
        if (n==93 && ack) { assert(!a.tx); continue; }
        if (n) {
            master=a.tx;
            packet(buf,n,ack);
            master=!master;
            assert(field_open(buf,a.bytes,n,ack));
        }
        ++count;
        tx+=a.tx;
    }
    assert(count==120 && tx==62);
    // 3 acquisition and 60 busy beats. Includes large pilots at 18/36/54
    // and ordinary 108-byte data packets on the same hop calendar.
    passive=true;
    for (unsigned pattern=0;pattern<=PHY_LR;pattern++) {
        reset_fixture(7);
        snprintf(listen_line,sizeof listen_line,"QW1 2a0000003c%02x%s",pattern,hex);
        updates=0;
        if (pattern==3 || pattern==4)
            assert(!monitor(listen_line) && !index_rx);
        else
            assert(monitor(listen_line) && index_rx==3+60*30 && updates==663);
    }
    puts("PASS 6 calendars x 63 pilots, coding rate and deadline across 18-beat rollover");
    puts("PASS disciplined oscillator, 5 pilots, 7 rejected visits, tampered data, 4 replies, 121 appointments");
}

void w12_ui_monitor(unsigned beat,unsigned channel,unsigned sf,unsigned heard,
                    unsigned observed,uint32_t mask) {
    assert(beat<63 && observed>=1 && observed<=30 && heard==index_rx);
    assert(beat>=3 || observed==1);
    assert(mask==((1u<<observed)-1));
    assert(channel==beat%32 && sf==(beat%9?7u:8u));
    unsigned frame=observed==30?10:(observed-1)/3;
    assert(updates==(beat<3?beat:3+(beat-3)*11+frame));
    ++updates;
}
unsigned w12_ui_cell(void) { return 2; }
void identify(bool ready) { (void)ready; }
bool park(void) { return true; }
void w12_ui_show(const char *s,unsigned b,unsigned ch,unsigned sf,unsigned p,int r) {
    (void)s; (void)b; (void)ch; (void)sf; (void)p; (void)r;
}
bool reply(unsigned ch,unsigned sf,const uint8_t *data,uint32_t target,uint32_t *done) {
    (void)ch; (void)sf; (void)data; (void)target; (void)done;
    assert(replied<4);
    unsigned n=turns[replied++];
    assert(ch==qk_channel(n,true) && sf==qk_sf(n));
    uint32_t expected=origin+((n/3)*1000000+qk_offset(n)+airtime(sf,104)+100+30000)*80;
    assert(target==expected-16000);
    uint8_t tag[16];
    memcpy(tag,data,16);
    master=true;
    assert(field_open(tag,16,n,true));
    master=false;
    *done=expected+airtime(sf,16)*80;
    return true;
}

void site_observed(uint32_t id,unsigned n,uint32_t raw) {(void)id;(void)n;(void)raw;}
bool site_command(const char *line) { (void)line; return false; }
