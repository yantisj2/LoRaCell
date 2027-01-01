// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "hotspot.h"
#include <stddef.h>
#include <string.h>

_Static_assert(offsetof(hs_gateway,lanes)==offsetof(hs_gateway,seats)+sizeof(vc_seat)*HS_MAX,
               "vc storage must be contiguous");
_Static_assert(sizeof(hs_gateway)<=768,"hotspot state budget");

static uint32_t bit(unsigned i) { return UINT32_C(1)<<i; }
static unsigned first(uint32_t bits) { return (unsigned)__builtin_ctz(bits); }
static uint32_t earlier(uint32_t a,uint32_t b) { return a<b ? a : b; }
static unsigned size(unsigned kind) { return kind==HS_SAMPLE ? 24 : HS_PAYLOAD; }
static void clear_guest(hs_gateway *g,unsigned i) {
    // Retain VC counters on close. Even generation exhaustion cannot
    // reactivate a disconnected connection or authorize a queued frame.
    g->ready &= ~bit(i);
    g->live &= ~bit(i);
    memset(&g->guest[i],0,sizeof(g->guest[i]));
    if (!vc_set(&g->vc,i+1,1,0)) {
        g->seats[i].serving=g->seats[i].wanted=0;
        g->lanes[VC_ACTIVE]&=~bit(i);
        g->lanes[VC_PENDING]&=~bit(i);
    }
}
unsigned hs_bytes(void) { return sizeof(hs_gateway); }
void hs_init(hs_gateway *g) {
    memset(g,0,sizeof(*g));
    vc_init(&g->vc,HS_MAX,g->seats,sizeof(g->seats)+sizeof(g->lanes));
}
void hs_stop(hs_gateway *g) {
    while (g->live) clear_guest(g,first(g->live));
    g->cap=g->site=g->join_first=0;
    g->until=g->next_check=0;
}
int hs_tick(hs_gateway *g,uint32_t now) {
    if (now<g->now) { hs_stop(g); return 0; }
    g->now=now;
    if (!g->cap) return 0;
    if (now>=g->until) { hs_stop(g); return 0; }
    if (now<g->next_check) return 1;
    g->next_check=g->until;
    for (uint32_t left=g->live; left; left&=left-1) {
        unsigned i=first(left);
        hs_guest *u=&g->guest[i];
        if (now>=u->until) { clear_guest(g,i); continue; }
        g->next_check=earlier(g->next_check,u->until);
        if (!(g->ready & bit(i))) continue;
        if (now>=u->expires) {
            g->ready&=~bit(i);
            u->sent=u->kind=0;
            memset(u->sealed,0,sizeof(u->sealed));
        } else g->next_check=earlier(g->next_check,u->expires);
    }
    return 1;
}
int hs_permit(hs_gateway *g,uint32_t now,uint32_t epoch,unsigned site,unsigned cap,uint32_t until) {
    if (now<g->now) { hs_stop(g); return 0; }
    if (epoch<=g->epoch) return 0;
    if (!site || site>255 || cap>HS_MAX || !cap || until<=now) {
        hs_stop(g);
        g->epoch=epoch;
        g->now=now;
        return 0;
    }
    hs_stop(g);
    g->epoch=epoch;
    g->now=now;
    g->until=g->next_check=until;
    g->site=site;
    g->cap=cap;
    return 1;
}
static unsigned lookup(hs_gateway *g,uint16_t conn) {
    for (uint32_t left=g->live; left; left&=left-1) {
        unsigned i=first(left);
        if (g->guest[i].conn==conn) return i;
    }
    return HS_MAX;
}
unsigned hs_status(hs_gateway *g,uint32_t now,uint16_t conn) {
    if (!hs_tick(g,now)) return HS_CLOSED;
    unsigned i=lookup(g,conn);
    if (i==HS_MAX) return ((bit(g->cap)-1)&~g->live) ? HS_AVAILABLE : HS_CLOSED;
    if (!g->seats[i].serving) return HS_JOINING;
    return (g->ready&bit(i)) ? HS_BUSY : HS_READY;
}
void hs_close(hs_gateway *g,uint16_t conn) {
    unsigned i=lookup(g,conn);
    if (i<HS_MAX) clear_guest(g,i);
}
static uint32_t deadline(uint32_t now,unsigned seconds,uint32_t end) {
    return end-now<=seconds ? end : now+seconds;
}
unsigned hs_write(hs_gateway *g,uint32_t now,uint16_t conn,int secure,const uint8_t *wire,unsigned len) {
    if (!secure) { hs_close(g,conn); return 0; }
    if (!hs_tick(g,now) || !wire || !len || wire[0]<HS_JOIN || wire[0]>HS_RECEIPT
            || len!=1+size(wire[0])) return 0;
    unsigned i=lookup(g,conn);
    if (wire[0]==HS_JOIN) {
        uint32_t free_slots=(bit(g->cap)-1)&~g->live;
        if (i!=HS_MAX || !free_slots) return 0;
        i=first(free_slots);
        if (!vc_set(&g->vc,i+1,1,g->site)) return 0;
        g->live|=bit(i);
        g->guest[i].conn=conn;
        g->guest[i].until=deadline(now,HS_PENDING_SECONDS,g->until);
    } else if (i==HS_MAX || !g->seats[i].serving || (g->ready & bit(i)) ||
               !vc_send(&g->vc,i+1)) return 0;

    hs_guest *u=&g->guest[i];
    u->kind=wire[0];
    u->sent=0;
    memcpy(u->sealed,wire+1,len-1);
    u->expires=deadline(now,HS_MAX_AGE,u->until);
    g->next_check=earlier(g->next_check,u->expires);
    g->ready|=bit(i);
    return i+1;
}
unsigned hs_pack(hs_gateway *g,uint32_t now,uint8_t *out,unsigned bytes,unsigned limit) {
    if (!hs_tick(g,now) || !out || !limit || !g->ready) return 0;
    if (bytes>HS_MAX_FRAME-HS_ENVELOPE) bytes=HS_MAX_FRAME-HS_ENVELOPE;
    uint32_t mask=g->ready;
    unsigned used=0, lane=g->join_first, joined=0;
    if ((mask&g->lanes[VC_ACTIVE]) && (mask&g->lanes[VC_PENDING]))
        g->join_first^=1;
    while (mask && limit) {
        unsigned id=vc_next_ready(&g->vc,lane,&mask);
        if (!id) {
            lane^=1;
            id=vc_next_ready(&g->vc,lane,&mask);
            if (!id) break;
        }
        unsigned i=id-1;
        mask&=~bit(i);
        hs_guest *u=&g->guest[i];
        unsigned n=size(u->kind);
        if (bytes-used<HS_HEADER+n) {
            // A skipped large record must get first chance in the next grant.
            g->vc.cursor[lane]=i;
            mask&=~g->lanes[lane];
            lane^=1;
            continue;
        }
        vc_seat s=g->seats[i];
        out[used++]=(uint8_t)((u->kind<<4)|id);
        out[used++]=(uint8_t)(s.session>>8);
        out[used++]=(uint8_t)s.session;
        out[used++]=(uint8_t)(s.sequence>>8);
        out[used++]=(uint8_t)s.sequence;
        memcpy(out+used,u->sealed,n);
        used+=n;
        u->sent=1;
        limit--;
        if (lane==VC_PENDING) joined=1;
        if (joined) mask&=~g->lanes[VC_PENDING];
        lane=joined ? VC_ACTIVE : VC_PENDING;
    }
    return used;
}
int hs_finish(hs_gateway *g,uint32_t now,uint32_t epoch,unsigned id,uint32_t token,
              uint32_t address,uint32_t until) {
    if (!hs_tick(g,now) || epoch!=g->epoch || !id || id>g->cap ||
            !(g->ready&bit(id-1))) return 0;
    hs_guest *u=&g->guest[id-1];
    vc_seat s=g->seats[id-1];
    if (!u->sent || token!=(((uint32_t)s.session<<16)|s.sequence)) return 0;
    if (u->kind==HS_JOIN) {
        if (!(address&0x7fff) || until<=now || until>g->until) return 0;
        for (uint32_t left=g->live; left; left&=left-1)
            if (g->guest[first(left)].address==address) return 0;
        if (!vc_accept(&g->vc,id,s.revision)) return 0;
        u->address=address;
        u->until=until;
        g->next_check=earlier(g->next_check,until);
    } else if (address!=u->address) return 0;
    u->sent=u->kind=0;
    memset(u->sealed,0,sizeof(u->sealed));
    g->ready&=~bit(id-1);
    return 1;
}
int hs_route(hs_gateway *g,uint32_t now,uint32_t epoch,unsigned id,unsigned session,uint32_t address) {
    if (!hs_tick(g,now) || epoch!=g->epoch || !id || id>g->cap || !(g->live&bit(id-1)))
        return -1;
    vc_seat s=g->seats[id-1];
    hs_guest *u=&g->guest[id-1];
    return s.serving==g->site && session==s.session && address==u->address ? u->conn : -1;
}

_Static_assert(sizeof(hs_gate)<=112,"tower metadata per hotspot");
unsigned hs_gate_bytes(void) { return sizeof(hs_gate); }

int hs_gate_policy(hs_gate *t,uint32_t epoch,unsigned site,unsigned cap,uint32_t until) {
    if (!epoch || epoch<=t->epoch) return 0;
    memset(t,0,sizeof(*t));
    t->epoch=epoch;
    if (!site || site>255 || !cap || cap>HS_MAX || !until) return 0;
    t->site=site;
    t->cap=cap;
    t->until=until;
    return 1;
}

void hs_gate_drop(hs_gate *t,uint32_t epoch,unsigned id,unsigned session) {
    if (epoch!=t->epoch || !id || id>t->cap) return;
    hs_binding *b=&t->bound[id-1];
    if (session==(b->token>>16)) b->until=0; // retain the replay watermark
}

int hs_gate_check(hs_gate *t,uint32_t now,uint32_t epoch,unsigned site,unsigned id,
                  uint32_t token,unsigned kind,uint32_t address,uint32_t until,int commit) {
    if (epoch!=t->epoch || site!=t->site || !id || id>t->cap || now>=t->until ||
        !(address&0x7fff) || !(token>>16) || kind<HS_JOIN || kind>HS_RECEIPT) return HS_DENY;
    hs_binding *b=&t->bound[id-1];
    if (token<b->token) return HS_DENY;
    if (kind==HS_JOIN) {
        if ((token&65535) || until<=now || until>t->until) return HS_DENY;
        if (token==b->token)
            return b->address==address && now<b->until && until==b->until ? HS_REPEAT : HS_DENY;
        for (unsigned i=0;i<t->cap;i++)
            if (i!=id-1 && t->bound[i].address==address && now<t->bound[i].until) return HS_DENY;
        if (commit) *b=(hs_binding){address,until,token};
    } else {
        if (!(token&65535) || (token>>16)!=(b->token>>16) ||
            now>=b->until || address!=b->address) return HS_DENY;
        if (token==b->token) return HS_REPEAT;
        if (commit) b->token=token;
    }
    return HS_NEW;
}

int hs_unpack(const uint8_t *payload,unsigned bytes,hs_item items[HS_MAX]) {
    if (!items || (bytes && !payload) || bytes>HS_MAX_FRAME-HS_ENVELOPE) return -1;
    unsigned count=0, seen=0, joins=0;
    for (unsigned pos=0;pos<bytes;) {
        if (bytes-pos<HS_HEADER) return -1;
        const uint8_t *p=payload+pos;
        unsigned id=p[0]&15, kind=p[0]>>4;
        if (!id || id>HS_MAX || (seen&bit(id-1)) || kind<HS_JOIN || kind>HS_RECEIPT) return -1;
        seen|=bit(id-1);
        uint32_t token=((uint32_t)p[1]<<24)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<8)|p[4];
        if (!(token>>16) || ((token&65535)==0)!=(kind==HS_JOIN)) return -1;
        if (kind==HS_JOIN && ++joins>1) return -1;
        pos+=HS_HEADER;
        unsigned n=size(kind);
        if (n>bytes-pos) return -1;
        items[count++]=(hs_item){token,id,kind,pos,n};
        pos+=n;
    }
    return (int)count;
}
