// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "pools.h"
#ifdef ESP_PLATFORM
#include "esp_heap_caps.h"
#else
#include <stdlib.h>
#endif

enum {
    // Keep both custody windows, an allowance for link metadata and the
    // additional 32 bytes per expedited alarm. No reduction in queue depth.
    LINK_BYTES = LC_SLOTS*96 + 2*8*256 + 1024 + LC_RESERVED*32,
    ACCESS_BYTES = 128*192 + 128*64,
    ROAM_BYTES = 128*128 + 24*16*96,
    BORDER_BYTES = 511*64 + 255*(16+64) - 16,
};
_Static_assert(sizeof(lc_pools)<=104, "control block");
_Static_assert(sizeof(lc_queue)+2*8*256+LC_RESERVED*32<=LINK_BYTES, "link layout");
_Static_assert(LC_METER_DEFAULT==2048, "dormant cap");

static size_t bytes(unsigned bit) {
    if (bit==LC_ACCESS) return ACCESS_BYTES;
    if (bit==LC_DORMANT_POOL) return lc_map_bytes(LC_METER_DEFAULT)+LC_METER_SCRATCH;
    if (bit==LC_ROAM) return ROAM_BYTES;
    if (bit==LC_BORDER) return BORDER_BYTES;
    return LINK_BYTES;
}

size_t lc_pool_bytes(unsigned mask) {
    if (mask & ~LC_POOL_ALL) return 0;
    size_t n=0;
    for (unsigned bit=1; bit<=mask; bit<<=1)
        if (mask & bit) n+=bytes(bit);
    return n;
}

static int room(unsigned live, unsigned add, size_t internal, size_t external) {
#ifdef ESP_PLATFORM
    (void)live;
    size_t a=heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    size_t b=heap_caps_get_free_size(MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
    size_t a=512u*1024;
    size_t b=2048u*1024-lc_pool_bytes(live);
#endif
    return a>=internal && a-internal>=LC_INTERNAL_FLOOR
        && b>=external && b-external>=LC_EXTERNAL_FLOOR+lc_pool_bytes(add);
}

static void release(lc_pools *p, unsigned mask) {
    for (unsigned i=0; i<LC_POOL_COUNT; ++i) {
        if (!(mask & (1u<<i)) || !p->slot[i]) continue;
#ifdef ESP_PLATFORM
        heap_caps_free(p->slot[i]);
#else
        free(p->slot[i]);
#endif
        p->slot[i]=NULL;
    }
}

int lc_apply(lc_pools *p, unsigned wanted, unsigned drained,
             size_t internal, size_t external) {
    if (!p || (wanted & ~LC_POOL_ALL)) return 0;
    if ((wanted & (LC_DORMANT_POOL | LC_ROAM)) && !(wanted & LC_ACCESS)) return 0;
    unsigned add=wanted & ~p->enabled, drop=p->enabled & ~wanted;
    if (drop & ~drained) return 0;
    for (unsigned i=4; i<LC_POOL_COUNT; ++i)
        if ((drop & (1u<<i)) && ((lc_queue *)p->slot[i])->used) return 0;

    // Require space during overlap. A failed expansion leaves the old role
    // and its duplicate history usable. Shrinking remains possible under pressure.
    if (add) {
        if (!room(p->enabled,add,internal,external)) return 0;
        for (unsigned i=0; i<LC_POOL_COUNT; ++i) {
            unsigned bit=1u<<i;
            if (!(add & bit)) continue;
#ifdef ESP_PLATFORM
            p->slot[i]=heap_caps_calloc(1,bytes(bit),MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
            p->slot[i]=calloc(1,bytes(bit));
#endif
            if (!p->slot[i]) goto rollback;
            if (bit>=LC_LINK0) lc_init(p->slot[i]);
        }
        if (!room(p->enabled|add,0,internal,external)) goto rollback;
    }
    release(p,drop);
    p->enabled=wanted;
    return 1;
rollback:
    release(p,add);
    return 0;
}
