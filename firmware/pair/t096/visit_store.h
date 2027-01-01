// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdbool.h>
#include <stdint.h>

// Pair loop only, single owner. Caller checks trusted time and authorization.
// Active means structurally open. Time expiry must still be checked on restore.
bool visit_initialized(void);
bool visit_saved(void);
bool visit_save(const uint8_t args[38]);
bool visit_read(uint8_t args[38],uint32_t *floor,unsigned *used);
// Commit after authentication, before acting on the grant. Abort on false.
bool visit_mark(uint32_t next_start,bool closing);
// Logical revocation only. The key remains on flash until explicit replacement.
bool visit_forget(void);
