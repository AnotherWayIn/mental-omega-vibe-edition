// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>
#include "mo_animated_bodies.hpp"
#include "mo_spindles.hpp"

namespace mo_art {
// A replacement roof can extend beyond the original shape. The unchanged
// ground in a transparent corner still belongs to the map, so the next
// building must be able to paint its own roof there. Derive this coverage
// once from the very same sheet and crop as the Metal fragment shader.
class Silhouettes {
    struct Cell {
        int rx=0, ry=0, w=0, h=0;
        uint8_t paint=0;
        std::vector<uint8_t> ink;
        std::vector<uint16_t> mask;
        bool covers(int x,int y,int width,int height) const {
            const int t=y*ry/height, b=((y+1)*ry-1)/height;
            const int l=x*rx/width, r=((x+1)*rx-1)/width;
            for (int j=t;j<=b;++j) for (int i=l;i<=r;++i)
                if (ink[j*rx+i]>=2) return true;
            return false;
        }
    };
    std::array<Cell,128> cells{};
    // Damaged frames use distinct cuts and sometimes a new anchor. Their
    // original draw extents must match exactly, not just the structure ID.
    std::array<Cell,128> damage{},projected{};
    const uint16_t *damaged(unsigned id,int w,int h) const {
        if (id<16 || id>=144) return nullptr;
        const auto &c=damage[id-16];
        if (!c.paint) return nullptr;
        if (c.w==w && c.h==h) return c.mask.data();
        const auto &p=projected[id-16];
        return p.w==w && p.h==h && p.paint ? p.mask.data() : nullptr;
    }
    // Only animation-only bodies have variable heights. Lazy extra masks
    // keep out-of-phase neighbours from rebuilding one another's layout.
    std::array<std::array<std::vector<uint16_t>,6>,128> raised{};
    std::array<std::vector<uint16_t>,11> posts{};
    // Distinct phases can expose different subrectangles of a damaged
    // building. The live weapon, vane or oscillating mast owns its own
    // coverage. Never extend a flat illustration over that moving region.
    std::vector<uint8_t> motion;
    std::array<std::vector<uint16_t>,sizeof(wornPoses)/sizeof(wornPoses[0])> worn{};
    SpindleMasks rotating;
public:
    bool loadSpindles(const void *rgba,int w,int h,int pitch) {
        return rotating.load(rgba,w,h,pitch);
    }
    void clear() {
        rotating.clear();
        for (auto &post:posts) post.clear();
        motion.clear();
        for (auto &v:worn) v.clear();
        for (auto &c:cells) c={};
        for (auto &c:damage) c={};
        for (auto &c:projected) c={};
        for (auto &variants:raised) for (auto &v:variants) v.clear();
    }
    bool available(unsigned id) const { return id>=16 && id<144 && cells[id-16].rx>0; }
    // The original atlas stored only the two extents. The third byte now
    // distinguishes the red and blue painted masters from legacy models.
    unsigned paint(unsigned id) const { return available(id) ? cells[id-16].paint : 0; }

    void load(const void *rgba,int w,int h,int pitch) {
        clear();
        if (!rgba || w!=3840 || h!=3840 || pitch<4*w) return;
        const auto *data=static_cast<const uint8_t *>(rgba);
        for (unsigned s=0;s<cells.size();++s) {
            const auto *extent=data+size_t(1279)*pitch+4*(s+16);
            const int rx=extent[0],ry=extent[1];
            if (rx<1 || ry<1 || rx>160 || ry>160) continue;
            const int left=320*(s<32 ? 4+s%8 : (s-32)%12)+160-rx;
            const int top=320*(s<32 ? s/8 : 4+(s-32)/12)+160-ry;
            auto &c=cells[s];
            c.paint=extent[2];
            c.rx=rx; c.ry=ry;
            c.ink.resize(rx*ry);
            // Retain thin masts and railings. Each sample covers two by
            // two texels and needs only the strongest alpha, never RGB.
            for (int y=0;y<ry;++y) {
                const auto *a=data+size_t(top+2*y)*pitch+4*left+3;
                const auto *b=a+pitch;
                for (int x=0;x<rx;++x) {
                    const int k=8*x;
                    c.ink[y*rx+x]=std::max(std::max(a[k],a[k+4]),std::max(b[k],b[k+4]));
                }
            }
        }
    }

    bool loadDamage(const void *rgba,int w,int h,int pitch) {
        rotating.clear();
        motion.clear();
        for (auto &v:worn) v.clear();
        for(auto &c:damage)c={};
        for(auto &c:projected)c={};
        if(!rgba || w!=2560 || h!=2048 || pitch<4*w)return false;
        const auto *data=static_cast<const uint8_t *>(rgba);
        if(data[0]!=68 || data[1]!=77 || data[2]!=4 || data[3]!=255)return false;
        auto extent=[](const uint8_t *v,int& a,int& b){
            a=int(v[0])|((int(v[1])&15)<<8);
            b=int(v[1]>>4)|(int(v[2])<<4);
            return v[3]==255 && a>0 && b>0;
        };
        int count=0;
        std::array<Cell,128> pending{},reduced{};
        for(int id=16;id<144;++id) {
            const auto *meta=data+4*id;
            auto *key=meta+3*pitch;
            if(!key[3])continue;
            if(key[3]!=255 || key[1]!=id || key[2]!=1 || key[0]<1 || key[0]>3 ||
                !paint(id))return false;
            auto &c=pending[id-16];
            int left,top;
            if(!extent(meta,left,top) || !extent(meta+pitch,c.rx,c.ry) ||
               !extent(meta+2*pitch,c.w,c.h) || left<2 || top<6 ||
               left+c.rx+2>w || top+c.ry+2>h || c.w>512 || c.h>512 ||
               c.rx<c.w || c.ry<c.h || c.rx>2*c.w || c.ry>2*c.h)return false;
            c.paint=key[0];
            c.ink.resize(size_t(c.rx)*c.ry);
            for(int y=0;y<c.ry;++y){
                auto *src=data+size_t(y+top)*pitch+4*left+3;
                for(int x=0;x<c.rx;++x)c.ink[y*c.rx+x]=src[x*4];
            }
            auto project=[&](Cell& into,int width,int height) {
                into.w=width; into.h=height; into.paint=c.paint;
                into.mask.resize(size_t(width)*height);
                for(int y=0;y<height;++y)for(int x=0;x<width;++x)
                    into.mask[y*width+x]=c.covers(x,y,width,height) ? 0xffffu : 0u;
            };
            project(c,c.w,c.h);
            // Some originals are drawn against a smaller depth surface.
            // Only measured size pairs may select that additional mask.
            switch(id) {
#define MO_DAMAGE_SIZE(n,sw,sh,pw,ph) case n: if(c.w==sw && c.h==sh)project(reduced[id-16],pw,ph); break;
#include "mo_damage_sizes.inc"
#undef MO_DAMAGE_SIZE
                default:break;
            }

            // No need to keep a second CPU copy of the texture.
            std::vector<uint8_t>().swap(c.ink);
            ++count;
        }
        if(!count || count!=data[pitch] || data[pitch+2]!=8)return false;
        const auto *stamp=data+pitch+255*4;
        if (stamp[0]==77 && stamp[1]==86 && stamp[2]==1 && stamp[3]==255) {
            constexpr size_t samples=166012;
            std::vector<uint8_t> cover(samples);
            for (size_t i=0;i<samples;++i) {
                const auto *p=data+size_t(20+i/2560)*pitch+4*(i%2560);
                if (p[3]!=255) return false;
                // The red channel is normally 0..184 (edge falloff) or
                // 255 (true motion). Reserve 254 for an empty region
                // across the entire animation, distinguished by B.
                cover[i]=!p[2] ? 254u : p[0];
            }
            motion.swap(cover);
        }
        damage.swap(pending);
        projected.swap(reduced);
        return true;
    }
    bool hasDamage(unsigned id,int w,int h) const { return damaged(id,w,h)!=nullptr; }
    const uint16_t *mask(unsigned id,int w,int h,bool hit=false) {
        if(hit)if(auto *support=damaged(id,w,h))return support;

        if (id<16 || id>=144 || w<1 || h<1 || w>2047 || h>1024) return nullptr;
        auto &c=cells[id-16];
        if (!c.rx) return nullptr;
        const auto body=housing(id);
        if (c.paint && body.fits(w,h) && h!=body.height) {
            const int pad=h-body.height;
            auto &high=raised[id-16][pad-1];
            if (high.empty()) {
                high.resize(size_t(w)*h);
                auto *base=mask(id,w,body.height);
                std::copy_n(base,w*body.height,high.begin()+pad*w);
            }
            return high.data();
        }
        if (c.w==w && c.h==h) return c.mask.data();
        c.w=w; c.h=h;
        c.mask.resize(size_t(w)*h);
        // Resolve the full draw extent, never the current dirty rectangle.
        // The masks are in source pixels, independent of window density.
        for (int y=0;y<h;++y) for (int x=0;x<w;++x)
            c.mask[y*w+x]=c.covers(x,y,w,h) ? 0xffffu : 0u;
        return c.mask.data();
    }

    bool hasMotion() const { return !motion.empty(); }
    bool movingAt(unsigned id,unsigned step,int w,int h,int x,int y) const {
        const auto body=wornHousing(id);
        const auto *pose=body.pose(step,w,h);
        if (!pose || x<0 || y<0 || x>=w || y>=h) return false;
        const size_t i=body.sample+(y+pose->y)*body.width+x+pose->x;
        return i<motion.size() && motion[i]==255;
    }
    const uint16_t *wornMask(unsigned id,unsigned step,int w,int h) {
        const auto body=wornHousing(id);
        const auto *pose=body.pose(step,w,h);
        if (!pose || pose->x+w>body.width || pose->y+h>body.height) return nullptr;
        const auto *base=damaged(id,body.width,body.height);
        if (!base) return nullptr;
        if (motion.size()<size_t(body.sample+body.width*body.height)) return nullptr;
        const unsigned phase=step;
        // Reuse an existing cut if this pose shares an earlier crop.
        for(unsigned i=0;i<step;++i) {
            const auto *p=body.pose(i,w,h);
            if (p && p->x==pose->x && p->y==pose->y) { step=i; break; }
        }
        auto &v=worn[body.base+step];
        if (v.empty()) {
            int crown=0;
            switch (id) {
#define MO_SWEEP(n,h) case n: crown=h; break;
#include "mo_worn_sweep.inc"
#undef MO_SWEEP
            }
            v.resize(w*h);
            for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
                int u=x+pose->x, t=y+pose->y;
                const int k=t*body.width+u;
                const unsigned edge=motion[body.sample+k];
                v[y*w+x]=(edge==255 || (edge==254 && t<crown)) ? 0u:base[k];
            }
        }
        return rotating.cover(v.data(),id,phase,true,w,h);
    }

    // Keep the original animated rectangle for the RGB565 depth test, with
    // zeros on both sides of the fixed housing. Share identical crops.
    const uint16_t *actorMask(unsigned id,unsigned frame,int w,int h) {
        if (id!=93 && id!=94) return rotating.cover(mask(id,w,h),id,frame,false,w,h);
        const auto part=housing(id);
        const int left=leftMargin(id,frame,w,h);
        if (left<0 || left+part.width>w || !paint(id)) return nullptr;
        auto &result=posts[id==93 ? frame : 8+w-57];
        if (result.empty()) {
            auto *base=mask(id,part.width,part.height);
            if (!base) return nullptr;
            result.resize(w*h);
            for (int y=0;y<part.height;++y)
                std::copy_n(base+y*part.width,part.width,
                            result.data()+(y+h-part.height)*w+left);
        }
        return rotating.cover(result.data(),id,frame,false,w,h);
    }
    // A neighbouring instance can use a different crop of this same cell.
    // Query without reallocating the mask in use for the current draw.
    bool clearAt(unsigned id,int w,int h,int x,int y,bool hit=false) const {
        if (id<16 || id>=144 || x<0 || y<0 || x>=w || y>=h || w>2047 || h>1024) return false;
        if(hit)if(auto *support=damaged(id,w,h))return !support[y*w+x];
        const auto &c=cells[id-16];
        if (!c.rx) return false;
        const auto body=housing(id);
        if (c.paint && body.fits(w,h) && h!=body.height) {
            const int pad=h-body.height;
            return y<pad || clearAt(id,w,body.height,x,y-pad);
        }
        if (c.w==w && c.h==h) return !c.mask[y*w+x];
        return !c.covers(x,y,w,h);
    }
};
} // namespace mo_art
