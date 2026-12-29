// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_roster.hpp"
#include <cstdint>

namespace mo_world {
// The upper corner of the occupied map cells. These coordinates are stable
// across cropped artwork, damage, scrolling and independently moving fittings.
// No game object or ownership pointer is retained by the presentation layer.
struct Site {
    int16_t x=0,y=0,z=0;
    uint8_t w=0,h=0,cell=0;
    bool flat=false;
    explicit operator bool() const {return w!=0;}
    bool same(Site other) const {
        return w && x==other.x && y==other.y && z==other.z && w==other.w &&
               h==other.h && cell==other.cell && flat==other.flat;
    }
    static Site make(const char *id,int u,int v,int height,int width,int depth) {
        if (!id || !*id || width<=0 || depth<=0 || width>16 || depth>16 ||
            u<-32768 || u>32767 || v<-32768 || v>32767 || height<-32768 || height>32767) return {};
        const int sprite=mo_art::structure(id);
        bool field=false;
        if (sprite<0) {
            // Only allow the known, rectangular, deployed and field-effect
            // variants. Custom mission scenery may have arbitrary foundations.
            char key[9];
            auto name=mo_art::rosterId(id,key);
            constexpr std::string_view mines[]={"GACRYO","NATRAP","YAVNMM","FAFILD","FACONF"};
            constexpr std::string_view extra[]={"NAFIST","NAFURY","YAQUAD","FAMSA","FAMSAW","FAORCI",
                "FABOID","FASWPR"};
            field=std::find(std::begin(mines),std::end(mines),name)!=std::end(mines);
            if (!field && std::find(std::begin(extra),std::end(extra),name)==std::end(extra)) return {};
        }
        return {int16_t(u),int16_t(v),int16_t(height),uint8_t(width),uint8_t(depth),uint8_t(sprite<0?0:sprite),field};
    }
    bool notch() const {
        return (cell==42 && w==3 && h==3) || (cell==54 && w==4 && h==4);
    }
    // At projected column k=u-v find the rear and front occupied cells.
    // A diagonal contributes to two neighbouring half-diamonds. The missing
    // southern corners on the reactor and dome are real building sites.
    bool ray(int k,int &first,int &last) const {
        int a=std::max(int(x),int(y)+k), b=std::min(int(x)+w-1,int(y)+h-1+k);
        if (notch() && b-k==y+h-1 && (b==x || b==x+w-1)) --b;
        if (a>b) return false;
        first=2*a-k;
        last=2*b-k;
        return true;
    }
    static int irregular(Site a,Site b) {
        int result=0;
        int lo=std::max(a.x-a.y-a.h,b.x-b.y-b.h),hi=std::min(a.x-a.y+a.w,b.x-b.y+b.w);
        for (int k=lo;k<=hi;++k) {
            int startA,endA;
            if (!a.ray(k,startA,endA)) continue;
            for (int p=k-1;p<=k+1;++p) {
                int startB,endB;
                if (!b.ray(p,startB,endB)) continue;
                int next=(startA>endB)-(endA<startB);
                if (!next || (result && next!=result)) return 0;
                result=next;
            }
        }
        return result;
    }
    // Return +1 when A is in front, -1 when B is in front, 0 when the
    // native depth test must decide. Never bridge a change of elevation.
    static int compare(Site a,Site b) {
        if (!a || !b || a.z!=b.z) return 0;
        if (a.notch() || b.notch()) return irregular(a,b);
        const int gap=(a.x-a.y)-(b.x-b.y);
        if (gap>=a.h+b.w || -gap>=a.w+b.h) return 0;
        return int(a.x>=b.x+b.w || a.y>=b.y+b.h)-int(b.x>=a.x+a.w || b.y>=a.y+a.h);
    }
};
}
