// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Standalone bounds and lifetime test. No RF simulation or board access.
#include "dormant.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef NDEBUG
#error Assertions required
#endif

static void exercise(unsigned limit) {
    size_t bytes = lc_map_bytes(limit);
    lc_map *m = malloc(bytes);
    uint8_t *scratch = malloc(LC_METER_SCRATCH);
    // One double position and five singles for each of 16 primary rows.
    unsigned rounds = (limit+95)/96, next = 1;
    assert(lc_map_init(m,bytes,limit,7,rounds,0,1,160));
    for (unsigned row=1; row<18 && next<=limit; ++row) {
        if (row==9) continue;
        for (unsigned col=0; col<7 && next<=limit; col+=(col ? 1 : 2)) {
            uint16_t ids[48];
            unsigned n=0;
            while (n<rounds && next<=limit) ids[n++]=next++;
            assert(lc_map_add(m,row,col,col ? 1 : 2,row%rounds,ids,n));
        }
    }
    assert(next==limit+1 && lc_map_seal(m,scratch,LC_METER_SCRATCH));
    free(scratch);

    unsigned first=0, duplicates=0;
    for (unsigned cycle=1; cycle<=1095; ++cycle) {
        unsigned before=first;
        for (unsigned phase=0; phase<LC_ROTATION; ++phase) {
            uint32_t epoch=cycle*LC_ROTATION+phase;
            for (unsigned row=1; row<18; ++row) {
                for (unsigned col=0; col<7; ++col) {
                    lc_turn turn;
                    if (!lc_turn_at(m,epoch,row,col,&turn)) continue;
                    assert(turn.cycle==cycle+1 && turn.id==turn.slot+1 && turn.id<=limit);
                    int rc=lc_accept(m,epoch,row,col,turn.id,1,turn.cycle,1);
                    assert(rc==(turn.attempt==0));
                    first+=rc;
                    duplicates+=1-rc;
                }
            }
        }
        assert(first-before==limit);
    }
    printf("%u owners, %zu bytes, %u first, %u repeat decodes\n",limit,bytes,first,duplicates);
    free(m);
}

int main(void) {
    exercise(LC_METER_DEFAULT);
    exercise(LC_METER_MAX);
    return 0;
}
