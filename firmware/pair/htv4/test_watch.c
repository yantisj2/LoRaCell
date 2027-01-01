// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
#include <assert.h>
#include "../../htv4/main/render.c"
#include "main/watch_display.h"

int main(void) {
    uint8_t buf[1026]={0x5a}, idle[1024], last[1024];
    buf[1025]=0xa5;
    watch_view view={.state={.time="12:34:56",.lock=true},.sats=11,.duration=630};
    watch_frame(&view,idle);
    view.active=true;
    for (unsigned pattern=0;pattern<=8;pattern++) {
        view.pattern=pattern;
        for (unsigned sec=0;sec<=view.duration;sec++) {
            view.elapsed=sec;
            view.turns=sec<30?0:(sec-30)*3;
            view.rx=view.turns-view.turns/50;
            watch_frame(&view,buf+1);
            assert(buf[0]==0x5a && buf[1025]==0xa5);
            assert(memcmp(idle,buf+1,sizeof idle));
            assert(!memcmp(idle+256,buf+257,256));
            if (sec) assert(memcmp(last,buf+1,sizeof last));
            memcpy(last,buf+1,sizeof last);
        }
        for (int i=896;i<1024;i++) assert(last[i]&0x80);
    }
    view.active=false;
    watch_frame(&view,buf+1);
    assert(!memcmp(idle,buf+1,sizeof idle));
    return 0;
}
