// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Standalone sizing probe. Inputs come from trusted caller and scheduler.
// No radio, crypto, pairing transport, persistent storage or display.
#include <stdint.h>

enum { EMPTY, CLAIMED, STAGED, LIVE, HOLD };
typedef struct {
    uint32_t generation;
    uint16_t node, parent;
    uint8_t mode, access, round, lane;
} assignment;
typedef struct {
    assignment active, candidate;
    uint8_t state;
} join_state;

unsigned lc_join_size(void) { return sizeof(join_state); }

// Each bit is a physical position held by a neighbor or a previous link.
// Prefer unused access positions. The parent and child alternate directions.
int lc_choose(uint32_t conflicts, uint32_t occupied, uint32_t lanes,
              uint8_t rounds, uint8_t phases) {
    if (!rounds || rounds > 6 || !phases || phases > 3) return -1;
    unsigned limit = phases * 8u;
    unsigned free = ((1u << limit) - 1u) & ~conflicts;
    if (free & ~occupied) free &= ~occupied;
    if (!free) return -1;
    unsigned access = 0;
    while (!(free & (1u << access))) ++access;
    unsigned best = 4, slot = 0;
    for (unsigned r = 0; r < rounds; ++r) {
        unsigned mask = (lanes >> (4*r)) & 15u;
        unsigned used = 0, pos = 4;
        for (unsigned i = 0; i < 4; ++i) {
            if (mask & (1u << i)) ++used;
            else if (pos == 4) pos = i;
        }
        if (used < best) { best = used; slot = 4*r + pos; }
    }
    return best == 4 ? -2 : (int)(access | (slot << 8));
}

int lc_claim(join_state *s, uint16_t node, uint8_t mode, int authorized) {
    if (s->state != EMPTY || !authorized || !node || mode < 1 || mode > 2) return 0;
    s->candidate.node = node;
    s->candidate.mode = mode;
    s->state = CLAIMED;
    return 1;
}

int lc_stage(join_state *s, const assignment *a, uint32_t floor,
             int verified_context, int timing_valid) {
    if (s->state != CLAIMED || !verified_context || !timing_valid ||
        a->generation <= floor || a->node != s->candidate.node ||
        a->mode != s->candidate.mode || !a->parent || a->parent == a->node ||
        a->access >= 24 || a->lane >= 4 || a->round >= 6) return 0;
    s->candidate = *a;
    s->state = STAGED;
    return 1;
}

// Caller validates binding to the staged bytes, both endpoints' readiness,
// activation time and durable readback. Silence cannot switch generations.
int lc_complete(join_state *s, uint32_t generation, int commit_verified, int durable) {
    if (s->state != STAGED || generation != s->candidate.generation || !commit_verified) return 0;
    if (!durable) { s->state = HOLD; return 0; }
    s->active = s->candidate;
    s->state = LIVE;
    return 1;
}
