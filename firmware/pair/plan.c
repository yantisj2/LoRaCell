// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
#include "pair.h"
#include <string.h>

// BW500, preamble 12, explicit header, payload CRC, CR 4/6.
unsigned airtime(unsigned sf, unsigned len) {
    unsigned bits=8*len+36-4*sf+(sf>=7?8:0);
    unsigned blocks=(bits+4*sf-1)/(4*sf);
    return ((sf<7?105:97)+24*blocks)<<(sf-1);
}

static bool word(const char *src, unsigned size, unsigned *value) {
    unsigned n=0;
    while (size--) {
        char ch=*src++;
        unsigned v=(ch>='0' && ch<='9') ? ch-'0' :
                   (ch>='a' && ch<='f') ? ch-'a'+10 : 16;
        if (v>=16) return false;
        n=n*16+v;
    }
    *value=n;
    return true;
}

// USB bench command only. Never accept arbitrary frequencies, power or payloads.
bool decode(plan *p, const char *line, unsigned now) {
    plan a={0};
    // Only the Nordic may request QK6 (one missed beat), QK7 or QK8
    // (receiver-side loss tests). The tower still has the QK5 USB command.
    if (now==86400 && !strncmp(line,"QK",2) && line[2]>='6' && line[2]<='8' && line[3]==' ')
        a.client_mode=line[2]-'0';
    a.watch=!strncmp(line,"QK9 ",4);
    if (a.watch && now==86400) a.client_mode=6;
    if (strlen(line)!=4+1+8+4+8+64 || (memcmp(line,"QK1 ",4) && memcmp(line,"QK3 ",4) &&
        memcmp(line,"QK4 ",4) && memcmp(line,"QK5 ",4) && !a.client_mode && !a.watch) ||
        (line[4]!='U' && line[4]!='D')) return false;
    a.down=line[4]=='D';
    a.tight=line[2]!='1';
    a.carrier=line[2]=='4';
    a.follow=line[2]=='5' || a.client_mode || a.watch;
    if ((a.carrier || a.follow) && !a.down) return false;
    if (!word(line+5,8,&a.start) || !word(line+13,4,&a.count) ||
        !word(line+17,8,&a.id) || !a.id || a.count<1 || a.count>(a.follow?60:MAX_PACKETS) ||
        a.start>=86400 || a.start%10 || (now<86400 && ((a.start+86400-now)%86400<3 ||
        (a.start+86400-now)%86400>20)) || (now>=86400 && (!a.follow || now!=86400))) return false;
    if (a.watch && a.count!=2 && a.count!=7) return false;
    uint32_t seen=0;
    for (unsigned i=0;i<32;i++) {
        unsigned ch;
        if (!word(line+25+i*2,2,&ch) || ch>=32 || (seen&(1u<<ch))) return false;
        a.channel[i]=ch;
        seen|=1u<<ch;
    }
    *p=a;
    return true;
}
