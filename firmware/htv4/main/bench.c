// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Exclusively for an unprovisioned diagnostic board. Never borrow live queues.
#include "bench.h"
#include <string.h>

static int fail(bench *b,const char *why) {
    if (!b->fault) b->fault=why;
    return 0;
}

int bench_open(bench *b,lc_pools *p) {
    *b=(bench){0};
    if (p->enabled!=(LC_ACCESS|LC_DORMANT_POOL) || ((lc_map *)p->slot[1])->used)
        return fail(b,"IN USE");
    if (!lc_apply(p,LC_POOL_ALL,0,0,0)) return fail(b,"ALLOC");
    lc_map *m=p->slot[1];
    size_t n=lc_map_bytes(LC_METER_DEFAULT);
    if (!lc_map_init(m,n,LC_METER_DEFAULT,7,22,0,1,160)) return fail(b,"MAP");
    unsigned id=1;
    for (unsigned row=1;row<18;++row) {
        if (row==9) continue;
        for (unsigned col=0;col<7 && id<=2048;col+=col?1:2) {
            uint16_t owners[22];
            unsigned count=0;
            while (count<22 && id<=2048) owners[count++]=id++;
            if (!lc_map_add(m,row,col,col?1:2,row,owners,count)) return fail(b,"ADD");
        }
    }
    uint16_t extra=2049;
    if (m->used!=2048 || lc_map_add(m,17,6,1,0,&extra,1) ||
        !lc_map_seal(m,(uint8_t *)m+n,LC_METER_SCRATCH)) return fail(b,"CAP");
    return 1;
}

static int queues(bench *b,lc_pools *p) {
    for (unsigned i=4;i<LC_POOL_COUNT;++i) {
        lc_queue *q=p->slot[i];
        if (q->used) return fail(b,"DRAIN");
        lc_record r={.kind=LC_SENSOR,.ready=1,.expires=9};
        for (unsigned k=0;k<192;++k) {
            if (k==184 && lc_put(q,&r,0)>=0) return fail(b,"RESERVE");
            r.token=k;
            r.serial=b->rounds;
            memset(r.sealed,(uint8_t)(i+k+b->rounds),sizeof r.sealed);
            if (lc_put(q,&r,k>=184)<0) return fail(b,"ADMIT");
        }
        if (lc_put(q,&r,1)>=0 || q->used!=192) return fail(b,"OVERFLOW");
    }
    // All eight neighbors must be full together. Refuse to release a live queue.
    if (lc_apply(p,LC_POOL_ALL^LC_LINK0,LC_LINK0,0,0)) return fail(b,"LIVE DROP");
    for (unsigned i=4;i<LC_POOL_COUNT;++i) {
        lc_queue *q=p->slot[i];
        if (q->used!=192) return fail(b,"CROSS LINK");
        uint8_t seen[192]={0};
        unsigned total=0,fast=0;
        while (q->used && total<192) {
            lc_batch out;
            unsigned cap=(i&1)?104:216;
            if (!lc_pack_limit(q,2,2,0,cap,&out) || !out.n || out.discarded || out.bytes>cap)
                return fail(b,"PACK");
            if (out.n>192-total) return fail(b,"PACK SIZE");
            for (unsigned j=0;j<out.n;++j) {
                lc_record *a=&q->records[out.taken[j]];
                // The packer admits one expedited record per batch, then fills with routine work.
                if (j==0 && fast<8) {
                    if (a->token!=184+fast) return fail(b,"PRIORITY");
                    ++fast;
                } else if (a->token>=184) return fail(b,"FAST LIMIT");
                if (a->token>=192 || seen[a->token]++ || a->serial!=b->rounds) return fail(b,"TOKEN");
                for (size_t z=0;z<sizeof a->sealed;++z)
                    if (a->sealed[z]!=(uint8_t)(i+a->token+b->rounds)) return fail(b,"PAYLOAD");
                ++total;
            }
        }
        if (q->used || total!=192 || fast!=8) return fail(b,"COUNT");
        b->packed+=total;
    }
    return 1;
}

int bench_round(bench *b,lc_pools *p) {
    if (b->fault || b->rounds>=ROUNDS || p->enabled!=LC_POOL_ALL) return fail(b,"STATE");
    lc_map *m=p->slot[1];
    unsigned base=160*(1+b->rounds);
    if (lc_accept(m,base,1,0,0,1,b->rounds+2,1)>=0) return fail(b,"OWNER");
    unsigned before=b->first,old=b->repeats;
    for (unsigned t=0;t<160;++t) {
        for (unsigned row=1;row<18;++row) {
            for (unsigned col=0;col<7;++col) {
                lc_turn turn;
                if (!lc_turn_at(m,base+t,row,col,&turn)) continue;
                int rc=lc_accept(m,base+t,row,col,turn.id,1,turn.cycle,1);
                if (turn.id!=turn.slot+1 || rc!=(turn.attempt==0)) return fail(b,"DUP");
                b->first+=rc;
                b->repeats+=1-rc;
            }
        }
    }
    if (b->first-before!=2048 || b->repeats-old!=6848) return fail(b,"MISSING");
    lc_wifi w;
    if (!lc_wifi_init(&w,3000,500000,5,6)) return fail(b,"LAN");
    for (unsigned i=0;i<5;++i)
        if (!lc_reserve(&w,0,1,20000)) return fail(b,"BOOK");
    if (lc_reserve(&w,0,1,20000) || !lc_reserve(&w,600000,600000,620000))
        return fail(b,"LIMIT");
    if (!queues(b,p)) return 0;
    ++b->rounds;
    return 1;
}

int bench_close(bench *b,lc_pools *p) {
    // The caller invokes this only after bench_open succeeded or acquired all
    // the synthetic blocks. A refused "IN USE" must never drain real owners.
    if (p->enabled!=LC_POOL_ALL) return fail(b,"STATE");
    for (unsigned i=4;i<LC_POOL_COUNT;++i) lc_init(p->slot[i]);
    if (!lc_apply(p,LC_ACCESS,LC_POOL_ALL,0,0) ||
        !lc_apply(p,LC_ACCESS|LC_DORMANT_POOL,0,0,0) ||
        ((lc_map *)p->slot[1])->used) return fail(b,"RELEASE");
    return !b->fault && b->rounds==ROUNDS;
}
