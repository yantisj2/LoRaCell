// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Run the actual client screen hooks in the scheduler fixture. No Zephyr I/O.
#define __ZEPHYR__ 1
#define main radio_main
#include "carrier_replay.c"
#undef main
static unsigned paints;
void lamps_show(const field_panel *p) {
    if (master) return;
    uint8_t pixels[6400];
    lamps_paint(p,"TC-00",pixels);
    for (unsigned i=0;i<sizeof pixels;i++)
        assert((pixels[i]&15)<12 && (pixels[i]>>4)<12);
    // Charge the full deadline, even when a real screen would retire early.
    t+=60000;
    ++paints;
}
int main(int argc,char **argv) {
    int rc=radio_main(argc,argv);
    if (!master && mode==10) {
        assert(face.state==COMPLETE && face.beat==face.beats);
        assert(face.good==14*face.beats && face.returned==15*face.beats);
        assert(paints==2+4*face.beats);
    }
    if (!master && mode==11) {
        assert(face.state==COMPLETE && face.beat==face.beats);
        assert(face.good==14*(face.beats-1)-1);
        assert(face.returned==15*(face.beats-1)-3);
    }
    return rc;
}
