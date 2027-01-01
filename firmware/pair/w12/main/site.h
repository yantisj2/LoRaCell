// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>
// Local USB only. The IP transport has no route to the radio owner.
bool site_is_idle(void);
bool site_command(const char *line);
void site_observed(uint32_t session,unsigned n,uint32_t raw);

// Sequence numbers are local to an association. A restarted station
// begins at 1. A restarted AP may join partway through a station run.
// Sent and received totals still include traffic across reconnects.
typedef struct { uint32_t link, last; } site_cursor;
static inline bool site_advance(site_cursor *c,uint32_t link,uint32_t seq,unsigned *gaps) {
    if (!seq || (link==c->link && seq<=c->last)) return false;
    if (link==c->link && c->last) *gaps+=seq-c->last-1;
    *c=(site_cursor){link,seq};
    return true;
}
