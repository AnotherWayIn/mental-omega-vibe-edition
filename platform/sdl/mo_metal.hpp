// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// All changes happen at presentation. The CPU picture remains the engine's
// unmodified RGB565 surface for mouse picking, saves and voxel depth tests.
#if defined(SDL_PLATFORM_MACOS) && defined(RA2_NATIVE_YR) && !defined(RA2_NATIVE_ENGINE) && SDL_VERSION_ATLEAST(3,4,0)
#define MO_MAC_METAL 1
#include "mo_frames.hpp"
#include "mo_world.hpp"
#include "mo_atlas_binding.hpp"
#include "mo_field_raster.hpp"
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
                float4 grid; uchar cards[64]; uchar tiles[512]; };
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
// Continuous, world-anchored pools of sunlight. The same field illuminates
// exposed terrain and the ground visible through cutouts in the sprite atlas.
inline float sunlight(float2 world) {
    float2 p=world*float2(.009,.014);
    float2 warp=sin(p.yx*float2(.89,.74)+p*float2(.53,-.37));
    float2 broad=sin(p+1.36*warp);
    float fine=sin(2.61*p.x-1.92*p.y+2.1*warp.x+warp.y);
    return smoothstep(-.88,.81,dot(broad,float2(.63,.47))+.23*fine);
}
inline float3 outdoor(float3 albedo,float2 world,int tile) {
    float value=luma(albedo);
    float lift=smoothstep(.032,.29,value);
    float sun=sunlight(world);
    float3 base=albedo;
    if (tile==0) {
        // Keep the blue of a winter shadow. Open snow picks up more sky.
        float ice=smoothstep(.07,.46,value);
        base=mix(albedo,float3(value)*float3(.97,1.02,1.085),.33*ice);
        base+=ice*(1.-saturate(base))*float3(.16,.15,.145);
    } else if (tile==3) {
        base=albedo*float3(.68,.98,1.04)+lift*float3(.002,.041,.041);
    } else {
        // Separate olive grass from sandstone. Only grade the soil pigment,
        // leaving cool road paint and neutral paving at their original hue.
        float yellow=smoothstep(.035,.26,min(albedo.r,albedo.g)-albedo.b);
        float grass=smoothstep(-.115,.052,albedo.g-albedo.r);
        float3 dry=float3(1.04,.91,.692);
        float3 green=float3(.75,.912,.57);
        float3 mineral=albedo*float3(.46,.46,.55)+value*mix(dry,green,grass)*.53;
        base=mix(albedo,mineral,yellow);
        base+=float3(-.038,.009,.033)*yellow*grass;
    }
    float3 sky=float3(.762,.825,.95);
    float3 beam=float3(1.097,1.075,1.025);
    float3 exposed=base*mix(sky,beam,sun);
    exposed+=float3(.017,.024,.05)*(1.-sun)*(1.-value);
    return mix(albedo,exposed,lift);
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
inline float2 structureOrigin(texture2d<float> sheet,uint cell) {
    if (cell>=144u) {
        uint4 packed=bytesAt(sheet,uint2(256u+cell,1279u));
        return float2(packed.x*16u,packed.y+packed.z*256u);
    }
    uint s=cell-16u;
    uint2 tile=s<32u ? uint2(4u+s%8u, s/8u) : uint2((s-32u)%12u,4u+(s-32u)/12u);
    return 320.*float2(tile)+160.;
}
inline float4 inlay(texture2d<float> sheet,sampler smp,uint cell,float2 uv,float2 pixel) {
    if (any(uv<0.) || any(uv>1.)) return float4(0.);
    float2 center=structureOrigin(sheet,cell);
    float2 dim=float2(bytesAt(sheet,uint2(cell,1279u)).xy);
    float2 r=2.*dim*min(pixel,.28);
    float2 reach=max(dim-.5-r*.37,0.);
    float2 pos=center+clamp((2.*uv-1.)*(dim-.5),-reach,reach);
    return miniature(sheet,smp,pos/3840.,r/3840.);
}
// Project an independent half span in each direction. The central
// material is periodic every map cell (30,15). End and corner posts
// belong to a fixed map point regardless of the current tight crop.
inline float4 rail(texture2d<float> sheet,sampler smp,uint variant,float2 pt,float slope,
                   float2 pixel) {
    constexpr float4 strip[]={
        float4( 5.0, 3.08,-51.,19.), float4(-4.5, 1.95,38.,14.),
        float4(-4.0,-.67, 49.,14.), float4( 7.5,-2.75,-30.,11.)};
    // Map rise intercept, vertical scale, seam phase and period. The
    // last style has two sets of closely spaced ribs in each tile.
    constexpr float4 run[]={
        float4( 5.,82.,15.,30.), float4(5.,76.,18.,30.),
        float4(-3.,83.,15.,30.), float4(5.,73.,7.5,15.)};
    float4 s=strip[variant], t=run[variant];
    float along=slope*pt.x;
    float u=fract((along-t.z)/t.w)-.5;
    float2 pitch=s.zw/float2(175.,95.);
    float2 uv=.5+s.xy/float2(175.,95.)+u*pitch;
    uv.y+=(pt.y-.5*along-t.x)/t.y;
    float2 footprint=pixel*float2(abs(pitch.x)/t.w,1./t.y);
    float4 a=inlay(sheet,smp,145u+variant,uv,footprint);
    // Only the last two source texels on either side need a second
    // sample. At the wrap the taps exchange places at equal weight.
    float inset=(.5-abs(u))*abs(s.z);
    if (inset>=2.) return a;
    float4 b=inlay(sheet,smp,145u+variant,uv-sign(u)*pitch,footprint);
    return mix(a,b,smoothstep(-2.,2.,-inset));
}

inline float4 fortification(texture2d<float> sheet,sampler smp,uint style,uint links,uint damage,
                            float2 q,float2 size,float2 pixel) {
    const uint cell=uint4(23u,59u,88u,114u)[style];
    uint start=512u+48u*style;
    uint4 dims=bytesAt(sheet,uint2(start+damage*16u+links,1279u));
    uint4 single=bytesAt(sheet,uint2(start,1279u));
    single.w=bytesAt(sheet,uint2(start+192u,1279u)).x;
    float2 pt=q*size+float2(dims.xy)-128.;
    float2 uv=(pt+128.-float2(single.xy))/max(float2(single.zw),1.);
    float4 post=inlay(sheet,smp,cell,uv,pixel/float2(single.zw));
    if (style==1u && post.a>.05) {
        // At play size the stone post's original trim was less than one
        // pixel and fell off the shaded side of the cap. Continue that
        // angled band around both faces, inside its existing silhouette.
        float2 cap=.5+uv*float2(69.,75.);
        float side=cap.x-34.8;
        float across=cap.y-24.2+.43*abs(side);
        float strap=(1.-smoothstep(1.63,2.65,abs(across)))*
                    (1.-smoothstep(11.0,12.4,abs(side)));
        float sheen=(side>0. ? .64 : .96)-.075*across;
        post.rgb=mix(post.rgb,post.a*float3(sheen,.035,.028),strap);
    }
    if (damage==2u && !links && (style==1u || style==2u) && post.a>.25) {
        // The broken, isolated post has lost its cap. A short remnant
        // of the house strap stays along the two surviving faces.
        float face=pt.x+.6;
        float hem=pt.y-9.+.45*abs(face);
        float chip=1.-smoothstep(1.3,1.65,abs(hem));
        chip*=1.-smoothstep(6.4,7.4,abs(face));
        chip*=smoothstep(.12,.89,abs(face-3.7-.4*hem));
        float light=(face<0. ? .91 : .68)-.095*hem;
        post.rgb=mix(post.rgb,post.a*float3(light,.055,.031),chip);
    }
    if (!links) return post;
    if (links==5u || links==10u) return rail(sheet,smp,style,pt,links==5u ? -1.:1.,pixel);
    float4 ink=float4(0.);
    if ((links&1u) && pt.x>=0.) ink=rail(sheet,smp,style,pt,-1.,pixel);
    if ((links&8u) && pt.x<=0.) ink=rail(sheet,smp,style,pt,1.,pixel);
    ink=over(post,ink);
    if ((links&4u) && pt.x<=-9.) ink=over(rail(sheet,smp,style,pt,-1.,pixel),ink);
    if ((links&2u) && pt.x>=9.) ink=over(rail(sheet,smp,style,pt,1.,pixel),ink);
    return ink;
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
#include "mo_workshops.hpp"
#include "mo_factory_fan_metal.hpp"
#include "mo_receiver.hpp"
#include "mo_heads.hpp"
#include "mo_hyperion.hpp"
#include "mo_pump.hpp"
#include "mo_psychic.hpp"
#include "mo_rotor.hpp"
#include "mo_aerials.hpp"
#include "mo_relay.hpp"
#include "mo_loading.hpp"
#include "mo_aerodome.hpp"
#include "mo_dockfan.hpp"
#include "mo_vault.hpp"
#include "mo_harbor.hpp"
#include "mo_foundryflag.hpp"
#include "mo_hammer.hpp"
#include "mo_glacier.hpp"
#include "mo_steelwork.hpp"
#include "mo_fixedheads_metal.hpp"
#include "mo_chamber.hpp"
#include "mo_assemblies.hpp"
#include "mo_bent_receiver.hpp"
#include "mo_cover.hpp"
#include "mo_mercury.hpp"
#include "mo_processing.hpp"
R"metal(
// Standalone function for the existing airbase painting. Apply only on
// visible NAAIR_A roof samples, before compositing with the existing ink.a.
// The stage is NAAIR_C's live frame + 1. A zero mask or stage keeps the roof.
inline float3 airbaseLamps(float3 paint,float2 point,uint stage,uint mask,float2 footprint) {
    if (!mask || !stage || stage>3u || point.y>63.6) return paint;
    float2 centre;
    float2 phases;
    uint bit;
    if (point.y<3.5) {
        centre=float2(78.04,1.16); bit=1u;
        phases=float2(.7804,.5098);
    } else if (point.y>27.5 && point.y<36.4) {
        bool inner=point.x<113.8;
        centre=inner ? float2(110.58,29.86) : float2(117.01,34.);
        phases=inner ? float2(.8000,.4714) : float2(.8264,.4618);
        bit=inner ? 2u : 4u;
    } else if (point.y>55.) {
        bool inner=point.x<34.;
        centre=inner ? float2(29.82,57.38) : float2(38.54,61.26);
        phases=inner ? float2(.7593,.4612) : float2(.7526,.4622);
        bit=inner ? 8u : 16u;
    } else return paint;
    if (!(mask&bit)) return paint;
    float2 v=point-centre;
    float d2=dot(v,v);
    if (d2>=4.) return paint;
    // The small glass lens replaces the baked white highlight on the cap.
    // A purely additive pulse cannot dim that highlight on the third frame.
    float pulse=stage==1u ? 1. : stage==2u ? phases.x : phases.y;
    float r=sqrt(d2);
    float aa=clamp(.5*max(footprint.x,footprint.y),.22,.61);
    float core=1.-smoothstep(.86-aa,.86+aa,r);
    float rim=1.-smoothstep(1.37-aa,1.37+aa,r);
    float3 reflected=bit==1u ? float3(1.,.76,.32) : float3(.53,.78,1.);
    float3 lens=mix(reflected,float3(1.),.85)*pulse*1.08;
    float3 coat=paint+reflected*(.28*pulse*pulse*rim)*(1.-saturate(paint));
    return mix(coat,lens,.97*core);
}

// Only the actual visible 2x2 marks from NANRCT_B stage 4 set these bits.
// Apply to the painted cooling tower's 166x129 local space, before ink alpha.
inline float3 reactorLamps(float3 paint,float2 point,uint mask,float2 footprint) {
    if (!mask || point.y>56.5) return paint;
    float2 centre;
    uint bit;
    if (point.y<7.5) {
        bool left=point.x<77.;
        centre=left ? float2(57.57,4.48) : float2(96.13,5.35);
        bit=left ? 4u : 8u;
    } else if (point.y>51.) {
        if (point.x<83.) {
            bool left=point.x<34.;
            centre=left ? float2(17.20,53.65) : float2(50.14,54.17);
            bit=left ? 1u : 2u;
        } else {
            bool left=point.x<132.;
            centre=left ? float2(116.59,54.47) : float2(148.70,53.19);
            bit=left ? 16u : 32u;
        }
    } else return paint;
    if (!(mask&bit)) return paint;
    float2 v=point-centre;
    float d2=dot(v,v);
    if (d2>=2.56) return paint;
    float aa=clamp(.5*max(footprint.x,footprint.y),.22,.61);
    float core=1.-smoothstep(.93-aa,.93+aa,sqrt(d2));
    // The original two-by-two light has one orange texel in the upper right.
    float glint=smoothstep(-.02,.85,v.x-v.y);
    return mix(paint,float3(1.,.036+.46*glint,.025),.98*core);
}

// Resolve a registered mount at its native pivot. The two-byte
// visibility field applies to exactly the engine-selected heading. A
// malformed draw, recoil frame or absent registration keeps its live art.
inline float3 mountPaint(texture2d<float> structures,sampler smp,uint4 info,uint2 extent,
                         float2 q,float2 size,float2 px,float3 live,float3 palette,float coverage) {
    if (structures.get_width()!=3840u) return live;
    uint slot=(info.w>>1)&3u, facing=info.w>>3;
    // With a dynamically indexed local array the SDL Metal fragment
    // can read the wrong cell even when the same compute test succeeds.
    const uint cell=uint4(27u,45u,119u,123u)[slot];
    uint2 origin=uint2(structureOrigin(structures,cell))-160u;
    uint4 stage=bytesAt(structures,origin+uint2(facing,0u));
    uint4 check=bytesAt(structures,origin+uint2(32u+facing,0u));
    uint4 body=bytesAt(structures,origin+uint2(0u,1u));
    uint4 pad=bytesAt(structures,origin+uint2(1u,1u));
    if (any(uint2(size)!=uint2(stage.z,check.x)) || check.y!=slot || check.z!=facing ||
            pad.y!=cell || pad.z!=32u) return live;
    float2 dim=float2(body.z,pad.x);
    float2 pivot=q*size+float2(stage.xy)-float2(body.xy);
    bool basePixel=false;
    if (all(pivot>=0.) && all(pivot<dim)) {
        uint2 xy=uint2(pivot);
        uint4 mask=bytesAt(structures,origin+uint2(2u*xy.x+(facing>>4),xy.y+2u));
        basePixel=((mask.x+256u*mask.y)&(1u<<(facing&15u)))!=0u;
    }
    if (!basePixel) {
        float2 point=q*size+float2(stage.xy)-128.;
        if (coverage>.5 && point.y<float4(14.,20.,-29.,24.)[slot]) {
            float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
            live=movingHead(structures,smp,slot,facing,point,px,live,team,palette);
        }
        return live;
    }
    float4 steel=inlay(structures,smp,cell,pivot/dim,min(px,1.)/dim);
    float3 p=steel.rgb/max(steel.a,.005);
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    float red=p.r-max(p.g,p.b);
    float trim=smoothstep(.034,.135,red)*smoothstep(.14,.43,red/max(.04,p.r));
    if (any(team>0.)) p=mix(p,team*(p.r*1.14)+min(p.g,p.b)*.64,trim);
    // Keep the scene light and a little of the original edge relief.
    p*=float3(.985,1.,1.043)*(.78+.36*smoothstep(.05,.43,luma(live)));
    return mix(live,p,steel.a*(slot==0u ? .68 : .88));
}
// The blue pennant is only twenty native pixels wide. Use the measured
// moving crease and the live palette for the icy blue embroidery. These
// values shade the existing cloth only. Holes, mast and roof keep their
// own visible paints, including on diagonally overlapping buildings.
constant float4 clothRidge[]={
    float4(5.,5.5,11.,10.5),float4(5.5,5.5,10.5,10.5),
    float4(5.,6.,8.5,11.),float4(4.,6.5,8.,11.),
    float4(4.,6.5,8.5,10.),float4(4.,6.5,9.5,7.),
    float4(4.,5.,10.,10.),float4(4.,5.,10.5,7.5),
    float4(4.,5.,9.,8.5),float4(4.,5.,7.5,9.5),
    float4(4.,5.5,7.5,10.5),float4(4.,6.,8.,10.),
    float4(4.,7.5,10.5,8.5),float4(4.5,7.5,10.5,8.),
    float4(4.,4.,10.,7.5),float4(5.5,6.,11.5,9.5)
};
inline float3 clothPaint(float2 pt,uint phase,float3 live) {
    if (phase>=16u || pt.x<1.5 || pt.x>21. || pt.y<1. || pt.y>21.) return live;
    float4 ridge=clothRidge[phase];
    float d=clamp((pt.x-4.5)*.25,0.,3.);
    uint j=min(2u,uint(d));
    float dy=pt.y-mix(ridge[j],ridge[j+1u],smoothstep(0.,1.,d-float(j)));
    float fold=.5+.5*cos(pt.x*.78+dy*.16-float(phase)*.39269908);
    float high=max(live.r,max(live.g,live.b));
    float weave=clamp(.16+.53*fold+.45*luma(live)-.068*dy,0.,1.);
    float3 base=mix(float3(.023,.061,.157),float3(.164,.424,.799),weave);
    float crest=smoothstep(.21,.70,high)*smoothstep(.069,.31,max(live.b,live.g)-live.r);
    float3 embroidery=mix(float3(.39,.82,.86),float3(.92,.967,1.),fold);
    float3 cloth=mix(base,embroidery,crest);
    float seam=1.-smoothstep(2.8,6.3,abs(dy));
    return mix(live,cloth,(.36+.45*seam)*smoothstep(.002,.098,high));
}
__attribute__((noinline)) float3 fixedPart(texture2d<float> structures,sampler smp,uint4 info,uint2 extent,
                        float2 q,float2 size,float2 px,float3 live) {
    if (structures.get_width()!=3840u) return live;
    if (info.w>=250u)
        return dockGear(structures,smp,info.w,size,q*size,px,live,float3(extent.x>>11,extent.y>>11,info.z>>3)/31.);
    if (info.w==88u && size.x==22. && size.y==29. && (info.z>>3)<15u)
        return foundryFlag(q*size,info.z>>3,size,px,live);
    if (info.w==248u && size.x>=14. && size.x<=16. && size.y>=25. && size.y<=28. && (info.z>>3)<16u) {
        // The outlines of the torn cloth come from its actual damage loop.
        // Only relight its existing folds. Keep the loose lower threads.
        float2 pt=q*size;
        float phase=float(info.z>>3)*.39269908;
        float fold=.5+.5*cos(pt.x*.815-pt.y*.22-phase);
        float3 weave=mix(float3(.042,.10,.21),float3(.105,.29,.55),fold);
        float crest=smoothstep(.089,.42,max(live.b,live.g)-live.r);
        return mix(weave,mix(live,float3(.58,.86,.91),.23*fold),.23+.77*crest);
    }
    if (info.w==248u && size.x>=20. && size.x<=22. && size.y>=18. && size.y<=24.)
        return clothPaint(q*size,info.z>>3,live);
    if (info.w>=196u) {
        uint stage=(info.w-196u)>>1;
        if (!psychicSize(stage,size)) return live;
        return psychicPaint(q*size,stage,px,live,float3(extent.x>>11,extent.y>>11,info.z>>3)/31.);
    }
    if (info.w>=132u) {
        if (size.x!=61. || size.y!=69.) return live;
        return pumpPaint(q*size,(info.w-132u)>>1,px,live);
    }
    bool mast=info.w<96u;
    uint phase=(info.w-(mast ? 8u : 96u))>>1;
    float2 point=q*size;
    float2 dim=mast ? float2(46.,84.) : float2(94.,53.);
    float2 at;
    float opacity;
    if (mast) {
        if (phase>=40u || size.y!=150. || size.x<81. || size.x>84.) return live;
        live=relayPaint(point,phase,px,live,float3(extent.x>>11,extent.y>>11,info.z>>3)/31.);
        // The original arms pass in front of and behind the pivot.
        // Keep those moving pixels and register only the central column.
        float d=point.x-((phase==24u || phase==25u) ? 42. : 41.);
        float radius=point.y<20. || point.y>76. ? 10.5 : 4.75;
        if (abs(d)>radius || point.y>84.) return live;
        at=float2(d+12.2,point.y)/dim;
        opacity=(1.-smoothstep(radius-2.,radius,abs(d)))*.90;
    } else {
        if (phase>=18u || any(size!=float2(94.,164.))) return live;
        live=rotorPaint(point,phase,px,live);
        if (point.y<111.) return live;
        at=(point-float2(0.,111.))/dim;
        // The central shaft passes through the opening in the turbine.
        float2 hub=(at-float2(.49,.457))/float2(.17,.136);
        if (dot(hub,hub)<.78 || (abs(point.x-46.)<3.8 && point.y<136.)) return live;
        at=hubUV(at,float2(.49,.43),float2(.411,.304),.041*float(phase%6u));
        opacity=.94;
    }
    float4 part=inlay(structures,smp,mast?151u:150u,at,min(px,1.)/dim);
    float3 steel=part.rgb/max(.005,part.a);
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    float red=steel.r-max(steel.g,steel.b);
    float strip=smoothstep(.08,.29,red)*smoothstep(.50,.75,(steel.r-steel.g)/max(.018,steel.r-steel.b));
    if (any(team>0.)) steel=mix(steel,team*steel.r*1.18+.6*min(steel.g,steel.b),strip);
    return mix(live,steel,opacity*part.a);
}
// First ten poses close and raise the arms, followed by an electrical
// discharge of increasing radius and the eight steady powered poses.
// Program coordinates follow each native crop, never presentation time.
constant ushort4 domePoses[]={
    // packed component, left in the original frame, width, rows hidden by the plinth
    ushort4(152,35,60,16),ushort4(152,35,60,16),ushort4(156,35,60,15),ushort4(156,35,60,15),
    ushort4(153,35,60,15),ushort4(157,35,60,14),ushort4(154,35,62,11),ushort4(158,27,75,9),
    ushort4(155,22,83,6),ushort4(159,20,87,4),
    ushort4(160,22,82,0),ushort4(160,22,82,0),ushort4(161,22,82,0),ushort4(161,22,82,0),
    ushort4(162,22,82,0),ushort4(162,22,82,0),ushort4(163,22,82,0),ushort4(163,22,82,0),
    ushort4(149,22,82,0)
};
constant ushort domeHeight[]={
    144,146,148,150,151,152,153,156,159,165,168,169,169,170,171,170,169,169,
    168,167,167,167,166,167,167,168,142
};
 )metal"
#include "mo_dome_damage_metal.hpp"
R"metal(
inline bool domeFitting(uint4 info) {
    return wornDomeActor(info) ||
        (info.x==149u && info.y==144u && (info.z>>1)>0u && (info.z>>1)<=26u && info.w==0u);
}
 )metal"
#include "mo_worn_metal.hpp"
R"metal(
inline bool movingHouse(uint4 info) {
    if (wornActor(info)) return true;
    return info.y==144u && info.x>=16u && info.x<144u && (info.z>>1)>0u &&
           (info.w&0x81u)==0x80u && (!(info.w&0x70u) || info.x==93u || info.x==94u);
}
// The health of the visible draw selects the original damaged frame.
// Each cell has an independent crop, native shape and team-paint key.
// The loader verifies all bounds before this texture can be bound.
inline uint2 damagePair(uint4 c) {
    return uint2(c.x|((c.y&15u)<<8),(c.y>>4)|(c.z<<4));
}
inline uint damageKey(texture2d<float> sheet,uint cell,float2 size) {
    if (sheet.get_width()!=2560u || sheet.get_height()!=2048u ||
        !all(bytesAt(sheet,uint2(0,0))==uint4(68u,77u,4u,255u))) return 0u;
    uint4 key=bytesAt(sheet,uint2(cell,3));
    if (key.x<1u || key.x>3u || !all(key.yzw==uint3(cell,1u,255u))) return 0u;
    uint2 source=damagePair(bytesAt(sheet,uint2(cell,2)));
    uint2 screen=uint2(size);
    if (all(source==screen)) return key.x;
    switch (cell) {
)metal"
#define MO_DAMAGE_SIZE(id,w,h,vw,vh) "case " #id "u: return all(source==uint2(" #w "," #h ")) && all(screen==uint2(" #vw "," #vh ")) ? key.x : 0u;\n"
#include "mo_damage_sizes.inc"
#undef MO_DAMAGE_SIZE
R"metal(
        default: return 0u;
    }
}
inline float4 damageArt(texture2d<float> sheet,sampler linearSampler,uint cell,float2 q,float2 pixel) {
    float2 start=float2(damagePair(bytesAt(sheet,uint2(cell,0))));
    float2 dim=float2(damagePair(bytesAt(sheet,uint2(cell,1))));
    float2 radius=min(pixel,.28)*dim;
    float2 pad=.5+.37*radius;
    float2 pos=start+clamp(.5+q*(dim-1.),pad,dim-pad);
    return miniature(sheet,linearSampler,pos/float2(2560.,2048.),radius/float2(2560.,2048.));
}
// The right garage and short upper dome are separate draw calls in the
// game. Read their continuation of the same picture as the registered
// plinth. Deliberately keep them out of the plinth's depth footprint.
inline float4 dockWing(texture2d<float> damage,sampler smp,float2 point,float2 footprint) {
    if (point.x<0. || point.x>=124. || point.y< -10. || point.y>=108. ||
        !damageKey(damage,80u,float2(98.,108.)) ||
        !all(bytesAt(damage,uint2(240,3))==uint4(80u,124u,118u,255u))) return float4(0.);
    float2 start=float2(damagePair(bytesAt(damage,uint2(80,0))));
    float2 dim=float2(damagePair(bytesAt(damage,uint2(80,1))));
    float2 extra=float2(damagePair(bytesAt(damage,uint2(240,0))));
    if (any(extra>float2(56.,22.)) || any(extra<float2(26.,10.)) || start.y<extra.y ||
        any(start+dim+float2(extra.x,0.)>float2(2560.,2048.))) return float4(0.);
    float2 radius=min(footprint,1.)*dim/float2(98.,108.);
    float2 pad=.5+.37*radius;
    float2 pos=start+clamp(.5+point*(dim-1.)/float2(98.,108.),
                  pad-float2(0.,extra.y),dim+float2(extra.x,0.)-pad);
    return miniature(damage,smp,pos/float2(2560.,2048.),radius/float2(2560.,2048.));
}
)metal"
#include "mo_depot_crane_metal.hpp"
#include "mo_cranes_metal.hpp"
#include "mo_silo_damage.hpp"
#include "mo_ore_metal.hpp"
#include "mo_barracks_metal.hpp"
#include "mo_approach_metal.hpp"
#include "mo_structure_seams.hpp"
#include "mo_loading_joint.hpp"
#include "mo_pulse_metal.hpp"
#include "mo_damaged_dish_metal.hpp"
#include "mo_furnace_metal.hpp"
#include "mo_research_metal.hpp"
R"metal(
// Both programs consume the same frame, uniforms and art. The lower pass
// handles the field, units, smoke and scenery. The upper program is also
// the complete renderer whenever the layer selector is disabled.
#ifdef VIBE_FIELD
constant bool fieldPass=true;
#else
constant bool fieldPass=false;
#endif

// Decorations shared by roofs, registered strips and moving equipment.
// Keep this work away from the sampler path for ordinary field sprites.
__attribute__((noinline)) float3 houseLights(texture2d<float> structures,int tag,uint cell,uint4 info,
        uint2 extent,float2 q,float2 local,float2 size,float2 footprint,
        float3 team,float3 sourcePaint,float3 original,float3 paint,float4 ink,
        uint motion,uint injury,uint paintKey,bool moving,bool groundOnly,bool overlay,bool stripTower) {
    if (injury && cell==67u && ink.a>.005 && all(size==float2(82.,87.)))
        paint=depotBearing(paint,local*size,footprint);
    if (injury && cell==54u && motion && motion<=11u && ink.a>.005 && all(size==float2(166.,133.))) {
        // NANRCT_AD 11..21. The paired furnace openings flare then cool.
        // Sampled from the two orange palette regions in the live cycle.
        // The red tower indicators are separate depth-tested drawings.
        float2 p=local*size;
        float2 d=(p-(p.x<83. ? float2(30.,111.) : float2(135.,111.)))/float2(28.,11.);
        float band=saturate(1.-dot(d,d));
        if (band>0.) {
            constexpr float heat[]={0.,1.,.954,.813,.708,.591,.434,.246,.186,.019,.006};
            float hot=smoothstep(.16,.45,sourcePaint.r-sourcePaint.b)*smoothstep(.03,.14,sourcePaint.g);
            paint+=float3(1.,.40,.075)*band*(.075+.44*hot)*heat[motion-1u];
        }
    }
    if (injury && cell==17u && motion>0u && motion<=8u && ink.a>.005) {
        float2 ember=(local*size-float2(41.85,37.))/float2(8.4,4.4);
        float heat=(1.-smoothstep(.04,1.,dot(ember,ember)))*smoothstep(.03,.35,paint.r-paint.b);
        paint+=heat*float3(.16,.055,.007)*(.68+.32*cos(.785398*float(motion-1u)));
    }
    if (injury && motion && ink.a>.005 &&
        ((cell==43u && motion<=20u) || (cell==47u && motion<=19u) || (cell==76u && motion<=8u) ||
         (cell==129u && motion<=64u) || (cell==35u && motion<=12u) ||
         (cell==78u && motion<=8u) || (cell==85u && motion<=11u) ||
         ((cell==83u || cell==100u) && motion<=64u) || (cell==143u && motion<=12u))) {
        float3 lit=machineryLight(paint,sourcePaint,local,cell,motion-1u);
        paint=mix(paint,lit,cell==47u ? .61 : .72);
    }
    if (injury && cell==57u && ink.a>.005) {
        // The charge state follows measured heat, including the unpowered
        // housing. Let some surface scarring show through the lit glass.
        float3 bulb=machineryLight(paint,sourcePaint,local,cell,motion ? motion-1u : 0u);
        paint=mix(paint,bulb,motion>16u ? .65:.92);
    }
    if (injury && cell==98u && motion && motion<=16u && ink.a>.005) {
        float2 lens=(local-float2(.525,.095))/float2(.1,.055);
        float glint=saturate(1.-dot(lens,lens));
        paint+=glint*float3(.17,.33,.45)*(.5+.5*cos(.392699*float(motion-1u)));
    }
    if (injury && (cell==128u || cell==99u) && motion && motion<=3u && ink.a>.005) {
        float2 tip=(local-float2(.817,.083))/float2(.065,.052);
        float sweep=saturate(1.-dot(tip,tip))*(.42+.39*cos(float(motion)*2.0943951));
        paint+=float3(.55,.38,.16)*sweep;
    }
    if (tag==32 && info.w==1u && injury==1u && ink.a>.005 && furnaceDrive(cell,size,motion))
        paint=furnaceLight(paint,sourcePaint,cell,local*size,motion-1u);
    if (tag==32 && !injury && paintKey && (motion || cell==57u))
        paint=machineryLight(paint,sourcePaint,q,cell,motion ? motion-1u : 0u);
    if (cell==20u && tag==32 && !groundOnly && motion && info.z==2u*motion && ink.a>.005 &&
        all(extent==uint2(199u,info.w==1u ? 133u:128u)) &&
        ((!info.w && paintKey==1u) || (info.w==1u && injury==1u)))
        paint=factoryFan(paint,local*size,footprint,motion,info.w==1u);
    if (tag==32 && info.y==32u && cell==75u && motion && motion<=8u && ink.a>.005 &&
        ((!info.w && paintKey==1u) || (info.w==1u && injury==1u)))
        paint=barracksLight(paint,sourcePaint,local*size,size,motion-1u,info.w==1u);
    if (tag==32 && cell==81u && paintKey && ink.a>.005 && !info.w && all(size==float2(211.,144.))) {
        paint=aerodomeTower(paint,local*size,footprint,motion,extent.x>>11,extent.y>>11);
        paint=aerodomeBody(paint,local*size,footprint,team);
    } else if (tag==32 && cell==81u && paintKey && ink.a>.005 && info.w==1u && all(size==float2(211.,141.))) {
        float2 origin=local*size+float2(0.,3.);
        if (injury) paint=aerodomeTower(paint,origin,footprint,motion,0u,extent.y>>11);
        paint=aerodomeBody(paint,origin,footprint,team,true);
    }
    if (tag==32 && (cell==106u || cell==107u) && paintKey && !(info.w&1u) && ink.a>.005) {
        // Each moving drawing owns a phase of its own. A partial frame
        // or a cached previous phase cannot advance another attachment.
        uint first=extent.x>>11, second=extent.y>>11;
        if (cell==107u && all(size==float2(212.,164.))) {
            paint=dockFan(paint,local*size,first,footprint);
            paint=dockLights(paint,local*size,second,footprint);
        }
        if (cell==106u && all(size==float2(199.,150.)))
            paint=vaultLights(paint,local*size,first,second,footprint);
    }
    if (injury && tag==32 && ink.a>.005 && info.w==1u && (cell==106u || cell==107u)) {
        uint first=extent.x>>11,second=extent.y>>11;
        if (cell==107u && all(size==float2(213.,168.))) {
            float2 deck=local*size-float2(0.,4.);
            paint=dockFan(paint,deck,first,footprint);
            paint=dockLights(paint,deck,second,footprint);
        }
        if (cell==106u && all(size==float2(200.,151.)))
            paint=vaultLights(paint,local*size-float2(1.),first,second,footprint);
    }
    if (moving && cell==52u && motion<=16u && all(size==float2(157.,152.)) && ink.a>.005)
        paint=airbaseLamps(paint,q*size,(extent.x>>11)&3u,extent.y>>11,footprint);
    if (tag==32 && cell==34u && paintKey &&
        ((!info.w && all(size==float2(100.,84.))) || (injury && info.w==1u && all(size==float2(100.,85.)))) &&
        ink.a>.005 && all(bytesAt(structures,uint2(0u,1278u))==uint4(161u,37u,2u,255u)))
    {
        float2 housing=q*size-float2(0.,info.w==1u ? 1. : 0.);
        paint=chamberJoint(housing-float2(39.,29.),footprint,paint,0u);
        paint=chamberRails(housing-float2(56.,35.),footprint,paint,6u);
    }
    if (tag==32 && cell==54u && paintKey && !(info.w&1u) && all(size==float2(166.,129.)) && ink.a>.005)
        paint=reactorLamps(paint,q*size,(extent.x>>11)|((extent.y>>11)<<5),footprint);
    if (tag==32 && (info.w&1u) && !injury) {
        // Scorched metal and exposed damage from the actual damaged frame.
        if (damagedGroundPose(info,size) && !overlay && paintKey) {
            if (ink.a>.005) paint=damagedGroundPaint(paint,cell,local*size,footprint,original);
        } else paint=mix(paint*.66,original,.45);
    }
    if (stripTower && (extent.y>>11) && ink.a>.005)
        paint=apronGlint(paint,local*size+float2(0.,info.w?3.:0.),motion,extent.y>>11);
    if (stripTower && (extent.x>>11) && ink.a>.005)
        paint=approachMast(paint,local*size,footprint,extent.x>>11,info.w==1u);
    if (info.y==48u && cell==31u && info.w<=1u && !info.z && (extent.x>>11) && ink.a>.005)
        paint=approachGlow(paint,local,size,footprint,extent.x>>11,extent.y>>11);
    return paint;
}

// The full and roof programs share the heavy body for both contour
// and visible paint. Let the compiler fold the much smaller field paths
// directly into the call sites to keep the register cost down.
#ifndef VIBE_FIELD
__attribute__((noinline))
#else
inline
#endif
float3 spriteColor(texture2d<float> tex,texture2d<float> terrain,texture2d<float> structures,texture2d<float> troops,texture2d<float> blasts,
                          texture2d<float> map,texture2d<float> bank,texture2d<float> frames,texture2d<float> damage,sampler linearSampler,int tag,float2 pix,float2 world,float2 footprint,float3 original,bool groundOnly,bool enclosed=false) {
    if (pix.x>=float(map.get_width()) || pix.y+32.>=float(map.get_height())) return original;
    uint2 entry=unpack16(bytesAt(map,uint2(pix)));
    uint idx=entry.y&4095u;
    if (idx==0 || idx>=4096) return original;
    uint2 address=uint2(4*(idx%128),map.get_height()-32+idx/128);
    uint4 info=bytesAt(map,address+uint2(2,0));
    bool overlay=tag==0;
    if (overlay) tag=int(info.y);
    if (fieldPass && overlay && tag!=64 && tag!=80 && tag!=192) return original;
    if (info.y!=uint(tag) || (tag==32 && info.x>=(structures.get_width()==3840u ? 144u : 16u))) return original;
    bool moving=!fieldPass && movingHouse(info) && structures.get_width()==3840u;
    if (groundOnly && !moving && (tag!=32 || info.x<16u)) return original;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    uint2 extent=unpack16(bytesAt(map,address+uint2(1,0)));
    uint seq=tag==96?((extent.x>>11)|((extent.y>>11)<<5)):0u;
    float2 size=float2(extent&2047u);
    float2 q=(world-float2(anchor))/max(size,float2(1.));
    if (any(q<0.) || any(q>1.)) return original;
    const bool worn=moving && wornActor(info);
    float2 actorSize=size;
    float2 actorPoint=world-float2(anchor);
    float3 movement=0.;
    uint hitKey=0u;
    if (!fieldPass && info.x==58u && info.y==144u && (info.w&1u)) {
        if (!worn || idx<2048u || groundOnly) return original;
        return damagedSilo(structures,damage,frames,linearSampler,info,extent,
                           unpack16(bytesAt(map,address+uint2(3,0))),actorPoint,footprint,original,overlay);
    }
    if (worn) {
        if (idx<2048u || damage.get_width()!=2560u || damage.get_height()!=2048u ||
            any(bytesAt(damage,uint2(255,1))!=uint4(77u,86u,1u,255u))) return original;
        uint4 cut=hitLayout(info.x,(info.w>>1)&63u);
        if (!cut.x) return original;
        uint4 crop=uint4(hitGeometry[cut.z]);
        if (any(crop.xy!=uint2(size))) return original;
        size=float2(cut.xy);
        hitKey=damageKey(damage,info.x,size);
        if (!hitKey) return original;
        float2 pos=actorPoint+float2(crop.zw);
        if (any(pos<0.) || any(pos>=size)) return original;
        q=pos/size;
        uint addressInTape=cut.w+uint(pos.y)*cut.x+uint(pos.x);
        movement=damage.read(uint2(addressInTape%2560u,20u+addressInTape/2560u)).rgb;
        if ((overlay || groundOnly) &&
            (movement.r>.995 || (movement.b==0. && uint(pos.y)<sweptCrown(info.x)))) return original;
    }
    if (moving && !worn && info.x==58u) {
        // Each pose has an absolute projection into a 147 x 192 canvas.
        // Only pixels already owned by the game can reach this path.
        uint phase=info.z>>1;
        if (info.w!=0x80u || idx<2048u || phase==0u || phase>21u ||
            size.x!=147. || size.y>178. || size.y<129. ||
            any(q>=1.) || groundOnly ||
            any(bytesAt(structures,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return original;
        float2 pos=q*size+float2(0.,192.-size.y);
        float4 layer=assemblyTile(structures,linearSampler,325u+30u*(phase-1u),5u,pos,footprint);
        return assemblyCoat(layer,map.read(address+uint2(3,0)).bgr,original);
    }
    if (moving && !worn && (info.w&14u)) {
        // A change of upper bounds should never displace a foundation.
        float extra=float((info.w>>1)&7u);
        if (extra>=size.y) return original;
        size.y-=extra;
        q.y=(world.y-float(anchor.y)-extra)/size.y;
        if (q.y<0.) groundOnly=true;
    }
    if (moving && !worn && (info.x==93u || info.x==94u)) {
        size.x=info.x==93u ? 52. : 57.;
        q.x=(world.x-float(anchor.x)-float((info.w>>4)&7u))/size.x;
        if (q.x<0. || q.x>1.) groundOnly=true;
    }
    bool assembly=!fieldPass && info.x==253u && tag==144 && idx>=2048u;
    bool accent=!fieldPass && info.x==252u && tag==144 && idx>=2048u;
    bool aerial=!fieldPass && info.x==251u && tag==144 && idx>=2048u;
    bool swivel=!fieldPass && info.x==248u && tag==144 && idx>=2048u;
    bool fittedKit=!fieldPass && info.x==249u && tag==144 && idx>=2048u;
    bool crane=!fieldPass && info.x==250u && tag==144 && idx>=2048u;
    if (fieldPass ? (info.x==255u && tag==160) :
        (swivel || fittedKit || crane || aerial || accent || assembly || (info.x==255u && (tag==144 || tag==160)))) {
        uint2 raw=unpack16(bytesAt(map,address+uint2(3,0)));
        bool stepped=info.x==255u && !fieldPass && tag==144 && (info.w==90u || info.w==92u || info.w==94u);
        const bool wornOre=accent && (raw.x&0xf000u)==0x1000u;
        float2 low=float2(stepped ? raw&uint2(4095u,16383u) : wornOre ? uint2(raw.x&4095u,raw.y) : raw);
        bool mounted=!aerial && !crane && !fieldPass && tag==144 && (info.w&1u);
        mounted=mounted || (!fieldPass && tag==160 && info.x==255u && (info.w&1u));
        bool fitting=swivel || (!fieldPass && tag==144 && !mounted && info.w>=8u);
        float zoom=float((mounted || fitting) ? info.z&7u : info.z>>1);
        if (aerial && (overlay || !aerialValid(info.w,size,zoom,low))) return original;
        if (crane && (overlay || !craneValid(info.w,size,zoom,low))) return original;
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
        float amount=(mounted || fitting || info.w==0u) ? .95 : 1.-.125*float(info.w);
        float3 movingPart=mix(original,mix(graded,paint,.96*match),amount*ink.a);
        if (fieldPass) return movingPart;
        if (info.x==255u && tag==144 && idx>=2048u && (extent.y>>11)==15u && info.z==6u &&
            structures.get_width()==3840u && base.a>.20 && any(original>0.)) {
            // Retain the live alpha gate. The screen is an isometric
            // 20 by 20 plane with its midline 15 rows below the rear edge.
            uint stage=extent.x>>11;
            if (info.w==6u && stage<4u && all(size==float2(20.,29.))) {
                float2 point=q*size;
                float y=point.y-.5*point.x;
                float edge=min(min(y,19.5-y),min(point.x,20.-point.x));
                float border=1.-smoothstep(.31,.89+.34*footprint.y,abs(edge-.35));
                float line=1.-smoothstep(.2,.66+.32*footprint.y,abs(y-15.3));
                float sheen=1.-smoothstep(.5,3.5,abs(point.x-.42*y-5.));
                constexpr float brightness[]={.35,.24,.14,.29};
                float3 light=float3(.15,.71,.89)*(brightness[stage]*(.61+.39*sheen)+.26*border+.24*line);
                float3 glass=original*float3(.44,.60,.75)+float3(.014,.029,.047);
                return mix(movingPart,glass+light,.80*ink.a);
            }
            if (info.w==4u && stage<5u && all(size==float2(101.,34.))) {
                float3 tint=stage==4u ? float3(.24,.94,.68) : float3(.50,.84,1.);
                float intensity=.12+.33*saturate(luma(paint));
                return mix(movingPart,movingPart*.63+tint*intensity,ink.a);
            }
        }
        if (info.x==255u && tag==144 && idx>=2048u && info.w==2u &&
            (extent.y>>11)>=16u && (extent.y>>11)<=26u && structures.get_width()==3840u && base.a>.20)
            return researchPaint(extent,info,raw,q*size,footprint,movingPart,original,paint,ink.a);
        // Pulse markers use even blend flags. On a turning weapon the
        // same extent bits encode player green, so a lime or white first
        // heading must still reach the mounted paint pass.
        if (!mounted && info.x==255u && tag==144 && idx>=2048u && info.w<=6u && (extent.y>>11)>=27u &&
            structures.get_width()==3840u && base.a>.20)
            return pulsePaint(extent,info,raw,q*size,footprint,movingPart,original,paint,ink.a,entry.x);
        if (crane || aerial || assembly || accent) {
            if (base.a<=.5 || structures.get_width()!=3840u || any(low+wh>float2(4096.,12288.)))
                return movingPart;
            float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
            if (crane && info.w>=232u) return depotCrane(movingPart,ref,team,info.w,q*size,footprint);
            if (crane) return craneLayerPaint(structures,damage,linearSampler,
                                     info.w,size,q*size,footprint,movingPart,team);
            if (aerial) {
                // A dark neighbour from the lit side of a folded strut
                // can subtract the whole centre colour in a linear tap.
                // A zero centre still needs the same-actor visibility test.
                movingPart=max(movingPart,.28*saturate(original));
                float3 live=aerialPaint(frames,linearSampler,info.w,q*size,size,footprint,zoom,low,
                                        movingPart,team,ref,ink.a);
                return info.w<54u ? bentReceiver(damage,linearSampler,info.w,q*size,size,
                                               footprint,team,live) : live;
            }
            if (wornOre)
                return wornOrePaint(damage,linearSampler,info.w,q*size,size,footprint,movingPart,team,ref);
            if (accent)
                return processingPaint(structures,linearSampler,info.w,q*size,size,footprint,movingPart,team,ref);
            if (assembly && info.w>=116u && info.w<=130u)
                return damagedDishPaint(structures,damage,linearSampler,info.w,q*size,size,footprint,zoom,movingPart,team,ref);
            return assemblyPaint(structures,linearSampler,info.w,q*size,size,footprint,movingPart,team);
        }
        if (stepped) {
            uint phase=(raw.x>>12)|((raw.y>>14)<<4);
            if (base.a<=.5 || structures.get_width()!=3840u || any(low+wh>float2(4096.,12288.)))
                return movingPart;
            float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
            if (info.w==90u) {
                if (!enclosed && all(original==0.)) return original;
                return glacierPaint(q*size,phase,footprint,movingPart,team,ref,enclosed);
            }
            if (info.w==94u) {
                float3 lit=chamberDisplay(tex,map,idx,pix,q*size,phase,footprint,movingPart,team,ref);
                return chamberCover(structures,linearSampler,q*size,phase,footprint,lit,team,ref);
            }
            // Step 92 preserves the original bank position and ownership.
            // The 61x69 pump has no overlap with the 44-wide hammer.
            if (phase>=26u) {
                if (size.x==61.) return damagedPumpPaint(q*size,phase,size,footprint,movingPart);
                return damagedHammerPaint(q*size,phase,size,footprint,movingPart,team,ref);
            }
            return hammerPaint(q*size,phase,size,footprint,movingPart,team,ref);
        }
        if (swivel || fittedKit) return movingPart;
        if (fitting) return fixedPart(structures,linearSampler,info,extent,q,size,footprint,movingPart);
        if (mounted && idx>=2048u && (info.w&7u)==3u && !overlay && all(low+wh<=float2(4096.,12288.)) &&
            hyperionRim(structures,damage,linearSampler,info,extent,q*size,footprint,ref,
                        min(base.a,ink.a),movingPart)) return movingPart;
        if (mounted && tag==160) {
            if (idx<2048u || any(low+wh>float2(4096.,12288.))) return movingPart;
            return damagedMountPaint(structures,damage,linearSampler,info,extent,q,size,footprint,movingPart,ref,base.a);
        }
        return mounted ? mountPaint(structures,linearSampler,info,extent,q,size,footprint,movingPart,ref,base.a) : movingPart;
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
    if (!worn && (info.z&1u)) q.x=1.-q.x;

    if (!fieldPass && tag==48) {
        if (structures.get_width()!=3840u) return original;
        if (info.x==81u) {
            bool damaged=info.w==1u;
            if (info.z || info.w>1u || size.x!=205. || size.y!=(damaged ? 152. : 77.)) return original;
            float2 p=local*size+float2(6.,damaged ? 24. : 99.);
            return aerodomePaving(p,footprint,map.read(address+uint2(3,0)).bgr,original,damaged);
        }
        if (info.x!=31u && info.x!=92u && info.x!=144u) {
            if (info.w>1u || info.z) return original;
            float3 team=map.read(address+uint2(3,0)).bgr;
            // The ordinary path keeps unproven black samples untouched.
            // A verified seam still has to pass the exact frame check.
            if (enclosed && !overlay && idx<2048u && all(original==0.))
                return registeredRamp(info.x,size,local*size,footprint,original,team,info.w==1u,true);
            if (info.w==1u) return damagedLoadingRamp(info.x,size,local*size,footprint,original,team);
            return loadingRamp(info.x,size,local*size,footprint,original,team);
        }
        tag=32;
    }
    uint cell=info.x;
    bool dome=!fieldPass && tag==144 && domeFitting(info) && structures.get_width()==3840u;
    float2 cagePoint=q*size;
    if (dome) {
        if (info.w==2u ? !wornDomeSize(info.z>>1,size) :
                (size.x!=125. || size.y<142. || size.y>171.)) return original;
        ushort4 slide=info.w==2u ? wornDomeSlide(info.z>>1) : domePoses[min(18u,(info.z>>1)-1u)];
        float2 pos=q*size-float2(slide.y,0.);
        if (pos.y>=size.y-78.) return original;
        cell=uint(slide.x);
        size=float2(slide.z,size.y-78.+float(slide.w));
        q=pos/size;
        tag=32;
    }
    if (moving) tag=32;
    if (tag==144 || tag==112 || tag==120 || tag==128) return original;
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
    uint motion=worn ? 1u+((info.w>>1)&63u):info.z>>1;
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
    uint paintKey=0u;
    uint injury=hitKey;
    if (!fieldPass && tag==32 && info.y==32u && info.w==1u && cell>=16u && cell<144u)
        injury=damageKey(damage,cell,size);
    float4 ink;
    if (tag==64) {
        ink=detail(bank,linearSampler,320+cell,q,pixel);
    } else if (tag==80) {
        if (motion>=1u && motion<=4u && info.w<=2u && structures.get_width()==3840u) {
            ink=fortification(structures,linearSampler,motion-1u,cell,info.w,q,size,pixel*size);
            paintKey=1u;
        } else ink=rampart(bank,linearSampler,cell,info.w,q,pixel);
    } else if (tag==96 && cell<144 && motion>=9 && motion<=16 &&
               !(cell>=8 && motion==9)) {
        ink=detail(bank,linearSampler,256+4*(motion-9)+(cell&3u),q,pixel);
    } else {
        if (tag==96 && cell>=16) {
            ink=detail(bank,linearSampler,cell-16,q,pixel);
        } else if (injury) {
            paintKey=injury;
            float2 hitLocal=local;
            if (worn && cell==69u) {
                // The cracked dome sits at (40,19) in the union. Only
                // the mast reaches its first seven rows on lift-off.
                float2 p=local*size;
                float2 d=(p-float2(39.9,18.95))/float2(13.,12.);
                float weight=1.-smoothstep(.94,1.5,dot(d,d));
                float2 glass=float2(37.85,11.95)+d*float2(11.7,11.5);
                hitLocal=mix(hitLocal,glass/size,weight);
            }
            if (cell==56u && motion && motion<=13u && all(size==float2(161.,158.))) {
                // NAINDP_AD 13..25. The opposed rods reverse after a
                // two-stage dwell. Keep the stroke inside each cylinder,
                // clear of the broken wall, fixed pipework and indicator.
                float2 pos=local*size;
                bool left=pos.x<98.;
                float2 d=(pos-(left ? float2(87.,101.) : float2(110.,92.)))/float2(9.,16.);
                if (dot(d,d)<1.) {
                    constexpr float travel[]={-1.,-.875,-.5,0.,.5,.875,1.};
                    float stroke=travel[min(motion-1u,14u-motion)];
                    hitLocal.y+=(left ? 2.2 : -2.2)*stroke*(1.-smoothstep(.11,1.,dot(d,d)))/size.y;
                }
            } else if (cell==126u && motion && motion<=3u) {
                float turn=.206*float(motion-1u);
                hitLocal=hubUV(hitLocal,float2(.461,.292),float2(.049,.036),turn);
                hitLocal=hubUV(hitLocal,float2(.596,.192),float2(.05,.034),-turn);
            } else if (cell==129u && motion && motion<=64u)
                hitLocal=hubUV(hitLocal,float2(.518,.089),float2(.083,.058),.112*float((motion-1u)%5u));
            if (cell==131u && motion && motion<=8u)
                hitLocal=machineryUV(hitLocal,cell,motion-1u);
            if (tag==32 && info.w==1u && injury==1u && furnaceDrive(cell,size,motion))
                hitLocal=furnaceUV(cell,local,size,motion-1u);
            ink=damageArt(damage,linearSampler,cell,hitLocal,pixel);
        } else if (!fieldPass && tag==32 && cell>=16u) {
            uint4 rect=bytesAt(structures,uint2(cell,1279u));
            float2 halfExtent=float2(rect.xy);
            paintKey=rect.z;
            if (paintKey && motion) q=machineryUV(q,cell,motion-1u);
            float2 center=structureOrigin(structures,cell);
            float2 r=2.*halfExtent*min(pixel,.28);
            float2 at=center+(2.*q-1.)*max(halfExtent-.5,0.);
            at=clamp(at,center-halfExtent+.5+r*.37,center+halfExtent-.5-r*.37);
            ink=(moving || dome) && (q.y<0. || q.x<0. || q.x>1.) ? float4(0.) :
                miniature(structures,linearSampler,at/3840.,r/3840.);
            if (dome && info.w==2u) ink=wornDomeMetal(ink,cagePoint,info.z>>1);
            if ((cell==87u || cell==101u) && !(info.w&1u) && motion && motion<=27u &&
                all(size==float2(125.,103.)) && local.y*103.<25.) {
                // The stock lower joint is a mixture of unchanged housing
                // and moving metal. Use the same world-space projection
                // on both, never relying on a palette change at the seam.
                uint stage=motion-1u;
                ushort4 slide=domePoses[stage==26u ? 0u : min(stage,18u)];
                float h=float(domeHeight[stage]);
                float2 dim=float2(slide.z,h-78.+float(slide.w));
                float2 pos=local*size+float2(-float(slide.y),h-103.);
                if (pos.x>=0. && pos.x<dim.x) {
                    float4 hinge=inlay(structures,linearSampler,uint(slide.x),pos/dim,footprint/dim);
                    ink=over(hinge,ink);
                }
            }
        } else {
            float4 bounds=!fieldPass && tag==32 ? buildings[cell]/float(structures.get_width()) : people[cell]/620.;
            float2 uv=mix(bounds.xy,bounds.zw,q);
            float2 radius=(bounds.zw-bounds.xy)*pixel;
            ink=!fieldPass && tag==32 ? miniature(structures,linearSampler,uv,radius) : miniature(troops,linearSampler,uv,radius);
        }
        if (!fieldPass && tag==32) {
            if (cell==142u && info.y==32u && paintKey && motion && motion<=18u &&
                size.x==161. && ((!info.w && size.y==156.) || (injury && info.w==1u && size.y==154.))) {
                // The damaged crop loses two rows at the top. Both
                // reflectors turn in live 20-degree steps on the same
                // bearing, 91 native pixels above the bottom edge.
                float2 offset=world-(float2(anchor)+float2(37.,size.y-91.));
                if (abs(offset.x)<33. && offset.y>-52. && offset.y<2.)
                    ink=over(receiver(offset,motion-1u,min(footprint,1.)),ink);
            }
            if ((cell==87u || cell==101u) && paintKey && info.w<=1u && (!info.w || injury) &&
                all(size==float2(125.,103.)))
                ink=domeSocket(structures,linearSampler,ink,local*size,footprint,cell,motion,info.w==1u);
            // The illustrated roof ends before the original foundation.
            // Its last two corners still have native body pixels between
            // the roof and the bib. Use only that body's actual ground
            // samples, never a projected edge or an untouched neighbour.
            if (cell==81u && paintKey && info.w<=1u && !groundOnly && !overlay &&
                size.x==211. && size.y==(info.w ? 141. : 144.) && ink.a<.999) {
                float2 apron=local*size+float2(0.,info.w ? 3. : 0.);
                if ((apron.y>=116. || (apron.x>185. && apron.y>=96.)) && apron.x*.5+apron.y>125.) {
                    float3 tint=map.read(address+uint2(3,0)).bgr;
                    ink.rgb+=(1.-ink.a)*aerodomeField(apron,footprint,tint,info.w==1u);
                    ink.a=1.;
                }
            }
        }
        if (tag==96 && cell<144 && motion>0 && motion<=9) {
            // The first stance follows the eight walk frames. Keep the
            // specialist's torso, weapon and headgear when kneeling too.
            float4 stride=detail(bank,linearSampler,224+4*(motion-1)+(cell&3u),q,pixel);
            ink=mix(ink,stride,smoothstep(.47,.63,q.y));
        }
    }
    // A narrow black remnant of an earlier silhouette can expose only
    // confirmed floor. Never draw a wall, roof or fitting on this path.
    if (groundOnly && ink.a>.001) return original;
    bool stripTower=!fieldPass && tag==32 && info.y==32u && cell==131u && info.w<=1u && !groundOnly &&
        all(size==float2(217.,info.w==1u ? 94.:97.)) && (info.w==1u ? injury==1u : paintKey==1u);
    if (stripTower && !overlay) ink=hangarBacking(ink,local*size,info.w==1u);
    float4 tint=map.read(address+uint2(3,0));
    float3 team=worn ? float3(extent.x>>11,extent.y>>11,info.z>>3)/31. : tint.bgr;
    float3 paint=ink.rgb/max(ink.a,.004);
    // A neutral Tech Protector can appear without a valid owner during
    // a transition. Preserve its live colour on the enamel in that case.
    if (worn && cell==138u && !any(team>0.) && paint.r-max(paint.g,paint.b)>.04)
        return original;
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
    if (paintKey!=0u) {
        // The polished team paint can be cobalt or scarlet. Preserve
        // neutral reflections, the amber coil and gold vehicle cranes.
        if (paintKey<3u && any(team>0.)) {
            float3 v=paintKey==2u ? sourcePaint.bgr : sourcePaint;
            float contrast=v.r-min(v.g,v.b);
            float chroma=(v.r-max(v.g,v.b))/max(.035,v.r);
            float mask=smoothstep(.12,.43,chroma)*smoothstep(.03,.13,contrast);
            if(paintKey==1u) mask*=smoothstep(.52,.81,(v.r-v.g)/max(.01,contrast));
            // The hospital emblems and the Iron Curtain's glowing core
            // are identification marks. Only the surrounding trim remaps.
            // Include the full painted signs in both frame crops. The
            // broken tower extends ten pixels to the left of its base,
            // and the damaged field hospital loses its upper ten rows.
            if ((cell==136u && q.x>.353 && q.x<.49 && q.y>.57 && q.y<.76) ||
                (cell==137u && ((q.x>.56 && q.x<.925 && q.y>.04 && q.y<.41) ||
                               (q.x>.434 && q.x<.533 && q.y>.47 && q.y<.66))) ||
                (cell==69u && length((q-(worn ? float2(.532,.253) : float2(.506,.152)))/float2(.182,.179))<1.) ||
                (cell==57u && length((q-float2(.49,.217))/float2(.184,.22))<1.))
                mask=0.;
            float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
            float glint=min(v.g,v.b);
            float3 painted=glint+dye*contrast*(1.24-.23*v.r);
            paint=mix(sourcePaint,painted,mask);
        }
    } else if (any(team>0.) && ((tag==96 && cell<144) || (!fieldPass && tag==32 && ((cell!=2 && cell<12) || cell>=16)) || (tag==80 && info.w<16))) {
        float mask=smoothstep(.055,.24,sourcePaint.r-max(sourcePaint.g,sourcePaint.b));
        paint=mix(paint,team*(sourcePaint.r*1.38)+.32*min(sourcePaint.g,sourcePaint.b),mask);
    }
    float exposure=tag==96 ? 1.23 : 1.02;
    // A registered damaged animation stores the two bank coordinates
    // in that word. Neither its colour nor its exposure comes from it.
    float ambient=worn ? 1. : .41+.59*smoothstep(.025,.20,tint.a);
    paint*=exposure*ambient*float3(.963,1.,1.057);
    paint+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(paint));
    if (!fieldPass && (tag==32 || tag==48 || moving))
        paint=houseLights(structures,tag,cell,info,extent,q,local,size,footprint,team,sourcePaint,original,paint,ink,
                          motion,injury,paintKey,moving,groundOnly,overlay,stripTower);
    uint old=entry.x;
    float3 behind=float3(old>>11,(old>>5)&63u,old&31u)/float3(31.,63.,31.);
    int underneath=int(entry.y>>12);
    if (overlay || (underneath==12 && (old>>12)==12u)) behind=original;
    else if (underneath>0 && underneath<=9 && ink.a<.995) {
        behind=outdoor(landscape(terrain,linearSampler,underneath-1,world,behind),world,underneath-1);
        if (!fieldPass && !groundOnly && tag==32 && info.y==32u && idx<2048u &&
            info.w<=1u && paintKey==1u && (!info.w || injury==1u))
            behind=factoryThreshold(cell,size,local*size,footprint,info.w==1u,team,original,behind);
    }
    // Keep the deep window recesses distinct from the unlit shroud.
    // A small skylight contribution fades out by the lower midtones.
    // Retain the warmer soot on the Epsilon construction yards. This
    // path only has colour authority inside an accepted metal surface.
    if (!fieldPass && tag==32 && (paintKey || injury) && ink.a>.96) {
        bool soot=injury && (cell==99u || cell==128u);
        float3 sky=soot ? float3(.045,.038,.043) : float3(.031,.037,.049);
        paint+=sky*(1.-smoothstep(.005,.102,luma(paint)));
    }

    float3 result=mix(behind,paint,ink.a);
    if (worn && !overlay && !groundOnly && any(movement.rg>0.)) {
        uint2 lower=unpack16(bytesAt(map,address+uint2(3,0)));
        float3 live=movingInlay(frames,linearSampler,lower,info.z&7u,actorPoint,actorSize,original);
        result=wornHinge(frames,linearSampler,lower,info.z&7u,actorPoint,actorSize,live,
                         result,paint,ink.a,movement,cell,local*size);
    }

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

// An old palette outline can extend a few pixels into an HD cutout.
// Stop at a changed owner, shroud, another object or the viewport edge.
inline bool litSide(texture2d<float> tex,texture2d<float> map,float2 coord,
                    float2 stepDir,float2 lo,float2 hi,uint instance,int kind) {
    for (int i=0;i<5;++i) {
        coord+=stepDir;
        if (any(coord<lo) || any(coord>hi)) return false;
        uint2 at=uint2(coord);
        float4 tap=tex.read(at);
        int type=int(tap.a*255.+.5);
        if (type==33 && all(tap.rgb==0.)) type=32;
        if (type!=kind) return type>=240 && type<=248 && any(tap.rgb>0.);
        uint2 sample=unpack16(bytesAt(map,at));
        if ((sample.y&4095u)!=instance) return false;
        if (any(tap.rgb>0.)) return true;
        if (!sample.x || !(sample.y>>12) || (sample.y>>12)>9u) return false;
    }
    return false;
}
__attribute__((noinline)) bool litCutout(texture2d<float> tex,texture2d<float> map,
                                       float2 coord,float2 lo,float2 hi,uint instance,int kind) {
    constexpr float2 axes[]={float2(1,0),float2(0,1),float2(1,1),float2(1,-1)};
    for (int i=0;i<4;++i)
        if (litSide(tex,map,coord,axes[i],lo,hi,instance,kind) &&
            litSide(tex,map,coord,-axes[i],lo,hi,instance,kind)) return true;
    return false;
}
inline float3 directLight(constant Params &p,float2 pix,float3 color,float exposure,bool shaded) {
    // Only emit from the visible hot fragments of a blast. Two falloffs
    // keep the white core tight while reflecting firelight on the ground.
    // The CPU bins every visible emitter into conservative bounds. Process
    // the intersecting lights in the original order, including the entire
    // particle trajectory and both light falloffs.
    // No emitters means zero contribution from both exponential falloffs.
    if (p.pressure.w==0.) return saturate(color);
    uint2 tile=min(uint2(pix*p.pressure.w),uint2(31,15));
    uint bits=p.tiles[tile.y*32+tile.x];
    if (bits==0u) return saturate(color);
    // Exposure for replacement metal comes from the visible new metal.
    // Using the old palette here imprints its black seams onto firelight.
    if (shaded) {
        float surface=luma(color);
        exposure=smoothstep(.0,.033,surface)*(.40+.60*smoothstep(.018,.255,surface));
    }
    float3 light=0.;
    while (bits!=0u) {
        uint j=ctz(bits);
        bits&=bits-1u;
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
            if (emitter.w>.32 && source.z<12.) {
                light+=trails(pix,source);
            }
        }
    }
    color+=exposure*(1.-saturate(color))*(1.-exp2(-1.6*light));
    return saturate(color);
}

 )metal"
#include "mo_spindles_metal.hpp"
#include "mo_equipment_metal.hpp"
#include "mo_turntable_metal.hpp"
R"metal(
inline float3 materialColor(texture2d<float> tex, constant Params &p,
                           float2 pix,float2 lo,float2 hi,float2 footprint,
                           float4 centre,float4 diagonal,float3 color,texture2d<float> terrain,
                           texture2d<float> structures,texture2d<float> troops,texture2d<float> blasts,
                           texture2d<float> map,texture2d<float> bank,texture2d<float> frames,texture2d<float> damage,
                           texture2d<float> fixedHeads,texture2d<float> spindles,sampler linearSampler) {
    int tag=int(centre.a*255.0+.5);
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
    if (!fieldPass && p.world.w==2.) {
        if (tag==32) return float3(0,.8,1.);
        if (tag==64) return float3(.1,.5,.12);
        if (tag==80) return float3(.97,.72,.1);
        if (tag==96) return float3(.25,1.,0);
        if (tag==112) return float3(.9,.12,.04);
        if (tag==120) return float3(.36,.76,1.);
        if (tag==128) return float3(.98,1.,.1);
        if (tag==160) return float3(1.,.2,.95);
        if (tag==192) return float3(1.,.3,0);
        if (tag==224 || tag==225) return float3(.15,.09,.34);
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
        if (fieldPass) {
            int neighbours=int(any(l>0.))+int(any(r>0.))+int(any(t>0.))+int(any(b>0.));
            if (neighbours>=2 && (tag==64 || tag==80 || tag==112 || tag==120 || tag==128 || tag==96))
                return saturate(spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,
                                linearSampler,tag,pix,pix+p.world.xy,footprint,float3(0.),false));
            return float3(0.);
        }
        // Scene verified the static projection behind a live puff before
        // unlock. A material-only mark keeps the neighbouring RGB samples
        // intact. Never interpret it as a lit endpoint in another test.
        if (tag==33 && p.world.w==3. && structures.get_width()==3840u &&
            pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint2 saved=unpack16(bytesAt(map,uint2(pix)));
            uint id=saved.y&4095u;
            if (id && id<2048u && saved.x && (saved.y>>12)>0u && (saved.y>>12)<=9u) {
                uint2 a=uint2(4u*(id%128u),map.get_height()-32u+id/128u);
                if (all(bytesAt(map,a+uint2(2,0))==uint4(46,32,0,1)) &&
                    all(unpack16(bytesAt(map,a+uint2(1,0)))==uint2(90,148)) &&
                    damageKey(damage,46u,float2(90,148))==1u) {
                    float3 steel=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,
                        linearSampler,32,pix,pix+p.world.xy,footprint,float3(0.),false);
                    return directLight(p,pix,steel,0.,true);
                }
            }
            return float3(0.);
        }
        // A roof or uniform can have opaque black outlines in its original
        // palette. Only replace one when this exact draw survives the final
        // visibility test and is surrounded by illuminated object pixels.
        // A moving building can have the same opaque black seams. Require
        // a live housing, never a generic animation or fog record.
        bool moving=false, chamber=false, accessory=false, glacier=false, pennant=false, cage=false;
        if (p.world.w==3. && (tag==144 || tag==160) && structures.get_width()==3840u &&
            pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint instance=unpack16(bytesAt(map,uint2(pix))).y&4095u;
            if (instance) {
                uint4 part=bytesAt(map,uint2(4*(instance%128)+2,map.get_height()-32+instance/128));
                if (part.y!=uint(tag)) return float3(0.);
                if (tag==144 && instance>=2048u && (part.x==250u || part.x==251u ||
                    (part.x==255u && part.w>=250u && !(part.w&1u))) &&
                    craneSeam(tex,map,frames,linearSampler,coord,lo,hi,instance,part,p.world.xy)) {
                    float3 m=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,
                        linearSampler,tag,pix,pix+p.world.xy,footprint,float3(.067,.076,.096),false,true);
                    return directLight(p,pix,m,0.,true);
                }
                // A registered cage replaces a full sprite. The other
                // fittings are partial and retain their live frame map.
                chamber=part.x==255u && part.y==144u && part.w==94u;
                glacier=instance>=2048u && part.x==255u && part.y==144u && part.w==90u;
                accessory=instance>=2048u && part.y==144u && part.x==252u &&
                    part.w>=8u && part.w<=244u && !(part.w&1u);
                bool turret=instance>=2048u && part.x==255u && (part.w&1u) &&
                    (part.z&7u)>=2u && (part.z&7u)<=4u && (tag==144 || tag==160);
                if (instance>=2048u && tag==144 && part.x==255u && part.w==92u) {
                    // The scored ram has wider palette-black marks than
                    // the intact stroke. Only bridge an enclosed run of
                    // this same visible actor, using the checks below.
                    uint2 pos=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint2 raw=unpack16(bytesAt(map,pos+uint2(3,0)));
                    uint phase=(raw.x>>12)|((raw.y>>14)<<4);
                    uint2 size=unpack16(bytesAt(map,pos+uint2(1,0)))&2047u;
                    accessory=hitHammerPose(phase,float2(size));
                }
                if (instance>=2048u && tag==144 && part.x==255u && part.w==88u && (part.z>>3)>=15u) {
                    uint2 row=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint2 size=unpack16(bytesAt(map,row+uint2(1,0)));
                    uint phase=part.z>>3, zoom=part.z&7u;
                    if (all(size==uint2(38,30)) && phase<30u && zoom>=2u && zoom<=4u) {
                        // Only a verified black thread carries an underlay.
                        // Require a lit point down a continuous run of this
                        // exact instance. Stop at the first gap or occluder.
                        if (!unpack16(bytesAt(map,uint2(pix))).x) return float3(0.);
                        int2 corner=int2(unpack16(bytesAt(map,row)));
                        corner=select(corner,corner-65536,corner>=32768);
                        float2 pt=pix+p.world.xy-float2(corner);
                        if (any(pt<float2(6.,2.)) || any(pt>=float2(21.,28.))) return float3(0.);
                        for (int j=0;j<9;++j) {
                            int2 d=int2(j%3,j/3)-1;
                            if (j==4) continue;
                            for (int dist=1;dist<=5;++dist) {
                                int2 p2=int2(coord)+d*dist;
                                if (any(float2(p2)<lo) || any(float2(p2)>hi)) break;
                                float4 tap=tex.read(uint2(p2));
                                if (tap.a!=centre.a || (unpack16(bytesAt(map,uint2(p2))).y&4095u)!=instance) break;
                                if (any(tap.rgb>0.)) return directLight(p,pix,tornFoundryFold(pt,phase),0.,true);
                            }
                        }
                        return float3(0.);
                    }
                }
                if (instance>=2048u && tag==144 && part.x==255u && part.w==248u) {
                    uint2 size=unpack16(bytesAt(map,uint2(4*(instance%128)+1,map.get_height()-32+instance/128)))&2047u;
                    pennant=all(size>=uint2(14,25)) && all(size<=uint2(16,28)) && (part.z>>3)<16u;
                    accessory=true;
                }
                cage=instance>=2048u && part.y==144u && domeFitting(part);
                accessory=accessory || turret || cage;
                moving=turret || movingHouse(part) || domeFitting(part) ||
                    ((part.x==255u || part.x==253u || part.x==252u) && part.y==144u && (part.w>6u || (part.w&1u)));
            }
        }
        if (p.world.w==3. && (moving || tag==32 || tag==48 || tag==64 || tag==80 || tag==112 || tag==120 || tag==128 || tag==96)) {
            int neighbours=int(any(l>0.))+int(any(r>0.))+int(any(t>0.))+int(any(b>0.));
            bool interior=false,groundOnly=false,graphite=false,registeredRoof=false;
            if (tag==48 && structures.get_width()==3840u &&
                loadingJoint(tex,map,coord,lo,hi,p.world.xy))
                interior=graphite=true;
            if (!interior && (neighbours<2 || glacier) && (tag==32 || tag==48 || moving) &&
                pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
                // Some palette-black seams are wider than one source
                // pixel. Require a recorded visible floor and lit building
                // pixels around this interior before replacing the seam.
                uint2 saved=unpack16(bytesAt(map,uint2(pix)));
                uint floorID=saved.y>>12;
                uint instance=saved.y&4095u;
                // Vents, the moving shutter and the rail housing can
                // contain solid palette black without a saved floor.
                // Cross them only when the same visible drawing continues
                // all the way through to lit pixels on both sides.
                if (tag==32 && instance && instance<2048u && structures.get_width()==3840u) {
                    uint2 a=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint4 m=bytesAt(map,a+uint2(2,0));
                    uint2 bounds=unpack16(bytesAt(map,a+uint2(1,0)))&2047u;
                    // Damage, especially inside a broken furnace, can be
                    // several solid black pixels across. Accept only a
                    // registered visible draw, with illuminated ground
                    // underneath and the same instance on both sides.
                    registeredRoof=m.y==32u && m.x>=16u && m.x<144u && saved.x &&
                        floorID>0u && floorID<=9u && m.w<=1u &&
                        (m.w==0u || damageKey(damage,m.x,float2(bounds))!=0u);
                    accessory=m.y==32u && !(m.w&1u) && (
                        (m.x==105u && all(bounds==uint2(156u,124u))) ||
                        (m.x==77u && all(bounds==uint2(149u,121u))) ||
                        (m.x==125u && all(bounds==uint2(138u,78u))));
                }
                if (tag==48 && instance && instance<2048u && saved.x && floorID && floorID<=9u &&
                    structures.get_width()==3840u) {
                    uint2 a=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint4 m=bytesAt(map,a+uint2(2,0));
                    uint2 dim=unpack16(bytesAt(map,a+uint2(1,0)))&2047u;
                    accessory=m.x==81u && m.y==48u && !m.z && m.w<=1u &&
                              dim.x==205u && dim.y==(m.w ? 152u : 77u);
                    // As with the Aerodome, only registered lit seams of the
                    // matching damaged ramp can receive pavement shading.
                    if (m.y==48u && !m.z && m.w==1u && (m.x==18u || m.x==20u || m.x==29u ||
                        m.x==48u || m.x==50u || m.x==77u || m.x==79u || m.x==105u || m.x==106u))
                        accessory=true;
                }
                if ((chamber || accessory || glacier || registeredRoof) && instance) {
                    // Small curved seams in the castings run diagonally.
                    // Follow that slope only when each intervening pixel
                    // belongs to this same visible surface on both sides.
                    const int axes=accessory || registeredRoof ? 4:2;
                    const int depth=registeredRoof ? 18 : cage ? 4 : accessory ? 9:6;
                    for (int axis=0;axis<axes && !interior;++axis) {
                        int sides=0;
                        for (int side=-1;side<=1;side+=2) {
                            int2 d=axis==0 ? int2(side,0) : axis==1 ? int2(0,side) :
                                   axis==2 ? int2(side,side) : int2(-side,side);
                            for(int step=1;step<=depth;++step) {
                                int2 tap=int2(coord)+d*step;
                                if (any(float2(tap)<lo) || any(float2(tap)>hi)) break;
                                float4 ink=tex.read(uint2(tap));
                                bool coat=tag==32 && int(ink.a*255.+.5)==33 && all(ink.rgb==0.);
                                if ((!coat && ink.a!=centre.a) ||
                                    (unpack16(bytesAt(map,uint2(tap))).y&4095u)!=instance) break;
                                if (any(ink.rgb>0.)) {++sides; break;}
                            }
                        }
                        // The torn pennant tapers to a black triangular end.
                        // The free edge has light on only one side. Demand
                        // visible terrain below and uninterrupted cloth all
                        // the way to the light on that same small animation.
                        interior=sides==2 || (pennant && sides==1 && saved.x && floorID>0u && floorID<=9u);
                        graphite=interior && glacier;
                    }
                }
                if (!interior && accessory && tag==144)
                    interior=mercuryContact(tex,map,coord,p.world.xy,lo,hi,instance);
                if (tag!=48 && !interior && instance && saved.x && floorID>0 && floorID<=9) {
                    constexpr float2 ring[]={float2(-3,0),float2(3,0),float2(0,-3),float2(0,3),
                                             float2(-3,-3),float2(3,3),float2(-3,3),float2(3,-3)};
                    // The small actuator passes through a perforated
                    // animation. Inside its measured steel hub the normal
                    // body can be bracketed by lamps of that same fitting.
                    if (tag==32 && instance<2048u && structures.get_width()==3840u) {
                        uint2 body=uint2(4*(instance%128),map.get_height()-32+instance/128);
                        uint4 base=bytesAt(map,body+uint2(2,0));
                        if (base.x==34u && base.y==32u && !(base.w&1u) &&
                            all((unpack16(bytesAt(map,body+uint2(1,0)))&2047u)==uint2(100u,84u))) {
                            int2 root=int2(unpack16(bytesAt(map,body)));
                            root=select(root,root-65536,root>=32768);
                            float2 q=coord+p.world.xy-float2(root)-float2(50.24,66.62);
                            if (dot(q,q)<54. && all(bytesAt(structures,uint2(0u,1278u))==uint4(161u,37u,2u,255u))) {
                                uint sides=0u;
                                for (int j=0;j<8;++j) {
                                    float2 pt=coord+ring[j];
                                    if (any(pt<lo) || any(pt>hi)) continue;
                                    uint2 tap=uint2(pt);
                                    float4 sample=tex.read(tap);
                                    if (!any(sample.rgb>0.)) continue;
                                    uint id=unpack16(bytesAt(map,tap)).y&4095u;
                                    if (id==instance && sample.a==centre.a) sides|=1u<<j;
                                    else if (id>=2048u && uint(round(sample.a*255.))==144u) {
                                        uint2 loc=uint2(4*(id%128),map.get_height()-32+id/128);
                                        uint4 part=bytesAt(map,loc+uint2(2,0));
                                        if (part.x==255u && part.y==144u && part.w==94u &&
                                            all((unpack16(bytesAt(map,loc+uint2(1,0)))&2047u)==uint2(69u,46u)) &&
                                            all(unpack16(bytesAt(map,loc))==(uint2(root+int2(39,29))&65535u)))
                                            sides|=1u<<j;
                                    }
                                }
                                interior=(sides&(sides>>1)&85u)!=0u;
                            }
                        }
                    }
                    float4 around=float4(L.a,R.a,T.a,B.a);
                    if (tag==32) around=select(around,float4(centre.a),uint4(around*255.+.5)==33u);
                    if (!interior && all(around==centre.a)) {
                        int lit=0;
                        for (int i=0;i<8;i++) {
                            uint2 sampleAt=uint2(clamp(coord+ring[i],lo,hi));
                            float4 tap=tex.read(sampleAt);
                            if (tap.a==centre.a && any(tap.rgb>0.))
                                lit+=int((unpack16(bytesAt(map,sampleAt)).y&4095u)==instance);
                        }
                        interior=lit>=3;
                    }
                    if (!interior && registeredRoof && tag==32)
                        interior=projectedSeam(tex,map,structures,damage,coord,p.world.xy,lo,hi,instance);
                    if (!interior && registeredRoof && tag==32)
                        interior=edgeFinish(tex,map,coord,lo,hi,instance);
                    if (!interior) groundOnly=litCutout(tex,map,coord,lo,hi,instance,tag);
                    if (!interior && !groundOnly && registeredRoof && tag==32) {
                        float3 heat=reflectedFlame(tex,map,coord,p.world.xy,lo,hi,instance);
                        if (any(heat>0.)) return directLight(p,pix,heat,0.,true);
                    }
                }
            }
            if (neighbours>=2 || interior || groundOnly) {
                float3 visible=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,linearSampler,
                                            tag,pix,pix+p.world.xy,footprint,float3(0.),groundOnly,graphite);
                if (tag==144 && moving && !groundOnly && any(visible>0.))
                    visible=movingCrown(spindles,map,linearSampler,pix,pix+p.world.xy,visible,visible,false);
                if ((moving || tag==32 || tag==48) && any(visible>0.))
                    return directLight(p,pix,visible,0.,true);
                return saturate(visible);
            }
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
    bool overlay=tag>=176 && tag<192;
    if (overlay) tag+=64;
    if (tag>=240) {
        if (p.world.w==3. && tag<=248)
            color=landscape(terrain,linearSampler,tag-240,world,color);
        // Two scales of map-locked surface detail. Rocks and snow catch a
        // cool light, moss and earth retain the warmer local theatre palette.
        float fleck=grain(floor(world*2.));
        float coarse=grain(floor(world*float2(.5,1.)));
        float grit=(.023*fleck+.012*coarse)*density;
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
        color+=headroom*((.125*relief+.10*slope+grit)*tint-contact*.135);
        color+=float3(.046,.052,.058)*smoothstep(.38,.50,fleck)*density*
               smoothstep(.43,.76,lum)*cool;
        if (p.world.w==3.) color=outdoor(color,world,tag-240);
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
    } else if (tag==224 || tag==225) {
        color*=float3(.83,.884,.974);
        color+=float3(.005,.012,.038)*exposure;
        // The old footprint can leave a one-pixel dark line beyond the
        // new base. Keep the ground texture and feather just the cast,
        // using the four visibility-tested neighbours already in hand.
        if (tag==225 && p.world.w==3. && pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint2 entry=unpack16(bytesAt(map,uint2(pix)));
            int tile=int(entry.y>>12)-1;
            if (entry.x && !(entry.y&4095u) && tile>=0 && tile<9) {
                float3 ground=float3(entry.x>>11,(entry.x>>5)&63u,entry.x&31u)/float3(31.,63.,31.);
                float4 casts=1.-step(.5,abs(float4(L.a,R.a,T.a,B.a)*255.-225.));
                float weight=dot(casts,float4(.25));
                float3 shade=float3(.065,.055,.035)+float3(.435,.4,.34)*weight*weight;
                color=outdoor(landscape(terrain,linearSampler,tile,world,ground),world,tile)*(1.-shade);
            }
        }
    } else if (tag==192 || tag==160) {
        float flame=smoothstep(.36,.91,color.r)*smoothstep(.03,.41,color.g)*
                    smoothstep(-.08,.16,color.r-color.b);
        float heat=tag==192 ? .96:.45;
        color+=flame*heat*float3(.74,.43,.19)*(1.-color);
        color+=headroom*(.13*relief+.14*slope);
    }

    bool actor=tag==96 || tag==112 || tag==120 || tag==128;
    if (fieldPass) {
        bool framed=false;
        if (actor || tag==160) {
            uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
            framed=id && bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128)).x==255u;
            if (!framed)
                color=redrawFrame(centre,L,R,T,B,tex.read(uint2(clamp(coord+sign(v),lo,hi))),v,footprint,tag,color);
        }
        if (overlay || tag==64 || tag==80 || actor || tag==160 || tag==192)
            color=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,linearSampler,
                              overlay ? 0 : tag,pix,world,footprint,color,false);
        return directLight(p,pix,color,exposure,overlay || (tag==160 && framed));
    }
    uint head=0u,equipment=0u,turn=0u;
    bool painted=false;
    if (p.world.w==3. && (actor || tag==32 || tag==144 || tag==160)) {
        uint2 link=unpack16(bytesAt(map,uint2(pix)));
        uint id=link.y&4095u;
        if (tag==32) {
            if ((link.y>>12)==12u && (link.x>>12)==12u && id && id<2048u) equipment=link.x&4095u;
            // No atlas pose means the visible building keeps its exact
            // game art. Use the existing texel footprint to refine it.
            if (id) {
                uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                painted=info.y==32u && info.x<(structures.get_width()==3840u ? 144u : 16u);
            }
            if (!painted && density>0.)
                color=redrawStructure(centre,L,R,T,B,diagonal,v,density,color);
        } else if (id) {
            uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
            if (tag==144 && info.x==254u && info.y==144u && id>=2048u) head=id;
            if (tag==144 && info.x==249u && info.y==144u && id>=2048u) equipment=id;
            if (tag==144 && info.x==248u && info.y==144u && id>=2048u) turn=id;
            painted=turn!=0u || equipment!=0u || info.x==255u || (tag==144 && (info.x==253u || info.x==252u ||
                    ((info.x==251u || info.x==250u) && id>=2048u) || movingHouse(info) || domeFitting(info)));
        }
    }
    if (p.world.w==3. && !painted && (tag==144 || tag==160 || actor))
        color=redrawFrame(centre,L,R,T,B,tex.read(uint2(clamp(coord+sign(v),lo,hi))),v,footprint,tag,color);
    if (head) {
        color=steelHead(tex,map,coord,v,lo,hi,footprint,centre,L,R,T,B,head,color);
        if (fixedHeads.get_width()==1536u && (fixedHeads.get_height()==1536u || fixedHeads.get_height()==2560u))
            color=fixedHead(fixedHeads,map,linearSampler,pix,world,footprint,head,centre.rgb,color);
    }
    if (p.world.w==3. && (overlay || (tag==32 && painted) || tag==48 || tag==64 || tag==80 || actor || (tag==144 && painted) || tag==160 || tag==192))
        color=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,linearSampler,overlay ? 0 : tag,pix,world,footprint,color,false);
    if (turn)
        color=turntablePaint(fixedHeads,map,linearSampler,pix,world,footprint,turn,color);
    else if (equipment>=2048u)
        color=equipmentPaint(structures,damage,fixedHeads,map,linearSampler,pix,world,footprint,
                             equipment,centre.rgb,color);
    else if (p.world.w==3. && (overlay || (tag==144 && painted)))
        color=movingCrown(spindles,map,linearSampler,pix,world,centre.rgb,color,overlay);
    bool shaded=p.world.w==3. && (overlay || (tag==32 && painted) || tag==48 ||
                                    (tag==144 && painted) || (tag==160 && painted));
    return directLight(p,pix,color,exposure,shaded);
}

fragment float4 main0(Input i [[stage_in]], texture2d<float> tex [[texture(0)]],
                      texture2d<float> terrain [[texture(1)]], texture2d<float> structures [[texture(2)]],
                      texture2d<float> troops [[texture(3)]], texture2d<float> blasts [[texture(4)]],
                      texture2d<float> map [[texture(5)]], texture2d<float> bank [[texture(6)]], texture2d<float> frames [[texture(7)]], texture2d<float> weather [[texture(8)]], texture2d<float> damage [[texture(9)]],
                      texture2d<float> fixedHeads [[texture(10)]], texture2d<float> spindles [[texture(11)]],
                      sampler linearSampler [[sampler(1)]],
                      sampler smp [[sampler(0)]], constant Params &params [[buffer(0)]]) {
    float4 field=params.field;
    float2 size(tex.get_width(),tex.get_height());
    float2 pix = i.uv*size;
    float2 footprint = max(fwidth(pix),float2(.001));
    if (!fieldPass && params.pressure.x<0.) {
        // Resolve the same source texel as the interpolation below. Derivatives
        // were computed before divergent control flow. Keep non-world pixels
        // from the lower pass, including the sidebar and the top strip.
        if (!all(pix>=field.xy) || !all(pix<field.zw)) {discard_fragment();return float4(0.);}
        int material=int(tex.read(uint2(pix)).a*255.+.5);
        bool house=material==32 || material==33 || material==48 || material==144;
        if ((material>=176 && material<192) || material==160) {
            house=true;
            if (pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
                uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
                uint4 kind=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                // Unmounted smoke and ordinary tree or wall overlays are
                // complete in the lower pass. Keep dual-linked lamps above.
                if (material==160) house=id && kind.x==255u && ((kind.w&1u) || kind.w>6u);
                else if (id<2048u && (!id || kind.y==64u || kind.y==80u || kind.y==192u)) house=false;
            }
        }
        if (!house) {discard_fragment();return float4(0.);}
    }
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

    float4 centre=f.y<.5 ? (f.x<.5 ? a4:b4):(f.x<.5 ? c4:d4);
    int tag=int(centre.a*255.+.5);
    if (fieldPass && (tag==32 || tag==33 || tag==48 || tag==144)) return float4(0.);
    // The material pass returns black for unlit terrain. Avoid the
    // neighbouring reads there, preserving all supported sprite outlines.
    if (params.world.w==3. && (tag==0 || tag>=176) && all(centre.rgb==0.))
        return float4(0.,0.,0.,1.);
    // A small exposure neighbourhood follows map coordinates while scrolling.
    // Exclude the interface and never light up fully unexplored terrain.
    float3 local = 0.0, glow = 0.0;
    constexpr float2 offsets[] = {float2(2,0),float2(0,2),float2(-2,0),float2(0,-2),
                                  float2(-4,-4),float2(4,-4),float2(-4,4),float2(4,4)};
    // Preserve the complete exposure kernel at every speed and unit count.
    for (int k=0;k<8;k++) {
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
    bool land=tag>=240 || (tag>=176 && tag<192);
    color = mix(float3(luma(color)),color,land ? 1.015 : 1.12);
    // Differentiate warm highlights and cool shadows without turning greys blue.
    color += mid * mix(float3(-.012,.004,.034),float3(.035,.021,-.013),smoothstep(.16,.75,y));
    color += glow * (1.0-saturate(color)) * smoothstep(.01,.10,y);
    if (fieldPass || params.world.w>0.) {
        float4 diagonal=f.y<.5 ? (f.x<.5 ? d4:c4):(f.x<.5 ? b4:a4);
        color=materialColor(tex,params,pix,lo,hi,footprint,centre,diagonal,saturate(color),terrain,structures,troops,blasts,map,bank,frames,damage,fixedHeads,spindles,linearSampler);
    }
    if (params.world.w==3. && any(color>.006)) {
        float4 cell=centre;
        if (tag==33) tag=32;
        bool ground=land;
        // An HD roof can extend onto a confirmed ground pixel. Light that
        // part as the same building, without projecting a crater or the
        // contact shadow of a nearby wall onto the roof.
        if (!fieldPass && tag>=176 && tag<192 && pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
            if (id && id<2048u) {
                uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                if (info.y==32u && info.x>=16u && info.x<144u) {
                    ground=false;
                    tag=32;
                }
            }
        }
        float2 at=pix+params.world.xy;
        float clock=params.pressure.y;
        float4 air=weather.sample(linearSampler,pix/(3.*float2(weather.get_width(),weather.get_height())),level(0));
        // Occlusion and glints only on explored, still-visible map pixels.
        // materialColor returns black outside the proven visible footprint.
        // A recovered roof or mount within it still needs the same smoke
        // and firelight as its neighbours, even above an old black texel.
        bool restored=tag==32 || tag==48 || tag==144 || tag==160;
        if (tag!=0 && (any(cell.rgb>0.) || restored)) {
            float sun=smoothstep(.05,.38,luma(color));
            if (ground) {
                // Project contact shadows toward the lower right. The
                // three penumbra samples use only the visible material IDs.
                float shade=0.;
                constexpr float2 offset[]={float2(3,2),float2(6,3),float2(8,5)};
                for(int k=0;k<3;k++) {
                    float m=tex.sample(linearSampler,clamp(pix-offset[k],lo,hi)/size,level(0)).a;
                    shade+=(1.-smoothstep(.32,.76,m))*step(.036,m);
                }
                color*=1.-shade*float3(.082,.067,.043);
                if (tag==243 || tag==179) {
                    float wave=sin(at.y*.35+sin(at.x*.046+clock*.019)*2.2+clock*.048);
                    float ripple=sin(at.y*.53+at.x*.059-clock*.033);
                    float broken=sin(at.x*.097+at.y*.116+wave+clock*.022);
                    float mask=smoothstep(1.57,2.45,wave+ripple+.51*broken);
                    float4 reflected=tex.sample(linearSampler,clamp(pix-float2(wave*3.,9.+ripple*3.),lo,hi)/size,level(0));
                    color=mix(color,reflected.rgb*float3(.55,.82,1.12),.17*sun);
                    color+=float3(.40,.52,.56)*mask*sun*(1.-color);
                } else if (air.r>0.) {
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
                }
            } else if (tag==32 || tag==144 || tag==160 || tag==192) {
                // Old specular dots on the original roof do not line up
                // with the lamps or seams of the new material.
                float3 emissive=tag==32 && structures.get_width()==3840u ? color:max(cell.rgb,color);
                // These animated finishes already carry the lamp, ore
                // and discharge intensities. A second pass of 1x glints
                // would stamp bright squares on the curved profiles.
                if (!fieldPass && tag==144 && any(cell.rgb>.68) && pix.x<float(map.get_width()) &&
                    pix.y+32.<float(map.get_height()) && structures.get_width()==3840u) {
                    uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
                    if (id>=2048u) {
                        uint4 part=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                        if (part.y==144u && ((part.x==255u && part.w==94u) ||
                            (part.x==252u && part.w>=8u && part.w<=244u && !(part.w&1u))) &&
                            all(bytesAt(structures,uint2(0u,1278u))==uint4(161u,37u,2u,255u)))
                            emissive=color;
                    }
                }
                float light=smoothstep(.68,.97,max(emissive.r,max(emissive.g,emissive.b)));
                color+=light*emissive*(1.-color)*.52;
                if (!fieldPass && tag==32) {
                    // Light the existing painted windows without treating a
                    // saturated red or blue team stripe as a light source.
                    float glass=smoothstep(.09,.29,color.g-color.r)*smoothstep(.65,.91,color.b);
                    color+=float3(.21,.36,.44)*glass*(1.-color);
                }
            } else if (tag==96 || tag==112 || tag==120 || tag==128) {
                // Recover team colours on overlapping troops and hard
                // edges along the sunlit side of the model.
                float north=tex.read(uint2(max(pix-float2(1,1),lo))).a;
                float rim=smoothstep(.21,.46,abs(north-cell.a));
                color=mix(float3(luma(color)),color,1.075)+float3(.106,.093,.066)*rim*sun;
            }
            color+=float3(.68,.81,1.)*air.a*(1.-color)*.78;
            if (air.b+air.g>.01) {
                // Advect the smoke detail with the plume instead of
                // stepping a grid of random pixels at every camera offset.
                float2 drift=(at+float2(-.17,.38)*clock)*.23;
                float2 curl=sin(drift+1.27*sin(drift.yx*.58+clock*.026));
                float eddy=dot(curl,float2(.53,.47));
                float ember=air.b*(.88+.19*eddy);
                color+=float3(1.,.41,.105)*ember*(1.-color);
                float ash=air.g*(.63+.17*eddy);
                float3 dust=mix(float3(.088,.094,.121),float3(.64,.655,.68),1.-air.g);
                // Backlight the windward edge, using the existing smoke
                // field. Preserve the burned core and the unit silhouette.
                float back=weather.sample(linearSampler,(pix+float2(3.,4.))/
                    (3.*float2(weather.get_width(),weather.get_height())),level(0)).g;
                float rim=max(0.,back-air.g);
                dust+=float3(.26,.28,.33)*rim+float3(.49,.205,.052)*ember;
                dust=mix(dust,float3(.81,.845,.90)+.07*eddy,
                         smoothstep(.016,.24,air.a)*(1.-saturate(air.b*3.)));
                color=mix(color,dust,ash*(ground?1.:.65));
            }
        }
    }
    return float4(saturate(color),1.0);
}
)metal";

struct Pipeline {
    SDL_GPUDevice *device = nullptr;
    SDL_GPUShader *shader = nullptr, *fieldShader = nullptr;
    uint64_t boundGeneration = 0;
    bool split = false;
    SDL_GPURenderState *state = nullptr;
    struct Deck { float x,y,dx,dy; uint8_t flags[64]; } deck{};
    struct Params { float rect[4]; mo_world::Lighting lighting; float pressure[4]; Deck cards; uint8_t tiles[512]; };
    static_assert(sizeof(Params)==896, "Metal parameter layout");
    Params last{};
    bool initialized = false, announced = false, failed = false;
    mo_atlas::Binding atlas;
    mo_motion::FieldRaster raster;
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
        raster.release();
        atlas.release();
        mo_world::scene.art={};
        if (fieldShader) SDL_ReleaseGPUShader(device,fieldShader);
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
        info.num_samplers = 12;
        info.num_uniform_buffers = 1;
        shader = SDL_CreateGPUShader(device,&info);
        if (!shader) return false;
        const char *base=SDL_GetBasePath();
        std::string root=base ? std::string(base)+"HDArt" : "";
        const char *overridePath=getenv("MO_ART_PATH");
        const bool modern=getenv("MO_GRAPHICS") && !strcmp(getenv("MO_GRAPHICS"),"modern");
        if (modern) {
            // Let Metal eliminate the complex building branches for ordinary
            // terrain and moving units. The primary shader still works alone.
            const std::string fieldText=std::string("#define VIBE_FIELD 1\n")+source;
            info.code = reinterpret_cast<const Uint8 *>(fieldText.data());
            info.code_size = fieldText.size();
            fieldShader=SDL_CreateGPUShader(device,&info);
            atlas.fieldShader=fieldShader;
            if (!fieldShader)
                fprintf(stderr,"mo-graphics: single pass (%s)\n",SDL_GetError());
        }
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
    bool update(const int area[4]) {
        if (!state) return false;
        Params next={{float(area[0]),float(area[1]),float(area[0]+area[2]),float(area[1]+area[3])},mo_world::scene.lights,{0.f,float(mo_world::scene.tick%65536),mo_world::scene.enabled ? 1.f:0.f,0},deck,{}};
        if (next.lighting.count>0) {
            // One bit per light in each 32 x 16 grid cell. The boxes are
            // conservative, so no affected fragment can lose a light.
            int side=64;
            while (next.rect[2]>32*side || next.rect[3]>16*side) side*=2;
            next.pressure[3]=1.f/side;
            for (int i=0;i<int(next.lighting.count);++i) {
                auto e=next.lighting.lights[i];
                int left=std::max(0,int((e.x-e.radius)/side));
                int top=std::max(0,int((e.y-e.radius)/side));
                int right=std::min(31,int((e.x+e.radius)/side));
                int bottom=std::min(15,int((e.y+e.radius)/side));
                for (int y=top;y<=bottom;++y)
                    for (int x=left;x<=right;++x) next.tiles[y*32+x]|=uint8_t(1u<<i);
            }
        }
        // Both weather and the instance map may be replaced on a resize.
        // A recycled state address alone cannot identify the bound textures.
        if (initialized && boundGeneration==atlas.generation && !memcmp(&last,&next,sizeof(next))) return true;
        if (!SDL_SetGPURenderStateFragmentUniforms(state,0,&next,sizeof(next))) {
            initialized=false;
            split=false;
            return false;
        }
        bool pair=false;
        if (next.lighting.enabled==3.f && area[2]>0 && area[3]>0 && atlas.fieldState && atlas.roofState) {
            // The primary state always retains a complete single-pass frame.
            // Only the separate building state receives the layer selector.
            auto upper=next;
            upper.pressure[0]=-1.f;
            pair=SDL_SetGPURenderStateFragmentUniforms(atlas.fieldState,0,&next,sizeof(next)) &&
                 SDL_SetGPURenderStateFragmentUniforms(atlas.roofState,0,&upper,sizeof(upper));
        }
        if (split!=pair)
            fprintf(stderr,"mo-graphics: %s\n",pair ? "split field and buildings" : "single pass");
        split=pair;
        boundGeneration=atlas.generation;
        if (!initialized || memcmp(last.rect,next.rect,sizeof(next.rect)))
            fprintf(stderr,"mo-graphics: Metal field %dx%d at %d,%d\n",area[2],area[3],area[0],area[1]);
        if ((!initialized || last.lighting.enabled!=3.f) && next.lighting.enabled==3.f)
            fprintf(stderr,"mo-graphics: full shading, 8 halo samples, 3 shadow samples\n");
        last=next;
        initialized=true;
        return true;
    }
    bool render(SDL_Renderer *r,SDL_Texture *picture,const SDL_FRect *src,const SDL_FRect *dest) {
        if (raster.active && split && last.lighting.enabled==3.f && atlas.generation==boundGeneration &&
            raster.render(r,picture,src,dest,last.rect,[&](const SDL_FRect *region,const SDL_FRect *to) {
                return direct(r,picture,region,to);
            })) return true;
        return direct(r,picture,src,dest);
    }
    bool direct(SDL_Renderer *r,SDL_Texture *picture,const SDL_FRect *src,const SDL_FRect *dest) {
        // Finish both passes on the same region before the voxel and UI
        // layers. A sidebar-only region has no building pixels to resolve.
        auto draw=[&](SDL_GPURenderState *pass) {
            return SDL_SetGPURenderState(r,pass) && SDL_RenderTexture(r,picture,src,dest);
        };
        if (split && boundGeneration==atlas.generation) {
            if (draw(atlas.fieldState) && ((src && src->x>=last.rect[2]) || draw(atlas.roofState))) return true;
            split=false;
            fprintf(stderr,"mo-graphics: single pass after draw error (%s)\n",SDL_GetError());
        }
        return draw(state);
    }
};
}
#endif
