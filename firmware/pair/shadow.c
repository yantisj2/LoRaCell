// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Replay only. Query lines contain the local counter, never a PPS label.
#include "shadow.h"
#include <assert.h>
#include <stdio.h>
#include <inttypes.h>
int main(void) {
    lc_shadow fit={0};
    uint64_t tick,ns;
    char kind;
    while (scanf(" %c %" SCNu64,&kind,&tick)==2) {
        if (kind=='A') {
            if (scanf("%" SCNu64,&ns)!=1 || !lc_observe(&fit,tick,ns)) return 2;
        } else if (kind=='Q') {
            if (lc_predict(&fit,tick,&ns)) printf("%" PRIu64 "\n",ns);
            else puts("-");
        } else return 3;
    }
    return !feof(stdin);
}
