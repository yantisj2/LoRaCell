// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "controller.h"
#include <string.h>

_Static_assert(sizeof(lc_record) == 96, "pressure record budget");
_Static_assert(sizeof(lc_queue) <= LC_SLOTS * 96 + 1024, "link metadata budget");
_Static_assert(LC_SLOTS < LC_NONE && LC_PARCEL < 256, "8 bit indices");
_Static_assert(LC_ENVELOPE + LC_BATCH * 24 == LC_PARCEL, "smallest object");
_Static_assert(sizeof(lc_wifi) <= 512, "internal calendar budget");

uint32_t lc_queue_bytes(void) { return sizeof(lc_queue); }
uint32_t lc_wifi_bytes(void) { return sizeof(lc_wifi); }

void lc_init(lc_queue *q) {
    memset(q, 0, sizeof(*q));
    memset(q->head, LC_NONE, sizeof(q->head));
    memset(q->tail, LC_NONE, sizeof(q->tail));
    for (unsigned i = 0; i < LC_SLOTS; ++i)
        q->records[i].next = i + 1 == LC_SLOTS ? LC_NONE : i + 1;
}

int lc_put(lc_queue *q, const lc_record *item, int urgent) {
    if (item->kind >= LC_KINDS || q->used == LC_SLOTS) return -1;
    unsigned k = urgent && q->count[LC_FAST] < LC_RESERVED ? LC_FAST : item->kind;
    if (k == LC_SENSOR && q->used >= LC_SLOTS - LC_RESERVED) return -1;
    uint8_t id = q->free_slot;
    q->free_slot = q->records[id].next;
    q->records[id] = *item;
    q->records[id].next = LC_NONE;
    if (q->count[k]++) q->records[q->tail[k]].next = id;
    else q->head[k] = id;
    q->tail[k] = id;
    if (++q->used > q->peak) q->peak = q->used;
    return id;
}

static uint8_t unlink_item(lc_queue *q, unsigned k, uint8_t prev, uint8_t id) {
    uint8_t next = q->records[id].next;
    if (prev == LC_NONE) q->head[k] = next;
    else q->records[prev].next = next;
    if (q->tail[k] == id) q->tail[k] = prev;
    --q->count[k];
    --q->used;
    q->records[id].next = q->free_slot;
    q->free_slot = id;
    return id;
}

int lc_take(lc_queue *q, unsigned k) {
    if (k > LC_FAST || !q->count[k]) return -1;
    return unlink_item(q, k, LC_NONE, q->head[k]);
}

static unsigned cost(unsigned kind) { return kind == LC_SENSOR ? 24 : 48; }

static void append(lc_queue *q, lc_batch *b, unsigned id) {
    b->taken[b->n++] = id;
    b->bytes += cost(q->records[id].kind);
}

// Return slot indices to the caller. Copy out before the next put on this link.
// Keep the existing packer's selection order and final one-object fill rule.
void lc_pack(lc_queue *q, uint64_t now, uint64_t cutoff, int blocked, lc_batch *b) {
    b->n = b->discarded = 0;
    b->bytes = LC_ENVELOPE;
    uint8_t prev = LC_NONE, id = q->head[LC_FAST];
    while (id != LC_NONE) {
        lc_record *r = &q->records[id];
        uint8_t next = r->next;
        if (r->expires <= now)
            b->expired[b->discarded++] = unlink_item(q, LC_FAST, prev, id);
        else if (!blocked && !b->n && r->ready <= cutoff)
            append(q, b, unlink_item(q, LC_FAST, prev, id));
        else prev = id;
        id = next;
    }
    if (blocked) return;
    // First pass retains the former outer IP/UDP cost. Reclaim it once.
    for (unsigned fill = 0; fill <= 1; ++fill) {
        unsigned limit = fill ? LC_PARCEL : LC_PARCEL - 28;
        while (b->n < LC_BATCH) {
            unsigned best = LC_NONE;
            for (unsigned k = 0; k < LC_KINDS; ++k) {
                while (q->count[k] && q->records[q->head[k]].expires <= now)
                    b->expired[b->discarded++] = lc_take(q, k);
                if (!q->count[k] || b->bytes + cost(k) > limit) continue;
                uint8_t h = q->head[k];
                if (q->records[h].ready > cutoff) continue;
                if (best == LC_NONE || (k != LC_SENSOR &&
                        q->records[h].ready < q->records[q->head[best]].ready))
                    best = k;
            }
            if (best == LC_NONE) break;
            append(q, b, lc_take(q, best));
            if (fill) break;
        }
        if (!b->n) break;
    }
}

int lc_wifi_init(lc_wifi *w, uint32_t duration, uint32_t tail, unsigned tx, unsigned rx) {
    if (!duration || tail > UINT32_MAX - duration || !tx || !rx ||
            tx > LC_WIFI_BOOKINGS || rx > LC_WIFI_BOOKINGS) return 0;
    memset(w, 0, sizeof(*w));
    w->duration = duration;
    w->tx_span = w->rx_span = duration + tail;
    w->tx_limit = tx;
    w->rx_limit = rx;
    return 1;
}

// All reservations for a pool have equal span. A new interval cannot cover
// any point already occupied by limit older bookings, including future RX
// bookings made before a logically earlier TX request.
static uint64_t advance(const lc_wifi *w, uint64_t at, unsigned span, unsigned limit) {
    for (unsigned j = limit; j <= w->n; ++j) {
        uint64_t start = w->starts[j-1], end = w->starts[j-limit] + span;
        if (start < end && at < end && at + span > start) at = end;
    }
    return at;
}

static unsigned depth(const lc_wifi *w, unsigned span) {
    unsigned left = 0, peak = 0;
    for (unsigned j = 0; j < w->n; ++j) {
        while (w->starts[left] + span <= w->starts[j]) ++left;
        if (j + 1 - left > peak) peak = j + 1 - left;
    }
    return peak;
}

uint64_t lc_reserve(lc_wifi *w, uint64_t floor, uint64_t at, uint64_t deadline) {
    if (!w->duration || at < floor || deadline > UINT64_MAX - w->tx_span) return 0;
    unsigned gone = 0;
    while (gone < w->n && w->starts[gone] + w->tx_span <= floor) ++gone;
    w->n -= gone;
    memmove(w->starts, w->starts + gone, w->n * sizeof(uint64_t));
    if (w->n == LC_WIFI_BOOKINGS) { ++w->overflow; return 0; }
    // Each round moves to a later reservation boundary or terminates.
    uint64_t candidate = at;
    while (candidate <= deadline && w->duration <= deadline - candidate) {
        uint64_t start = advance(w, candidate, w->duration, 1);
        if (start > deadline) return 0;
        uint64_t next = advance(w, start, w->tx_span, w->tx_limit);
        if (next <= deadline) next = advance(w, next, w->rx_span, w->rx_limit);
        if (next == start) {
            if (w->duration > deadline - start) return 0;
            unsigned i = w->n++;
            while (i && w->starts[i-1] > start) { w->starts[i] = w->starts[i-1]; --i; }
            w->starts[i] = start;
            unsigned tx = depth(w, w->tx_span), rx = depth(w, w->rx_span);
            if (tx > w->tx_peak) w->tx_peak = tx;
            if (rx > w->rx_peak) w->rx_peak = rx;
            return start + w->duration;
        }
        if (candidate == at) ++w->waits;
        candidate = next;
    }
    if (candidate != at) ++w->blocked;
    return 0;
}
