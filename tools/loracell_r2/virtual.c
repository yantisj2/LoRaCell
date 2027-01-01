// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "virtual.h"
_Static_assert(sizeof(vc_seat)==8,"virtual client budget");

uint32_t vc_bytes(unsigned n) {
    if (!n || n>VC_LIMIT) return 0;
    return n*sizeof(vc_seat)+2*((n+31)/32)*sizeof(uint32_t);
}

int vc_init(vc_pool *p, unsigned n, void *memory, unsigned bytes) {
    unsigned need=vc_bytes(n);
    if (!p || !memory || (uintptr_t)memory%_Alignof(uint32_t) || !need || bytes<need)
        return 0;
    p->seats=memory;
    p->bits=(uint32_t *)(p->seats+n);
    p->n=n;
    p->words=(n+31)/32;
    p->cursor[0]=p->cursor[1]=0;
    for (unsigned i=0;i<n;i++) p->seats[i]=(vc_seat){0};
    for (unsigned i=0;i<2u*p->words;i++) p->bits[i]=0;
    return 1;
}

static void flag(vc_pool *p,unsigned i,unsigned lane,int on) {
    uint32_t *w=p->bits+lane*p->words+i/32, bit=UINT32_C(1)<<(i%32);
    if (on) *w|=bit;
    else *w&=~bit;
}

int vc_set(vc_pool *p,unsigned first,unsigned count,unsigned target) {
    if (!p || !first || first>p->n || !count || count>p->n-first+1u || target>255)
        return 0;
    // Reject the whole change before a counter wraps. A duplicate command
    // is an absolute desired state and never creates another session.
    for (unsigned j=0;j<count;j++) {
        vc_seat *s=&p->seats[first-1+j];
        if (target!=s->wanted && (s->revision==UINT16_MAX ||
            (target && !s->wanted && s->session==UINT16_MAX))) return 0;
    }
    for (unsigned j=0;j<count;j++) {
        unsigned i=first-1+j;
        vc_seat *s=&p->seats[i];
        if (s->wanted==target) continue;
        if (!s->wanted) {
            s->session++;
            s->sequence=0;
        }
        s->revision++;
        s->wanted=target;
        if (!target) s->serving=0;
        flag(p,i,VC_ACTIVE,s->serving!=0);
        flag(p,i,VC_PENDING,s->wanted!=s->serving);
    }
    return 1;
}

unsigned vc_next(vc_pool *p,unsigned lane) {
    return vc_next_ready(p,lane,0);
}

unsigned vc_next_ready(vc_pool *p,unsigned lane,const uint32_t *mask) {
    if (!p || lane>VC_PENDING) return 0;
    const uint32_t *bits=p->bits+lane*p->words;
    unsigned start=p->cursor[lane];
    // Walk bitmap words, including the lower half of the starting word
    // after wrap. No array of waiters or per-beat scan of every client.
    for (unsigned j=0;j<=p->words;j++) {
        unsigned word=start/32+j;
        if (word>=p->words) word-=p->words;
        uint32_t live=bits[word];
        if (mask) live&=mask[word];
        if (!j) live&=UINT32_MAX<<(start%32);
        if (live) {
            unsigned id=32*word+(unsigned)__builtin_ctz(live)+1;
            p->cursor[lane]=id==p->n ? 0 : id;
            return id;
        }
    }
    return 0;
}

int vc_accept(vc_pool *p,unsigned id,unsigned revision) {
    if (!p || !id || id>p->n) return 0;
    vc_seat *s=&p->seats[id-1];
    if (!s->wanted || s->wanted==s->serving || revision!=s->revision) return 0;
    s->serving=s->wanted;
    flag(p,id-1,VC_ACTIVE,1);
    flag(p,id-1,VC_PENDING,0);
    return 1;
}

uint32_t vc_send(vc_pool *p,unsigned id) {
    if (!p || !id || id>p->n) return 0;
    vc_seat *s=&p->seats[id-1];
    if (!s->serving || s->sequence==UINT16_MAX) return 0;
    return ((uint32_t)s->session<<16) | ++s->sequence;
}
