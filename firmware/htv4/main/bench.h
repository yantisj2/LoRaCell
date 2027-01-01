// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include "pools.h"
enum { ROUNDS=64 };
typedef struct {
    unsigned rounds,first,repeats,packed;
    const char *fault;
} bench;
int field_check(lc_pools *p);
int bench_open(bench *b,lc_pools *p);
int bench_round(bench *b,lc_pools *p);
int bench_close(bench *b,lc_pools *p);
