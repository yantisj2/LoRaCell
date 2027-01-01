// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "visit_time.h"
#include <assert.h>

static void feed(int64_t us, const char *s, bool corrupt) {
    const char hex[]="0123456789ABCDEF";
    unsigned sum=corrupt;
    visit_time_byte('$',us);
    while (*s) {
        sum^=(unsigned)*s;
        visit_time_byte(*s++,us);
    }
    visit_time_byte('*',us);
    visit_time_byte(hex[sum>>4],us);
    visit_time_byte(hex[sum&15],us);
    visit_time_byte('\r',us);
    visit_time_byte('\n',us);
}

#define FIX(t,d) "GNRMC," t ",A,4807.038,N,01131.000,E,0,0," d ",,,A"
static void qualify(void) {
    uint32_t sec;
    feed(0,FIX("235958","311226"),false);
    assert(!visit_time_now(0,&sec));
    feed(1000000,FIX("235959","311226"),false);
    feed(1100000,"GNGGA,0",false);
    feed(1200000,FIX("235959","311226"),false);
    assert(!visit_time_now(1200000,&sec));
    feed(2000000,"GPRMC,000000.250,A,4807.038,N,01131.000,E,0,0,010127,,",false);
    assert(visit_time_now(2000000,&sec) && sec==1798761600u);
    assert(visit_time_now(2750000,&sec) && sec==1798761601u);
}

int main(void) {
    uint32_t sec=0;
    assert(!visit_time_now(0,&sec));
    qualify();
    assert(!visit_time_now(1999999,&sec));
    feed(3000000,FIX("000000","010127"),false);
    assert(!visit_time_now(3500000,&sec));
    const char *invalid[]={
        FIX("000001","010127"), // damaged checksum
        FIX("000001","290227"), FIX("000001","310427"),
        FIX("000001","000127"), FIX("000001","011327"),
        FIX("000001","01012x"), FIX("000001","01012"),
        FIX("235960","010127"), FIX("240000","010127"),
        FIX("006000","010127"), FIX("000001.","010127"),
        FIX("000001.0x","010127"), FIX("000001",""),
        "GNRMC,000001,V,,,,,,,010127,,,A",
        "GNRMC,000001,A,,,,,,,010127,,,N",
        "GNRMC,000001,A,,,,,,,010127,,,S",
        FIX("000002","010127"), FIX("235959","311226")
    };
    for (unsigned i=0;i<sizeof invalid/sizeof *invalid;i++) {
        qualify();
        feed(3000000,invalid[i],i==0);
        assert(!visit_time_now(3000000,&sec));
    }
    qualify();
    feed(3400000,FIX("000001","010127"),false);
    assert(!visit_time_now(3400000,&sec));
    feed(3400000,FIX("000002","010127"),false);
    feed(3400000,FIX("000003","010127"),false);
    assert(!visit_time_now(3400000,&sec));
    feed(5000000,FIX("235958","280228"),false);
    feed(6000000,FIX("235959","280228"),false);
    feed(7000000,FIX("000000","290228"),false);
    assert(visit_time_now(7000000,&sec) && sec==1835395200u);
    feed(8000000,FIX("235958","290228"),false);
    assert(!visit_time_now(8000000,&sec));
    feed(9000000,FIX("235959","290228"),false);
    feed(10000000,FIX("000000","010328"),false);
    assert(visit_time_now(10000000,&sec) && sec==1835481600u);
    return 0;
}
