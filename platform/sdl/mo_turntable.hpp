// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_mounts.hpp"
#include <cstddef>
namespace mo_art::turntable {
// The logical heading follows the live animation bank. Pixel coordinates
// below are private to the renderer. The game still owns pitch and firing.
struct Pose {
    unsigned id; const char *name;
    unsigned cell,step;
    int dx,dy;
    unsigned w,h,zoom,x,y,tw,th;
};
inline constexpr Pose poses[]={
#define MO_TURN(i,clip,c,f,u,v,w,h,z,x,y,a,b) {i,#clip,c,f,u,v,w,h,z,x,y,a,b},
#include "mo_turntable.inc"
#undef MO_TURN
};
constexpr unsigned count=sizeof(poses)/sizeof(*poses);
constexpr bool valid() {
    if(count!=222)return false;
    for(unsigned k=0;k<count;++k) {
        const auto &p=poses[k];
        if(p.id!=k || p.step!=(k<192 ? k%32 : k<204 ? k-192 : k-204) ||
           !p.w || !p.h || p.tw!=(13*p.w+7)/8 || p.th!=(13*p.h+7)/8 ||
           p.zoom<3 || p.zoom>4 || p.x<2 || p.y<1544 || p.x+p.tw>1534 || p.y+p.th>2558) return false;
    }
    return true;
}
static_assert(valid(),"unexpected turret schedule");
constexpr unsigned first(unsigned cell) {
    switch(cell) {
        case 64:return 0;
        case 62:return 32;
        case 71:return 64;
        case 66:return 96;
        case 97:return 128;
        case 115:return 160;
        case 37:return 192;
        case 36:return 204;
        default:return count;
    }
}
inline bool bind(uint32_t *r,unsigned cell,const char *clip,unsigned step,unsigned team) {
    if(!r || !clip || step>=32)return false;
    const unsigned k=first(cell)+step;
    if(k>=count)return false;
    const auto &p=poses[k];
    if(cell!=p.cell || step!=p.step ||
       (std::strcmp(clip,p.name) && (cell!=37 || std::strcmp(clip,"GAGAP_AD"))) ||
       r[1]!=(p.w|(p.h<<16)) || r[2]!=(255u|(144u<<8)|(p.zoom<<17)) ||
       (r[3]&65535u)+p.zoom*p.w>4096u || (r[3]>>16)+p.zoom*p.h>12288u ||
       !registerFitting(r,k,team)) return false;
    r[2]=(r[2]&~255u)|248u;
    return true;
}
// Validate the resident coordinates against the codebook once, before
// allocating a single new actor tag. Incorrect pages use normal bank art.
inline bool ready(const unsigned char *row,size_t pitch) {
    constexpr unsigned char version[]={84,71,1,255,222,13,8,255};
    if(!row || pitch<1536*4 || std::memcmp(row,version,sizeof version))return false;
    for(auto &p:poses) {
        const auto *at=row+4*(p.id+2);
        if(at[0]+((at[1]&15u)<<8)!=p.x || (at[1]>>4)+(at[2]<<4)!=int(p.y) || at[3]!=255 ||
           at[pitch]!=p.tw || at[pitch+1]!=p.th || at[pitch+2]!=p.step || at[pitch+3]!=255 ||
           at[2*pitch]!=p.w || at[2*pitch+1]!=p.h || at[2*pitch+2]!=p.zoom || at[2*pitch+3]!=255 ||
           at[3*pitch]!=p.cell || at[3*pitch+1]!=p.id || at[3*pitch+2]!=248 || at[3*pitch+3]!=255)
            return false;
    }
    return true;
}
} // namespace mo_art::turntable
