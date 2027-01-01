// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    char line[192],other_tag[6],bad_tag[6];
    unsigned used,valid,bad,other,checksum,overflow,gga_utc;
    int64_t last_gga,last_rmc,advanced,edge;
    unsigned utc,quality,sats,edges,intervals;
    bool gga,rmc,active,timed;
} navigation;

typedef struct {
    char time[9],gnss[16],pps[16],cell[16];
    unsigned free_k,low_k,external_k,used;
    bool pulse,lock,guard,test,busy,attempted,ok;
    unsigned rounds,rf_rounds;
    const char *radio_fault,*core_fault;
} panel;

// Only two fixed, local commands. Long, malformed and partial lines are discarded.
typedef struct { char line[16]; unsigned n; int64_t last; bool drop; } console_line;
enum { USB_NONE, USB_INFO, USB_BENCH };
int console_byte(console_line *in, char ch, int64_t now);

void nmea_byte(navigation *n, char ch, int64_t us);
void pulse_edge(navigation *n, int64_t us);
void snapshot(const navigation *n, int64_t now, size_t internal, size_t minimum,
              size_t external, bool test, unsigned used, panel *out);
void render(const panel *s, unsigned page, uint8_t pixels[1024]);
