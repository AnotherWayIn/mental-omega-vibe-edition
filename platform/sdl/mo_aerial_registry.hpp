// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_mounts.hpp"

namespace mo_art {
// Physical phases include the undamaged half of a shared file. The
// damaged Cloud Piercer instead has its own 36-phase file, with the
// same bounding box for every pose. Flags 8..155 index the four runs.
struct AerialCrop { int x,y,w,h; };
inline constexpr AerialCrop aerialCrops[]={
#define MO_AERIAL_POSE(x,y,w,h) {x,y,w,h},
#include "mo_aerial_shapes.inc"
#undef MO_AERIAL_POSE
};
static_assert(sizeof(aerialCrops)/sizeof(aerialCrops[0])==113);
inline const AerialCrop *registerAerial(uint32_t *r,unsigned cell,const char *clip,
                                        unsigned frame,unsigned team) {
    if (!r || !clip || (r[2]&0xff01ffffu)!=(255u|(144u<<8))) return nullptr;
    unsigned index;
    if (cell==53 && frame-46u<46u && !std::strcmp(clip,"NARADR_AD")) index=frame-46u;
    else if (cell==82 && frame-40u<40u && !std::strcmp(clip,"YAPSIS_AD")) index=46u+frame-40u;
    else if (cell==96 && frame-26u<26u && !std::strcmp(clip,"YAPSYT_AD")) index=86u+frame-26u;
    else if (cell==108 && frame<36 && !std::strcmp(clip,"FACLDP_AD")) index=112u+frame;
    else return nullptr;
    const auto &p=aerialCrops[index<112 ? index : 112];
    const unsigned zoom=(r[2]>>17)&127u;
    if (r[1]!=(unsigned(p.w)|(unsigned(p.h)<<16)) ||
        (r[3]&65535u)+zoom*p.w>4096u || (r[3]>>16)+zoom*p.h>12288u ||
        !registerFitting(r,8u+index,team)) return nullptr;
    // The origin word stays available for the actual shelf at every zoom.
    r[2]=(r[2]&~255u)|251u;
    return &p;
}
} // namespace mo_art
