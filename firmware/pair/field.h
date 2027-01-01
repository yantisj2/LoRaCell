// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Temporary, pairwise diagnostic access. No flash state or general command interpreter.
#pragma once
#include "vendor/monocypher.h"

enum { VISIT_SECONDS=1800, VISIT_RUNS=8, FIELD_HEADER=13, FIELD_TAG=16 };
typedef struct {
    uint8_t key[32], salt[16], center, max_step;
    uint32_t epoch, earliest, expires, hard_seconds;
    unsigned max_runs;
    int64_t since;
    unsigned used;
    bool listen;
} visit;
static visit field;

static bool field_hex(uint8_t *dst,const char *text,unsigned bytes) {
    for (unsigned i=0;i<bytes*2;i++) {
        unsigned c=(uint8_t)text[i];
        if (c>='0' && c<='9') c-='0';
        else if (c>='a' && c<='f') c-='a'-10;
        else return false;
        dst[i/2]=(i%2)?dst[i/2]*16+c:c;
    }
    return true;
}

// Top two bits carry a drive step. Zero keeps the original field encoding.
// A capped visit and a non-default activation each fail on older decoders.
static bool field_length(uint8_t size) {
    return (size & 63)==DIAG_LINK || (size & 63)==DIAG_LEN;
}

// Local provisioning, once per walk. Host UTC only bounds freshness to
// seconds. No PPS or wall clock participates in scheduling a client TX.
static bool field_load(const char *cmd,bool tower,int64_t clock_us) {
    visit v={0};
    uint8_t args[54]={0};
    bool ok=false;
    unsigned pos=tower?89:4;
    unsigned bytes=tower?53:37;
    bool extended=strlen(cmd)==pos+2*bytes+2;
    if (extended) ++bytes;
    if (strlen(cmd)!=pos+2*bytes || !field_hex(args,cmd+pos,bytes)) goto done;
    if (!crypto_verify32(args,v.key)) goto done;
    memcpy(v.key,args,32);
    memcpy(&v.epoch,args+32,4);
    if (!v.epoch || v.epoch>UINT32_MAX-14400-640) goto done;
    if (tower) {
        char plan_text[90];
        memcpy(plan_text,cmd,89);
        plan_text[89]=0;
        // Only the authenticated field path can use arbitrary bounded
        // counts. Leave local QK9's two existing durations unchanged.
        plan_text[2]=extended?'5':'9';
        if ((args[53]&~7u)) goto done;
        if (!field_length(args[36]) || !decode(&job,plan_text,nav.utc) ||
            job.start!=v.epoch%86400 || job.count<2) goto done;
        job.watch=true;
        job.pattern=args[53]&3;
        job.last_visit=(args[53]&4)!=0;
        memcpy(v.salt,args+37,16);
        job.field_bytes=args[36]&63;
        job.client_step=args[36]>>6;
    } else {
        if (args[36]&32) goto done;
        v.center=args[36]&31;
        v.max_step=args[36]>>6;
        if (extended && args[37]!=1 && args[37]!=2 && args[37]!=4) goto done;
        v.hard_seconds=extended?args[37]*3600u:VISIT_SECONDS;
        v.max_runs=extended?128:VISIT_RUNS;
        v.expires=VISIT_SECONDS;
        v.since=clock_us;
        v.listen=true;
    }
    field=v;
    ok=true;
done:
    crypto_wipe(&v,sizeof v);
    crypto_wipe(args,sizeof args);
    return ok;
}

static bool field_ready(int64_t clock_us) {
    if (!field.listen) return false;
    int64_t dt=clock_us-field.since;
    if (dt<0 || dt>=INT64_C(1000000)*field.expires || field.used>=field.max_runs) {
        crypto_wipe(&field,sizeof field);
        return false;
    }
    return field.epoch+dt/1000000>=field.earliest;
}

static void field_nonce(uint8_t nonce[24],const uint8_t salt[16],uint32_t id,
                        unsigned seq,bool ack,bool tower) {
    memcpy(nonce,salt,16);
    memcpy(nonce+16,&id,4);
    nonce[20]=seq;
    nonce[21]=seq>>8;
    nonce[22]=ack?1:0;
    nonce[23]=tower?'H':'T';
}

// Bench stop-and-echo. Bind both echoes to the authenticated session and
// absolute turn. 0xff means no prior observation. Only 104-byte frames
// carry these 20 bytes in existing padding. No new transmission grant.
enum { FIVE_NONE=255, FIVE_MAGIC=0x51 };
static uint8_t five_seen, five_returned, five_round, five_link[DIAG_LINK];

static void five_reset(void) {
    five_seen=five_returned=five_round=FIVE_NONE;
}
static bool five_slot(unsigned n) {
    return job.field_bytes && job.pattern==3 && n/30>=QK_TRAIN &&
           (n%15==7 || n%15==12);
}
static unsigned five_index(unsigned n) {
    return n/15-2*QK_TRAIN;
}
static void five_log(unsigned n) {
    static const char hex[]="0123456789abcdef";
    unsigned p=snprintf(line,sizeof line,"F %08x %u %u %u ",job.id,n,five_returned,five_round);
    for (unsigned i=0;i<DIAG_LINK;i++) {
        line[p++]=hex[five_link[i]>>4];
        line[p++]=hex[five_link[i]&15];
    }
    line[p]=0;
    emit(line);
}

// Header and session salt are public. Encrypted initial carrier contains
// UTC start, duration, report size and the complete validated hop order.
static void field_seal(uint8_t *buf,unsigned len,unsigned n,bool ack) {
    bool first=n==0 && !ack;
    unsigned clear=ack?0:first?29:FIELD_HEADER;
    uint8_t nonce[24];
    if (first) {
        memcpy(buf+13,field.salt,16);
        memcpy(buf+29,&field.epoch,4);
        buf[33]=job.count | (job.pattern<<6);
        buf[34]=job.field_bytes | (job.client_step<<6) | job.last_visit;
        memcpy(buf+35,job.channel,32);
    }
    if (!ack && five_slot(n) && len==104) {
        buf[13]=FIVE_MAGIC;
        buf[14]=five_index(n);
        buf[15]=five_seen;
        buf[16]=five_returned;
        if (!master) memcpy(buf+17,diag_current,DIAG_LINK);
    }
    field_nonce(nonce,field.salt,job.id,n,ack,master);
    crypto_aead_lock(buf+clear,buf+len-FIELD_TAG,field.key,nonce,
                     buf,clear,buf+clear,len-FIELD_TAG-clear);
}

// One successful open consumes the start time even if training later fails.
// Ignore unauthenticated data before it reaches the estimator, state or logs.
static bool field_open(uint8_t *buf,unsigned len,unsigned n,bool ack) {
    bool first=n==0 && !ack;
    unsigned clear=ack?0:first?29:FIELD_HEADER;
    if (len<clear+FIELD_TAG || (first && (master || len!=108))) return false;
    uint8_t nonce[24];
    uint32_t id=job.id;
    if (first) memcpy(&id,buf+9,4);
    field_nonce(nonce,first?buf+13:field.salt,id,n,ack,!master);
    if (crypto_aead_unlock(buf+clear,buf+len-FIELD_TAG,field.key,nonce,buf,clear,
                           buf+clear,len-FIELD_TAG-clear)) return false;
    if (ack) return true;
    if (buf[0]!='L' || buf[1]!='C' || buf[2]!=10 || buf[3] || buf[4]!=1 ||
        buf[5]!=slot_sf(n) || buf[6]!=job.channel[qk_channel(n,false)] ||
        buf[7]+256u*buf[8]!=n || memcmp(&id,buf+9,4)) return false;
    if (first) {
        uint32_t start,seen=0;
        memcpy(&start,buf+29,4);
        unsigned count=buf[33]&63, pattern=buf[33]>>6;
        if (!field_ready(now) || !id || start%10 || start<field.earliest ||
            count<2 || count>QK_LIMIT || !field_length(buf[34]&0xfe) ||
            (buf[34]>>6)>field.max_step || buf[35]!=field.center)
            return false;
        int64_t dt=now-field.since;
        int64_t skew=((int64_t)start-field.epoch)*1000000-dt;
        if (skew < -2000000 || skew > 2000000 ||
            dt+((count+QK_TRAIN)*10+2)*INT64_C(1000000)>field.hard_seconds*INT64_C(1000000))
            return false;
        for (unsigned i=35;i<67;i++) {
            if (buf[i]>=32 || (seen&(1u<<buf[i]))) return false;
            seen|=1u<<buf[i];
        }
        job.start=start%86400;
        job.id=id;
        job.count=count;
        job.field_bytes=buf[34]&62;
        job.pattern=pattern;
        job.last_visit=(buf[34]&1)!=0;
        job.client_step=buf[34]>>6;
        memcpy(job.channel,buf+35,32);
        memcpy(field.salt,buf+13,16);
        field.earliest=start+(count+QK_TRAIN)*10+12;
        // A fresh, accepted activation renews listening. The locally
        // provisioned absolute stop and run counter can never increase.
        uint32_t renewed=(uint32_t)(dt/1000000)+VISIT_SECONDS;
        field.expires=renewed<field.hard_seconds?renewed:field.hard_seconds;
        ++field.used;
        if (job.last_visit) field.max_runs=field.used;
        memset(follow.feedback,0,sizeof follow.feedback);
    } else if (n%30==0) {
        if (n/30==QK_TRAIN && (buf[25]!=0xd1 || buf[26]!=job.count-1)) return false;
        memcpy(follow.feedback,buf+13,sizeof follow.feedback);
    } else if (five_slot(n)) {
        if (len!=104 || buf[13]!=FIVE_MAGIC || buf[14]!=five_index(n) ||
            (buf[15]!=FIVE_NONE && buf[15]>=buf[14]+(!master)) ||
            (buf[16]!=FIVE_NONE && (buf[15]==FIVE_NONE || buf[16]>=buf[15]+master)))
            return false;
        if (master) {
            if (buf[17]!=0x11 || buf[18]!=(uint8_t)id || buf[19]!=n/30 ||
                (buf[20]&0xf8)!=field_echo()) return false;
            memcpy(five_link,buf+17,DIAG_LINK);
        }
        five_seen=buf[14];
        five_returned=buf[15];
        five_round=buf[16];
    } else if (diag_slot(n)) {
        if (buf[13]!=0x11 || buf[14]!=(uint8_t)id || buf[15]!=n/30-1 ||
            (buf[16]&0xf8)!=field_echo()) return false;
        memcpy(diag_pending,buf+13,job.field_bytes);
    }
    return true;
}
