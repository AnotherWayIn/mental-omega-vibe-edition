// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// All changes happen at presentation. The CPU picture remains the engine's
// unmodified RGB565 surface for mouse picking, saves and voxel depth tests.
#if defined(SDL_PLATFORM_MACOS) && defined(RA2_NATIVE_YR) && !defined(RA2_NATIVE_ENGINE) && SDL_VERSION_ATLEAST(3,4,0)
#define MO_MAC_METAL 1
#include "mo_frames.hpp"
#include "mo_world.hpp"
#include "mo_atlas_binding.hpp"
namespace mo_metal {
static const char source[] = R"metal(
#include <metal_stdlib>
using namespace metal;
struct Input {
    float4 color [[user(locn0)]];
    float2 uv [[user(locn1)]];
};
inline float luma(float3 c) { return dot(c, float3(.24, .67, .09)); }
inline float delta(float3 a, float3 b) { return luma(abs(a - b)); }

// Join like-coloured pixels along a diagonal rather than interpolating
// across it. The triangle weights sum to one, including at texel centres.
inline float3 reconstruct(float3 a, float3 b, float3 c, float3 d, float2 f, float edge) {
    float3 base = mix(mix(a,b,f.x), mix(c,d,f.x), f.y);
    float ad = delta(a,d), bc = delta(b,c);
    float confidence = smoothstep(.028,.22,abs(ad-bc)) * (1.0-smoothstep(.06,.24,min(ad,bc)));
    float w = ad<bc ? min(f.x,f.y)-f.x*f.y : max(f.x+f.y-1.0,0.0)-f.x*f.y;
    return base + (a+d-b-c) * (w * confidence * edge);
}

struct Params { float4 field; float4 world; float4 lights[8]; float4 sources[8]; float4 pressure;
                float4 grid; uchar cards[64]; };
inline float grain(float2 cell) {
    float3 q=fract(cell.xyx*float3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z)-.5;
}

// The last 32 rows carry instance data, addressed using integer reads.
// Texture coordinates below stay fractional at Retina resolution.
inline uint4 bytesAt(texture2d<float> map,uint2 coord) {
    return uint4(round(map.read(coord)*255.));
}
inline uint2 unpack16(uint4 c) { return c.xz+256u*c.yw; }

inline float3 landscape(texture2d<float> terrain,sampler linearSampler,int tile,float2 world,float3 surface) {
    // Vary the phase gradually, keeping both sides of every tile edge in the
    // same map space. Leave the expansion joints in paving perfectly straight.
    float2 p=world*float2(1.,1.55);
    if (tile!=5) {
        p+=float2(p.y,-p.x)*.19;
        p+=float2(9.,7.)*sin(p.yx*.021)+float2(2.,3.)*sin(p.yx*.057);
    }
    float2 repeat=abs(fract(p/(tile==5 ? 238. : 348.))*2.-1.);
    float2 uv=(float2(tile%3,tile/3)+.016+.968*repeat)/3.;
    float3 detail=terrain.sample(linearSampler,uv,level(0)).rgb;
    constexpr float3 palette[]={
        float3(.82,.87,.94),float3(.34,.39,.12),float3(.74,.51,.29),
        float3(.08,.28,.39),float3(.24,.24,.25),float3(.51,.49,.46),
        float3(.34,.25,.19),float3(.37,.36,.35),float3(.26,.29,.12)};
    float3 base=palette[tile];
    float value=luma(surface);
    float ratio=clamp((value+.06)/(luma(base)+.06),.28,1.75);
    float3 pigment=detail*ratio;
    // Keep theatre light, road paint, coastlines and local elevation shading.
    float3 adapted=surface+(detail-base)*mix(.67,ratio,.66);
    float strength=tile==4 ? .44 : tile==3 ? .67 : tile==0 ? .94 : .68;
    float match=1.-smoothstep(.065,.28,delta(surface,base*ratio));
    if (tile!=0 && tile!=3) strength*=.50+.50*match;
    return mix(surface,mix(adapted,pigment,.38*match),strength*smoothstep(.02,.21,value));
}
inline float4 miniature(texture2d<float> sheet,sampler filter,float2 uv,float2 radius) {
    // A rotated four-tap footprint reduces shimmer on helmets and roof lines.
    float2 a=radius*float2(.36,.13), b=radius*float2(-.13,.36);
    return .25*(sheet.sample(filter,uv+a,level(0))+sheet.sample(filter,uv-a,level(0))+
                sheet.sample(filter,uv+b,level(0))+sheet.sample(filter,uv-b,level(0)));
}
// All bounds are in texels. Limit the entire filter footprint to this cell,
// including the outer samples when rendering a tiny distant unit.
inline float4 detail(texture2d<float> bank,sampler smp,uint id,float2 q,float2 pixel) {
    if (id>=368 || any(q<0.) || any(q>1.)) return float4(0.);
    float2 low=float2(unpack16(bytesAt(bank,uint2(2*id,0))));
    float2 high=float2(unpack16(bytesAt(bank,uint2(2*id+1,0))));
    float2 texel=1./float2(bank.get_width(),bank.get_height());
    float2 r=(high-low)*min(pixel,.28);
    float2 at=clamp(mix(low,high,q),low+r*.37,high-r*.37);
    return miniature(bank,smp,texel*(at+.5),texel*r);
}
inline float4 over(float4 top,float4 base) {
    return top+base*(1.-top.a);
}
inline float4 rampart(texture2d<float> bank,sampler smp,uint links,uint flags,float2 q,float2 pixel) {
    uint type=flags>>4, damage=flags&15u;
    float2 flipped=float2(1.-q.x,q.y);
    if (type==3) return detail(bank,smp,364+(links&1u),q,pixel);
    if (type==4) return detail(bank,smp,366+(links>>1),links&1u ? flipped:q,pixel);
    if (type==5) {
        links=links==0 ? 9u : links==1 ? 10u : 5u;
        type=0;
    }
    uint first=352+4*type;
    if (!links) return detail(bank,smp,first+2,q,pixel);
    if (links==9 && !damage) return detail(bank,smp,first+1,q,pixel);
    uint panel=first+(damage ? 3 : 0);
    if (links==5) return detail(bank,smp,panel,q,pixel);
    if (links==10) return detail(bank,smp,panel,flipped,pixel);
    // The original bounding box tightens around end posts and bends.
    // Rebuild each half-span, projecting rear arms before front arms.
    float left=(links&12u) ? 0. : .39, right=(links&3u) ? 1. : .61;
    float top=(links&9u) ? 0. : .20, bottom=(links&6u) ? 1. : .80;
    float2 pt=mix(float2(left,top),float2(right,bottom),q);
    float4 a=detail(bank,smp,panel,pt,pixel);
    float4 b=detail(bank,smp,panel,float2(1.-pt.x,pt.y),pixel);
    float4 ink=float4(0.);
    if ((links&1u) && pt.x>=.46) ink=a;
    if ((links&8u) && pt.x<=.54) ink=over(b,ink);
    if (type!=1) ink=over(detail(bank,smp,first+2,(pt-.5)/float2(.245,.70)+.5,pixel),ink);
    if ((links&4u) && pt.x<=.54) ink=over(a,ink);
    if ((links&2u) && pt.x>=.46) ink=over(b,ink);
    return ink;
}
)metal"
#include "mo_redraw.hpp"
R"metal(
inline float3 spriteColor(texture2d<float> terrain,texture2d<float> structures,texture2d<float> troops,texture2d<float> blasts,
                          texture2d<float> map,texture2d<float> bank,texture2d<float> frames,sampler linearSampler,int tag,float2 pix,float2 world,float2 footprint,float3 original) {
    if (pix.x>=float(map.get_width()) || pix.y+32.>=float(map.get_height())) return original;
    uint2 entry=unpack16(bytesAt(map,uint2(pix)));
    uint idx=entry.y&4095u;
    if (idx==0 || idx>=4096) return original;
    uint2 address=uint2(4*(idx%128),map.get_height()-32+idx/128);
    uint4 info=bytesAt(map,address+uint2(2,0));
    bool overlay=tag==0;
    if (overlay) tag=int(info.y);
    if (info.y!=uint(tag) || (tag==32 && info.x>=(structures.get_width()==3840u ? 144u : 16u))) return original;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    uint2 extent=unpack16(bytesAt(map,address+uint2(1,0)));
    uint seq=tag==96?((extent.x>>11)|((extent.y>>11)<<5)):0u;
    float2 size=float2(extent&2047u);
    float2 q=(world-float2(anchor))/max(size,float2(1.));
    if (any(q<0.) || any(q>1.)) return original;
    if (info.x==255u && (tag==144 || tag==160)) {
        float2 low=float2(unpack16(bytesAt(map,address+uint2(3,0))));
        float zoom=float(info.z>>1);
        float2 wh=size*zoom;
        float2 uv=(low+clamp(q*wh,.5,wh-.5))/float2(4096.,12288.);
        float4 ink=frames.sample(linearSampler,uv,level(0));
        if (ink.a<.005) return original;
        // Compare against the painting at the source pixel centre. Where
        // the live palette differs, carry over the high-resolution relief
        // without replacing a team colour, a translucent field or a flash.
        float2 centre=clamp((floor(q*size)+.5)*zoom,.5,wh-.5);
        float4 base=frames.sample(linearSampler,(low+centre)/float2(4096.,12288.),level(0));
        float3 paint=ink.rgb/ink.a;
        float3 ref=base.rgb/max(base.a,.005);
        float match=1.-smoothstep(.07,.32,length(original-ref));
        float3 graded=original+(paint-ref)*clamp((luma(original)+.13)/(luma(ref)+.13),.4,1.15);
        float amount=info.w==0u ? .95 : 1.-.125*float(info.w);
        return mix(original,mix(graded,paint,.96*match),amount*ink.a);
    }
    // The depth-tested engine silhouette is authoritative. Only sample
    // layers belonging to this exact picture, including barrel and turret.
    if (info.x==255u && idx>=2048u && (tag==96 || tag==112 || tag==120 || tag==128)) {
        float4 ink=float4(0.);
        uint2 base=uint2((idx%256u)*16u,(idx-2048u)/256u);
        for (uint i=0;i<min(info.z>>1,4u);++i) {
            uint2 a=base+uint2(i*4,0);
            float2 low=float2(unpack16(bytesAt(frames,a)));
            float2 wh=float2(unpack16(bytesAt(frames,a+uint2(1,0))));
            int2 rel=int2(unpack16(bytesAt(frames,a+uint2(2,0))));
            rel=select(rel,rel-65536,rel>=32768);
            float2 dim=float2(unpack16(bytesAt(frames,a+uint2(3,0))));
            float2 coord=(world-float2(anchor+rel))/max(dim,float2(1.));
            if (any(coord<0.) || any(coord>1.)) continue;
            float2 uv=(low+clamp(coord*wh,.5,wh-.5))/float2(4096.,12288.);
            ink=over(frames.sample(linearSampler,uv,level(0)),ink);
        }
        if (ink.a<.005) return original;
        float3 paint=ink.rgb/ink.a;
        float3 team=map.read(address+uint2(3,0)).bgr;
        float accent=smoothstep(.08,.32,paint.r-max(paint.g,paint.b));
        paint=mix(paint,team*(.12+1.08*paint.r)+paint.g*.18,accent);
        paint*=.79+.40*smoothstep(.018,.32,luma(original));
        return mix(original,paint,.94*ink.a);
    }
    float2 local=q;
    if (info.z&1u) q.x=1.-q.x;

    if (tag==144 || tag==112 || tag==120 || tag==128) return original;
    uint cell=info.x;
    float2 pixel=min(footprint,1.)/max(size,float2(1.));
    if (tag==160) {
        float4 fx=detail(bank,linearSampler,288+cell,q,pixel);
        // The original animated color remains visible, especially on the
        // translucent fringes of smoke and short-lived electrical arcs.
        float fade=1.-smoothstep(.38,.5,max(abs(q.x-.5),abs(q.y-.5)));
        float power=(cell<8 || (cell>=16 && cell<28)) ? 1.26 : 1.;
        float3 paint=mix(original,fx.rgb*(power/max(fx.a,.004)),fx.a*fade*.87);
        if (cell>=16 && cell<28) {
            float2 d=q-.5;
            float stage=float(cell&3u);
            float r=length(d);
            float pulse=exp2(-28.*r*r);
            float3 aura;
            if (cell<20) {
                float arc=d.x+.08*sin(23.*d.y+stage*9.)+.04*sin(63.*d.y);
                aura=float3(.28,.72,1.)*(.38+1.7*exp2(-950.*arc*arc));
            } else if (cell<24) {
                float ring=r-(.1+.085*stage);
                aura=float3(.82,.29,1.)*(.28+1.26*exp2(-650.*ring*ring));
            } else {
                aura=float3(.17,1.,.83)*(.32+.95*pulse)+float3(1.,.85,.55)*exp2(-820.*d.y*d.y);
            }
            paint+=(1.-saturate(paint))*aura*fade*sqrt(fx.a);
        }
        return paint;
    }
    if (tag==192) {
        float2 uv=(float2(cell%4,cell/4)+.021+.958*q)*.25;
        float4 fx=blasts.sample(linearSampler,uv,level(0));
        float weight=1.-smoothstep(12.,16.,float(cell));
        float edge=1.-smoothstep(.41,.5,length(q-.5));
        return mix(original,fx.rgb*(1.12/max(fx.a,.004)),fx.a*weight*edge*.92);
    }

    // The artists' individual cells have different gutters. These rectangles
    // fit the painted extents, excluding antennas and boots in adjacent rows.
    constexpr float4 buildings[]={
        float4(14,76,299,302),float4(386,3,553,313),float4(644,62,917,304),float4(949,56,1252,312),
        float4(3,357,305,608),float4(320,325,620,616),float4(638,316,932,611),float4(951,321,1251,620),
        float4(29,626,289,932),float4(348,620,589,923),float4(640,681,931,902),float4(949,646,1246,925),
        float4(16,953,298,1247),float4(316,966,625,1238),float4(635,933,931,1247),float4(949,956,1246,1237)};
    constexpr float4 people[]={
        float4(40,1,119,153),float4(197,2,282,154),float4(352,2,441,154),float4(504,2,592,154),
        float4(43,159,114,293),float4(183,158,289,306),float4(323,157,450,295),float4(502,158,601,307),
        float4(35,313,121,462),float4(188,312,290,462),float4(337,313,452,463),float4(497,312,605,462),
        float4(41,469,122,616),float4(195,468,273,613),float4(349,468,408,612),float4(492,466,581,614)};
    uint motion=info.z>>1;
    // Single-frame ready/guard cells use the painted portrait. Every other
    // real engine action is articulated on its current, depth-tested pose.
    if (seq!=0u && ((seq&63u)>2u || (seq&512u) || ((seq>>6)&7u)==4u)) {
        float4 tint=map.read(address+uint2(3,0));
        float4 cloth=cell>=16u ? detail(bank,linearSampler,cell-16u,q,pixel) :
            miniature(troops,linearSampler,mix(people[cell].xy,people[cell].zw,q)/620.,pixel*.2);
        float3 dye=cloth.rgb/max(cloth.a,.004);
        if (cell<144 && any(tint.rgb>0.)) {
            float trim=smoothstep(.055,.24,dye.r-max(dye.g,dye.b));
            dye=mix(dye,tint.bgr*dye.r*1.38+.32*min(dye.g,dye.b),trim);
        }
        if (cell>=8 && cell<12 && (info.w>>6)>0) {
            uint weapon=info.w>>6;
            float3 pigment=weapon==1?float3(1.,.41,.08):weapon==2?float3(.53,1.,.14):float3(.76,.79,.84);
            dye=mix(dye,pigment*dye.b,smoothstep(.06,.26,dye.b-dye.r)*smoothstep(.15,.50,dye.b));
        }
        dye*=1.23*(.41+.59*smoothstep(.025,.20,tint.a))*float3(.963,1.,1.057);
        return specialistFrame(local,pixel,seq,float(motion)/128.,cell,original,dye,cloth.a,tint.bgr,overlay);
    }
    float4 ink;
    if (tag==64) {
        ink=detail(bank,linearSampler,320+cell,q,pixel);
    } else if (tag==80) {
        ink=rampart(bank,linearSampler,cell,info.w,q,pixel);
    } else if (tag==96 && cell<144 && motion>=9 && motion<=16 &&
               !(cell>=8 && motion==9)) {
        ink=detail(bank,linearSampler,256+4*(motion-9)+(cell&3u),q,pixel);
    } else {
        if (tag==96 && cell>=16) {
            ink=detail(bank,linearSampler,cell-16,q,pixel);
        } else if (tag==32 && cell>=16u) {
            uint s=cell-16u;
            uint2 tile=s<32u ? uint2(4u+s%8u, s/8u) : uint2((s-32u)%12u, 4u+(s-32u)/12u);
            float2 halfExtent=float2(bytesAt(structures,uint2(cell,1279u)).xy);
            float2 center=320.*float2(tile)+160.;
            float2 r=2.*halfExtent*min(pixel,.28);
            float2 at=center+(2.*q-1.)*max(halfExtent-.5,0.);
            at=clamp(at,center-halfExtent+.5+r*.37,center+halfExtent-.5-r*.37);
            ink=miniature(structures,linearSampler,at/3840.,r/3840.);
        } else {
            float4 bounds=tag==32 ? buildings[cell]/float(structures.get_width()) : people[cell]/620.;
            float2 uv=mix(bounds.xy,bounds.zw,q);
            float2 radius=(bounds.zw-bounds.xy)*pixel;
            ink=tag==32 ? miniature(structures,linearSampler,uv,radius) : miniature(troops,linearSampler,uv,radius);
        }
        if (tag==96 && cell<144 && motion>0 && motion<=9) {
            // The first stance follows the eight walk frames. Keep the
            // specialist's torso, weapon and headgear when kneeling too.
            float4 stride=detail(bank,linearSampler,224+4*(motion-1)+(cell&3u),q,pixel);
            ink=mix(ink,stride,smoothstep(.47,.63,q.y));
        }
    }
    float4 tint=map.read(address+uint2(3,0));
    float3 team=tint.bgr;
    float3 paint=ink.rgb/max(ink.a,.004);
    // Derive both masks from the unmodified artwork. A blue uniform is
    // not a coil, and an orange flame is not a patch of house trim.
    float3 sourcePaint=paint;
    if (tag==96 && cell>=8 && cell<12) {
        // The heavy suit is shared. Keep flame, chemical and conventional
        // weapons distinct from the electric coils, independent of team tint.
        float coil=smoothstep(.06,.26,paint.b-paint.r)*smoothstep(.15,.50,paint.b);
        uint weapon=info.w>>6;
        float3 color=weapon==1 ? float3(1.,.41,.08) : weapon==2 ? float3(.53,1.,.14) : float3(.76,.79,.84);
        if (weapon>0) paint=mix(paint,color*paint.b,coil);
    }
    if (any(team>0.) && ((tag==96 && cell<144) || (tag==32 && ((cell!=2 && cell<12) || cell>=16)) || (tag==80 && info.w<16))) {
        float mask=smoothstep(.055,.24,sourcePaint.r-max(sourcePaint.g,sourcePaint.b));
        paint=mix(paint,team*(sourcePaint.r*1.38)+.32*min(sourcePaint.g,sourcePaint.b),mask);
    }
    float exposure=tag==96 ? 1.23 : 1.02;
    float ambient=.41+.59*smoothstep(.025,.20,tint.a);
    paint*=exposure*ambient*float3(.963,1.,1.057);
    paint+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(paint));
    if (tag==32 && (info.w&1u)) {
        // Scorched metal and exposed damage from the actual damaged frame.
        paint=mix(paint*.66,original,.45);
    }
    uint old=entry.x;
    float3 behind=float3(old>>11,(old>>5)&63u,old&31u)/float3(31.,63.,31.);
    int underneath=int(entry.y>>12);
    if (overlay) behind=original;
    else if (underneath>0 && underneath<=9 && ink.a<.995)
        behind=landscape(terrain,linearSampler,underneath-1,world,behind);
    float3 result=mix(behind,paint,ink.a);
    if (tag==80 && (info.w&15u) && !overlay) result=mix(result,original,.26);
    if (tag==96 && cell>=144 && motion!=0) {
        // Animal legs, wings, swimming and collapse poses retain their
        // species-specific articulation from this exact simulation step.
        float nativeWeight=motion<=8 ? .84*smoothstep(.52,.84,q.y) : motion==16 ? .85 : .54;
        result=mix(result,original,nativeWeight);
    }
    if (tag==96 && (info.w&4u)) result=mix(result,original,((info.w>>3)&7u)<2u ? .34 : .19);
    return result;
}

// Work in source pixel units. Derivatives keep the line and texture widths
// sensible when dragging the window across displays with different density.
inline float3 trails(float2 pix,float4 source) {
    float age=(source.z+1.)/13.;
    constexpr float2 path[]={float2(-.70,-1.14),float2(.72,-.67),
        float2(-.91,-.35),float2(.41,-1.29),float2(-.14,-.94)};
    float2 point=pix-source.xy;
    float best=64.;
    for (int n=0;n<5;++n) {
        float2 velocity=path[n]*source.w;
        velocity.x*=sin(source.x*.21+source.y*.37)<0.?-1.:1.;
        float2 q=point-age*(velocity+float2(0.,age*52.));
        float2 step=(velocity+float2(0.,age*104.))*.044;
        float2 toTrail=q-step*clamp(dot(q,step)/max(.01,dot(step,step)),-1.,0.);
        best=min(best,dot(toTrail,toTrail));
    }
    float spark=exp2(-best*1.6)+.12*exp2(-best*.12);
    return float3(3.6,1.92,.46)*spark*(1.-age);
}

inline float3 materialColor(texture2d<float> tex, constant Params &p,
                           float2 pix,float2 lo,float2 hi,float2 footprint,
                           float4 centre,float4 diagonal,float3 color,texture2d<float> terrain,
                           texture2d<float> structures,texture2d<float> troops,texture2d<float> blasts,
                           texture2d<float> map,texture2d<float> bank,texture2d<float> frames,sampler linearSampler) {
    int tag=int(centre.a*255.0+.5);
    if (p.pressure.x>0. && p.world.w==3. && all(centre.rgb==0.) &&
        (tag>=240 || tag==0 || tag==224)) return float3(0.);
    float2 coord=floor(pix)+.5;
    float2 v=pix-coord;
    float4 L=tex.read(uint2(max(coord-float2(1,0),lo)));
    float3 l=L.rgb;
    float4 R=tex.read(uint2(min(coord+float2(1,0),hi)));
    float3 r=R.rgb;
    float4 T=tex.read(uint2(max(coord-float2(0,1),lo)));
    float3 t=T.rgb;
    float4 B=tex.read(uint2(min(coord+float2(0,1),hi)));
    float3 b=B.rgb;
    float3 mid=centre.rgb;
    if (p.world.w==2.) {
        if (tag==32) return float3(0,.8,1.);
        if (tag==64) return float3(.1,.5,.12);
        if (tag==80) return float3(.97,.72,.1);
        if (tag==96) return float3(.25,1.,0);
        if (tag==112) return float3(.9,.12,.04);
        if (tag==120) return float3(.36,.76,1.);
        if (tag==128) return float3(.98,1.,.1);
        if (tag==160) return float3(1.,.2,.95);
        if (tag==192) return float3(1.,.3,0);
        if (tag==224) return float3(.15,.09,.34);
        return float3(luma(mid)*.52);
    }
    // Round stair steps only where a diagonal is supported by neighbours
    // on both axes. Preserve single-pixel ridges and fine infantry details.
    float3 h=v.x<0.?l:r, k=v.y<0.?t:b;
    float3 oppositeH=v.x<0.?r:l, oppositeK=v.y<0.?b:t;
    float difference=min(delta(h,mid),delta(k,mid));
    float contrast=min(delta(h,oppositeH),delta(k,oppositeK));
    float join=smoothstep(.025,.135,min(contrast,difference)-1.6*delta(h,k));
    float density=1.-smoothstep(.54,1.13,max(footprint.x,footprint.y));
    float cornerWeight=smoothstep(.32,.73,abs(v.x)+abs(v.y));
    float3 curve=mix(mid,(h+k)*.5,cornerWeight);
    color=mix(color,curve,join*density*.90);

    if (all(mid==0.)) {
        // A roof or uniform can have opaque black outlines in its original
        // palette. Only replace one when this exact draw survives the final
        // visibility test and is surrounded by illuminated object pixels.
        if (p.world.w==3. && (tag==32 || tag==64 || tag==80 || tag==112 || tag==120 || tag==128 || tag==96)) {
            int neighbours=int(any(l>0.))+int(any(r>0.))+int(any(t>0.))+int(any(b>0.));
            if (neighbours>=2)
                return saturate(spriteColor(terrain,structures,troops,blasts,map,bank,frames,linearSampler,
                                            tag,pix,pix+p.world.xy,footprint,float3(0.)));
        }
        return float3(0.);
    }
    float lum=luma(color);
    float exposure=smoothstep(.015,.165,lum);
    float3 mean=(l+r+t+b)*.25;
    float relief=clamp(luma(mid-mean),-.23,.23);
    float slope=clamp(dot(float2(luma(r-l),luma(b-t)),float2(.42,.58)),-.32,.32);
    float headroom=4.*lum*(1.-lum);
    float2 world=pix+p.world.xy;
    float3 light=0.;
    bool overlay=tag>=176 && tag<192;
    if (overlay) tag+=64;
    if (tag>=240) {
        if (p.world.w==3. && tag<=248)
            color=landscape(terrain,linearSampler,tag-240,world,color);
        // Two scales of map-locked surface detail. Rocks and snow catch a
        // cool light, moss and earth retain the warmer local theatre palette.
        float fleck=grain(floor(world*2.));
        float coarse=grain(floor(world*float2(.5,1.)));
        float grit=(.052*fleck+.019*coarse)*density;
        float cool=smoothstep(-.09,.09,color.b-color.r);
        float grass=smoothstep(.01,.12,color.g-max(color.r,color.b));
        float3 tint=mix(float3(1.12,.94,.71),float3(.83,.97,1.15),cool);
        tint=mix(tint,float3(.90,1.28,.58),grass);
        float4 nearShade=tex.read(uint2(clamp(coord-float2(2,3),lo,hi)));
        float4 farShade=tex.read(uint2(clamp(coord-float2(4,6),lo,hi)));
        float contact=clamp(lum-luma(nearShade.rgb)-.13,0.,.32);
        // Tight, graduated contact shadows at the base of structures and feet.
        float shadow=nearShade.a<.45 ? .125 : 0.;
        shadow+=farShade.a<.20 ? .045 : 0.;
        color*=1.-shadow*float3(1.,.88,.7);
        color+=headroom*((.22*relief+.105*slope+grit)*tint-contact*.135);
        color+=float3(.07,.08,.09)*smoothstep(.36,.50,fleck)*density*
               smoothstep(.43,.76,lum)*cool;
    } else if (tag==32 || tag==144 || tag==80) {
        // Directional bevel and seam shading on opaque building pixels.
        float highlight=max(0.,slope+.35*relief);
        float shine=smoothstep(.26,.62,lum)*highlight;
        color+=headroom*(.33*relief+.22*slope)+shine*float3(.24,.23,.20);
        float lamp=smoothstep(.58,.95,max(mid.r,max(mid.g,mid.b)));
        color+=mid*lamp*.21*(1.-color);
    } else if (tag==96) {
        // Soft rim follows the sprite outline. Keep small team markings
        // distinct from the uniform even at fractional scaling.
        float rim=max(0.,luma(mid-(l+t)*.5));
        color=mix(float3(lum),color,1.16);
        color+=headroom*(.23*relief+.058)+float3(1.,.93,.74)*min(rim,.4)*.32;
    } else if (tag==224) {
        color*=float3(.915,.936,.978);
    } else if (tag==192 || tag==160) {
        float flame=smoothstep(.36,.91,color.r)*smoothstep(.03,.41,color.g)*
                    smoothstep(-.08,.16,color.r-color.b);
        float heat=tag==192 ? .96:.45;
        color+=flame*heat*float3(.74,.43,.19)*(1.-color);
        color+=headroom*(.13*relief+.14*slope);
    }

    bool actor=tag==96 || tag==112 || tag==120 || tag==128;
    bool painted=false;
    if (p.world.w==3. && (actor || tag==32 || tag==144 || tag==160)) {
        uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
        if (tag==32) {
            // No atlas pose means the visible building keeps its exact
            // game art. Use the existing texel footprint to refine it.
            if (id) {
                uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                painted=info.y==32u && info.x<(structures.get_width()==3840u ? 144u : 16u);
            }
            if (!painted && density>0.)
                color=redrawStructure(centre,L,R,T,B,diagonal,v,density,color);
        } else painted=id!=0 && map.read(uint2(4*(id%128)+2,map.get_height()-32+id/128)).r==1.;
    }
    if (p.world.w==3. && !painted && (tag==144 || tag==160 || actor))
        color=redrawFrame(centre,L,R,T,B,tex.read(uint2(clamp(coord+sign(v),lo,hi))),v,footprint,tag,color);
    if (p.world.w==3. && (overlay || (tag==32 && painted) || tag==64 || tag==80 || actor || (tag==144 && painted) || tag==160 || tag==192))
        color=spriteColor(terrain,structures,troops,blasts,map,bank,frames,linearSampler,overlay ? 0 : tag,pix,world,footprint,color);
    // Only emit from the visible hot fragments of a blast. Two falloffs
    // keep the white core tight while reflecting firelight on the ground.
    for (int j=0;j<int(p.world.z);++j) {
        float4 emitter=p.lights[j];
        float2 d=(pix-emitter.xy)/emitter.z;
        float d2=dot(d,d);
        if (d2<1.) {
            float falloff=1.-d2;
            float broad=falloff*falloff*emitter.w;
            float core=exp2(-d2*18.)*emitter.w;
            light+=float3(1.,.40,.096)*(.47*broad+.8*core);
            // A few bright fragments in the initial burst. Their streaks
            // follow the current tangent of each short ballistic trajectory.
            float4 source=p.sources[j];
            if (emitter.w>.32 && source.z<12. && (p.pressure.x==0. || d2<.64)) {
                light+=trails(pix,source);
            }
        }
    }
    color+=exposure*(1.-saturate(color))*(1.-exp2(-1.6*light));
    return saturate(color);
}

fragment float4 main0(Input i [[stage_in]], texture2d<float> tex [[texture(0)]],
                      texture2d<float> terrain [[texture(1)]], texture2d<float> structures [[texture(2)]],
                      texture2d<float> troops [[texture(3)]], texture2d<float> blasts [[texture(4)]],
                      texture2d<float> map [[texture(5)]], texture2d<float> bank [[texture(6)]], texture2d<float> frames [[texture(7)]], texture2d<float> weather [[texture(8)]], sampler linearSampler [[sampler(1)]],
                      sampler smp [[sampler(0)]], constant Params &params [[buffer(0)]]) {
    float4 field=params.field;
    float2 size(tex.get_width(),tex.get_height());
    float2 pix = i.uv*size;
    float2 footprint = max(fwidth(pix),float2(.001));
    float2 corner = floor(pix-.5)+.5;
    float2 f = pix-corner;
    bool world = all(pix>=field.xy) && all(pix<field.zw);
    float2 lo = world ? field.xy+.5 : float2(.5);
    float2 hi = world ? field.zw-.5 : size-.5;
    float2 s = clamp(corner,lo,hi);
    float2 t = clamp(corner+1.0,lo,hi);
    float4 a4 = tex.read(uint2(s));
    float3 a = a4.rgb;
    float4 b4 = tex.read(uint2(t.x,s.y));
    float3 b = b4.rgb;
    float4 c4 = tex.read(uint2(s.x,t.y));
    float3 c = c4.rgb;
    float4 d4 = tex.read(uint2(t));
    float3 d = d4.rgb;
    // A narrower transition on the HUD keeps one-pixel type and symbols
    // readable. At 1:1 a sample lands exactly at the original pixel.
    float2 span = clamp(footprint,world ? .72 : .56,1.0);
    float2 u = saturate((f-.5)/span+.5);
    float3 color = reconstruct(a,b,c,d,u,world ? .92 : .50);
    if (!world) {
        if (field.z>0. && pix.x>=field.z && params.pressure.z>0.) {
            float2 q=pix-float2(field.z,0.);
            if (q.x>18. && q.x<149. && q.y>=227.) {
                // Locate a named portrait using the engine's two-column
                // layout. Ignore gaps, empty slots and the native name bar.
                float2 origin=q-params.grid.xy;
                float2 pitch=params.grid.zw;
                if (all(origin>=0.) && all(pitch>=float2(60.,48.))) {
                    float2 slot=floor(origin/pitch);
                    float2 uv=origin-slot*pitch;
                    if (slot.x<2. && slot.y<30. && uv.x<60. && uv.y<36. &&
                        pix.y-uv.y+36.<=size.y && pix.x-uv.x+60.<=size.x) {
                        uint status=params.cards[uint(slot.y)*2u+uint(slot.x)];
                        if ((status&32u)!=0u) {
                            color=portraitColor(tex,pix,uv,f,a,b,c,d);
                            if (status&1u) {
                                // The engine already shades unavailable art.
                                // Remove its colour and keep the silhouette.
                                color=float3(.032,.041,.055)+luma(color)*float3(.74,.78,.84);
                            } else {
                                float3 tint=(status&16u)?float3(1.,.55,.18):
                                    (status&8u)?float3(1.,.8,.22):
                                    (status&4u)?float3(1.,.49,.32):float3(.24,.86,1.);
                                // Retain the stock progress clock and top
                                // text. Concentrate the tint along the rim.
                                float edge=min(min(uv.x,60.-uv.x),36.-uv.y);
                                float rim=1.-smoothstep(.5,6.,edge);
                                float amount=.22*rim+.045;
                                color=mix(color,tint,amount*smoothstep(0.,10.,uv.y));
                            }
                        }
                    }
                }
            } else if (q.y>=47. && q.y<157. && q.x>=34. && q.x<134.) {
                color=radarColor(a,b,c,d,f);
            }
        }
        return float4(color,1.0);
    }

    // A small exposure neighbourhood follows map coordinates while scrolling.
    // Exclude the interface and never light up fully unexplored terrain.
    float3 local = 0.0, glow = 0.0;
    constexpr float2 offsets[] = {float2(2,0),float2(0,2),float2(-2,0),float2(0,-2),
                                  float2(-4,-4),float2(4,-4),float2(-4,4),float2(4,4)};
    // The four samples used to reconstruct the full Retina target also
    // give a local lighting kernel. Reuse them during mass combat so those
    // pixels don't pay for another set of filtered samples.
    bool fast=params.pressure.w>0. && params.world.w==3.;
    bool busy=fast || params.pressure.x>0.;
    if (busy) {
        local=(a+b+c+d)*.25;
        float3 peak=max(max(a,b),max(c,d));
        glow=peak*(.16*smoothstep(.74,1.,max(peak.x,max(peak.y,peak.z)))*smoothstep(.32,.75,luma(peak)));
    } else for (int k=0;k<8;k++) {
        float3 p = tex.sample(smp,clamp(pix+offsets[k],lo,hi)/size,level(0)).rgb;
        local += p * .125;
        // Nearby bright lamps, fire and energy weapons get a restrained halo.
        float peak = max(p.r,max(p.g,p.b));
        glow += p * smoothstep(.76,1.0,peak) * smoothstep(.32,.75,luma(p)) * (k<4 ? .059 : .026);
    }
    float y = luma(color);
    float mid = 4.0*y*(1.0-y);
    float detail = clamp(y-luma(local),-.20,.20);
    color += mid * (.14*detail + .058*(y-.38));
    color = mix(float3(luma(color)),color,1.12);
    // Differentiate warm highlights and cool shadows without turning greys blue.
    color += mid * mix(float3(-.012,.004,.034),float3(.035,.021,-.013),smoothstep(.16,.75,y));
    color += glow * (1.0-saturate(color)) * smoothstep(.01,.10,y);
    if (fast) {
        // At one simulation tick per refresh, use the four reconstruction
        // samples as the material neighbourhood too. Keep exact instance
        // lookups, team colours and animation layers at display resolution.
        float4 cell=f.y<.5 ? (f.x<.5 ? a4:b4):(f.x<.5 ? c4:d4);
        int tag=int(cell.a*255.+.5);
        bool overlay=tag>=176 && tag<192;
        int material=overlay ? tag+64 : tag;
        bool actor=tag==96 || tag==112 || tag==120 || tag==128;
        bool prop=tag==32 || tag==64 || tag==80 || tag==144;
        float2 at=pix+params.world.xy;
        // A fully black pixel must stay hidden unless it is an outline
        // between lit object pixels, as in the normal-speed pass.
        if (all(cell.rgb==0.)) {
            if ((!actor && !prop) || tag==144) return float4(0.,0.,0.,1.);
            int neighbours=int(any(tex.read(uint2(max(pix-float2(1,0),lo))).rgb>0.))+
                           int(any(tex.read(uint2(min(pix+float2(1,0),hi))).rgb>0.))+
                           int(any(tex.read(uint2(max(pix-float2(0,1),lo))).rgb>0.))+
                           int(any(tex.read(uint2(min(pix+float2(0,1),hi))).rgb>0.));
            if (neighbours<2) return float4(0.,0.,0.,1.);
            color=float3(0.);
        }
        color=saturate(color);
        float relief=clamp(luma(cell.rgb-local),-.23,.23);
        float slope=clamp(luma((d-a)*.5+(c-b)*.08),-.32,.32);
        if (material>=240 && material<=248) {
            color=landscape(terrain,linearSampler,material-240,at,color);
            float4 nearShade=tex.read(uint2(max(pix-float2(2,3),lo)));
            float contact=clamp(y-luma(nearShade.rgb)-.13,0.,.32);
            color*=1.-(nearShade.a<.45 ? .125 : 0.)*float3(1.,.88,.7);
            color+=mid*(.28*relief+.135*slope+.052*grain(floor(at*2.))-.135*contact);
        } else if (prop) {
            color+=mid*(.40*relief+.28*slope);
        } else if (tag==96) {
            color=mix(float3(y),color,1.16)+mid*(.23*relief+.058);
        } else if (tag==224) {
            color*=float3(.915,.936,.978);
        } else if (tag==192 || tag==160) {
            float flame=smoothstep(.36,.91,color.r)*smoothstep(.03,.41,color.g)*smoothstep(-.08,.16,color.r-color.b);
            color+=flame*(tag==192 ? .96:.45)*float3(.74,.43,.19)*(1.-color);
        }
        if (actor || prop || overlay || tag==160 || tag==192)
            color=spriteColor(terrain,structures,troops,blasts,map,bank,frames,linearSampler,
                              overlay ? 0:tag,pix,at,footprint,color);
        // Compose all blast lights in one scalar pass.
        float energy=0.;
        float3 sparks=0.;
        for (int j=0;j<int(params.world.z);++j) {
            float4 e=params.lights[j];
            float2 d=pix-e.xy;
            float r=dot(d,d)/(e.z*e.z);
            if (r<1.) {
                float q=1.-r;
                energy+=(.47*q*q+.8*exp2(-r*18.))*e.w;
                if (r<.64 && e.w>.32 && params.sources[j].z<12.)
                    sparks+=trails(pix,params.sources[j]);
            }
        }
        if (energy>0.)
            color+=smoothstep(.015,.165,y)*(1.-saturate(color))*
                   (1.-exp2(-energy*float3(1.6,.64,.1536)-1.6*sparks));
        color=saturate(color);
    } else if (params.world.w>0.) {
        float4 centre=f.y<.5 ? (f.x<.5 ? a4:b4):(f.x<.5 ? c4:d4);
        float4 diagonal=f.y<.5 ? (f.x<.5 ? d4:c4):(f.x<.5 ? b4:a4);
        color=materialColor(tex,params,pix,lo,hi,footprint,centre,diagonal,saturate(color),terrain,structures,troops,blasts,map,bank,frames,linearSampler);
    }
    if (params.world.w==3. && any(color>.006)) {
        float4 cell=f.y<.5 ? (f.x<.5 ? a4:b4):(f.x<.5 ? c4:d4);
        int tag=int(cell.a*255.+.5);
        bool ground=tag>=240 || (tag>=176 && tag<192);
        float2 at=pix+params.world.xy;
        float clock=params.pressure.y;
        float4 air=weather.sample(linearSampler,pix/(3.*float2(weather.get_width(),weather.get_height())),level(0));
        // Occlusion and glints only on explored, still-visible map pixels.
        if (tag!=0 && any(cell.rgb>0.)) {
            float sun=smoothstep(.05,.38,luma(color));
            if (ground) {
                // Project contact shadows toward the lower right. The
                // three penumbra samples use only the visible material IDs.
                float shade=0.;
                constexpr float2 offset[]={float2(3,2),float2(6,3),float2(8,5)};
                // A single filtered centre tap estimates the penumbra in
                // crowded views. Full-resolution contact shadows remain.
                if(busy) {
                    float m=tex.sample(linearSampler,clamp(pix-offset[1],lo,hi)/size,level(0)).a;
                    shade=2.*(1.-smoothstep(.32,.76,m))*step(.036,m);
                } else for(int k=0;k<3;k++) {
                    float m=tex.sample(linearSampler,clamp(pix-offset[k],lo,hi)/size,level(0)).a;
                    shade+=(1.-smoothstep(.32,.76,m))*step(.036,m);
                }
                color*=1.-shade*float3(.068,.057,.037);
                if (tag==243 || tag==179) {
                    float wave=sin(at.y*.35+sin(at.x*.046+clock*.019)*2.2+clock*.048);
                    float ripple=sin(at.y*.53+at.x*.059-clock*.033);
                    float mask=smoothstep(1.32,2.,wave+ripple);
                    float3 reflected=tex.sample(linearSampler,clamp(pix-float2(wave*3.,9.+ripple*3.),lo,hi)/size,level(0)).rgb;
                    color=mix(color,reflected*float3(.55,.82,1.12),.17);
                    color+=float3(.12,.24,.31)*mask*sun;
                } else {
                    float grit=grain(floor(at*.75));
                    float soot=saturate(air.r*(1.16+grit*.55));
                    color=mix(color,float3(.10,.078,.062)+.18*color,soot*.82);
                    color+=float3(.11,.082,.055)*max(grit,0.)*soot;
                    // Irregular scorched metal flecks only in deep craters.
                    if (air.r>.65) {
                        float2 uv=float2(at.x+.42*at.y,at.y-.21*at.x)/float2(7.,4.);
                        float2 chip=fract(uv);
                        float mask=step(.18,grain(floor(uv)))*step(chip.y,.67)*step(.2+chip.y*.47,chip.x);
                        float3 metal=mix(float3(.42,.4,.38),float3(.065,.066,.08),smoothstep(.08,.29,chip.y));
                        color=mix(color,metal,mask*smoothstep(.65,.92,air.r));
                    }
                    // Theatre-specific broad, seamless variation around
                    // the original road and shoreline transitions.
                    float cloud=sin(at.x*.013+at.y*.021)*sin(at.y*.011-at.x*.007);
                    color*=1.+cloud*.045;
                }
            } else if (tag==32 || tag==144 || tag==160 || tag==192) {
                float3 emissive=max(cell.rgb,color);
                float light=smoothstep(.68,.97,max(emissive.r,max(emissive.g,emissive.b)));
                color+=light*emissive*(1.-color)*.52;
            } else if (tag==96 || tag==112 || tag==120 || tag==128) {
                // Recover team colours on overlapping troops and hard
                // edges along the sunlit side of the model.
                float north=tex.read(uint2(max(pix-float2(1,1),lo))).a;
                float rim=smoothstep(.21,.46,abs(north-cell.a));
                color=mix(float3(luma(color)),color,1.075)+float3(.106,.093,.066)*rim*sun;
            }
            color+=float3(.68,.81,1.)*air.a*(1.-color)*.78;
            if (air.b+air.g>.01) {
                float noise=grain(floor((at+float2(-.17,.38)*clock)*.24));
                float ember=air.b*(.86+.32*noise);
                color+=float3(1.,.41,.105)*ember*(1.-color);
                float ash=air.g*(.57+.23*noise);
                float3 dust=mix(float3(.082,.088,.107),float3(.47,.45,.44),1.-air.g);
                dust+=float3(.44,.18,.045)*ember;
                color=mix(color,dust,ash*(ground?1.:.65));
            }
        }
    }
    return float4(saturate(color),1.0);
}
)metal";

struct Pipeline {
    SDL_GPUDevice *device = nullptr;
    SDL_GPUShader *shader = nullptr;
    SDL_GPURenderState *state = nullptr;
    struct Deck { float x,y,dx,dy; uint8_t flags[64]; } deck{};
    struct Params { float rect[4]; mo_world::Lighting lighting; float pressure[4]; Deck cards; };
    static_assert(sizeof(Params)==384, "Metal parameter layout");
    Params last{};
    bool initialized = false, announced = false, failed = false;
    mo_atlas::Binding atlas;
    uint64_t uploadedRevision=0;
    void uploadArt() {
        auto &scene=mo_world::scene;
        if (!atlas.ready || !scene.art.live || scene.lights.enabled!=1.f) return;
        auto *previous=state;
        // Cursor/selection repaints can change the base picture without a
        // new tactical draw. Keep the GPU's previously uploaded instance
        // map and frame descriptors. Always refresh moving weather.
        const bool reuse=uploadedRevision && !failed && !scene.surface &&
                         uploadedRevision==scene.artRevision;
        if ((!reuse && !mo_frames::cache.upload()) ||
            !atlas.uploadWeather(state,scene.weather) ||
            (!reuse && !atlas.upload(state,scene.art.frame.data(),scene.width,
                                      scene.height+mo_art::Sprites::rows,scene.width*4))) {
            if (!failed) fprintf(stderr,"mo-atlas: upload failed (%s)\n",SDL_GetError());
            failed=true;
            return;
        }
        uploadedRevision=scene.surface ? 0 : scene.artRevision;
        scene.lights.enabled=3.f;
        if (previous!=state) initialized=false;
        if (!announced || previous!=state || failed)
            fprintf(stderr,"mo-atlas: active %dx%d\n",scene.width,scene.height);
        announced=true;
        failed=false;
    }

    void release() {
        if (state) SDL_DestroyGPURenderState(state);
        atlas.release();
        mo_world::scene.art={};
        if (shader) SDL_ReleaseGPUShader(device,shader);
        mo_world::scene.enabled=false;
        mo_world::scene.lights={};
        *this = Pipeline{};
    }
    bool install(SDL_Renderer *r) {
        device = SDL_GetGPURendererDevice(r);
        if (!device || !(SDL_GetGPUShaderFormats(device) & SDL_GPU_SHADERFORMAT_MSL)) return false;
        SDL_GPUShaderCreateInfo info{};
        info.stage = SDL_GPU_SHADERSTAGE_FRAGMENT;
        info.format = SDL_GPU_SHADERFORMAT_MSL;
        info.code = reinterpret_cast<const Uint8 *>(source);
        info.code_size = sizeof(source)-1;
        info.entrypoint = "main0";
        info.num_samplers = 9;
        info.num_uniform_buffers = 1;
        shader = SDL_CreateGPUShader(device,&info);
        if (!shader) return false;
        const char *base=SDL_GetBasePath();
        std::string root=base ? std::string(base)+"HDArt" : "";
        const char *overridePath=getenv("MO_ART_PATH");
        const bool modern=getenv("MO_GRAPHICS") && !strcmp(getenv("MO_GRAPHICS"),"modern");
        state=atlas.create(r,shader,modern ? (overridePath ? overridePath : root.c_str()) : nullptr);
        mo_world::scene.art.active=atlas.ready;
        return state != nullptr;
    }
    SDL_Renderer *create(SDL_Window *w) {
        const char *mode = getenv("MO_GRAPHICS");
        // Respect the software renderer and headless test harness.
        if (!mode || (strcmp(mode,"modern") && strcmp(mode,"performance")) || getenv("SDL_RENDER_DRIVER") ||
            !SDL_GetCurrentVideoDriver() || strcmp(SDL_GetCurrentVideoDriver(),"cocoa")) return nullptr;
        SDL_Renderer *r = SDL_CreateRenderer(w,SDL_GPU_RENDERER);
        if (r && install(r)) {
            mo_world::scene.enabled=!strcmp(mode,"modern");
            fprintf(stderr,"mo-graphics: Metal pipeline ready on %s\n",SDL_GetGPUDeviceDriver(device));
            return r;
        }
        fprintf(stderr,"mo-graphics: falling back to standard presentation (%s)\n",SDL_GetError());
        release();
        if (r) SDL_DestroyRenderer(r);
        return nullptr;
    }
    bool update(const int area[4],bool fastSync) {
        if (!state) return false;
        Params next={{float(area[0]),float(area[1]),float(area[0]+area[2]),float(area[1]+area[3])},mo_world::scene.lights,{mo_world::scene.mobiles>=100 ? 1.f : 0.f,float(mo_world::scene.tick%65536),mo_world::scene.enabled ? 1.f:0.f,fastSync?1.f:0.f},deck};
        if (initialized && !memcmp(&last,&next,sizeof(next))) return true;
        if (!SDL_SetGPURenderStateFragmentUniforms(state,0,&next,sizeof(next))) return false;
        if (!initialized || memcmp(last.rect,next.rect,sizeof(next.rect)))
            fprintf(stderr,"mo-graphics: Metal field %dx%d at %d,%d\n",area[2],area[3],area[0],area[1]);
        last=next;
        initialized=true;
        return true;
    }
};
}
#endif
