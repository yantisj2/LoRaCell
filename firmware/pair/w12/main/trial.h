// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdbool.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void trial_open(uint32_t token);
bool trial_pending(void);
bool trial_control(const char *cmd);
#ifdef __cplusplus
}
#endif
