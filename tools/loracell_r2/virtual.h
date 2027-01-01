// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Local participant handles only. No RF, credentials or authority to admit.
#pragma once
#include <stdint.h>

enum { VC_LIMIT=2048, VC_ACTIVE=0, VC_PENDING=1 };
typedef struct {
    uint16_t session, revision, sequence;
    uint8_t serving, wanted;
} vc_seat;

typedef struct {
    vc_seat *seats;
    uint32_t *bits;
    uint16_t n, words, cursor[2];
} vc_pool;

// Storage belongs to the caller. Seats and sites are 1-based. Zero leaves.
uint32_t vc_bytes(unsigned n);
int vc_init(vc_pool *pool, unsigned n, void *storage, unsigned bytes);
int vc_set(vc_pool *pool, unsigned first, unsigned count, unsigned target);
unsigned vc_next(vc_pool *pool, unsigned lane);
// Restrict a lane to clients with real work. mask has pool->words entries.
unsigned vc_next_ready(vc_pool *pool, unsigned lane, const uint32_t *mask);
int vc_accept(vc_pool *pool, unsigned id, unsigned revision);
uint32_t vc_send(vc_pool *pool, unsigned id);
