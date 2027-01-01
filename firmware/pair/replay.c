// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Host-only time and SPI boundary for the actual schedule. No USB or radio.
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "pair.c"

typedef struct {
    uint32_t pll,start,finish;
    unsigned len,sf;
    uint8_t bytes[LONGEST];
} frame;

static frame wire[MAX_PACKETS][2], current;
static uint32_t t, stops, high;
static unsigned pass, faults, previous_utc;
static int flags;
static unsigned later, end_flags;
static bool off;
static const frame *received;

uint32_t fine_local(void) {return t*16u;}
uint32_t fine_radio(void) {return high*(master?80u:16u);}
uint32_t fine_pps(void) {return edge()*(master?80u:16u);}
uint32_t tick(void) {return t+=5;}
uint32_t edge(void) {
    if (faults==2 && t>12000000) return 12000000;
    return t/1000000*1000000;
}
void pair_idle(void) {t+=1000;}
bool dio(void) {return high && t>=high;}
int input(void) {return -1;}
void display(const panel *s,bool busy) {}
void restore(void) {}
void radio_off(void) {off=true;}
bool select_radio(bool tx) {return !off;}
bool physical_init(void) {off=false;return true;}
void emit(const char *s) {
    if (!strncmp(s,"END ",4)) {
        assert(off);
        assert(strstr(s,faults==2?" PPS":" OK"));
        stops++;
    }
    if (pass) printf("%c %s\n",master?'H':'T',s);
}

static void sentence(const char *body) {
    unsigned x=0;
    for (const char *p=body;*p;p++) x^=*p;
    char buffer[80];
    snprintf(buffer,sizeof buffer,"$%s*%02X\r\n",body,x);
    for (char *p=buffer;*p;p++) gnss(*p);
}
void service(void) {
    unsigned utc=t/1000000;
    if (previous_utc==utc || t%1000000<220000) return;
    previous_utc=utc;
    char b[64];
    snprintf(b,sizeof b,"GPGGA,00%02u%02u,,,,,1,09,",utc/60,utc%60);
    sentence(b);
    snprintf(b,sizeof b,"GNRMC,00%02u%02u,A,",utc/60,utc%60);
    sentence(b);
}

bool transfer(const uint8_t *d,uint8_t *rx,unsigned n,uint32_t target,sample *stamp) {
    assert(!off);
    memset(rx,0,n);
    switch (d[0]) {
        case 0x11:rx[2]=1;break;
        case 0x02:
            if (d[2]==16) {high=later;flags=end_flags;}
            else {high=0;flags=0;}
            break;
        case 0x86:current.pll=(uint32_t)d[1]<<24|d[2]<<16|d[3]<<8|d[4];break;
        case 0x8b:current.sf=d[1];assert(d[2]==6 && (d[3]==2 || d[3]==3) && !d[4]);break;
        case 0x8c:current.len=d[4];assert(d[2]==12 && d[3]==0 && d[5]==1 && d[6]==0);break;
        case 0x0e:assert(n-2+d[1]<=current.len);memcpy(current.bytes+d[1],d+2,n-2);break;
        case 0x82: case 0x83: {
            assert(n==4 && d[1]==0 && d[2]==0x32 && !d[3]);
            unsigned seq=slot-1,ack=current.len==RECEIPT;
            unsigned width=length(seq)==108?112768:airtime(current.sf,length(seq));
            uint32_t at=10000000+seq*500000+80000+ack*(job.tight?width+30000:260000);
            assert(stamp && target>t && target==at-(d[0]==0x82?15000:0));
            t=target;
            frame *p=&wire[seq][ack];
            if (d[0]==0x83) {
                current.start=t;
                current.finish=t+(ack?airtime(current.sf,current.len):width)+80;
                if (pass==2) assert(!memcmp(current.bytes,p->bytes,current.len));
                *p=current;
                flags=1;
                high=current.finish;
            } else if (p->len) {
                assert(p->start>t && p->finish<t+200000 && p->pll==current.pll &&
                       p->len==current.len && p->sf==current.sf);
                flags=(faults==1 && seq==6 && !ack)?0x42:2;
                high=p->finish+50;
                if (faults==1 && seq==8 && ack) high=0;
                if (job.tight && high) {
                    later=high;end_flags=flags;flags=0x10;
                    high=p->start+2000;
                }
                received=p;
            }
            break;
        }
        case 0x12:rx[3]=dio()?flags:0;break;
        case 0x13:rx[2]=received->len;break;
        case 0x14:rx[2]=146;rx[3]=21;break;
        case 0x1e:
            assert(n-3+d[1]<=received->len);
            memcpy(rx+3,received->bytes+d[1],n-3);
            if (faults==1 && slot==8) rx[6]^=1;
            break;
    }
    return true;
}

int main(int argc,char **argv) {
    assert(argc==3);
    faults=atoi(argv[2]);
    // First record the independent source transmissions. Replay those at
    // the destination. Then replay only its actual replies at the source.
    for (pass=0;pass<3;pass++) {
        t=0;prev=last_edge=0;now=0;slot=0;nav=(navigation){0};
        high=previous_utc=0;off=true;
        while (t<5800000) {pump();pair_idle();}
        assert(locked() && decode(&job,argv[1],nav.utc) && job.start==10);
        master=pass==1?!job.down:job.down;
        execute();
        assert(stops==pass+1 && !job.id);
    }
    return 0;
}
