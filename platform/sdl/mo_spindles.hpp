// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_animated_bodies.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>

namespace mo_art {
struct Spindle {
    int cell, hurt, first, count, width, height, end, sample;
};
inline constexpr Spindle spindles[]={
#define MO_SPINDLE(...) {__VA_ARGS__},
#include "mo_spindles.inc"
#undef MO_SPINDLE
};
constexpr int spindleIndex(unsigned cell) {
    switch(cell) {
        case 38: return 0;
        case 69: return 2;
        case 93: return 4;
        case 94: return 6;
        case 121: return 8;
        case 124: return 10;
        case 138: return 12;
        default:return -1;
    }
}
inline constexpr bool checkSpindles() {
    int step=0,bit=0,slot=0;
    for(const auto& r:spindles) {
        if(r.first!=step || r.sample!=bit || r.end>=r.height ||
           slot++!=spindleIndex(r.cell)+r.hurt || r.width>96 || r.end>88) return false;
        step+=r.count;
        bit+=r.count*r.width*r.end;
    }
    return slot==14 && step==358 && bit==1637840;
}
static_assert(checkSpindles(),"invalid spindle directory");

// All states, both health roles, share one compact bit field of original
// opacity. Construct each tight mask only when that pose is actually drawn.
class SpindleMasks {
    struct Crop {
        uint8_t x=0,y=0,w=0,h=0;
        std::vector<uint16_t> pixels;
    };
    std::vector<Crop> poses;
    std::vector<uint8_t> bits;
public:
    void clear() { poses.clear();bits.clear(); }
    bool active() const { return !poses.empty(); }
    bool load(const void *image,int w,int h,int pitch) {
        clear();
        if(!image || w!=2048 || h!=2304 || pitch<8192) return false;
        auto read=[&](int u,int v){
            return static_cast<const uint8_t*>(image)+v*pitch+u*4;
        };
        auto sig=read(2047,0);
        if(sig[0]!=83||sig[1]!=74||sig[2]!=1||sig[3]!=255)return false;
        // Stable FNV-1a layout identifier for rows 0..39. Includes
        // every measured original crop, packing address and opacity bit.
        // An individually valid dimension cannot authorize a different
        // phase in the same rectangle. Art and seam weights may change
        // independently of this directory. Release pins cover the file.
        uint64_t layout=14695981039346656037ull;
        for (int y=0;y<40;++y) {
            const auto *row=read(0,y);
            for (int x=0;x<4*w;++x)
                layout=(layout^row[x])*1099511628211ull;
        }
        if (layout!=0x5a1276b5a98127e0ull) return false;
        std::vector<Crop> out(358);
        for (const auto &s:spindles) for(int n=0;n<s.count;++n) {
            const int k=s.first+n;
            auto key=read(k,0),rect=read(k,1),meta=read(k,2),tile=read(k,3);
            int left=tile[0]+256*(tile[2]&15),top=tile[1]+256*(tile[2]>>4);
            if(key[3]!=255||key[0]!=s.cell||key[1]!=n+1||key[2]!=1+s.hurt||
               rect[3]!=255||meta[3]!=255||tile[3]!=255||meta[1]!=s.width||
               meta[2]!=s.end||!rect[0]||!rect[1]||rect[2]+rect[0]>s.width||
               meta[0]+rect[1]!=s.height||left<1||top<140||
               left+(s.width*3+1)/2>=w||top+(s.end*3+1)/2>=h)return false;
            if(s.hurt) {
                auto pose=wornHousing(s.cell).pose(n,rect[0],rect[1]);
                if(!pose||rect[2]!=pose->x||meta[0]!=pose->y) return false;
            } else if(leftMargin(s.cell,n,rect[0],rect[1])<0) return false;
            out[k]={rect[2],meta[0],rect[0],rect[1],{}};
        }
        constexpr unsigned bytes=1637840/8;
        bits.resize(bytes);
        for(unsigned i=0;i<bytes;++i){
            auto texel=read((i/3)%2048,6+i/(2048*3));
            if(texel[3]!=255) {clear();return false;}
            bits[i]=texel[i%3];
        }
        poses.swap(out);
        return true;
    }
    const uint16_t* cover(const uint16_t *base,unsigned id,unsigned phase,bool hurt,int w,int h) {
        if(!base||!active())return base;
        int family=spindleIndex(id);
        if(family<0)return base;
        const auto &s=spindles[family+int(hurt)];
        if(phase>=unsigned(s.count))return base;
        auto &c=poses[s.first+phase];
        if(c.w!=w||c.h!=h)return base;
        if(c.pixels.empty()){
            c.pixels.assign(base,base+w*h);
            const unsigned start=s.sample+phase*s.width*s.end;
            for(int y=0;y+c.y<s.end;++y)for(int x=0;x<w;++x) {
                const int bit=start+(y+c.y)*s.width+x+c.x;
                c.pixels[y*w+x]=bits[bit>>3] & (1u<<(bit&7)) ? 0xffffu:0u;
            }
        }
        return c.pixels.data();
    }
};
} // namespace mo_art
