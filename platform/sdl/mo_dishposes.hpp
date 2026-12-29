// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_mounts.hpp"
namespace mo_art {
// The real sweep speeds up, slows down and reverses. Respect its cropped
// coordinate system at each frame. Do not infer a bearing from wall time.
struct DishPose { int x,y,w,h; };
inline constexpr DishPose dishPoses[]={
    {-23,-74,59,93},{-22,-74,58,93},{-21,-74,57,93},{-20,-75,56,94},
    {-20,-74,56,93},{-19,-75,55,94},{-18,-75,53,94},{-18,-75,53,94},
    {-18,-75,53,94},{-17,-75,52,94},{-17,-75,52,94},{-17,-75,53,94},
    {-17,-75,53,94},{-17,-75,54,94},{-17,-75,55,94},{-17,-75,55,94},
    {-17,-75,55,94},{-18,-75,57,94},{-18,-75,57,94},{-19,-75,58,94},
    {-20,-74,59,93},{-20,-74,59,93},{-21,-74,60,93},{-22,-74,61,93},
    {-23,-74,62,93},{-24,-74,63,93},{-25,-74,64,93},{-26,-73,65,92},
    {-26,-73,65,92},{-27,-73,66,92},{-28,-73,66,92},{-28,-73,66,92},
    {-28,-73,65,92},{-28,-73,65,92},{-28,-73,64,92},{-28,-73,63,92},
    {-28,-73,62,92},{-28,-73,62,92},{-28,-73,61,92},{-27,-73,61,92},
    {-27,-73,61,92},{-26,-73,61,92},{-26,-73,61,92},{-25,-74,60,93},
    {-24,-74,59,93},{-23,-74,59,93},{-36,-73,53,60},{-41,-74,58,61},
    {-42,-74,59,61},{-39,-74,56,61},{-33,-72,50,59},{-35,-71,52,58},
    {-35,-71,52,58},{-33,-72,50,59},
};
// 253 is a registered original actor with an extra pre-lit articulated
// part. Its unmodified bank location remains available at every zoom.
inline bool registerAssembly(uint32_t *r,unsigned part,unsigned team) {
    if (part>=124 || !registerFitting(r,8u+(part<<1),team)) return false;
    r[2]=(r[2]&~255u)|253u;
    return true;
}
inline bool registerDish(uint32_t *r,unsigned cell,const char *name,unsigned frame,unsigned team) {
    unsigned part;
    if (!name) return false;
    if (cell==53 && !std::strcmp(name,"NARADR_A") && frame<46) part=frame;
    else if (cell==29 && !std::strcmp(name,"GAAIRF_C") && frame<8) part=46+frame;
    else return false;
    const auto d=dishPoses[part];
    return r[1]==(unsigned(d.w)|(unsigned(d.h)<<16)) && registerAssembly(r,part,team);
}
}
