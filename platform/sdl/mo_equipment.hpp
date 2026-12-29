// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_mounts.hpp"
#include <cstring>

namespace mo_art {
// The training hall screen and the lights along the three ramp edges
// use different transparency levels. Neither is a team-colour overlay.
inline bool registerTraining(uint32_t *r,const char *clip,unsigned step) {
    if (!r || !clip) return false;
    bool panel=!std::strcmp(clip,"FABARR_A");
    if (!panel && std::strcmp(clip,"FABARR_C")) return false;
    unsigned w=panel?20:101,h=panel?29:34;
    if (step>=(panel?4u:5u) || r[1]!=(w|(h<<16)) ||
        r[2]!=(255u|(144u<<8)|(3u<<17)|((panel?6u:4u)<<24)) ||
        (r[3]&65535u)+3*w>4096u || (r[3]>>16)+3*h>12288u) return false;
    r[1]|=(step<<11)|(15u<<27);
    return true;
}

namespace equipment {
// Source dimensions and phase numbers are the physical records in
// animations.mof. A shared bank can carry both damaged and intact art.
struct Clip {
    unsigned host;
    const char *name;
    unsigned first, count, key, w, h, zoom;
};
constexpr Clip clips[]={
    {17, "GAPOWR_B",   0, 8, 0, 44,83,3},
    {17, "GAPOWR_BD",  8, 8, 8, 43,80,3},
    {54, "NANRCT_D",   0,11,16,127,133,2},
    {54, "NANRCT_DD",  0,11,27,127,110,2},
    {29, "GAAIRF_D",  21, 1,38,114,95,2},
    {29, "GAAIRF_DD", 22, 1,39,110,95,2},
    {83, "YAPVLT",     0, 2,40, 52,92,3},
    {83, "YACVLT",     0, 7,42, 61,103,2},
    {83, "YAGVLT",     0, 2,49, 56,96,3},
    {103,"FABARR_D",   0, 5,51, 74,72,3},
    {103,"FABARR_B",   0,15,56, 65,0,3}
};
constexpr unsigned lifts[]={53,53,55,58,59,53,61,53,63,53,53,53,53,53,53};
constexpr bool valid() {
    unsigned n=0;
    for(const auto &c:clips) {
        if(c.key!=n || (!c.h && c.count!=sizeof(lifts)/sizeof(*lifts)))return false;
        n+=c.count;
    }
    return n==71;
}
static_assert(valid(),"equipment stage mismatch");
// Relative to the installed base in the source draw, not the screen.
// Trimmed origins vary with damage and the raised training bay shutter.
inline bool matches(const uint32_t *part,const uint32_t *body,unsigned cell) {
    if (!part || !body || (part[2]&65535u)!=(249u|(144u<<8)) ||
        (body[2]&65535u)!=(cell|(32u<<8)) || (body[2]>>24)>1u) return false;
    const unsigned flags=part[2]>>24;
    if (flags<8 || flags>148 || (flags&1u)) return false;
    const unsigned k=(flags-8)/2;
    const bool hit=body[2]>>24;
    const int x=int16_t(part[0])-int16_t(body[0]);
    const int y=int16_t(part[0]>>16)-int16_t(body[0]>>16);
    auto placed=[&](unsigned w,unsigned h,int dx,int dy) {
        return x==dx && y==dy && (body[1]&0x07ff07ffu)==(w|(h<<16));
    };
    if (k<16) return cell==17 && hit==(k>=8) && placed(84,hit?90:92,hit?17:20,0);
    if (k<38) return cell==54 && hit==(k>=27) && placed(166,hit?133:129,29,hit?20:-7);
    if (k<40) return cell==29 && hit==(k==39) && placed(112,115,-58,40);
    if (k<51) return cell==83 && placed(hit?134:121,hit?222:221,
                       (hit?5:0)+(k<42?21:k<49?17:20), k>=42 && k<49 ? 112:118);
    return cell==103 && (k<56 ? placed(151,81,40,-28) : placed(151,81,43,44-int(lifts[k-56])));
}

// The atlas encoder stores two RGBA texels per plate. Check the full
// directory before tagging the first draw, even on a partially replaced
// page with a correct leading signature. Turrets have a separate header.
inline bool directory(const unsigned char *row,size_t bytes) {
    constexpr unsigned char key[]={77,79,9,255};
    if (!row || bytes<sizeof(key)*19 || std::memcmp(key,row,sizeof key))return false;
    unsigned x=2;
    for(unsigned i=0;i<9;++i) {
        const auto &clip=clips[i+2];
        const unsigned h=clip.h ? clip.h : lifts[0];
        const auto scaled=[](unsigned n){return (n*15+7)/8;};
        const unsigned char *plate=row+4+8*i;
        if(plate[0]+256u*plate[1]!=x || plate[2]!=scaled(clip.w) || plate[3]!=255 ||
           plate[4]!=scaled(h) || plate[5]!=clip.w || plate[6]!=h || plate[7]!=255 ||
           x+plate[2]>=1535 || 1270+plate[4]>=1535) return false;
        x+=plate[2]+4;
    }
    return true;
}
} // namespace equipment

// Same encoding as the other team fittings. Reserve ID 249 and even
// stage flags for upgrades. Retain all 32 bits of the fallback bank UV.
inline bool registerEquipment(uint32_t *r,unsigned cell,const char *clip,unsigned step,unsigned team) {
    if(!r || !clip)return false;
    for(const auto &c:equipment::clips) {
        if(cell!=c.host || step-c.first>=c.count || std::strcmp(clip,c.name))continue;
        const unsigned h=c.h ? c.h : equipment::lifts[step];
        if(r[2]!=(255u|(144u<<8)|(c.zoom<<17)) || r[1]!=(c.w|(h<<16)) ||
           (r[3]&65535u)+c.w*c.zoom>4096u || (r[3]>>16)+h*c.zoom>12288u ||
           !registerFitting(r,8u+2u*(c.key+step-c.first),team))return false;
        r[2]=(r[2]&~255u)|249u;
        return true;
    }
    return false;
}
} // namespace mo_art
