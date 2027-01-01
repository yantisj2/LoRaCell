// Copyright (c) 2026 Jonathan Yantis. SPDX-License-Identifier: MIT
// Host-only. Query the compiled fit, before releasing the next carrier.
// PPS observations are withheld from the fit and scored by the caller.
#include "pair.h"
#include "follower.h"
#include <stdio.h>
#include <assert.h>

int main(void) {
    follower f={0};
    unsigned b,ok,raw,lag[3],expected=0;
    while (scanf("%u%u%u%u%u%u",&b,&ok,&raw,&lag[0],&lag[1],&lag[2])==6) {
        assert(b==expected++ && b<QK_LIMIT+QK_TRAIN && ok<=1);
        if (b>=QK_TRAIN && f.coast==b) {
            printf("%u",b);
            for (unsigned n=30*b+1;n<30*b+30;n++) {
                unsigned us=qk_offset(n);
                if (!(n%2)) us+=airtime(qk_sf(n),qk_size(n))+30000;
                uint64_t when=(n/3)*UINT64_C(1000000000)+(uint64_t)us*1000, stamp;
                assert(qk_inverse(&f.fit,when,&stamp));
                printf(" %u",(unsigned)stamp);
            }
            puts("");
        }
        f.coast=0;
        if (ok) assert(qk_anchor(&f,b,raw,lag));
    }
    return !feof(stdin) || expected<QK_TRAIN+1;
}
