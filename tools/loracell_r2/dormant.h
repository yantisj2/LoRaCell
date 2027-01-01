// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Offline R2 candidate. One exclusive scheduler owner per access radio.
#pragma once
#include <stdint.h>
#include <stddef.h>

enum {
    LC_HOME_MAX = 32767, LC_ROWS = 18, LC_COLS = 7, LC_LANES = 112,
    LC_ROTATION = 160, LC_METER_DEFAULT = 2048, LC_METER_MAX = 4608,
    LC_METER_SCRATCH = 4096, LC_INTERNAL_FLOOR = 96 * 1024,
    LC_EXTERNAL_FLOOR = (2 * 1024 * 1024 * 2 + 4) / 5
};

typedef struct {
    uint16_t base;
    uint8_t count, shift, span, pad;
} lc_lane;

typedef struct {
    uint32_t generation, first_epoch;
    uint16_t limit, used;
    uint8_t columns, rounds, periodic, lanes, live;
    uint8_t index[LC_ROWS][LC_COLS];
    lc_lane lane[LC_LANES];
    // One flat external arena. Last cycle, admission generation, sealed-key
    // handle reserve and local ID cost 4 + 4 + 16 + 2 bytes per assignment.
    uint32_t arena[];
} lc_map;

typedef struct {
    uint32_t cycle;
    uint16_t id, slot;
    uint8_t attempt, span, sf, pad;
} lc_turn;

// Map and construction scratch must be separate, external allocations.
// Rebuild offline with radio closed. No allocation fallback or per-packet heap.
size_t lc_map_bytes(unsigned limit);
int lc_map_init(lc_map *m, size_t bytes, unsigned limit, unsigned columns,
                unsigned rounds, int periodic, uint32_t generation, uint32_t first_epoch);
int lc_map_add(lc_map *m, unsigned beat, unsigned pos, unsigned span, unsigned shift,
               const uint16_t *ids, unsigned count);
int lc_map_seal(lc_map *m, uint8_t *scratch, size_t bytes);
int lc_turn_at(const lc_map *m, uint32_t epoch, unsigned beat, unsigned pos, lc_turn *out);
// Only after the external authentication and current admission check.
// 1 = first local acceptance, 0 = duplicate, -1 = invalid or stale.
int lc_accept(lc_map *m, uint32_t epoch, unsigned beat, unsigned pos, unsigned id,
              uint32_t generation, uint32_t cycle, int authenticated);

#ifdef ESP_PLATFORM
// Reserve the entire external pool before admission. Release using heap_caps_free.
// Pass outstanding driver and service commitments, excluding the map itself.
// Call in a serialized provisioning phase with the radio closed.
lc_map *lc_map_reserve(unsigned limit, uint8_t **scratch,
                       size_t pending_internal, size_t pending_external);
#endif
