// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstring>
namespace mo_art {
// The healthy sequence is 0..15, followed by damaged and shadow banks.
// All pivots end at +80. Keep the original live A lamps separate.
inline int siloPose(const char* clip,unsigned frame,int w,int h) {
    if (!clip || w!=147 || frame>=16) return -1;
    constexpr int rising[]={129,130,131,131,131,131,132,132,133,133,133,133,133,145,160,178};
    constexpr int closing[]={133,133,133,133,133,133,135,135,134,133,131,132,133,132,131,129};
    if (!std::strcmp(clip,"NAMISL_E")) return !frame && h==129 ? 0:-1;
    if (!std::strcmp(clip,"NAMISL_F")) return h==rising[frame]?int(frame):-1;
    if (!std::strcmp(clip,"NAMISL_G")) return !frame && h==178 ? 15:-1;
    if (!std::strcmp(clip,"NAMISL_H") && h==closing[frame]) {
        if (frame<6) return 16;
        if (frame<10) return int(frame)+11;
        return int(15-frame);
    }
    return -1;
}
// Preserve the H damage steps used by the original coverage tape.
// Launch and ready have their own draw masks and never use that tape.
inline int damagedSiloStep(const char* clip,unsigned frame,int w,int h) {
    if (!clip || w!=147 || frame>=32) return -1;
    constexpr unsigned char heights[]={
#define MO_SILO_CUT(height,pose) height,
#include "mo_silo_damage.inc"
#undef MO_SILO_CUT
    };
    static_assert(sizeof heights==32);
    unsigned k;
    if (frame==1 && !std::strcmp(clip,"NAMISL_ED")) k=16;
    else if (frame==1 && !std::strcmp(clip,"NAMISL_GD")) k=31;
    else if (frame>=16 && !std::strcmp(clip,"NAMISL_FD")) k=frame;
    else if (frame>=16 && !std::strcmp(clip,"NAMISL_HD")) k=frame-16;
    else return -1;
    return heights[k]==h ? int(k):-1;
}
}
