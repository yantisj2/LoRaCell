// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "status.h"

typedef struct {
    unsigned start, count, id;
    uint8_t channel[32];
    bool down, tight, carrier, follow, watch;
    uint8_t client_step; // authenticated visit, index within the compiled drive table
    uint8_t pattern; // 0 original, 1 swap 7/9, 2 alternate, 3 five, 4 five with 3/18 exchanged, 5..7 see phy.h
    bool last_visit;
    unsigned field_bytes; // 0 local, 16 summary, 50 extended
    unsigned client_mode; // Local USB policy. No change to QK5 radio frames.
} plan;
typedef struct {
    uint32_t first_tick, done_tick, target_tick, fired;
    int open, close, done, rssi2, snr4, irq;
    bool ok;
} sample;
enum { LONGEST=108, DATA=40, RECEIPT=16, MAX_PACKETS=384 };
unsigned airtime(unsigned sf, unsigned len);
bool decode(plan *p, const char *line, unsigned now);
void run_pair(bool tower);

uint32_t tick(void); // modulo 2^32, microseconds
uint32_t edge(void);
// Both channels share one free-running counter. Units are target-specific.
uint32_t fine_pps(void);
uint32_t fine_radio(void);
uint32_t fine_local(void);
bool physical_init(void);
bool select_radio(bool tx);
void radio_off(void);
bool transfer(const uint8_t *data, uint8_t *rx, unsigned size, uint32_t target, sample *stamp);
bool dio(void);
void emit(const char *line);
void service(void);
int input(void);
void pair_idle(void);
void restore(void);
void display(const panel *state, bool active);
#ifdef ESP_PLATFORM
void display_watch(const panel *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned);
void display_result(unsigned id);
#endif
void gnss(char ch);
