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

// This fixture exercises the USB-only, volatile screen path. A reference
// to persistent state other than the boot probe is a test failure.
bool visit_saved(void) {return false;}
bool visit_save(const uint8_t args[38]) {(void)args;abort();}
bool visit_read(uint8_t args[38],uint32_t *floor,unsigned *used) {
    (void)args; (void)floor; (void)used; abort();
}
bool visit_mark(uint32_t next,bool close) {(void)next; (void)close; abort();}
bool visit_forget(void) {abort();}
void recovery_restart(void) {abort();}
