// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "status.h"
#include "pools.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int field_check(lc_pools *p);

static void feed(navigation *n, const char *s, int64_t time) {
    unsigned sum=0;
    nmea_byte(n,'$',time);
    for (const char *p=s;*p;++p) { sum^=(unsigned char)*p; nmea_byte(n,*p,time); }
    char suffix[8];
    snprintf(suffix,sizeof suffix,"*%02X\r\n",sum);
    for (char *p=suffix;*p;++p) nmea_byte(n,*p,time);
}

static void emit(const panel *s, unsigned page) {
    uint8_t p[1024];
    render(s,page,p);
    assert(fwrite(p,1,sizeof p,stdout)==sizeof p);
}

static int type(console_line *line, const char *text, int64_t now) {
    int last=0;
    while (*text) last=console_byte(line,*text++,now);
    return last;
}

int main(void) {
    console_line line={0};
    assert(type(&line,"LC INFO\n",1)==USB_INFO);
    assert(type(&line,"LC BENCH RX\n",2)==USB_BENCH);
    assert(type(&line,"LC BENCH TX\n",3)==USB_NONE);
    assert(type(&line,"LC BENCH RX extra\n",4)==USB_NONE);
    assert(type(&line,"LC BENCH",5)==USB_NONE);
    assert(type(&line," RX\n",3000000)==USB_NONE);
    assert(type(&line,"01234567890123456789LC BENCH RX\n",3000001)==USB_NONE);
    assert(type(&line,"LC BENCH RX\r",3000002)==USB_BENCH);
    assert(type(&line,"\n",3000003)==USB_NONE);
    lc_pools p={0};
    assert(field_check(&p) && p.enabled==(LC_ACCESS|LC_DORMANT_POOL));
    assert(lc_apply(&p,0,p.enabled,0,0));
    panel s;
    navigation n={0};
    snapshot(&n,0,157696,141312,1300480,true,0,&s);
    assert(!s.lock && !strcmp(s.gnss,"NO DATA"));
    emit(&s,0);
    feed(&n,"GPGGA,173201.00,,,,,0,03,6.2,,,,,,",1000000);
    snapshot(&n,1000000,157696,141312,1300480,true,0,&s);
    assert(!s.lock && !strcmp(s.gnss,"SEEK 03 SAT"));
    emit(&s,0);
    for (unsigned i=1;i<=4;++i) pulse_edge(&n,i*1000000);
    feed(&n,"GNGGA,173204.00,3500.0,N,08200.0,W,1,12,1.2,400,M,,,",4070000);
    feed(&n,"GNRMC,173204.00,A,3500.0,N,08200.0,W,0,0,311226,,,A",4080000);
    snapshot(&n,4100000,157696,141312,1300480,true,0,&s);
    assert(s.lock && s.pulse && !strcmp(s.time,"17:32:04") && !strcmp(s.cell,"UNASSIGNED"));
    emit(&s,0);
    emit(&s,1);
    emit(&s,2);
    s.attempted=true;
    s.busy=true;
    s.rounds=s.rf_rounds=31;
    emit(&s,2);
    s.busy=false;
    s.ok=true;
    s.rounds=s.rf_rounds=64;
    emit(&s,2);
    s.ok=false;
    s.radio_fault="NO DIO1";
    s.rf_rounds=0;
    emit(&s,2);
    snapshot(&n,5690000,157696,141312,1300480,true,0,&s);
    assert(!s.lock && !strcmp(s.pps,"LOST") && !strcmp(s.cell,"WAIT PPS"));
    emit(&s,0);
    snapshot(&n,5700000,96*1024-1,94000,1300480,true,0,&s);
    assert(!strcmp(s.cell,"LOW MEMORY"));
    emit(&s,0);
    snapshot(&n,5750000,120*1024,94000,LC_EXTERNAL_FLOOR,true,0,&s);
    assert(!strcmp(s.cell,"LOW MEMORY"));
    snapshot(&n,5800000,96*1024,96*1024,LC_EXTERNAL_FLOOR,false,0,&s);
    assert(!strcmp(s.cell,"CHECK FAILED"));
    feed(&n,"GNRMC,173204.00,A,,,,,,,,,",7000000);
    snapshot(&n,7000000,157696,141312,1300480,true,0,&s);
    assert(!s.lock && !strcmp(s.time,"--:--:--") && !strcmp(s.gnss,"STALE"));
    pulse_edge(&n,7040000);
    pulse_edge(&n,7050000);
    assert(!n.intervals);
    feed(&n,"GPRMC,206300.00,A,",7080000);
    feed(&n,"GPGGA,,",7100000);
    const char *bad="$GPRMC,173204,A,*00\r\n";
    for (;*bad;++bad) nmea_byte(&n,*bad,7200000);
    nmea_byte(&n,'$',7300000);
    for (int i=0;i<200;++i) nmea_byte(&n,'X',7300000);
    assert(n.bad==4);
    feed(&n,"PQTEST,1234",7500000);
    assert(n.bad==4 && n.other==1 && n.overflow==1 && n.checksum==1);
    feed(&n,"BDGSV,1,1,00",7600000);
    assert(n.bad==4 && n.other==2 && !strcmp(n.other_tag,"BDGSV"));
    navigation roll={0};
    for (unsigned i=1;i<=4;++i) pulse_edge(&roll,i*1000000);
    feed(&roll,"GNGGA,235959.0,,,,,1,05,",4000000);
    feed(&roll,"GNRMC,000000.0,A,",4000000);
    snapshot(&roll,4050000,150000,140000,1500000,true,0,&s);
    assert(s.lock && !strcmp(s.time,"00:00:00"));
    feed(&roll,"GNGGA,000003.0,,,,,1,05,",4500000);
    snapshot(&roll,4600000,150000,140000,1500000,true,0,&s);
    assert(!s.lock);
    return 0;
}
