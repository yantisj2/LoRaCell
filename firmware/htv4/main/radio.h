// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>
typedef struct {
    const char *fault;
    unsigned round,fifo,irq,worst_us,errors;
    int rssi_half,weakest,strongest;
    unsigned samples,initial_floor,settled_floor;
    unsigned timeouts,packets,crc,min_wait,max_wait;
} radio;
bool rx_open(radio *r);
bool rx_step(radio *r);
bool rx_close(radio *r);
// Board boundary, supplied by a mock transport for host fault injection.
bool board_radio_init(void);
bool board_radio_spi(const uint8_t *tx,uint8_t *rx,unsigned n);
bool board_radio_irq(void);
bool board_radio_off(void);
void board_wait(void);
int64_t board_now(void);
