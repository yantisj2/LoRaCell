// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Synthetic queue and slot exercise only. No persistent or network identity.
#include "pools.h"

int field_check(lc_pools *p) {
    lc_wifi w;
    if (!lc_wifi_init(&w,3000,500000,5,6) || lc_reserve(&w,0,1,3500)!=3001) return 0;
    const unsigned role=LC_ACCESS|LC_DORMANT_POOL;
    if (!lc_apply(p,role|LC_LINK0,0,0,0)) return 0;
    lc_queue *q=p->slot[4];
    lc_map *m=p->slot[1];
    size_t n=lc_map_bytes(LC_METER_DEFAULT);
    uint8_t *bits=(uint8_t *)m+n;
    uint16_t owner=1;
    lc_record item={.kind=LC_SENSOR,.ready=1,.expires=8};
    lc_batch out;
    if (!lc_map_init(m,n,LC_METER_DEFAULT,7,1,0,1,160)
        || !lc_map_add(m,1,0,1,0,&owner,1) || !lc_map_seal(m,bits,LC_METER_SCRATCH)
        || lc_accept(m,160,1,0,owner,1,2,1)!=1 || lc_accept(m,161,1,0,owner,1,2,1)!=0
        || lc_put(q,&item,0)<0 || !lc_pack_limit(q,2,2,0,104,&out)
        || out.n!=1 || out.bytes!=48 || q->used) return 0;
    // Drop the synthetic map and test link. Retain only the unassigned access role.
    if (!lc_apply(p,LC_ACCESS,LC_DORMANT_POOL|LC_LINK0,0,0)) return 0;
    return lc_apply(p,role,0,0,0) && !((lc_map *)p->slot[1])->used;
}
