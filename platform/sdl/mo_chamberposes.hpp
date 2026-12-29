// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstring>
namespace mo_art {
// Six states of the separate four-bar signal at the back of the dome.
inline unsigned chamberSignal(const char *clip,unsigned n,int w,int h) {
    return clip && w==25 && h==17 && n<6 && std::strcmp(clip,"GACSPH_B")==0 ? 46+n : 64;
}
// The damage bank begins immediately after its paired normal track.
// The pressure housing anchors at (+46,+26) on a 100 by 85 body.
// The A caps disappear on this state. Its position is never inferred.
inline unsigned damagedChamberPhase(const char *clip,unsigned n,int w,int h) {
    if (!clip || w!=128 || h!=82) return 64;
    if (n==1 && !std::strcmp(clip,"GACSPH_ED")) return 0;
    if (n>=12 && n<24 && !std::strcmp(clip,"GACSPH_FD")) return n-12+1;
    if (n>=6 && n<12 && !std::strcmp(clip,"GACSPH_GD")) return n-6+13;
    if (n>=15 && n<30 && !std::strcmp(clip,"GACSPH_HD")) return n-15+19;
    return 64;
}
// Only the normal Chronosphere tracks. A separate track at the same
// dimensions is not evidence of a new live phase. The shadow bank,
// damaged variants and independent B lamp are outside this contract.
inline unsigned chamberPhase(const char *clip,unsigned n,int w,int h) {
    if (!clip) return 64;
    if (w==128 && h==82) {
        if (n==0 && std::strcmp(clip,"GACSPH_E")==0) return 0;
        if (n<12 && std::strcmp(clip,"GACSPH_F")==0) return n+1;
        if (n<6 && std::strcmp(clip,"GACSPH_G")==0) return n+13;
        if (n<15 && std::strcmp(clip,"GACSPH_H")==0) return n+19;
    } else if (w==69 && h==46 && n<12 && std::strcmp(clip,"GACSPH_A")==0) return n+34;
    return 64;
}
}
