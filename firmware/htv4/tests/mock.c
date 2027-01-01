// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "radio.h"
#include "bench.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t fifo[256];
static int64_t now,deadline;
static bool open,rx_mode;
static int fault;
static unsigned step;

bool board_radio_init(void) { assert(!open); open=true; return true; }
bool board_radio_off(void) { open=false; rx_mode=false; deadline=0; return true; }
bool board_radio_irq(void) {return fault==4 || (fault!=2 && deadline && now>=deadline);}
void board_wait(void) { now+=1000; }
int64_t board_now(void) { return now; }
bool board_radio_spi(const uint8_t *tx,uint8_t *rx,unsigned n) {
    assert(open && n>1 && n<=64);
    now+=100;
    memset(rx,0,n);
    switch (tx[0]) {
        case 0x80: rx_mode=false; break;
        case 0x82:
            assert(n==4 && tx[1]==0 && tx[2]==8 && !tx[3]);
            deadline=now+(fault==9?5000:fault==11?150000:fault==12?530000:32000);
            rx_mode=true; break;
        case 0x11: assert(n==3); rx[2]=fault==8?0:1; break;
        case 0x8b: assert(n==5 && tx[1]==5+(step/8)%6 && tx[2]==6 && tx[3]==2 && !tx[4]); break;
        case 0x0e: assert(tx[1]+n-2<=256); memcpy(fifo+tx[1],tx+2,n-2); break;
        case 0x1e: assert(tx[1]+n-3<=256); memcpy(rx+3,fifo+tx[1],n-3); if (fault==1) rx[3]^=1; break;
        case 0xc0: rx[1]=fault==5?255:rx_mode?0x54:0x24; break;
        case 0x12:
            rx[2]=(fault==6 || fault==12 || fault==13)?0:2;
            rx[3]=fault==10 || fault==12?2:fault==13?0x42:0;
            break;
        case 0x02: deadline=0; break;
        case 0x17: rx[3]=fault==3; break;
        case 0x15: rx[2]=deadline-now>30000?255:202; break;
        case 0x86: {
            unsigned freq=(903+3*(step%8))<<20;
            assert(n==5 && tx[1]==(freq>>24) && tx[2]==((freq>>16)&255) &&
                tx[3]==((freq>>8)&255) && tx[4]==(freq&255));
            break;
        }
        case 0x07: case 0x08: case 0x89: case 0x8a: case 0x8c:
        case 0x8f: case 0x96: case 0x97: case 0x98: case 0x9d: break;
        default: assert(0);
    }
    return fault!=7;
}

int main(void) {
    lc_pools p={0};
    assert(field_check(&p));
    radio r;
    bench b;
    for (int cycle=0;cycle<4;++cycle) {
        assert(bench_open(&b,&p));
        assert(rx_open(&r));
        for (step=0;step<ROUNDS;++step) {
            assert(rx_step(&r));
            if (!bench_round(&b,&p)) { fprintf(stderr,"Round %u failed %s\n",step,b.fault); return 1; }
        }
        assert(rx_close(&r) && bench_close(&b,&p));
        assert(!open && r.fifo==256*ROUNDS && r.irq==ROUNDS && r.timeouts==ROUNDS);
        assert(r.initial_floor==ROUNDS && r.samples==ROUNDS && !r.settled_floor && r.weakest==-202 && r.strongest==-202);
        assert(b.first==2048*ROUNDS && b.repeats==6848*ROUNDS && b.packed==192*8*ROUNDS);
        assert(p.enabled==(LC_ACCESS|LC_DORMANT_POOL) && !((lc_map *)p.slot[1])->used);
    }
    const char *errors[]={"","FIFO","NO DIO1","CHIP ERROR","DIO HIGH","STATUS","IRQ","SPI BUSY",
                          "NOT LORA","RX TIMER","IRQ","RX TIMER"};
    step=0;
    for (fault=1;fault<=11;++fault) {
        assert(!(rx_open(&r) && rx_step(&r)));
        assert(r.fault && !strcmp(r.fault,errors[fault]));
        assert(rx_close(&r) && !open);
    }
    for (fault=12;fault<=13;++fault) {
        assert(rx_open(&r) && rx_step(&r) && rx_close(&r));
        assert(!r.timeouts && r.packets==(fault==12) && r.crc==(fault==13));
    }
    assert(lc_apply(&p,0,LC_POOL_ALL,0,0));
    puts("PASS four complete synthetic pressure runs, 11 injected radio errors, long packet and CRC event");
    return 0;
}
