// SPDX-License-Identifier: GPL-3.0-or-later
R"metal(
// A palette-zero run in a damaged body can end exactly where the same
// object's HD paint continues onto a visible ground sample. The normal
// body-only witness cannot cross that material boundary. Never infer a
// continuation from position or colour alone.
inline uint seamEnd(texture2d<float> tex,texture2d<float> map,float2 at,float2 dir,
                    float2 lo,float2 hi,uint instance) {
    for (uint step=1u;step<=7u;++step) {
        at+=dir;
        if (any(at<lo) || any(at>hi)) break;
        uint2 key=unpack16(bytesAt(map,uint2(at)));
        if ((key.y&4095u)!=instance) break;
        uint4 tap=bytesAt(tex,uint2(at));
        // A verified monument seam is traversable only as the same
        // unlit body. It cannot count as a lit endpoint.
        if (tap.w==32u || (tap.w==33u && all(tap.xyz==0u))) {
            if (any(tap.xyz!=0u)) return step;
            uint floorID=key.y>>12;
            if (!key.x || !floorID || floorID>9u) break;
        } else {
            // Projected ground stores its exact pre-paint RGB565 value.
            // An occluder, fire, fog, a stale pass or a different material
            // must stop the ray, even if the old token is still present.
            uint raw=((tap.x&248u)<<8)|((tap.y&252u)<<3)|(tap.z>>3);
            if (tap.w>=176u && tap.w<=184u && raw && key.x==raw) return 8u|step;
            break;
        }
    }
    return 0u;
}

__attribute__((noinline)) bool projectedSeam(texture2d<float> tex,texture2d<float> map,
        texture2d<float> structures,texture2d<float> damage,float2 coord,float2 offset,
        float2 lo,float2 hi,uint instance) {
    if (!instance || instance>=2048u || structures.get_width()!=3840u ||
        structures.get_height()!=3840u || any(coord<lo) || any(coord>hi) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0u,0u,0u,32u))) return false;
    uint2 saved=unpack16(bytesAt(map,uint2(coord)));
    if (!saved.x || !(saved.y>>12) || (saved.y>>12)>9u || (saved.y&4095u)!=instance) return false;
    uint2 address=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 info=bytesAt(map,address+uint2(2,0));
    uint cell=info.x;
    if (info.y!=32u || info.w!=1u || cell<16u || cell>=144u) return false;
    // The hydraulic and fan strokes distort their texture coordinates.
    // Only test ordinary stationary body coordinates here.
    if ((info.z>>1) && (cell==56u || cell==126u || cell==129u || cell==131u)) return false;
    float2 size=float2(unpack16(bytesAt(map,address+uint2(1,0)))&2047u);
    if (any(size<1.) || !damageKey(damage,cell,size) ||
        any(bytesAt(structures,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return false;
    uint2 origin=damagePair(bytesAt(damage,uint2(cell,0)));
    uint2 extent=damagePair(bytesAt(damage,uint2(cell,1)));
    uint reserved=all(bytesAt(damage,uint2(255u,1u))==uint4(77u,86u,1u,255u)) ? 85u:4u;
    if (origin.y<reserved || any(extent<3u) || any(origin+extent>uint2(2560u,2048u))) return false;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    float2 point=coord+offset-float2(anchor);
    float2 scale=(float2(extent)-1.)/size;
    constexpr float2 axes[]={float2(1,0),float2(0,1),float2(1,1),float2(1,-1)};
    for (uint i=0u;i<4u;++i) {
        uint first=seamEnd(tex,map,coord,axes[i],lo,hi,instance);
        if (!first) continue;
        uint last=seamEnd(tex,map,coord,-axes[i],lo,hi,instance);
        // Exactly one lit native body endpoint and one matching projection.
        if (!last || !((first^last)&8u)) continue;
        bool solid=true;
        for (int step=-int(last&7u);step<=int(first&7u) && solid;++step) {
            float2 q=point+axes[i]*float(step);
            if (any(q<.5) || any(q>size-.5)) { solid=false; break; }
            uint2 p=uint2(.5+q*scale);
            if (any(p<1u) || any(p+1u>=extent)) { solid=false; break; }
            // Inspect a full 3x3 patch at each native sample including
            // the endpoints. A transparent lip is never an interior seam.
            uint2 start=origin+p-1u;
            for (uint y=0u;y<3u && solid;++y)
                for (uint x=0u;x<3u;++x)
                    if (damage.read(start+uint2(x,y)).a<239.5/255.) { solid=false; break; }
        }
        if (solid) return true;
    }
    return false;
}
// The old silhouette can exceed the new one by a few source pixels.
// This separate check handles partial coverage. A roof and a projection
// of the same building must bound the sample on one straight line. A
// purely native pair was handled earlier. Around a corner require a
// strictly enclosing triangle of three lit pixels of this same roof.
// Never treat effects, uncovered ground or the edge of the map as proof.
__attribute__((noinline)) bool edgeFinish(texture2d<float> tex,texture2d<float> map,
        float2 coord,float2 lo,float2 hi,uint instance) {
    if (!instance || instance>=2048u || any(coord<lo) || any(coord>hi) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0u,0u,0u,32u))) return false;
    uint2 saved=unpack16(bytesAt(map,uint2(coord)));
    if ((saved.y&4095u)!=instance || !saved.x || !(saved.y>>12) || (saved.y>>12)>9u) return false;
    constexpr float2 axes[]={float2(1,0),float2(1,1),float2(0,1),float2(-1,1)};
    uint ends=0u;
    for (uint i=0u;i<4u;++i) {
        uint a=seamEnd(tex,map,coord, axes[i],lo,hi,instance);
        uint b=seamEnd(tex,map,coord,-axes[i],lo,hi,instance);
        if (a && b && ((a^b)&8u)) return true;
        if (a && a<8u) ends|=1u<<i;
        if (b && b<8u) ends|=16u<<i;
    }
    // Three positive angular steps of under four eighth-turns can
    // sum to a full turn only as a rotation of 2,3,3. No open half-plane.
    ends|=ends<<8;
    return (ends & (ends>>2) & (ends>>5) & 255u)!=0u;
}
// A few solid black pixels can survive along a moving flame. Only
// borrow light from a confirmed, visible flame facing a lit portion of
// this very roof. Never fetch hidden art or use fire as proof of a
// projected silhouette. Both paths stop at the first change in coverage.
__attribute__((noinline)) float3 reflectedFlame(texture2d<float> tex,texture2d<float> map,
        float2 coord,float2 offset,float2 lo,float2 hi,uint instance) {
    if (!instance || instance>=2048u || any(coord<lo) || any(coord>hi) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0u,0u,0u,32u))) return float3(0.);
    uint2 saved=unpack16(bytesAt(map,uint2(coord)));
    if ((saved.y&4095u)!=instance || !saved.x || !(saved.y>>12) || (saved.y>>12)>9u) return float3(0.);
    uint2 base=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 roof=bytesAt(map,base+uint2(2u,0u));
    if (roof.x<16u || roof.x>=144u || roof.y!=32u || roof.w!=1u) return float3(0.);
    int2 corner=int2(unpack16(bytesAt(map,base)));
    corner=select(corner,corner-65536,corner>=32768);
    uint2 roofSize=unpack16(bytesAt(map,base+uint2(1u,0u)))&2047u;
    float2 pos=coord+offset-float2(corner);
    if (any(roofSize<uint2(4u,6u)) || roofSize.y>1024u ||
        any(pos<0.) || any(pos>=float2(roofSize))) return float3(0.);
    constexpr int2 axes[]={int2(1,0),int2(0,1),int2(1,1),int2(-1,1)};
    float hottest=0.;
    for (int k=0;k<8;++k) {
        float2 d=float2(axes[k&3])*(k>=4 ? -1. : 1.);
        for (int s=1;s<=4;++s) {
            float2 at=coord+float(s)*d;
            if (any(at<lo) || any(at>hi)) break;
            uint2 key=unpack16(bytesAt(map,uint2(at)));
            uint4 tap=bytesAt(tex,uint2(at));
            if ((tap.w==32u || tap.w==33u) && (key.y&4095u)==instance && !any(tap.xyz!=0u) &&
                all(pos+float(s)*d>=0.) && all(pos+float(s)*d<float2(roofSize)) &&
                key.x && (key.y>>12) && (key.y>>12)<=9u) continue;
            uint id=key.y&4095u;
            if (tap.w!=160u || id<2048u || tap.x<176u || tap.y<54u || tap.z*10u>=tap.x*7u) break;
            uint2 address=uint2(4u*(id%128u),map.get_height()-32u+id/128u);
            uint4 info=bytesAt(map,address+uint2(2u,0u));
            if ((info.x&~3u)!=4u || info.y!=160u || info.z || info.w) break;
            int2 origin=int2(unpack16(bytesAt(map,address)));
            origin=select(origin,origin-65536,origin>=32768);
            float2 point=at+offset-float2(origin);
            uint2 extent=unpack16(bytesAt(map,address+uint2(1u,0u)));
            if (any(point<0.) || any(extent<uint2(4u,6u)) || any(extent>64u) || any(point>=float2(extent))) break;
            for (int j=1;j<=18;++j) {
                float2 other=coord-float(j)*d;
                float2 witness=pos-float(j)*d;
                if (any(other<lo) || any(other>hi) || any(witness<0.) || any(witness>=float2(roofSize))) break;
                uint2 mark=unpack16(bytesAt(map,uint2(other)));
                uint4 body=bytesAt(tex,uint2(other));
                if ((mark.y&4095u)!=instance || (body.w!=32u && !(body.w==33u && all(body.xyz==0u)))) break;
                if (any(body.xyz!=0u)) {
                    float heat=(float(tap.x)+.35*float(tap.y))/344.;
                    hottest=max(hottest,heat/(1.+.15*float(s*s)*dot(d,d)));
                    break;
                }
                if (!mark.x || !(mark.y>>12) || (mark.y>>12)>9u) break;
            }
            break;
        }
    }
    return hottest*float3(.26,.114,.053);
}
)metal"
