// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_roster.hpp"
#include "mo_specialists.hpp"
#include "mo_fx.hpp"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace mo_art {
// A campaign is free to assign a familiar class a completely different
// image. Keep the matching role where known. Unknown images retain the
// frame redraw without a potentially incorrect painted uniform.
inline const char *costume(const char *id,const char *image) {
    if (!id || !image || !*image) return nullptr;
    if (!strcasecmp(id,image)) return id;
    struct Look {const char *image, *role;};
    static constexpr Look kits[]={
#include "mo_costumes.inc"
    };
    auto find=[&](const char *key) -> const char * {
        const auto end=std::end(kits);
        auto first=std::lower_bound(std::begin(kits),end,key,
                        [](const Look &item,const char *s){return strcasecmp(item.image,s)<0;});
        if (first==end || strcasecmp(first->image,key)) return nullptr;
        for (auto it=first;it!=end && !strcasecmp(it->image,key);++it)
            if (!strcasecmp(it->role,id)) return id;
        return first->role;
    };
    if (auto role=find(image)) return role;
    size_t len=strlen(image);
    if (len>1 && len<32 && (image[len-1]=='A' || image[len-1]=='a')) {
        char bare[32]{};
        memcpy(bare,image,len-1);
        return find(bare);
    }
    return nullptr;
}

// This is scoped to the main body draw only. Engine pointers are never
// retained beyond a call, including when a draw is skipped or clipped.
struct Pose {
    int material=0, cell=0;
    unsigned flags=0, team=0, motion=0;
    bool mirror=false;
    // Packed only on live infantry records. The legacy atlas preview can
    // still request a static cell, without inventing an engine sequence.
    unsigned sequence=0, cycle=0;
    void select(int kind,const char *id,int direction,int action,int phase,unsigned rgb) {
        *this={};
        if (!kind || !id) return;
        if (kind==1) {
            cell=structure(id);
            if (cell<0) return;
            material=32;
            flags=action ? 1 : 0;
            team=rgb;
        } else if (kind==2) {
            if (action<0 || action>41) return;
            unsigned count=unsigned(phase)>>16;
            if (count) {
                unsigned stage=(unsigned(phase)&65535u)%count;
                sequence=unsigned(action+1) | ((direction&7u)<<6) | (count>1 ? 512u : 0u);
                cycle=(stage*128u)/count;
                phase=int(cycle>>4);
            }
            int group=troop(id);
            if (group<0) {
                const auto *entry=specialists::find(id);
                if (!entry) return;
                group=entry->originalGroup>=0 ? entry->originalGroup : 4+entry->row;
            }
            // SequenceName in infatype.cpp gives the runtime action order.
            // Rows 32 onward in the specialist sheets use nonhuman anatomy.
            const bool human=group<4+32;
            const bool striding=group!=4+39 && group!=4+35; // quad, raven
            const bool firing=action==4 || action==8 || action==22 || action==26 ||
                              action==29 || action==40 || action==41;
            switch (action) {
                case 3: case 37: case 39: // walk, panic, carry
                    if (striding) motion=1+(phase&7);
                    else if (group==4+35) motion=14;
                    break;
                case 5: case 7: case 27: case 28: case 29: case 30: case 31: case 38:
                    if (human) motion=9;
                    break;
                case 2: case 8: case 41:
                    if (human) motion=10;
                    break;
                case 6:
                    motion=human ? 11+(phase&1) : striding ? 1+(phase&7) : 0;
                    break;
                case 16: case 17: case 18: case 19: case 22:
                    motion=13;
                    break;
                case 23: case 24: case 25: case 26:
                    // Powered flight must retain the jetpack, wings or suit.
                    // A raven uses its native wing animation instead.
                    if (group==4+35) motion=14;
                    break;
                case 33: // suspended from a parachute
                    motion=14;
                    break;
                case 32:
                    if (human) motion=15;
                    break;
                case 11: case 12: case 13: case 14: case 15:
                case 20: case 21: case 34: case 35: case 36:
                    motion=16;
                    break;
            }
            direction&=7;
            mirror=direction>4;
            int column=std::min(3,mirror ? 8-direction : direction);
            const bool walking=motion>=1 && motion<=8;
            if (!group && (walking || firing)) group=1;
            cell=group*4+column;
            material=96;
            team=rgb;
            // Walking and firing still use the original footfall and recoil.
            flags=(walking ? 2 : firing ? 4 : 0) | ((phase&7)<<3);
            if (group==2) {
                char key[9];
                const auto name=rosterId(id,key);
                if (name=="FLAMER" || name=="SP_FLAMER") flags|=1u<<6;
                else if (name=="DESO" || name=="DESOR" || name=="SP_DESOR") flags|=2u<<6;
                else if (name=="GGI" || name=="FLAKT" || name=="ENFO" ||
                         name=="SP_GGI" || name=="XFLAKT") flags|=3u<<6;
            }
        } else if (kind==3 && action>0 && phase>=0 && phase<action) {
            const int fx=effect(id);
            if (fx<0) return;
            material=fx ? 160 : 192;
            const int frames=fx ? 4 : 16;
            cell=(fx ? (fx-1)*4 : 0)+int(uint64_t(phase)*frames/action);
        } else if (kind==5 && direction>=0 && direction<32) {
            material=64;
            cell=direction;
            flags=unsigned(action)&255;
        } else if (kind==6) {
            material=80;
            cell=direction&15;
            flags=((unsigned(phase)&15)<<4)|(unsigned(action)&15);
            team=rgb;
        }
    }
};

struct Sprites {
    // One extra texture, nearest sampled. Visible entries hold the pre-draw
    // RGB565 and a 16-bit index. The last 32 rows hold four RGBA8 texels per
    // instance. Coordinates are in map space, so camera pans need no rebasing.
    static constexpr int columns=128,rows=32,limit=columns*rows,split=limit/2;
    std::vector<uint32_t> tiles, frame;
    Pose pose;
    bool active=false, live=false;
    int cameraX=0,cameraY=0;
    unsigned sample[split]{};
    unsigned nextBase=1, nextActor=split;
    uint32_t current=0;
    static uint32_t pair(int x,int y) {return uint16_t(x) | uint32_t(uint16_t(y))<<16;}
    void begin(bool cache,bool reset,int w,int h,int dx,int dy) {
        pose={};
        current=0;
        if (!active || w<columns*4) {live=false;return;}
        size_t n=size_t(w)*h;
        if (!live || tiles.size()!=n || frame.size()!=n+size_t(w)*rows) {
            tiles.assign(n,0);
            frame.assign(n+size_t(w)*rows,0);
            reset=true;
            live=true;
        }
        if (reset) {
            nextBase=1;
            std::fill_n(sample,split,0);
            std::fill(tiles.begin(),tiles.end(),0);
        } else if (dx || dy) {
            // The scene rejects moves of a full screen or more before here.
            // Move rows in overlap-safe order, clearing only the new strips.
            int left=std::max(dx,0), span=w-std::abs(dx);
            for (int line=0;line<h;++line) {
                int y=dy>0 ? h-1-line : line;
                auto *out=tiles.data()+size_t(y)*w;
                if (unsigned(y-dy)>=unsigned(h)) {
                    std::fill_n(out,w,0);
                    continue;
                }
                auto *src=tiles.data()+size_t(y-dy)*w;
                memmove(out+left,src+(left-dx),span*sizeof(uint32_t));
                if (dx>0) std::fill_n(out,dx,0);
                if (dx<0) std::fill_n(out+span,-dx,0);
            }
        }
        if (!cache) {
            nextActor=split;
            memcpy(frame.data(),tiles.data(),n*sizeof(uint32_t));
        }
    }
    uint32_t *record(unsigned index,int w,int h) {
        return frame.data()+(h+index/columns)*size_t(w)+4*(index%columns);
    }
    void before(int material,bool cache,int w,int h,int x,int y,int sw,int sh) {
        current=0;
        if (!live || material!=pose.material || !material || sw<1 || sh<1 || (pose.cell!=255 && (sw<4 || sh<6)) ||
            sw>2047 || sh>1024 || x<-32768 || y<-32768 || x>32767 || y>32767) return;
        // Extents use eleven bits. Use the five spare bits in each
        // component for the action, eight-way direction and animation flag.
        const uint32_t origin=pair(x,y), extent=pair(sw,sh) |
            ((pose.sequence&31u)<<11) | ((pose.sequence>>5)<<27);
        const uint32_t identity=pose.cell | (material<<8) |
            (material==80 ? ((pose.flags&0xf0u)<<24) : 0u);
        const uint32_t identityMask=material==80 ? 0xf000ffffu : 0xffffu;
        unsigned index;
        if (cache) {
            // Repaint of the same base (e.g. damage, dirty strip). Never
            // recycle a visible slot belonging to a different building.
            // A tree and a building can share their cropped top-left corner.
            // A partial redraw keeps the same full extent and wall style.
            for (index=1;index<nextBase;++index) {
                const auto *d=record(index,w,h);
                if (d[0]==origin && d[1]==extent && (d[2]&identityMask)==identity) break;
            }
            if (index==split) {
                // On long camera tours reclaim an entry only after its
                // entire rectangle has moved outside the cached surface.
                for (index=1;index<split;++index) {
                    auto *d=record(index,w,h);
                    int ax=int16_t(d[0])-cameraX,ay=int16_t(d[0]>>16)-cameraY;
                    if (ax>=w || ay>=h || ax+int(d[1]&2047)<=0 || ay+int((d[1]>>16)&2047)<=0) break;
                }
                if (index==split) return;
                sample[index]=0;
            } else if (index==nextBase) ++nextBase;
        } else {
            if (nextActor==limit) return;
            index=nextActor++;
        }
        auto *data=record(index,w,h);
        // A change of damage stage can reuse the same rectangle. Evidence
        // of a previous draw must belong to this stage before a clipped strip
        // can reuse it, even for the same house and sprite.
        if (cache && material==32 && sample[index] && ((data[2]>>24)&1u)!=(pose.flags&1u))
            sample[index]=0;
        data[0]=origin; data[1]=extent;
        const unsigned movement=((pose.sequence ? pose.cycle : pose.motion)<<1)|unsigned(pose.mirror);
        data[2]=pose.cell | (material<<8) | (movement<<16) | (pose.flags<<24);
        data[3]=pose.team | (cache && sample[index] ? data[3]&0xff000000u : 0x38000000u);
        current=index<<16;
    }
};
}
