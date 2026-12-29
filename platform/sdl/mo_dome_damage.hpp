// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <cstring>

namespace mo_art {
// All 47 damaged drawings have the same physical bottom (+73), left
// (-70), 125-pixel width and 78 rows of repeated housing. The first
// nine lift heights and the retracted height differ from the intact set.
struct WornDome {
    unsigned phase=0;
    bool rising=false, closing=false;
    explicit operator bool() const { return phase!=0; }
};

inline WornDome wornDome(unsigned cell,const char *clip,unsigned frame,int w,int h) {
    if ((cell!=87 && cell!=101) || !clip || w!=125) return {};
    constexpr int lift[]={140,142,144,146,148,150,151,154,157,165,168,169,169,170,171,170,169,169,168};
    constexpr int hold[]={168,167,167,167,166,167,167,168};
    if (frame>=19 && frame<=37) {
        const bool rise=std::strcmp(clip,"YAPPET_FD")==0;
        if (!rise && std::strcmp(clip,"YAPPET_HD")!=0) return {};
        const unsigned i=rise ? frame-19 : 37-frame;
        if (h==lift[i]) return {i+1,rise,!rise};
    } else if (frame>=8 && frame<=15 && std::strcmp(clip,"YAPPET_GD")==0 && h==hold[frame-8]) {
        return {19+frame-8,false,false};
    } else if (frame==1 && h==136 && std::strcmp(clip,"YAPPET_ED")==0) {
        return {27,false,false};
    }
    return {};
}

// Call after validating the site, underlying damaged body and offsets.
// Flag 2 distinguishes damaged fittings from the intact 149/144 family.
inline void registerWornDome(uint32_t *r,WornDome d,uint32_t team) {
    if (!d || d.phase>27 || !r) return;
    r[2]=149u|(144u<<8)|(d.phase<<17)|(2u<<24);
    r[3]=(team&0xffffffu)|0x38000000u;
}
} // namespace mo_art
