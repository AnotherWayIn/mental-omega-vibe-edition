// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <cstring>
namespace mo_art {
namespace research {
struct Pose { unsigned step,width,height; };
inline constexpr Pose poses[]={
#define MO_RESEARCH(n,w,h,cx,cy) {n,w,h},
#include "mo_research_marks.inc"
#undef MO_RESEARCH
};
inline constexpr unsigned stages=114;
inline constexpr bool valid(){
    if(sizeof(poses)/sizeof(*poses)!=stages || stages*3>11*32)return false;
    for(unsigned i=0;i<stages;i++)
        if(poses[i].step!=i || !poses[i].width || !poses[i].height ||
           poses[i].width>176 || poses[i].height>175 || !(poses[i].height&1))return false;
    return true;
}
static_assert(valid(),"research projection mismatch");
} // namespace research

// All three hosts use FGUPGR, but each draws a separate logical animation.
// Its exact bank origin, 2x scale, translucency and current team are retained.
inline bool registerResearch(uint32_t *r,unsigned cell,const char *clip,unsigned step) {
    if (!r || !clip || cell<108 || cell>110 || step>=research::stages ||
        r[2]!=(255u|(144u<<8)|(2u<<17)|(2u<<24)))return false;
    constexpr const char *ids[]={"FACLDP_B","FACYBR_B","FANANO_B"};
    if (std::strcmp(ids[cell-108],clip))return false;
    const auto &p=research::poses[step];
    if (r[1]!=(p.width|(p.height<<16)) || (r[3]&65535u)+2*p.width>4096u ||
        (r[3]>>16)+2*p.height>12288u)return false;
    // The ten spare extent bits encode all 342 host/phase pairs. Y slots
    // 16..26 are reserved for this purpose. Existing light marks start at 27.
    unsigned key=(cell-108)*research::stages+step;
    r[1]|=((key&31u)<<11)|((16u+(key>>5))<<27);
    return true;
}
} // namespace mo_art
