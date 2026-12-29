// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstring>

namespace mo_art {
// GASPST_A and AD share a 64-frame source. The moving head is only part
// of each draw. Keep the disconnected islands in the rectangle and
// never accept the second half (shadows) or a frame from another bank.
inline unsigned mercuryPhase(const char *clip,unsigned frame,int w,int h) {
    static constexpr unsigned char size[][2]={
        {45,74},{44,75},{44,75},{45,75},{47,73},{48,72},{48,72},{46,73},
        {44,75},{44,75},{44,76},{44,75},{45,73},{47,72},{48,72},{48,73},
        {43,67},{42,68},{42,68},{42,68},{45,66},{46,65},{45,65},{43,66},
        {41,68},{41,69},{41,69},{41,68},{43,66},{45,65},{46,65},{45,66}
    };
    // Pose heights are disjoint. A shared angular index fits the existing
    // material flags without taking a single bit from the frame address.
    return clip && frame<32u && w==size[frame][0] && h==size[frame][1] &&
           !std::strcmp(clip,frame<16u ? "GASPST_A" : "GASPST_AD") ? (frame&15u) : 64u;
}
} // namespace mo_art
