// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "status.h"
#include "dormant.h"
#include <stdio.h>
#include <string.h>

int console_byte(console_line *in, char ch, int64_t now) {
    if (in->n && now-in->last>2000000) in->drop=true;
    in->last=now;
    if (ch=='\n' || ch=='\r') {
        int result=USB_NONE;
        in->line[in->n]=0;
        if (!in->drop) {
            if (!strcmp(in->line,"LC INFO")) result=USB_INFO;
            if (!strcmp(in->line,"LC BENCH RX")) result=USB_BENCH;
        }
        *in=(console_line){0};
        return result;
    }
    if (ch<' ' || ch>'~' || in->n>=sizeof in->line-1) in->drop=true;
    else if (!in->drop) in->line[in->n++]=ch;
    return USB_NONE;
}

static int hex(char ch) {
    if (ch>='0' && ch<='9') return ch-'0';
    if (ch>='A' && ch<='F') return ch-'A'+10;
    if (ch>='a' && ch<='f') return ch-'a'+10;
    return -1;
}

static int pair(const char *s) {
    if (*s<'0' || *s>'9' || s[1]<'0' || s[1]>'9') return -1;
    return 10*(s[0]-'0')+s[1]-'0';
}

static void tag(char out[6],const char *s) {
    // Record only the sentence identifier. No fields or coordinates.
    if (strspn(s,"ABCDEFGHIJKLMNOPQRSTUVWXYZ")>=5 && s[5]==',') {
        memcpy(out,s,5);
        out[5]=0;
    } else strcpy(out,"OTHER");
}

static bool decode(navigation *n, int64_t us) {
    char *s=n->line+1, *star=strchr(s,'*');
    if (!star || strlen(star)!=3 || hex(star[1])<0 || hex(star[2])<0) return false;
    unsigned sum=0;
    for (char *p=s;p<star;++p) sum^=(uint8_t)*p;
    if (sum!=(unsigned)(hex(star[1])*16+hex(star[2]))) {
        ++n->checksum;
        return false;
    }
    *star=0;
    char *field[9]={s};
    size_t count=1;
    for (char *p=s;*p && count<9;++p)
        if (*p==',') { *p=0; field[count++]=p+1; }
    // Only Gx GGA and RMC can update a fix. Classify auxiliary talkers separately.
    if (s[0]!='G' && strlen(s)>=4 && strspn(s,"ABCDEFGHIJKLMNOPQRSTUVWXYZ")>=2) {
        ++n->other;
        if (strlen(s)==5) memcpy(n->other_tag,s,6);
        else strcpy(n->other_tag,"OTHER");
        return true;
    }
    if (strlen(s)!=5 || s[0]!='G') return false;
    bool gga=!strcmp(s+2,"GGA"),rmc=!strcmp(s+2,"RMC");
    if (!gga && !rmc) return true;
    if (count<(gga?8u:3u) || strlen(field[1])<6) return false;
    const char *time=field[1];
    int h=pair(time),m=pair(time+2),sec=pair(time+4);
    if (h<0 || h>23 || m<0 || m>59 || sec<0 || sec>59) return false;
    if (time[6] && (time[6]!='.' || !time[7] || strspn(time+7,"0123456789")!=strlen(time+7))) return false;
    unsigned value=(unsigned)(h*3600+m*60+sec);
    if (gga) {
        if (strlen(field[6])!=1 || *field[6]<'0' || *field[6]>'8') return false;
        int sat=pair(field[7]);
        if (*field[7]==0 && *field[6]=='0') sat=0;
        else if (strlen(field[7])!=2 || sat<0) return false;
        n->gga_utc=value;
        n->quality=*field[6]-'0';
        n->sats=sat;
        n->last_gga=us;
        n->gga=true;
        return true;
    } else {
        if (strcmp(field[2],"A") && strcmp(field[2],"V")) return false;
        n->active=*field[2]=='A';
        n->last_rmc=us;
        n->rmc=true;
    }
    if (!n->timed || n->utc!=value) n->advanced=us;
    n->utc=value;
    n->timed=true;
    return true;
}

void nmea_byte(navigation *n, char ch, int64_t us) {
    if (ch=='$') n->used=0;
    else if (!n->used) return;
    if (ch=='\r' || ch=='\n') {
        n->line[n->used]=0;
        char id[6];
        tag(id,n->line+1);
        if (decode(n,us)) ++n->valid;
        else { ++n->bad; strcpy(n->bad_tag,id); }
        n->used=0;
    } else if (n->used>=sizeof(n->line)-1 || ch<' ' || ch>'~') {
        n->line[n->used]=0;
        tag(n->bad_tag,n->line+1);
        n->used=0;
        ++n->bad;
        ++n->overflow;
    } else n->line[n->used++]=ch;
}

void pulse_edge(navigation *n, int64_t us) {
    int64_t dt=us-n->edge;
    if (n->edges && dt>=950000 && dt<=1050000) {
        if (n->intervals<3) ++n->intervals;
    } else n->intervals=0;
    n->edge=us;
    ++n->edges;
}

void snapshot(const navigation *n, int64_t now, size_t internal, size_t minimum,
              size_t external, bool test, unsigned used, panel *o) {
    *o=(panel){.free_k=internal/1024,.low_k=minimum/1024,.external_k=external/1024,
               .used=used,.test=test};
    bool fresh=n->timed && now-n->advanced<2500000;
    bool gga=n->gga && now-n->last_gga<2500000;
    bool active=n->rmc && now-n->last_rmc<2500000 && n->active;
    unsigned gap=(n->utc+86400-n->gga_utc)%86400;
    bool fix=fresh && gga && (gap<=1 || gap==86399) && active && n->quality>=1 && n->quality<=5 && n->sats>0;
    bool seen=n->edges && now-n->edge<1500000;
    bool pps=seen && n->intervals>=3;
    o->pulse=seen && now-n->edge<260000;
    o->guard=internal>=LC_INTERNAL_FLOOR && minimum>=LC_INTERNAL_FLOOR && external>=LC_EXTERNAL_FLOOR;
    o->lock=pps && fix;
    if (fresh && active) snprintf(o->time,sizeof o->time,"%02u:%02u:%02u",
                                  n->utc/3600%24,n->utc/60%60,n->utc%60);
    else strcpy(o->time,"--:--:--");
    if (gga) snprintf(o->gnss,sizeof o->gnss,"%s %02u SAT",fix?"FIX":"SEEK",n->sats%100);
    else strcpy(o->gnss,n->gga?"STALE":n->rmc?"WAIT GGA":n->valid?"SEEK":"NO DATA");
    strcpy(o->pps,pps?"1 HZ":seen?"ACQUIRING":n->edges?"LOST":"WAIT");
    strcpy(o->cell,!o->guard?"LOW MEMORY":!test?"CHECK FAILED":
           !fix?"WAIT GNSS":!pps?"WAIT PPS":"UNASSIGNED");
}
