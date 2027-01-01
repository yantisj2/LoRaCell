// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Exercise production command parser and both turns against a virtual SX1262.
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pair.c"

static uint32_t t=1000000;
static unsigned count_tx, count_rx, epoch, fail, started;
static uint8_t expected[64];
static bool reply;
uint32_t fine_pps(void) {return epoch;}
uint32_t fine_local(void) {return t*16u;}
uint32_t fine_radio(void) {return 0;}
uint32_t tick(void) {return t+=5;}
uint32_t edge(void) {return 1000000;}
void pair_idle(void) {t+=1000;}
bool dio(void) {return started && t>=started;}
int input(void) {return -1;}
void display(const panel *s,bool busy) {}
void service(void) {}
void radio_off(void) {}
bool physical_init(void) {return true;}
bool select_radio(bool tx) {return true;}
void restore(void) {}
void emit(const char *s) {assert(s[0]=='E');}

bool transfer(const uint8_t *d,uint8_t *rx,unsigned n,uint32_t target,sample *sample) {
    memset(rx,0,n);
    switch (d[0]) {
        case 0x11: rx[2]=1; break;
        case 0x02: started=0; break;
        case 0x8b: assert(d[1]>=5 && d[1]<=10 && d[2]==6 && d[3]==2 && !d[4]);break;
        case 0x8c: reply=d[4]==RECEIPT;break;
        case 0x0e: memcpy(expected,d+2,n-2);break;
        case 0x82: case 0x83:
            assert(target>t && n==4 && d[2]==0x32);
            t=target;
            if (d[0]==0x83) count_tx++; else count_rx++;
            started=target+2000;
            epoch=d[0];
            break;
        case 0x12: rx[3]=epoch==0x83?1:fail==1?0x42:2;break;
        case 0x13: rx[2]=reply?RECEIPT:DATA;break;
        case 0x1e: memcpy(rx+3,expected,n-3); if (fail==2) rx[7]^=1;break;
    }
    return true;
}

int main(void) {
    char cmd[]="QK1 U0000000a00c0cafeabcd000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";
    assert(decode(&job,cmd,2) && job.count==192);
    assert(!decode(&job,cmd,9));
    assert(!decode(&job,cmd,86384));
    cmd[88]='e'; assert(!decode(&job,cmd,2));
    cmd[88]='f'; cmd[13]='f'; assert(!decode(&job,cmd,2));
    assert(init_radio());
    last_edge=1000000;
    for (unsigned n=0;n<192;n++) {
        t=1000000; master=false; period=16000000; slot=n;
        assert(exchange(last_edge,10+n/2));
        assert(expected[3]==0 && expected[5]==5+(n%32+n/32)%6);
        assert(expected[6]==n%32);
        t=1000000;master=true;period=80000000;slot=n;
        assert(exchange(last_edge,10+n/2));
        assert(expected[3]==1 && expected[6]==(n+16)%32);
    }
    assert(count_tx==384 && count_rx==384);
    for (fail=1;fail<=2;fail++) {
        t=1000000;slot=1;
        assert(exchange(last_edge,10));
        assert(count_tx==384);
    }
    for (unsigned sf=5;sf<=10;sf++) printf("%u %u %u\n",sf,airtime(sf,DATA),airtime(sf,RECEIPT));
}
