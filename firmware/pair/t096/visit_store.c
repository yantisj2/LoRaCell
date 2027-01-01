// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// T096 only. Little-endian flash. Integrity checks detect accidental damage,
// not malicious flash replacement. Physical access exposes the temporary key.
#include "visit_store.h"
#include "vendor/monocypher.h"
#include <stddef.h>
#include <string.h>

enum { PAGE_BYTES=4096, LIMIT=128, COMMIT=0x31434c56 };
#ifndef VISIT_STORE_TEST
#include <zephyr/drivers/flash.h>
#include <hal/nrf_power.h>
#define PART DT_NODELABEL(visit_partition)
#define BASE DT_REG_ADDR(PART)
BUILD_ASSERT(BASE==0x50000 && DT_REG_SIZE(PART)==PAGE_BYTES);
BUILD_ASSERT(DT_SAME_NODE(DT_GPARENT(PART),DT_NODELABEL(flash0)));
BUILD_ASSERT(DT_REG_ADDR(DT_NODELABEL(code_partition))+
             DT_REG_SIZE(DT_NODELABEL(code_partition))<=BASE);
BUILD_ASSERT(sizeof LC_SOURCE_ID==65);
static const struct device *const storage=DEVICE_DT_GET(DT_MTD_FROM_FIXED_PARTITION(PART));
static uint32_t silicon(unsigned n) {return NRF_FICR->DEVICEID[n];}
static bool fetch(void *dst) {
    return device_is_ready(storage) && !flash_read(storage,BASE,dst,PAGE_BYTES);
}
static bool erase_page(void) {return !flash_erase(storage,BASE,PAGE_BYTES);}
static bool program(unsigned off,const void *p,unsigned n) {
    return off<=PAGE_BYTES && n<=PAGE_BYTES-off && !flash_write(storage,BASE+off,p,n);
}
#endif

typedef struct {
    uint32_t magic,id[2];
    char source[64];
    uint8_t args[38],reserved[2],digest[16];
    uint32_t commit;
} visit_header;
typedef struct {
    uint32_t floor,closed;
    uint8_t digest[16];
    uint32_t commit;
} visit_record;
typedef struct {
    visit_header head;
    visit_record log[LIMIT];
    uint8_t tail[PAGE_BYTES-sizeof(visit_header)-LIMIT*sizeof(visit_record)];
} visit_page;
_Static_assert(sizeof(visit_page)==PAGE_BYTES && sizeof(visit_header)==136 &&
               sizeof(visit_record)==28,"visit layout");

static visit_page page;
typedef struct {uint32_t floor,end; unsigned used; bool closed,blank;} cursor_state;

static bool erased(const void *data,size_t n) {
    const uint8_t *p=data;
    while (n--) if (*p++!=0xff) return false;
    return true;
}

static bool parse(const uint8_t args[38],cursor_state *s) {
    static const uint8_t zero[32];
    uint32_t epoch;
    memcpy(&epoch,args+32,4);
    if (!crypto_verify32(args,zero) || !epoch || epoch>UINT32_MAX-14400-640 ||
        (args[36]&32) || (args[37]!=1 && args[37]!=2 && args[37]!=4)) return false;
    s->floor=epoch;
    s->end=epoch+args[37]*3600u;
    return true;
}

// Each digest includes the previous one, starting with the bound header.
static void chain(uint8_t out[16],unsigned i,const visit_record *r) {
    const uint8_t *prev=i?page.log[i-1].digest:page.head.digest;
    crypto_blake2b_keyed(out,16,prev,16,(const uint8_t *)r,offsetof(visit_record,digest));
}

static bool scan(cursor_state *s) {
    *s=(cursor_state){0};
    if (!fetch(&page)) return false;
    if (erased(&page,sizeof page)) {
        s->blank=true;
        return true;
    }
    visit_header *h=&page.head;
    uint8_t digest[16];
    crypto_blake2b(digest,16,(const uint8_t *)h,offsetof(visit_header,digest));
    if (h->magic!=0x31564c51 || h->commit!=COMMIT ||
        h->id[0]!=silicon(0) || h->id[1]!=silicon(1) ||
        memcmp(h->source,LC_SOURCE_ID,64) || h->reserved[0] || h->reserved[1] ||
        crypto_verify16(digest,h->digest) || !parse(h->args,s)) return false;
    while (s->used<LIMIT) {
        visit_record *r=&page.log[s->used];
        if (erased(r,sizeof *r)) break;
        chain(digest,s->used,r);
        if (s->closed || r->commit!=COMMIT || crypto_verify16(digest,r->digest) ||
            r->closed>1 || r->floor<s->floor || r->floor>s->end+12 ||
            (!r->closed && (r->floor==s->floor || r->floor>=s->end || s->used+1==LIMIT)))
            return false;
        s->floor=r->floor;
        s->closed=r->closed;
        ++s->used;
    }
    size_t n=sizeof page.head+s->used*sizeof(visit_record);
    return erased((const uint8_t *)&page+n,sizeof page-n);
}

static bool finish(bool result) {
    crypto_wipe(&page,sizeof page);
    return result;
}

static bool active(cursor_state *s) {return scan(s) && !s->blank && !s->closed;}
bool visit_initialized(void) {
    cursor_state s;
    return finish(scan(&s) && !s.blank);
}
bool visit_saved(void) {
    cursor_state s;
    return finish(active(&s));
}
bool visit_read(uint8_t args[38],uint32_t *floor,unsigned *used) {
    cursor_state s;
    if (!args || !floor || !used) return false;
    crypto_wipe(args,38);
    *floor=*used=0;
    if (!active(&s)) return finish(false);
    memcpy(args,page.head.args,38);
    *floor=s.floor;
    *used=s.used;
    return finish(true);
}

// Separate final word. Any nonempty torn record poisons the entire page.
static bool commit(unsigned off,const void *p,unsigned len) {
    const uint32_t word=COMMIT;
    return program(off,p,len) && program(off+len,&word,sizeof word);
}

static bool append(cursor_state *s,uint32_t next,bool closing) {
    if (next<s->floor || next>s->end+12 || s->used>=LIMIT) return false;
    closing=closing || next>=s->end || s->used+1==LIMIT;
    visit_record r={.floor=next,.closed=closing};
    chain(r.digest,s->used,&r);
    cursor_state check;
    return commit(sizeof page.head+s->used*sizeof r,&r,offsetof(visit_record,commit)) &&
           scan(&check) && check.used==s->used+1 && check.floor==next && check.closed==closing;
}

bool visit_mark(uint32_t next_start,bool closing) {
    cursor_state s;
    return finish(active(&s) && next_start>s.floor && append(&s,next_start,closing));
}
bool visit_forget(void) {
    cursor_state s;
    return finish(scan(&s) && (s.blank || s.closed || append(&s,s.floor,true)));
}

bool visit_save(const uint8_t args[38]) {
    cursor_state s;
    if (!args || !parse(args,&s) || !scan(&s)) return finish(false);
    if (!s.blank) {
        // Never reset a replay floor for the same key. Revoke before erase.
        if (!crypto_verify32(args,page.head.args) ||
            (!s.closed && !append(&s,s.floor,true)) ||
            !erase_page() || !scan(&s) || !s.blank) return finish(false);
    }
    visit_header *h=&page.head;
    *h=(visit_header){.magic=0x31564c51,.id={silicon(0),silicon(1)}};
    memcpy(h->source,LC_SOURCE_ID,64);
    memcpy(h->args,args,38);
    crypto_blake2b(h->digest,16,(const uint8_t *)h,offsetof(visit_header,digest));
    return finish(commit(0,h,offsetof(visit_header,commit)) && active(&s) &&
                  !s.used && !memcmp(page.head.args,args,38));
}
