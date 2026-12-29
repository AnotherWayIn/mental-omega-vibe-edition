// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <cstring>

namespace mo_art {
// A light is an ordinary, already visible animation. Mark its spare
// sequence bits only. Leave coverage, opacity, tint and bank address intact.
namespace pulse {
enum Family : unsigned { FGINHI_B=27, YGMPSI_C=28, GGPOST_C=29, IRDMCELL=30, IRDMCAST=31 };
struct Mark { unsigned family,stage,width,height; };
inline constexpr Mark marks[]={
#define MO_PULSE(name,n,w,h,cx,cy,fx,fy) {name,n,w,h},
#include "mo_pulse_marks.inc"
#undef MO_PULSE
};
inline constexpr bool valid() {
    if (sizeof(marks)/sizeof(*marks)!=67) return false;
    unsigned i=0;
    for (auto &m:marks) {
        if (m.family!=(i<20?GGPOST_C:i<44?IRDMCELL:i<52?IRDMCAST:i<58?FGINHI_B:YGMPSI_C) ||
            m.stage!=(i<20?i:i<44?i-20:i<52?i-44:i<58?i-52:i-58) || !m.width || !m.height) return false;
        ++i;
    }
    return true;
}
static_assert(valid(),"light schedule mismatch");
} // namespace pulse

inline bool registerPulse(uint32_t *r,unsigned cell,const char *clip,unsigned step) {
    if (!r || !clip || (r[2]&65535u)!=(255u|(144u<<8)) || (r[2]&0xf9010000u) ||
        (r[1]&0xf800f800u)) return false;
    unsigned index=0;
    if (cell==38 && !std::strcmp(clip,"GAPOST_C") && step<20) index=step;
    else if (cell==69 && !std::strcmp(clip,"IRDMCELL") && step<24) index=20+step;
    else if (cell==69 && !std::strcmp(clip,"IRDMCAST") && step<8) index=44+step;
    else if (cell==121 && !std::strcmp(clip,"FAINHI_B") && step<6) index=52+step;
    else if (cell==94 && !std::strcmp(clip,"YAMPSI_C") && step<9) index=58+step;
    else return false;
    const auto &m=pulse::marks[index];
    const unsigned scale=(r[2]>>17)&127u;
    const unsigned expected=index<20?4u:index<44?2u:index<52?3u:index<59?4u:index<61?3u:2u;
    if (scale!=expected || (index<20 && (r[2]>>24)!=0) || (index>=52 && (r[2]>>24)!=6) ||
        (r[3]&65535u)+scale*m.width>4096u || (r[3]>>16)+scale*m.height>12288u ||
        r[1]!=(m.width|(m.height<<16))) return false;
    r[1]|=(step<<11)|(m.family<<27);
    return true;
}
} // namespace mo_art
