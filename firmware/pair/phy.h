// Copyright (c) 2027 Jonathan Yantis. SPDX-License-Identifier: MIT
// Field PHY trials only. Keep pilots, delayed reports and five-second echoes.
#pragma once
#include "follower.h"

enum { PHY_SR=5, PHY_MR=6, PHY_LR=7 };
static inline bool phy_probe(unsigned pattern,unsigned n) {
    unsigned j=n%30;
    return pattern>=PHY_SR && pattern<=PHY_LR && j>1 && j%15!=7 && j%15!=12;
}
static inline unsigned phy_sf(unsigned pattern,unsigned n) {
    // tools/loracell_active.py SPREAD, in short / mixed / range order.
    static const uint8_t sf[3][3]={{5,7,8},{7,8,9},{8,9,10}};
    unsigned j=n%30;
    if (phy_probe(pattern,n)) return sf[pattern-PHY_SR][j%3];
    if (pattern>=PHY_SR && j) return 8;
    bool swap=pattern==1 || (pattern==2 && (n/30)%2==0);
    return qk_sf(swap && (j==7 || j==9)?n-j+(16-j):n);
}
static inline unsigned phy_size(unsigned pattern,unsigned n) {
    // Bound the longer waveforms to the existing turn and beat budgets.
    return phy_probe(pattern,n)?(n%3?40:64):qk_size(n);
}
