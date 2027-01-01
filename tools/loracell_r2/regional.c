// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Regional variant of the frozen paper controller. Link exactly one
// implementation. Preserve its queue ABI and Wi-Fi reservation behavior.
#include "regional.h"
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

static int enqueue(lc_queue *q, const lc_record *item, unsigned k) {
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

int lc_put(lc_queue *q, const lc_record *item, int urgent) {
    if (item->kind >= LC_KINDS || q->used == LC_SLOTS) return -1;
    unsigned k = urgent && q->count[LC_FAST] < LC_RESERVED ? LC_FAST : item->kind;
    if (k != LC_FAST && q->used - q->count[LC_FAST] >= LC_SLOTS - LC_RESERVED) return -1;
    return enqueue(q,item,k);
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

static unsigned cost(unsigned kind) { return kind == LC_COPY ? 80 : kind == LC_SENSOR ? 24 : 48; }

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

// Copies stay in the existing expedited lane. Refuse overflow instead of
// letting a copy enter an ordinary queue with the wrong record type.
int lc_put_copy(lc_queue *q, const lc_record *item) {
    if (item->kind!=LC_COPY || q->count[LC_FAST]>=LC_RESERVED) return -1;
    if (q->used==LC_SLOTS) return -1;
    return enqueue(q,item,LC_FAST);
}

// Preserve the existing packing order and return trailing items before
// the host detaches tokens. Only the first item can have come from FAST.
int lc_pack_limit(lc_queue *q, uint64_t now, uint64_t cutoff, int blocked,
                  unsigned limit, lc_batch *b) {
    if (limit < LC_ENVELOPE+80 || limit>LC_PARCEL) return 0;
    lc_pack(q,now,cutoff,blocked,b);
    while (b->bytes>limit) {
        uint8_t id=b->taken[--b->n];
        unsigned k=q->records[id].kind;
        // unlink_item pushes removals to the head of the free list. An
        // expiry can intervene, so unlink this ID even when not at head.
        uint8_t *prev=&q->free_slot;
        while (*prev!=id) prev=&q->records[*prev].next;
        *prev=q->records[id].next;
        q->records[id].next=q->head[k];
        q->head[k]=id;
        if (!q->count[k]++) q->tail[k]=id;
        ++q->used;
        b->bytes-=cost(k);
    }
    return 1;
}

int lc_qos_put(lc_queue *q, const lc_record *item, unsigned service) {
    if (!q || !item || service > LC_PROTECTED || item->kind > LC_COPY ||
        item->ready >= item->expires || q->used == LC_SLOTS) return -1;
    if (item->kind == LC_COPY && service != LC_PROTECTED) return -1;
    // Only originals can consume the last eight slots. Count copies in
    // the protected lane only on copy arrival or near the ordinary limit.
    if (item->kind == LC_COPY || (service != LC_PROTECTED && q->used >= LC_SLOTS - LC_RESERVED)) {
        unsigned copies = 0;
        for (uint8_t i = q->head[LC_PROTECTED]; i != LC_NONE; i = q->records[i].next)
            copies += q->records[i].kind == LC_COPY;
        if (item->kind == LC_COPY && copies >= LC_RESERVED) return -1;
        if (q->used - q->count[LC_PROTECTED] + copies >= LC_SLOTS - LC_RESERVED) return -1;
    }
    return enqueue(q, item, service);
}

// Scan past future and oversized records without changing their order.
// The protected lane gets a second pass for neighboring alarm copies.
static void fill_lane(lc_queue *q, unsigned lane, uint64_t cutoff,
                      unsigned limit, lc_batch *b) {
    unsigned passes = lane == LC_PROTECTED ? 2 : 1;
    for (unsigned copies = 0; copies < passes; ++copies) {
        uint8_t prev = LC_NONE, i = q->head[lane];
        while (i != LC_NONE && b->n < LC_BATCH && b->bytes + cost(LC_SENSOR) <= limit) {
            const lc_record *r = &q->records[i];
            uint8_t next = r->next;
            if (r->ready <= cutoff && (r->kind == LC_COPY) == copies &&
                b->bytes + cost(r->kind) <= limit)
                append(q, b, unlink_item(q, lane, prev, i));
            else prev = i;
            i = next;
        }
    }
}

int lc_qos_pack(lc_queue *q, uint64_t now, uint64_t cutoff, int blocked,
                unsigned limit, uint8_t *phase, lc_batch *b) {
    if (!q || !phase || !b || cutoff > now || *phase >= LC_QOS_PERIOD ||
        limit < LC_ENVELOPE + 24 || limit > LC_PARCEL) return 0;
    b->n = b->discarded = 0;
    b->bytes = LC_ENVELOPE;
    unsigned ready = 0;
    for (unsigned lane = LC_LOCAL; lane <= LC_PROTECTED; ++lane) {
        uint8_t prev = LC_NONE, i = q->head[lane];
        while (i != LC_NONE) {
            const lc_record *r = &q->records[i];
            uint8_t next = r->next;
            if (r->expires <= now)
                b->expired[b->discarded++] = unlink_item(q, lane, prev, i);
            else {
                if (r->ready <= cutoff && LC_ENVELOPE + cost(r->kind) <= limit)
                    ready |= 1u << lane;
                prev = i;
            }
            i = next;
        }
    }
    if (blocked || !ready) return 1;
    if (ready & (1u << LC_PROTECTED)) {
        fill_lane(q, LC_PROTECTED, cutoff, limit, b);
    } else if (ready & (ready - 1u)) {
        // Only contested ordinary turns spend a phase. Preserve the
        // regional entitlement across urgent interruptions and retries.
        if (*phase == 2 && (ready & (1u << LC_REGIONAL))) {
            fill_lane(q, LC_REGIONAL, cutoff, limit, b);
            ready &= ~(1u << LC_REGIONAL);
        }
        *phase = (*phase + 1u) % LC_QOS_PERIOD;
    }
    for (unsigned lane = LC_LOCAL; lane < LC_PROTECTED; ++lane)
        if (ready & (1u << lane)) fill_lane(q, lane, cutoff, limit, b);
    return 1;
}
