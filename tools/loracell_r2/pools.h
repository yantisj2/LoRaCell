// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include "regional.h"
#include "dormant.h"

// Radio boards only. SD directory controllers have a separate service profile.
// Bits 4..11 refer to stable neighbor positions, never a sorted route index.
enum {
    LC_ACCESS = 1, LC_DORMANT_POOL = 2, LC_ROAM = 4, LC_BORDER = 8,
    LC_LINK0 = 16, LC_POOL_COUNT = 12, LC_POOL_ALL = (1 << LC_POOL_COUNT)-1
};

typedef struct {
    void *slot[LC_POOL_COUNT];
    unsigned enabled;
} lc_pools;

// Initialize to zero. Configuration changes require an exclusive scheduler pause.
// 'drained' certifies retired ownership, drained custody and no borrowed pointers.
// Charge all outstanding allocations outside these pools to the two pending values.
// The host starts with the R2 capacity, the target queries the actual free heaps.
size_t lc_pool_bytes(unsigned mask);
int lc_apply(lc_pools *p, unsigned wanted, unsigned drained,
             size_t pending_internal, size_t pending_external);
