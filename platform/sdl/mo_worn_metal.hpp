// SPDX-License-Identifier: GPL-3.0-or-later
// Included within the one Metal program. Share the original physical
// dimensions with the live draw validator and CPU overlap test.
R"metal(
constant uchar4 hitGeometry[]={
)metal"
#define MO_WORN_BODY(...)
#define MO_WORN_FRAME(w,h,x,y) "uchar4(" #w "," #h "," #x "," #y "),\n"
#include "mo_worn_shapes.inc"
#undef MO_WORN_BODY
#undef MO_WORN_FRAME
R"metal(
};
inline uint sweptCrown(uint cell) {
    switch(cell) {
)metal"
#define MO_SWEEP(n,h) "case " #n "u: return " #h "u;\n"
#include "mo_worn_sweep.inc"
#undef MO_SWEEP
R"metal(
        default:return 0u;
    }
}
inline bool wornActor(uint4 info) {
    return info.y==144u && info.x>=38u && info.x<=138u && info.x!=113u &&
           (info.w&129u)==129u && (info.z&7u)>=2u && (info.z&7u)<=4u;
}
inline uint4 hitLayout(uint cell, uint step) {
    switch(cell) {
)metal"
#define MO_WORN_FRAME(...)
#define MO_WORN_BODY(id,name,clip,b,e,x,y,w,h,base,start,file) "case " #id "u: if (step<" #e "u-" #b "u) return uint4(" #w "," #h "," #base "u+step," #start "); break;\n"
#include "mo_worn_shapes.inc"
#undef MO_WORN_BODY
#undef MO_WORN_FRAME
R"metal(
        default:break;
    }
    return uint4(0u);
}
// R is the moving silhouette, G the frequency of palette changes in a
// full cycle. A true moving edge always belongs to the live pose. Relight
// from its own high-resolution bank, preserving colour and depth already
// tested by the game. This never projects moving metal onto bare ground.
__attribute__((noinline)) float3 movingInlay(texture2d<float> frames,sampler smp,
                       uint2 lower,uint zoom,float2 pos,float2 size,float3 live) {
    float2 span=float2(4096.,12288.);
    float2 extent=size*float(zoom);
    float2 base=float2(lower);
    if (any(base+extent>span)) return live;
    float2 one=clamp(pos*float(zoom),.5,extent-.5);
    float2 axis=clamp((floor(pos)+.5)*float(zoom),.5,extent-.5);
    float4 ink=frames.sample(smp,(base+one)/span,level(0));
    float4 from=frames.sample(smp,(base+axis)/span,level(0));
    if (ink.a<=.005 || from.a<=.005) return live;
    float3 paint=ink.rgb/ink.a;
    float3 ref=from.rgb/from.a;
    float match=1.-smoothstep(.07,.32,length(live-ref));
    float gain=clamp((luma(live)+.1)/(luma(ref)+.1),.4,1.2);
    float3 colour=mix(live+(paint-ref)*gain,paint,.94*match);
    // A little cool reflected light follows the moving metal, including
    // shadowed pivots inside the original opaque outline.
    float a=smoothstep(.01,.45,luma(colour));
    colour+=float3(.031,.046,.069)*(1.-a);
    return mix(live,saturate(colour),ink.a*.98);
}

// Relight metal whose silhouette really turns in the indexed animation.
// Sample inside this pose's two opposite bevels, never from a neighbouring
// allocation. Only the moving plate's colour is changed. The live owner
// and its test against the terrain stay exactly the same.
__attribute__((noinline)) float3 wornHinge(texture2d<float> frames,sampler smp,
        uint2 lower,uint zoom,float2 pos,float2 size,float3 live,float3 inlay,
        float3 plate,float alpha,float3 motion,uint cell,float2 p) {
    float2 span=float2(4096.,12288.);
    float2 base=float2(lower);
    float z=float(zoom);
    float2 extent=size*z;
    if (any(base+extent>span)) return live;
    // Exact sixteenths match the bank's fixed subpixel grid at 1.6x.
    // Decimal offsets can tip texture interpolation one unit on a row
    // change, even if the stored images are identical.
    constexpr float2 offset=float2(.4375,.6875);
    float4 up=frames.sample(smp,(base+clamp((pos-offset)*z,.5,extent-.5))/span,level(0));
    float4 down=frames.sample(smp,(base+clamp((pos+offset)*z,.5,extent-.5))/span,level(0));
    float bevel=clamp(down.a-up.a+1.45*(luma(down.rgb)-luma(up.rgb)),-1.,1.);
    float shade=luma(live);
    float hi=max(live.r,max(live.g,live.b));
    float lo=min(live.r,min(live.g,live.b));
    float chroma=(hi-lo)/(.08+hi);
    float3 edge=float3(.785,.91,1.);
    float3 bounce=float3(.039,.052,.068);
    if (cell==93u || cell==94u) {
        // Brass hinges, blue or red coils and the black iron spars all
        // rotate together. Separate the colour of the metal from its edge.
        float brass=smoothstep(.03,.26,live.r-live.b)*(1.-smoothstep(.13,.38,live.r-live.g));
        edge=mix(float3(1.,.96,.91),float3(1.,.82,.52),brass);
        bounce=mix(float3(.051,.045,.054),float3(.107,.066,.018),brass);
    }
    float soft=1.-smoothstep(.26,.72,shade);
    float3 relief=live*(1.01+.14*bevel)+bounce*soft*(1.-.63*chroma);
    relief+=edge*(.12*max(bevel,0.)+.10*smoothstep(.58,.92,shade));
    // A constantly covered axle retains its detailed enamel between
    // flickers. A swinging arm can borrow a highlight only if the
    // same material occupies this point and the underlying ink agrees.
    float3 l=live/(hi+.13);
    float3 d=plate/(max(plate.r,max(plate.g,plate.b))+.13);
    float match=(1.-smoothstep(.16,.54,length(l-d)))*
                (1.-smoothstep(.15,.39,abs(shade-luma(plate))));
    float stable=smoothstep(.35,1.,motion.b);
    float donor=match*smoothstep(.35,.98,alpha)*stable;
    float glint=clamp(.18+luma(plate),.22,1.);
    relief=mix(relief,plate+edge*(.067*bevel*glint),.44*donor);
    float pulse=smoothstep(.48,.91,hi);
    float flicker=min(.47,motion.g*1.36);
    float moving=max(motion.r,flicker*(1.-.36*donor));
    if (motion.g>0.) moving=max(moving,.88*pulse);
    // The centre of the orb stays put while the arms and mast rise.
    // Keep real flashes and occlusions in front of the polished glass.
    if (cell==69u) {
        float2 lens=(p-float2(39.9,18.95))/float2(11.75,11.55);
        float glass=(1.-smoothstep(.53,1.12,dot(lens,lens)))*smoothstep(.65,.96,alpha);
        moving*=1.-glass*.89*(1.-pulse);
    }
    return mix(inlay,saturate(relief),moving);
}
)metal"
