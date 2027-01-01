// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "dormant.h"
#include <string.h>

_Static_assert(sizeof(lc_lane) == 6 && sizeof(lc_turn) == 12, "compact map ABI");
_Static_assert(sizeof(lc_map) <= 1024, "fixed calendar metadata");
_Static_assert(sizeof(lc_map) + 26 * LC_METER_DEFAULT <= 53 * 1024, "default arena");
_Static_assert(sizeof(lc_map) + 26 * LC_METER_MAX <= 118 * 1024, "extension arena");

size_t lc_map_bytes(unsigned n) {
    return n && n <= LC_METER_MAX ? (sizeof(lc_map) + 26u*n + 3u) & ~(size_t)3 : 0;
}

// Last accepted reporting cycle and a generation per slot. The reserved
// 16-byte handles are budgeted here but no secrets enter this simulator.
// Keep the variable tail uint32_t aligned. IDs occupy the last two bytes/slot.
static unsigned get_id(const lc_map *m, unsigned slot) {
    uint16_t id;
    memcpy(&id, (const uint8_t *)m->arena + 24u*m->limit + 2u*slot, sizeof id);
    return id;
}

int lc_map_init(lc_map *m, size_t bytes, unsigned n, unsigned columns,
                unsigned rounds, int periodic, uint32_t gen, uint32_t first) {
    size_t size = lc_map_bytes(n);
    if (!m || !size || bytes < size || !gen || !first || (columns != 7 && columns != 3)
        || !rounds || rounds > LC_ROTATION || (periodic != 0 && periodic != 1)) return 0;
    memset(m, 0, size);
    m->limit = n;
    m->columns = columns;
    m->rounds = rounds;
    m->periodic = periodic;
    m->generation = gen;
    m->first_epoch = first;
    return 1;
}

int lc_map_add(lc_map *m, unsigned beat, unsigned pos, unsigned span, unsigned shift,
               const uint16_t *ids, unsigned n) {
    if (!m || m->live || !ids || !n || n > m->rounds || m->used+n > m->limit
        || m->lanes >= LC_LANES || !beat || beat == 9 || beat >= LC_ROWS
        || (span != 1 && span != 2) || pos >= m->columns || pos+span > m->columns
        || shift >= (m->periodic ? LC_ROTATION : m->rounds)) return 0;
    for (unsigned j=pos; j<pos+span; ++j) if (m->index[beat][j]) return 0;
    for (unsigned j=0; j<n; ++j) if (!ids[j] || ids[j] > LC_HOME_MAX) return 0;
    lc_lane *l = &m->lane[m->lanes++];
    l->base = m->used;
    l->count = n;
    l->shift = shift;
    l->span = span;
    m->index[beat][pos] = m->lanes;
    if (span == 2) m->index[beat][pos+1] = 255; // blocked continuation
    memcpy((uint8_t *)m->arena + 24u*m->limit + 2u*m->used, ids, 2u*n);
    m->used += n;
    return 1;
}

int lc_map_seal(lc_map *m, uint8_t *scratch, size_t bytes) {
    if (!m || m->live || !m->used || !scratch || bytes < LC_METER_SCRATCH) return 0;
    memset(scratch, 0, LC_METER_SCRATCH);
    for (unsigned j=0; j<m->used; ++j) {
        unsigned id = get_id(m,j), mask = 1u << (id & 7);
        if (scratch[id >> 3] & mask) return 0;
        scratch[id >> 3] |= mask;
        m->arena[m->limit+j] = m->generation;
    }
    m->live = 1;
    return 1;
}

int lc_turn_at(const lc_map *m, uint32_t epoch, unsigned beat, unsigned pos, lc_turn *out) {
    if (!m || !out || !m->live || beat >= LC_ROWS || pos >= m->columns
        || epoch < m->first_epoch) return 0;
    unsigned i=m->index[beat][pos];
    if (!i || i>m->lanes) return 0;
    const lc_lane *l=&m->lane[i-1];
    unsigned phase=epoch % LC_ROTATION, rank, attempt, age;
    if (m->periodic) {
        // Invert floor(rank*160/count), including starts crossing a cycle boundary.
        unsigned x=(phase + LC_ROTATION - l->shift) % LC_ROTATION;
        rank=((x+1)*l->count-1)/LC_ROTATION;
        age=attempt=x-rank*LC_ROTATION/l->count;
        if (attempt >= LC_ROTATION/l->count) return 0;
    } else {
        rank=(phase + m->rounds - l->shift) % m->rounds;
        if (rank >= l->count) return 0;
        attempt=phase/m->rounds;
        age=phase;
    }
    if (attempt >= (l->span==2 ? 6u : 4u) || epoch-m->first_epoch < age) return 0;
    unsigned slot=l->base+rank;
    out->cycle=(epoch-age)/LC_ROTATION+1; // zero reserved for never seen
    out->slot=slot;
    out->id=get_id(m,slot);
    out->attempt=attempt;
    out->span=l->span;
    out->sf=(m->columns==3 ? 7 : 6) + (l->span-1)*2;
    out->pad=0;
    return 1;
}

int lc_accept(lc_map *m, uint32_t epoch, unsigned beat, unsigned pos, unsigned id,
              uint32_t gen, uint32_t cycle, int authenticated) {
    lc_turn turn;
    if (!authenticated || !m || m->generation!=gen || !lc_turn_at(m,epoch,beat,pos,&turn)
        || id!=turn.id || cycle!=turn.cycle || m->arena[m->limit+turn.slot]!=gen)
        return -1;
    uint32_t *last=&m->arena[turn.slot];
    if (*last>=cycle) return *last==cycle ? 0 : -1;
    *last=cycle;
    return 1;
}

#ifdef ESP_PLATFORM
#include "esp_heap_caps.h"

static int room(size_t internal, size_t external, size_t request) {
    size_t a = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    size_t b = heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    return a >= internal && a-internal >= LC_INTERNAL_FLOOR
        && b >= external && b-external >= LC_EXTERNAL_FLOOR + request;
}

lc_map *lc_map_reserve(unsigned limit, uint8_t **scratch,
                       size_t pending_internal, size_t pending_external) {
    if (!scratch) return NULL;
    *scratch = NULL;
    if (limit > LC_METER_DEFAULT) return NULL;
    size_t size = lc_map_bytes(limit);
    size_t total = size + LC_METER_SCRATCH;
    if (!size || !room(pending_internal, pending_external, total)) return NULL;
    lc_map *pool = heap_caps_calloc(1, total, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!pool) return NULL;
    // Catch allocator overhead and intervening heap pressure.
    if (!room(pending_internal, pending_external, 0)) {
        heap_caps_free(pool);
        return NULL;
    }
    *scratch = (uint8_t *)pool + size;
    return pool;
}
#endif
