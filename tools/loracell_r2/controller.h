// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Offline controller. Times are absolute microseconds. One owner per queue.
#pragma once
#include <stdint.h>

enum {
    LC_SLOTS = 192, LC_RESERVED = 8, LC_FAST = 4, LC_SENSOR = 3, LC_KINDS = 4,
    LC_NONE = 255, LC_PARCEL = 216, LC_ENVELOPE = 24, LC_BATCH = 8,
    LC_WIFI_BOOKINGS = 32, LC_RX = 6, LC_TX = 4
};

// Keep references out of stored objects. The opaque correlation token lets
// the host simulator attach an application object without an embedded pointer.
typedef struct {
    uint64_t ready, expires;
    uint32_t token, source, target, session, serial, group;
    uint8_t kind, next, flags, hops;
    uint8_t sealed[48];
} lc_record;

typedef struct {
    lc_record records[LC_SLOTS];
    uint8_t head[5], tail[5], count[5], free_slot, used, peak;
} lc_queue;

typedef struct {
    uint8_t taken[LC_BATCH], expired[LC_SLOTS];
    uint8_t n, discarded, bytes;
} lc_batch;

typedef struct {
    uint64_t starts[LC_WIFI_BOOKINGS];
    uint32_t tx_span, rx_span, duration;
    uint8_t n, tx_limit, rx_limit, tx_peak, rx_peak;
    uint32_t waits, blocked, overflow;
} lc_wifi;

uint32_t lc_queue_bytes(void);
uint32_t lc_wifi_bytes(void);
void lc_init(lc_queue *q);
int lc_put(lc_queue *q, const lc_record *item, int urgent);
int lc_take(lc_queue *q, unsigned lane);
void lc_pack(lc_queue *q, uint64_t now, uint64_t cutoff, int blocked, lc_batch *out);
int lc_wifi_init(lc_wifi *w, uint32_t duration, uint32_t tail, unsigned tx, unsigned rx);
uint64_t lc_reserve(lc_wifi *w, uint64_t floor, uint64_t at, uint64_t deadline);
