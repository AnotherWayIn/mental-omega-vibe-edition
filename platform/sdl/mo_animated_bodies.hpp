// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
namespace mo_art {
// The logical damage clip, physical frame, exact native size and atlas
// entry must all agree. Insets are measured relative to one fixed union
// rectangle, so a moving aerial never changes its foundation's scale.
struct WornPose {
    int w,h,x,y;
    constexpr bool fits(int u,int v) const { return w==u && h==v; }
};
inline constexpr WornPose wornPoses[]={
#define MO_WORN_BODY(...)
#define MO_WORN_FRAME(w,h,x,y) {w,h,x,y},
#include "mo_worn_shapes.inc"
#undef MO_WORN_BODY
#undef MO_WORN_FRAME
};
struct WornHousing {
    const char *clip=nullptr;
    unsigned first=0,last=0;
    int width=0,height=0,base=0,sample=0;
    constexpr const WornPose *pose(unsigned step,int w,int h) const {
        return clip && step<last-first && wornPoses[base+step].fits(w,h) ? &wornPoses[base+step]:nullptr;
    }
};
constexpr WornHousing wornHousing(unsigned cell) {
    switch(cell) {
#define MO_WORN_BODY(id,name,clip,b,e,x,y,w,h,base,sample,file) case id: return {#clip,b,e,w,h,base,sample};
#define MO_WORN_FRAME(...)
#include "mo_worn_shapes.inc"
#undef MO_WORN_BODY
#undef MO_WORN_FRAME
        default:return {};
    }
}

// These sites have no visible static body. Use only the identified
// healthy, in-service housing. An opening door, firing/turning turret,
// power transition or other attachment stays a live frame. Damage uses the match above.
// Bounds are native source pixels, including the maximum extra rows ABOVE
// the housing. The lower edge and size of the foundation do not move.
struct AnimatedBody {
    const char *name=nullptr;
    int width=0,height=0,extra=0,frames=0;
    constexpr bool fits(int w,int h) const {
        return name && w==width && h>=height && h<=height+extra;
    }
};
constexpr AnimatedBody housing(unsigned cell) {
    switch (cell) {
        case 38:  return {"GAPOST_A",61,83,2,16};
        case 40:  return {"GASCEA_B",82,111,0,32};
        case 42:  return {"GASTAS_A",126,71,0,8};
        case 52:  return {"NAAIR_A",157,152,0,16};
        case 58:  return {"NAMISL_E",147,129,4,1};
        case 69:  return {"NAIRDM_A",74,67,1,32};
        case 93:  return {"YARAIL_A",52,108,1,8};
        case 94:  return {"YAMPSI_A",57,107,0,24};
        case 104: return {"FATRAP_A",127,96,1,18};
        case 110: return {"FANANO_A1",178,107,3,7};
        case 113: return {"FAELEV_A",164,128,0,2};
        case 116: return {"FAGUAR_A",49,37,0,10};
        case 121: return {"FAINHI_A",44,109,2,6};
        case 124: return {"FAHARB_A",92,129,6,24};
        case 138: return {"CASHLD_A",90,109,4,16};
        default: return {};
    }
}
// The head swings beyond the slim post in these two loops. Use the
// intersection of their recorded rectangles for the foot. Each accepted
// input has an exact width, height and frame, excluding shadows and damage.
constexpr int leftMargin(unsigned id,unsigned frame,int w,int h) {
    const auto part=housing(id);
    if (frame>=unsigned(part.frames)) return -1;
    if (id==93) {
        constexpr int widths[]={60,60,59,58,59,60,60,57};
        constexpr int left[]={5,4,2,0,2,4,5,5};
        return w==widths[frame] && h==108+int(frame>=3) ? left[frame] : -1;
    }
    if (id==94) {
        constexpr int widths[]={58,59,58,57,58,58,58,58,58,57,57,59,
                                58,59,58,57,58,59,58,59,58,57,57,59};
        return w==widths[frame] && h==107 ? int(w==59) : -1;
    }
    return part.fits(w,h) ? 0 : -1;
}
}
