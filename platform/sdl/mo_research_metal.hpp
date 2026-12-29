// SPDX-License-Identifier: GPL-3.0-or-later
R"metal(
constant uchar4 researchCrops[]={
)metal"
#define MO_RESEARCH(n,w,h,cx,cy) "uchar4(" #w "," #h "," #cx "," #cy "),\n"
#include "mo_research_marks.inc"
#undef MO_RESEARCH
R"metal(
};
// The original pulse controls motion. Restrict highlights to its occupied
// scan lines. The native frame is neither scrolled nor resampled here.
__attribute__((noinline)) float3 researchPaint(uint2 extent,uint4 info,uint2 origin,float2 point,
        float2 footprint,float3 live,float3 native,float3 paint,float alpha) {
    uint slot=extent.y>>11;
    if (slot<16u || slot>26u || any(info!=uint4(255,144,4,2))) return live;
    uint key=((slot-16u)<<5)|(extent.x>>11);
    if (key>=342u) return live;
    uint4 crop=uint4(researchCrops[key%114u]);
    if (any(crop.xy!=(extent&2047u)) || any(origin+2u*crop.xy>uint2(4096u,12288u)) ||
        any(point<0.) || any(point>=float2(crop.xy)) || (uint(point.y)&1u) ||
        alpha<=.005 || all(native==0.))return live;
    // Use the measured emitter, not the centre of the moving bounding box.
    // A fine highlight in each line falls away towards the transparent gap.
    float2 p=point-float2(crop.zw)+float2(1.5,1.);
    float rr=dot(p,p);
    float core=1.-smoothstep(160.,1750.,rr);
    float rim=1.-smoothstep(80.,480.,abs(rr-760.));
    float line=1.-smoothstep(.06,.5,abs(fract(point.y)-.5));
    float resolved=1.-smoothstep(.44,1.1,footprint.y);
    float glow=smoothstep(.22,.94,luma(paint));
    float gain=(.021+.060*core+.064*rim)*(.35+.65*glow);
    gain+=resolved*(line-.52)*.115;
    // Modulate all three channels together on the already blended pixel.
    // No new alpha, texture access, hue shift or channel clipping.
    float peak=max(live.r,max(live.g,live.b));
    return live*(1.+.68*gain*alpha*(1.-smoothstep(.78,1.,peak)));
}
)metal"
