// SPDX-License-Identifier: GPL-3.0-or-later
// The eight cropped Allied dish poses share exactly the healthy silhouette.
// Keep the panel roll, clipped rim, feed and white signal at their live phase.
R"metal(
constant ushort2 damagedDishSize[]={
    ushort2(53,60),ushort2(58,61),ushort2(59,61),ushort2(56,61),
    ushort2(50,59),ushort2(52,58),ushort2(52,58),ushort2(50,59)
};
inline float3 damagedDishPaint(texture2d<float> sheet,texture2d<float> damage,sampler smp,
        uint flags,float2 pos,float2 size,float2 px,float zoom,float3 live,float3 team,float3 ref) {
    if (flags<116u || flags>130u || (flags&1u) || zoom!=3. ||
        any(pos<0.) || any(pos>=size)) return live;
    uint phase=(flags-116u)>>1;
    if (any(float2(damagedDishSize[phase])!=size) ||
        sheet.get_width()!=3840u || sheet.get_height()!=3840u ||
        any(bytesAt(sheet,uint2(0,1278))!=uint4(161u,37u,2u,255u)) ||
        damageKey(damage,29u,float2(112.,115.))!=1u) return live;
    float4 layer=assemblyTile(sheet,smp,1u+6u*(46u+phase),2u,pos,px);
    float3 steel=assemblyCoat(layer,team,live);
    // The damaged palette is effectively unchanged on the reflector.
    // The lower grille (last 17 native rows) is about two levels darker.
    float base=smoothstep(size.y-19.,size.y-12.,pos.y);
    float shade=base*(1.-smoothstep(.4,.82,luma(ref)))*smoothstep(.044,.97,layer.a);
    return steel*(1.-float3(.025,.029,.026)*shade);
}
)metal"
