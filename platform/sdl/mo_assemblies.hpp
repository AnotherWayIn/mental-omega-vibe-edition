// SPDX-License-Identifier: GPL-3.0-or-later
// The source actor's own coverage and z-order are already established.
// Only shade inside it. Every edge tile contains its true neighbouring
// subpixel so crossing an interior boundary needs no conditional taps.
R"metal(
inline float4 assemblyTile(texture2d<float> sheet,sampler smp,uint first,uint across,
                           float2 pos,float2 pixel) {
    if (any(pos<0.)) return 0.;
    float2 span=first>=955u ? float2(26.,21.) : float2(34.,32.);
    uint2 index=uint2(pos/span);
    uint4 address=bytesAt(sheet,uint2(first+across*index.y+index.x,1278u));
    if (address.w==0u) return 0.;
    uint2 corner=uint2(address.x+((address.y&15u)<<8),(address.y>>4)+(address.z<<4));
    float2 at=float2(corner)+2.*(pos-span*float2(index));
    if (any(corner<2u) || any(at>=3839.)) return 0.;
    // .36 * 2 * .6875 + the half-texel interpolation support is
    // .995 texel. Even the smallest window stays inside the bleed.
    return miniature(sheet,smp,at/3840.,2.*min(pixel,.6875)/3840.);
}
inline float3 assemblyCoat(float4 ink,float3 team,float3 live) {
    float3 c=ink.rgb/max(.005,ink.a);
    float red=c.r-max(c.g,c.b);
    float enamel=smoothstep(.064,.193,red)*smoothstep(.57,.875,red/max(.016,c.r-c.b));
    if(any(team>0.)) c=mix(c,team*(1.08*c.r)+min(c.g,c.b)*.62,enamel);
    return mix(live,c,.979*smoothstep(.044,.97,ink.a));
}
inline float3 assemblyPaint(texture2d<float> sheet,sampler smp,uint flags,float2 pos,
                            float2 size,float2 pixel,float3 live,float3 team) {
    if (flags<8u || (flags&1u) || any(bytesAt(sheet,uint2(0u,1278u))!=uint4(161u,37u,2u,255u)))
        return live;
    uint k=(flags-8u)>>1;
    if(k>=54u || any(size>float2(68.,96.)) || any(pos>=size)) return live;
    float4 layer=assemblyTile(sheet,smp,1u+6u*k,2u,pos,pixel);
    return assemblyCoat(layer,team,live);
}
)metal"
