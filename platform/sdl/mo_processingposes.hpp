// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_mercuryposes.hpp"
#include "mo_mounts.hpp"
namespace mo_art {
// The original unloading animation is a separate depth-tested layer. The
// offsets and phase here identify measured production frames, including the damaged dish.
// The original x/y in the animation bank is unchanged, including the zoom.
inline unsigned processingPose(unsigned cell,const char *clip,unsigned n,int w,int h) {
    constexpr unsigned inactive=124;
    if (!clip) return inactive;
    if (cell==22) {
        if (n<6 && w==33 && h==36 && !std::strcmp(clip,"GASPST_B"))return 113+n;
        unsigned i=mercuryPhase(clip,n,w,h);
        return i<16 ? i : inactive;
    }
    if (cell==79 && n<8 && w==100 && h==(n==0 ? 130:92) && !std::strcmp(clip,"YAWEAP_A"))
        return 16+n;
    if (cell==18 && n<3) {
        static constexpr int dims[][2]={{19,23},{29,27},{41,30}};
        static constexpr const char *names[]={"GAREFNL1","GAREFNL2","GAREFNL3"};
        for(unsigned j=0;j<3;++j)
            if (w==dims[j][0] && h==dims[j][1] && !std::strcmp(clip,names[j]))
                return 24+3*j+n;
    }
    if (cell==48 && n<3 && w==71 && h==63) {
        static constexpr const char *names[]={"NAREFNL1","NAREFNL2","NAREFNL3","NAREFNL4"};
        for(unsigned j=0;j<4;++j)
            if (!std::strcmp(clip,names[j]))return 33+3*j+n;
    }
    if (cell==105 && n<8) {
        static constexpr const char *names[]={"FAREFNL1","FAREFNL2","FAREFNL3","FAREFNL4"};
        for(unsigned j=0;j<4;++j)
            if (w==(j ? 45:128) && h==(j ? 45:87) && !std::strcmp(clip,names[j]))
                return 45+8*j+n;
    }
    if (cell==77 && n<12) {
        constexpr unsigned char heights[]={172,171,171,172,171,172,176,176,177,176,171,170};
        // Only the longest two share an ordinal. Their widths are disjoint.
        if (h==heights[n]) {
            if (w==140 && !std::strcmp(clip,"YARIREFN_A"))return 77+n;
            if (w==140 && !std::strcmp(clip,"YARIREFN_A2"))return 89+n;
            if (w==143 && !std::strcmp(clip,"YARIREFN_A3"))return 101+n;
        }
        if (h==heights[n]+1 && w==151 && !std::strcmp(clip,"YARIREFN_A4"))return 101+n;
    }
    return inactive;
}
inline bool registerProcessing(uint32_t *r,unsigned cell,const char *name,unsigned frame,unsigned team) {
    unsigned k=processingPose(cell,name,frame,r[1]&2047,(r[1]>>16)&2047);
    if (k>=119u || (r[3]&0xc000f000u) || (r[3]>>16)>=12288u ||
        !registerFitting(r,8u+2u*k,team))return false;
    r[2]=(r[2]&~255u)|252u;
    return true;
}
} // namespace mo_art
