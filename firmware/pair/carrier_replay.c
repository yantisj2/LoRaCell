// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Exercise the firmware scheduler with a 2 ppm client oscillator. No device IO.
#include <assert.h>
#include <stdlib.h>
#include <unistd.h>
#include "pair.c"
static unsigned t,mode,current_sf,current_cr,len,pll,flags,later,go,mark;
static bool off;
static int radio_drive=100;
static FILE *wire;
static uint8_t frame[LONGEST];
static int air=-1;
static void exchange_bytes(bool send) {
    size_t i=0;
    while (i<len) {
        ssize_t k=send?write(air,frame+i,len-i):read(air,frame+i,len-i);
        assert(k>0);
        i+=k;
    }
}

static uint32_t local(unsigned us) {
    return master?us*80u:(uint32_t)(us*16u+(uint64_t)us*32/1000000+2134567890);
}
uint32_t fine_pps(void) {
    // The tower's PPS is always present. Client alternatives are shifted or absent.
    if (!master && mode==2) return 0;
    return local(t/1000000*1000000)+(!master && mode==1?1280:0);
}
uint32_t edge(void) {assert(master);return t/1000000*1000000;}
uint32_t tick(void) {return t+=5;}
uint32_t fine_radio(void) {return mark;}
uint32_t fine_local(void) {return local(t);}
bool dio(void) {return go && t>=go;}
void pair_idle(void) {t+=1000;}
int input(void) {return -1;}
void display(const panel *p,bool a) {}
void restore(void) {}
bool physical_init(void) {return true;}
bool select_radio(bool tx) {return !off;}
void radio_off(void) {off=true;}
void emit(const char *s) {puts(s);}
static void nmea(const char *s) {
    unsigned x=0;
    for (const char *a=s;*a;a++) x^=*a;
    char b[96];snprintf(b,sizeof b,"$%s*%02X\r\n",s,x);
    for (const char *a=b;*a;a++) gnss(*a);
}
void service(void) {
    if (!master) return;
    static unsigned last;
    unsigned u=t/1000000;
    if (last==u || t%1000000<200000) return;
    last=u;
    char b[96];
    snprintf(b,sizeof b,"GPGGA,00%02u%02u,,,,,1,09,",u/60,u%60);nmea(b);
    snprintf(b,sizeof b,"GNRMC,00%02u%02u,A,",u/60,u%60);nmea(b);
}
bool transfer(const uint8_t *d,uint8_t *rx,unsigned size,uint32_t target,sample *s) {
    assert(!off);
    memset(rx,0,size);
    switch (d[0]) {
        case 0x8e:
            assert(size==3 && d[2]==2);
            radio_drive=(int8_t)d[1];
            assert(radio_drive==LC_PAIR_DBM || (!LC_FIELD_BUILD && !master && field.used && field.listen &&
                   job.client_step<=field.max_step && radio_drive==-9+3*job.client_step));
            break;
        case 0x11:rx[2]=1;break;
        case 0x02:
            if (d[2]==16) {go=later;flags=2;mark=local(later);}
            else {go=0;flags=0;}
            break;
        case 0x86:pll=(uint32_t)d[1]<<24|d[2]<<16|d[3]<<8|d[4];break;
        case 0x8b:
            current_sf=d[1];current_cr=d[3];
            assert(d[2]==6 && !d[4]); // BW500, LDRO off
            break;
        case 0x8c:
            assert(!d[1] && d[2]==12 && !d[3] && d[5]==1 && !d[6]);
            len=d[4];break;
        case 0x0e:memcpy(frame+d[1],d+2,size-2);break;
        case 0x82:case 0x83: {
            assert(s && (int32_t)(target-t)>0);
            t=target;
            unsigned n=0;
            bool ack=len==RECEIPT;
            if (t>10000000) {
                unsigned sec=(t-10000000)/1000000;
                unsigned k=t%1000000;
                n=sec*3+(k<310000?0:k<610000?1:2);
            }
            unsigned b=n/30;
            bool tx=d[0]==0x83;
            unsigned ch=job.channel[qk_channel(n,ack)];
            assert(pll==(((uint64_t)(902600000u+800000u*ch)<<25)+16000000)/32000000);
            assert(current_sf==slot_sf(n) && len==(ack?16:length(n)));
            // Independent of the transmitter's length-based selection.
            assert(current_cr==((!ack && n%540==0)?3:2));
            unsigned span=carrier(n)&&len==108?112768:airtime(current_sf,len);
            unsigned at=10000000+(n/3)*1000000+qk_offset(n)+(ack?airtime(current_sf,length(n))+30000:0);
            assert(tx==(master==((!slot_uplink(n))!=ack)));
            if (tx || n) {
                int dt=(int)(s->target_tick-local(at-(tx?0:15000)));
                assert(abs(dt)<=(master?80:(tx?16:2560)));
            }
            // Socket-only fault fixture, never linked into either device.
            // Lost pilots 5 and 6 leave one holdover and one silent client
            // frame. A missing data packet has no conditional response.
            bool silent=mode==11 && b==6 && n%30;
            bool damaged=mode==11 && (n==112 || n==132 || n==211);
            bool no_return=damaged && ack;
            assert(!silent || master);
            assert(!no_return || !tx);
            if (tx) {
                assert(radio_drive==(master?LC_PAIR_DBM:LC_TX_DBM(job.client_step)));
                if (air>=0) {if (!silent) exchange_bytes(true);}
                else {
                assert(frame[0]=='L' && frame[1]=='C' && frame[2]==5 && frame[3]==ack);
                assert(frame[7]+256u*frame[8]==n);
                if (!ack && diag_slot(n)) assert(fwrite(frame,len,1,wire)==1);
                }
                s->fired=s->target_tick;
                s->close=1;
                go=at+span+210;mark=local(go);flags=1;
            } else {
                memset(frame,0,sizeof frame);
                if (air>=0) {
                    if (silent || no_return) return true;
                    exchange_bytes(false);
                    if (mode==11) {
                        if (n==150 || n==180 || (n==115 && ack)) return true;
                        if (damaged) frame[len-1]^=1; // wrong tag with good CRC
                    }
                }
                else {
                uint8_t header[]={'L','C',5,ack,1,current_sf,ch,n,n>>8};
                memcpy(frame,header,9);memcpy(frame+9,&job.id,4);
                for (unsigned j=13;j<len;j++)frame[j]=n*17+(j+2)*29+current_sf;
                if (!ack && diag_slot(n)) assert(fread(frame,len,1,wire)==1);
                if (carrier(n)) {
                    if (job.watch && b==QK_TRAIN && mode!=9) {
                        frame[25]=0xd1;frame[26]=job.count-1;
                    }
                    unsigned lags[3]={210000,210000,210000};
                    if (mode==4 && b==4) lags[0]=0;
                    memcpy(frame+13,lags,sizeof lags);
                    if (mode==3 && b==4) return true;
                    if (mode==6 && b==5) return true; // genuine timeout
                    if (mode==7 && b==5) frame[9]^=1; // conflicting session
                    if (mode==8 && (b==5 || b==6)) return true;
                    if (mode==5 && b==0) return true;
                }
                }
                unsigned delay=carrier(n)?qk_path(b):2000000;
                go=at+210+delay/1000;
                mark=local(at+210)+qk_ticks(delay);
                later=at+span+250;
                flags=16;
            }
            break;
        }
        case 0x12:rx[3]=dio()?flags:0;break;
        case 0x13:rx[2]=len;break;
        case 0x1e:memcpy(rx+3,frame+d[1],size-3);break;
    }
    return true;
}
int main(int argc,char **argv) {
    assert(argc==4 || argc==5);
    master=argv[1][0]=='H';
    mode=atoi(argv[2]);
    if (master) while (t<5800000) {pump();pair_idle();}
    else t=5000000;
    if (mode==10 || mode==11) {
        assert(argc==5);
        air=atoi(argv[4]);
        assert(field_load(argv[3],master,t));
        if (!master) {
            job=(plan){.follow=true,.tight=true,.down=true,.watch=true,.client_mode=6,
                       .field_bytes=DIAG_LINK,.count=7};
            job.channel[0]=field.center;
        }
        execute();
        assert(off && (master || field.used==1 || !field.listen));
        return 0;
    }
    if (argv[3][2]>'5' && argv[3][2]<'9') assert(!master && !decode(&job,argv[3],6));
    assert(decode(&job,argv[3],master?nav.utc:86400));
    assert(job.follow && job.start==10);
    if (job.watch) {
        assert(argc==5);
        wire=fopen(argv[4],master?"rb":"wb");
        assert(wire);
    }
    execute();
    if (wire) assert(fclose(wire)==0);
    assert(off);
    return 0;
}
