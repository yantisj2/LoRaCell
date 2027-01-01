// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <limits.h>
#include <stdint.h>
#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    char state[10];
    unsigned beat, channel, sf, pairs;
    int residual_ns;
    unsigned cell,heard;
    uint32_t mask;
    unsigned observed; // Completed turns in this beat, including the pilot.
    bool monitor;
} w12_face;

// Use UINT_MAX for absent counts and INT_MAX for an unknown residual.
// The caller never waits for I2C. The newest frame supersedes queued work.
void w12_ui_start(void);
void w12_ui_monitor(unsigned beat,unsigned channel,unsigned sf,unsigned heard,
                    unsigned observed,uint32_t mask);
unsigned w12_ui_cell(void);
void w12_ui_show(const char *state, unsigned beat, unsigned channel,
                 unsigned sf, unsigned pairs, int residual_ns);
void w12_render(const w12_face *face, uint8_t pages[1024]);

#ifdef __cplusplus
}
#endif
