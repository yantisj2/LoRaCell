// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>
enum { DARK, STEEL, EDGE, LABEL, IVORY, HONEY, AMBER, MINT, RED, ICE, WAKE, LIT };
enum { WAIT, LISTEN, TRAINING, LOCK, COAST, MUTED, COMPLETE, STOPPED, UTC_WAIT };
typedef struct {
    unsigned state,beat,beats,pattern,step;
    unsigned good,down,returned,sent;
    int rssi,snr;
    unsigned sf,center;
    uint8_t lamp[30];
    bool listening;
} field_panel;
void lamps_paint(const field_panel *s,const char *id,uint8_t pixels[6400]);
extern const uint16_t lamp_palette[12];
void lamps_start(const char *id);
void lamps_show(const field_panel *s);
