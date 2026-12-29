// SPDX-License-Identifier: GPL-3.0-or-later
R"metal(
// Same schedule as the CPU and the offline optical assemblies. Crops
// are absolute texels. Do not derive the heading from time or camera.
constant ushort4 turntableFrames[]={
)metal"
#define MO_TURN(i,clip,c,f,u,v,w,h,z,x,y,a,b) "ushort4(" #x "," #y "," #a "," #b "),\n"
#include "mo_turntable.inc"
#undef MO_TURN
R"metal(
};
constant uchar4 turntableSizes[]={
)metal"
#define MO_TURN(i,clip,c,f,u,v,w,h,z,x,y,a,b) "uchar4(" #w "," #h "," #z "," #c "),\n"
#include "mo_turntable.inc"
#undef MO_TURN
R"metal(
};
__attribute__((noinline)) float3 turntablePaint(texture2d<float> sheet,texture2d<float> map,
        sampler smp,float2 pix,float2 world,float2 footprint,uint key,float3 live) {
    if (key<2048u || key>=4096u || sheet.get_width()!=1536u || sheet.get_height()!=2560u ||
        (unpack16(bytesAt(map,uint2(pix))).y&4095u)!=key) return live;
    uint2 addr=uint2(4u*(key%128u),map.get_height()-32u+key/128u);
    uint4 info=bytesAt(map,addr+uint2(2u,0u));
    if (info.y!=144u || info.x!=248u || info.w>=222u) return live;
    uint4 shape=uint4(turntableSizes[info.w]);
    uint2 ext=unpack16(bytesAt(map,addr+uint2(1u,0u)));
    if (any((ext&2047u)!=shape.xy) || (info.z&7u)!=shape.z) return live;
    int2 origin=int2(unpack16(bytesAt(map,addr)));
    origin=select(origin,origin-65536,origin>=32768);
    float2 point=world-float2(origin);
    float2 native=float2(shape.xy);
    if (any(point<0.) || any(point>=native)) return live;
    float4 area=float4(turntableFrames[info.w]);
    float2 radius=min(footprint/native,.28)*area.zw;
    float2 pad=.5+.37*radius;
    float2 uv=area.xy+clamp(point/native*area.zw,pad,area.zw-pad);
    float2 dim=float2(1536.,2560.);
    float4 layer=miniature(sheet,smp,uv/dim,radius/dim);
    if (layer.a<.006) return live;
    // The gap generator has amber rails, not team paint. The other
    // projections carry enamel from the exact house that owns this draw.
    float3 team=shape.w==37u ? float3(0.) : float3(ext.x>>11,ext.y>>11,info.z>>3)/31.;
    float3 surface=equipmentSteel(layer.rgb/layer.a,team,false);
    // Blend into the live shape at the muzzle tips. Keep sight lines,
    // shroud and any higher priority foreground attachment untouched.
    return mix(live,saturate(surface),layer.a);
}
)metal"
