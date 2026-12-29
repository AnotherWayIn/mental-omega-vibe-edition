// SPDX-License-Identifier: GPL-3.0-or-later
// Verify cached, uncached, tagged and untagged frame addressing.
#include "mo_trim.hpp"
#include <cassert>
#include <cstdio>
#include <initializer_list>
int main() {
    using namespace mo_trim;
    unsigned checked=0,hidden=0;
    for (const auto &m:models) {
        assert(m.first==checked && m.count>0 && m.count%32==0);
        for (unsigned i=0;i<m.count;++i) {
            const auto &c=crops[checked++];
            int x=-31,y=29,w=c.width,h=c.height;
            if (!c.width) {
                w=h=1;
                assert(!fit(m.name,i,x,y,w,h) && x==-31 && y==29 && w==1 && h==1);
                ++hidden;continue;
            }
            assert(fit(m.name,i,x,y,w,h));
            assert(x==c.x-31 && y==c.y+29 && w==c.w && h==c.h && w>0 && h>0);
            for(int offset:{-30,-3,0,7,40}) {
                int ax=0,ay=0,aw=c.width+offset,ah=c.height+offset;
                if (aw<=0 || ah<=0) continue;
                assert(fit(m.name,0x80000000u|(i+m.count),ax,ay,aw,ah));
                assert(ax>=0 && ay>=0 && aw>0 && ah>0 && ax+aw<=c.width+offset && ay+ah<=c.height+offset);
                if (!offset) assert(ax==c.x && ay==c.y && aw==c.w && ah==c.h);
            }
        }
    }
    assert(checked==sizeof(crops)/sizeof(*crops));
    int x=9,y=-7,w=12,h=14;
    assert(!fit("UNKNOWN",0,x,y,w,h) && x==9 && y==-7 && w==12 && h==14);
    assert(!fit(nullptr,0,x,y,w,h));
    std::printf("PASS %u layouts, %u invisible placeholders, tagged indices, camera offsets, raw and resized bounds\n",checked,hidden);
}
