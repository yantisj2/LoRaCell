// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// SX1262 diagnostics. Only bounded RX is permitted, never a transmit command.
#include "radio.h"
#include <string.h>

static bool stop(radio *r,const char *why) {
    if (!r->fault) r->fault=why;
    return false;
}

static bool send(radio *r,const uint8_t *tx,uint8_t *rx,unsigned n) {
    switch(tx[0]) {
        case 0x02: case 0x07: case 0x08: case 0x0e: case 0x11: case 0x12: case 0x15:
        case 0x17: case 0x1e: case 0x80: case 0x86: case 0x89: case 0x8a:
        case 0x8b: case 0x8c: case 0x8f: case 0x96: case 0x97: case 0x98:
        case 0x9d: case 0xc0: break;
        case 0x82:
            if (n==4 && tx[1]==0 && tx[2]==8 && tx[3]==0) break;
            return stop(r,"RX TIME");
        default: return stop(r,"OPCODE");
    }
    int64_t start=board_now();
    if (n>64 || !board_radio_spi(tx,rx,n)) return stop(r,"SPI BUSY");
    unsigned elapsed=(unsigned)(board_now()-start);
    if (elapsed>r->worst_us) r->worst_us=elapsed;
    return true;
}

#define CMD(...) do { const uint8_t request[]={__VA_ARGS__}; \
    if (!send(r,request,rx,sizeof request)) return false; } while (0)

static bool status(radio *r,unsigned want) {
    uint8_t rx[2];
    CMD(0xc0,0);
    unsigned command=(rx[1]>>1)&7;
    return (((rx[1]>>4)&7)==want && !(command>=3 && command<=5)) || stop(r,"STATUS");
}

static bool errors(radio *r) {
    uint8_t rx[4];
    CMD(0x17,0,0,0);
    r->errors=(rx[2]<<8)|rx[3];
    return !r->errors || stop(r,"CHIP ERROR");
}

bool rx_open(radio *r) {
    *r=(radio){0};
    if (!board_radio_init()) return stop(r,"PINS");
    uint8_t rx[12];
    CMD(0x80,0);
    if (!status(r,2)) return false;
    CMD(0x97,2,0,1,64); // TCXO 1.8 V, 5 ms
    CMD(0x07,0,0);      // Discard power-on flags before full recalibration
    CMD(0x89,0x7f);
    CMD(0x98,0xe1,0xe9);
    CMD(0x96,1);
    CMD(0x8a,1);
    CMD(0x11,0,0);
    if (rx[2]!=1) return stop(r,"NOT LORA");
    r->min_wait=~0u;
    CMD(0x9d,1);
    CMD(0x8f,0,0);
    CMD(0x8c,0,12,0,216,1,0);
    CMD(0x08,2,0x42,2,0x42,0,0,0,0); // timeout, RX complete, CRC error
    return status(r,2) && errors(r);
}

bool rx_step(radio *r) {
    if (r->fault || r->round>=64) return stop(r,"ROUND");
    uint8_t rx[64],tx[64];
    for (unsigned pos=0;pos<256;pos+=60) {
        unsigned n=256-pos<60?256-pos:60;
        tx[0]=0x0e;
        tx[1]=pos;
        for (unsigned j=0;j<n;++j) tx[j+2]=(uint8_t)((j+pos)*73+r->round*31);
        if (!send(r,tx,rx,n+2)) return false;
    }
    for (unsigned pos=0;pos<256;pos+=60) {
        unsigned n=256-pos<60?256-pos:60;
        memset(tx,0,sizeof tx);
        tx[0]=0x1e;
        tx[1]=pos;
        if (!send(r,tx,rx,n+3)) return false;
        for (unsigned j=0;j<n;++j)
            if (rx[j+3]!=(uint8_t)((j+pos)*73+r->round*31)) return stop(r,"FIFO");
        r->fifo+=n;
    }
    unsigned mhz=903+3*(r->round%8);
    uint32_t word=mhz<<20; // 2^25 / 32 MHz
    CMD(0x86,word>>24,word>>16,word>>8,word);
    CMD(0x8b,5+(r->round/8)%6,6,2,0); // SF5..10, 500 kHz, CR 4/6
    CMD(0x02,255,255);
    if (board_radio_irq()) return stop(r,"DIO HIGH");
    int64_t start=board_now();
    CMD(0x82,0,8,0); // 2,048 ticks at 64 kHz
    if (!status(r,5)) return false;
    CMD(0x15,0,0);
    r->initial_floor+=rx[2]==255;
    // A sample immediately after SetRx can still be at the register floor.
    // Wait with the scheduler running. Never sample outside an active window.
    int64_t ready=board_now();
    while (!board_radio_irq() && board_now()-ready<6000) board_wait();
    if (!board_radio_irq()) {
        CMD(0x15,0,0);
        if (!board_radio_irq()) {
            r->rssi_half=-(int)rx[2];
            if (!r->samples || r->rssi_half<r->weakest) r->weakest=r->rssi_half;
            if (!r->samples || r->rssi_half>r->strongest) r->strongest=r->rssi_half;
            ++r->samples;
            r->settled_floor+=rx[2]==255;
        }
    }
    // After a valid header, the SX1262 can extend RX beyond its timeout.
    // Allow a full SF10 packet, and still bound the host's wait for DIO1.
    while (!board_radio_irq() && board_now()-start<900000) board_wait();
    unsigned wait=(unsigned)(board_now()-start);
    if (!board_radio_irq() || wait>=900000) return stop(r,"NO DIO1");
    CMD(0x12,0,0,0);
    unsigned flags=(rx[2]<<8)|rx[3];
    if (flags==0x200) {
        // Broad tolerance for the polled pin and FreeRTOS tick. No timing claim.
        if (wait<24000 || wait>120000) return stop(r,"RX TIMER");
        ++r->timeouts;
        if (wait<r->min_wait) r->min_wait=wait;
        if (wait>r->max_wait) r->max_wait=wait;
    } else if (flags==2) ++r->packets;
    else if (flags==0x42 || flags==0x40) ++r->crc;
    else return stop(r,"IRQ");
    CMD(0x80,0);
    CMD(0x02,255,255);
    if (board_radio_irq()) return stop(r,"DIO CLEAR");
    if (!status(r,2) || !errors(r)) return false;
    ++r->irq;
    ++r->round;
    return true;
}

bool rx_close(radio *r) {
    return board_radio_off() || stop(r,"POWER OFF");
}
