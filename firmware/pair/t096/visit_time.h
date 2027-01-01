// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
#ifndef LC_VISIT_TIME_H
#define LC_VISIT_TIME_H
#include <stdbool.h>
#include <stdint.h>

// Single owner, boot-local. RMC time is an estimate for visit expiry only.
// The checksum detects corruption, not spoofing or replay.
static struct {
    int64_t at;
    uint32_t second, fraction_us;
    unsigned streak;
} visit_clock;

static struct {
    char type[5], time[13], date[6];
    unsigned length, field, pos, sum, checksum, digits;
    bool active, rmc, bad, trailer;
} visit_rmc;

static unsigned visit_pair(const char *p) {
    return (unsigned)(p[0]-'0')*10u + (unsigned)(p[1]-'0');
}

static void visit_sample(int64_t now_us) {
    static const unsigned days[] = {31,28,31,30,31,30,31,31,30,31,30,31};
    const char *t=visit_rmc.time, *d=visit_rmc.date;
    unsigned h=visit_pair(t), m=visit_pair(t+2), s=visit_pair(t+4);
    unsigned day=visit_pair(d), month=visit_pair(d+2), year=visit_pair(d+4);
    // Interpret yy as 2000..2099. Reject leap seconds and reacquire.
    bool leap=year%4==0;
    if (visit_rmc.bad || visit_rmc.field<9 || visit_rmc.digits!=2 ||
        visit_rmc.sum!=visit_rmc.checksum || now_us<0 ||
        h>=24 || m>=60 || s>=60 || month<1 || month>12 ||
        day<1 || day>days[month-1]+(month==2 && leap)) {
        visit_clock.streak=0;
        return;
    }
    unsigned elapsed=365*year+(year+3)/4+day-1;
    for (unsigned i=1;i<month;i++) elapsed+=days[i-1]+(i==2 && leap);
    uint32_t second=946684800u+elapsed*86400u+h*3600u+m*60u+s;
    uint32_t fraction=0;
    for (unsigned i=7;i<13;i++) fraction=fraction*10u+(t[i]?t[i]-'0':0);
    int64_t delta=now_us-visit_clock.at;
    // A duplicate cannot refresh the age or add a qualifying sample.
    if (visit_clock.streak && second==visit_clock.second && delta>=0) return;
    if (second!=visit_clock.second+1 || delta<750000 || delta>1250000)
        visit_clock.streak=0;
    if (visit_clock.streak<3) visit_clock.streak++;
    visit_clock.at=now_us;
    visit_clock.second=second;
    visit_clock.fraction_us=fraction;
}

static void visit_field_end(void) {
    unsigned n=visit_rmc.pos;
    switch (visit_rmc.field) {
    case 0: {
        const char *p=visit_rmc.type;
        visit_rmc.rmc=n==5 && p[0]=='G' && p[1]>='A' && p[1]<='Z' &&
                      p[2]=='R' && p[3]=='M' && p[4]=='C';
        break;
    }
    case 1: visit_rmc.bad |= n!=6 && (n<8 || n>13); break;
    case 2: visit_rmc.bad |= n!=1; break;
    case 9: visit_rmc.bad |= n!=6; break;
    case 12: visit_rmc.bad |= n!=1; break;
    }
    visit_rmc.pos=0;
}

static void visit_time_byte(char ch, int64_t now_us) {
    if (ch=='$') {
        if (visit_rmc.active && visit_rmc.rmc) visit_clock.streak=0;
        visit_rmc.active=true;
        visit_rmc.rmc=visit_rmc.bad=visit_rmc.trailer=false;
        visit_rmc.length=visit_rmc.field=visit_rmc.pos=0;
        visit_rmc.sum=visit_rmc.checksum=visit_rmc.digits=0;
        for (unsigned i=0;i<sizeof visit_rmc.time;i++) visit_rmc.time[i]=0;
        return;
    }
    if (!visit_rmc.active) return;
    if (ch=='\r' || ch=='\n') {
        if (visit_rmc.rmc) visit_sample(now_us);
        visit_rmc.active=false;
        return;
    }
    if (++visit_rmc.length>100 || ch<' ' || ch>'~') {
        if (visit_rmc.rmc) visit_clock.streak=0;
        visit_rmc.active=false;
        return;
    }
    if (visit_rmc.trailer) {
        unsigned digit;
        if (ch>='0' && ch<='9') digit=ch-'0';
        else if (ch>='A' && ch<='F') digit=ch-'A'+10;
        else if (ch>='a' && ch<='f') digit=ch-'a'+10;
        else { visit_rmc.bad=true; return; }
        visit_rmc.checksum=visit_rmc.checksum*16u+digit;
        visit_rmc.digits++;
        return;
    }
    if (ch!='*') visit_rmc.sum^=(unsigned)ch;
    if (ch==',' || ch=='*') {
        visit_field_end();
        if (ch=='*') visit_rmc.trailer=true;
        else visit_rmc.field++;
        return;
    }
    unsigned i=visit_rmc.pos++;
    bool decimal=ch>='0' && ch<='9';
    switch (visit_rmc.field) {
    case 0: if (i<5) visit_rmc.type[i]=ch; break;
    case 1:
        visit_rmc.bad |= i==6 ? ch!='.' : !decimal;
        if (i<13) visit_rmc.time[i]=ch;
        break;
    case 2: visit_rmc.bad |= ch!='A'; break;
    case 9:
        visit_rmc.bad |= !decimal;
        if (i<6) visit_rmc.date[i]=ch;
        break;
    case 12: // Exclude invalid, estimated, manual and simulated modes.
        visit_rmc.bad |= ch!='A' && ch!='D' && ch!='F' && ch!='R' && ch!='P';
        break;
    }
}

static bool visit_time_now(int64_t now_us, uint32_t *unix_seconds) {
    if (!unix_seconds || visit_clock.streak<3 || now_us<visit_clock.at) return false;
    int64_t age=now_us-visit_clock.at;
    if (age>=1500000) return false;
    *unix_seconds=visit_clock.second+((uint32_t)age+visit_clock.fraction_us)/1000000u;
    return true;
}
#endif
