// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif
int64_t micros_now(void);
bool receive(unsigned channel,unsigned sf,unsigned cr,uint8_t *data,
             unsigned len,int64_t deadline,uint32_t *capture);
bool reply(unsigned ch,unsigned sf,const uint8_t *data,uint32_t target,uint32_t *done);
bool park(void);
void identify(bool ready);
void sleep_tick(void);
bool pause_until(int64_t due);
void observe(void);
#ifdef __cplusplus
}
#endif
