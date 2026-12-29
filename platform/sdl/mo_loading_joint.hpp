// SPDX-License-Identifier: GPL-3.0-or-later
// A completely black palette entry is also the colour of unexplored
// ground. Require an unbroken run through one visible loading surface,
// with a lit, changed pavement sample on both ends of the same line.
R"metal(
__attribute__((noinline)) bool loadingJoint(texture2d<float> tex,texture2d<float> map,
        float2 coord,float2 lo,float2 hi,float2 worldOffset) {
    if (map.get_width()<512u || map.get_height()<=32u || any(coord<lo) || any(coord>hi) ||
        any(coord<0.) || coord.x>=float(map.get_width()) || coord.y+32.>=float(map.get_height()) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0,0,0,48))) return false;
    uint2 key=unpack16(bytesAt(map,uint2(coord)));
    uint instance=key.y&4095u;
    if (!instance || instance>=2048u || !key.x || !(key.y>>12) || (key.y>>12)>9u) return false;
    uint2 address=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 info=bytesAt(map,address+uint2(2,0));
    if (info.y!=48u || info.z || info.w>1u ||
        (info.x!=18u && info.x!=20u && info.x!=29u && info.x!=48u && info.x!=50u &&
         info.x!=77u && info.x!=79u && info.x!=105u && info.x!=106u)) return false;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    float2 size=float2(unpack16(bytesAt(map,address+uint2(1,0))));
    float2 at=coord+worldOffset-float2(anchor);
    if (any(size<3.) || any(size>210.) || any(at<0.) || any(at>=size)) return false;
    constexpr int2 axes[]={int2(1,0),int2(0,1),int2(1,1),int2(1,-1)};
    for (uint axis=0;axis<4;++axis) {
        bool both=true;
        for (int side=-1;side<=1;side+=2) {
            bool lit=false;
            for (int step=1;step<=4;++step) {
                float2 delta=float2(axes[axis]*(side*step));
                float2 q=coord+delta;
                if (any(q<lo) || any(q>hi) || any(at+delta<0.) || any(at+delta>=size) ||
                    q.x>=float(map.get_width()) || q.y+32.>=float(map.get_height())) break;
                uint2 next=unpack16(bytesAt(map,uint2(q)));
                if ((next.y&4095u)!=instance || !next.x || !(next.y>>12) || (next.y>>12)>9u) break;
                uint4 tap=bytesAt(tex,uint2(q));
                if (tap.w!=48u) break;
                uint rgb=((tap.x&248u)<<8)|((tap.y&252u)<<3)|(tap.z>>3);
                if (any(tap.xyz!=0u)) { lit=rgb!=0u && rgb!=next.x; break; }
            }
            if (!lit) { both=false; break; }
        }
        if (both) return true;
    }
    return false;
}
)metal"
