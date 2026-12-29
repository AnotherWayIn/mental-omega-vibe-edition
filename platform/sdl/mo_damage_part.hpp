// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <cstdint>
#include <cstring>

namespace mo_art {
// The per-cell index is made at compile time. A tank, unrelated machine or
// unmodified building must not walk hundreds of pose tests on every draw.
struct DamagePart {
    const char *clip;
    uint32_t size;
    uint8_t cell,first,last,zero;
    int16_t bw,bh,x,y;
};
inline constexpr DamagePart damageParts[]={
#define MO_DAMAGE_PART(number,name,first,last,zero,pw,ph,bw,bh,ox,oy) \
        {name,pw##u|(ph##u<<16),number,first,last,zero,bw,bh,ox,oy},
#include "mo_damage_layers.inc"
#undef MO_DAMAGE_PART
};
inline constexpr auto damageStarts=[] {
    std::array<unsigned,145> starts{};
    for(const auto &piece:damageParts) ++starts[piece.cell+1];
    for(unsigned i=1;i<starts.size();++i) starts[i]+=starts[i-1];
    return starts;
}();
static_assert([] {
    for(unsigned i=1; i<sizeof damageParts/sizeof damageParts[0]; ++i)
        if(damageParts[i-1].cell>damageParts[i].cell) return false;
    return true;
}(),"damage catalog must be ordered by cell");

inline const DamagePart *damagePart(unsigned cell,const char *clip,unsigned stage) {
    if(cell>=144 || !clip) return nullptr;
    for(unsigned n=damageStarts[cell],last=damageStarts[cell+1]; n<last; ++n) {
        const auto &p=damageParts[n];
        if(stage>=p.first && stage<p.last && !std::strcmp(clip,p.clip)) return &p;
    }
    return nullptr;
}
} // namespace mo_art
