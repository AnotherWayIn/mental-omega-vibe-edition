// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstring>
// Display-only state. A token is consumed synchronously by the existing
// 254 machinery blit, and cleared even after a cache hit or clipped draw.
namespace mo_heads {
struct State { unsigned site=0,row=0,yaw=0,rgb=0; };
inline thread_local State current;
inline State identify(const char *name,unsigned cell,unsigned part,unsigned phase,
                      unsigned yaw,unsigned pitch,unsigned rgb) {
    if (!name || yaw>=32u || pitch>=32u || rgb>0xffffffu) return {};
    if (cell==28 && part==2 && !phase && pitch>=7 && pitch<=8 && !std::strcmp(name,"SAM"))
        return {cell,pitch-7,yaw,rgb};
    if (cell==39 && part==1 && !phase && !std::strcmp(name,"GTGCANTUR"))
        return {cell,2,yaw,rgb};
    if (cell==91 && part==2 && phase<4 && pitch>=7 && pitch<=8 && !std::strcmp(name,"YAGGUN"))
        return {cell,3+2*phase+pitch-7,yaw,rgb};
    if (cell==39 && part==2 && !phase && pitch>=6 && pitch<=8 && !std::strcmp(name,"GTGCANBARL"))
        return {cell,11+pitch-6,yaw,rgb};
    return {};
}
template<class Pose> inline void apply(Pose &p,unsigned cell,int width,int height){
    const auto s=current;
    if (!s.site || s.site!=cell || p.cell!=254 || p.material!=144 || p.flags || p.motion ||
        width<16 || height<16 || width>128 || height>128) return;
    // The width, height, anchor, depth and actor index stay unmodified.
    // The shader will also confirm the exact box from the physical model.
    p.motion=s.row+1;
    p.flags=((s.row&7u)<<5)|s.yaw;
    p.team=s.rgb;
}
}
// Defined once in host.cpp. Never retain the source pointer.
void MO_FixedHead(const void *v,unsigned cell,unsigned part,unsigned phase,
                  unsigned yaw,unsigned pitch,unsigned rgb){
    mo_heads::current={};
    if (!v) return;
    auto it=mo_frames::models.find(v);
    if (it!=mo_frames::models.end())
        mo_heads::current=mo_heads::identify(it->second.c_str(),cell,part,phase,yaw,pitch,rgb);
}
