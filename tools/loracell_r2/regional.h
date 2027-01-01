// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include "controller.h"

// Optional regional simulation. The neighboring alarm report is 80 B
// on air. The host retains its object by token like other queue records.
enum { LC_COPY = 4 };
int lc_put_copy(lc_queue *q, const lc_record *item);
int lc_pack_limit(lc_queue *q, uint64_t now, uint64_t cutoff, int blocked,
                  unsigned limit, lc_batch *out);

// One phase byte per directed queue. Start with lc_init and phase zero.
// Use only the QoS pair on this queue. The caller supplies the verified
// service class after admission checks, never an untrusted packet marking.
// Protected originals preempt ordinary turns. Of the remaining contested
// turns, the third of each five prefers regional and the others prefer local.
// Eligible work borrows unused turns and parcel space. An 80-byte alarm
// copy follows originals and consumes ordinary capacity (at most eight).
enum {
    LC_LOCAL, LC_REGIONAL, LC_GATEWAY, LC_OUTSIDE, LC_PROTECTED = LC_FAST,
    LC_QOS_PERIOD = 5
};
int lc_qos_put(lc_queue *q, const lc_record *item, unsigned service);
// A blocked turn still returns expired indices. Invalid parameters return 0
// without mutation. Copy returned records before another insertion.
int lc_qos_pack(lc_queue *q, uint64_t now, uint64_t cutoff, int blocked,
                unsigned limit, uint8_t *phase, lc_batch *out);
