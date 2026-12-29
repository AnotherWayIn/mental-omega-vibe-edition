// SPDX-License-Identifier: GPL-3.0-or-later
R"metal(
// The source body includes a thin strip of pavement beyond its sill.
// Preserve only these direct original building fragments. No change to
// projected ground, footprint ownership or the separate runway draw.
inline float4 hangarBacking(float4 ink,float2 pos,bool hurt) {
    if (ink.w>=.999 || pos.x<21. || pos.x>=171.) return ink;
    float depth=pos.y+(hurt?3.:0.)+.455*pos.x-105.;
    if (depth<0. || depth>9.75) return ink;
    float stud=abs(fract((pos.x-23.)/12.+.5)-.5)*12.;
    float rail=1.-smoothstep(.18,.69,abs(depth-1.84));
    float light=.119+.027*smoothstep(1.,6.,depth)+.147*rail;
    light*=.64+.36*smoothstep(.065,.51,stud);
    float3 plate=float3(light,light+.006,light+.014)*(hurt?.83:1.);
    return ink+float4(plate,1.)*(1.-ink.a);
}
inline float3 signalLens(float3 paint,float2 d,float2 footprint,float3 white) {
    if (any(abs(d)>6.)) return paint;
    float area=max(.36,.38*(footprint.x+footprint.y));
    float q=dot(d,d);
    float core=1.-smoothstep(1.25-area,1.52+area,sqrt(q));
    float glow=exp2(-.157*q);
    return mix(paint,white,core)+glow*float3(.26,.27,.34);
}
inline float3 approachGlow(float3 paint,float2 q,float2 size,float2 footprint,uint phase,uint bits) {
    bool tech=all(size==float2(210.,104.));
    if (!phase || phase>6u || !bits || bits>(tech?1u:3u) ||
        (!tech && any(size!=float2(209.,109.)))) return paint;
    constexpr float2 front[]={
        float2(.268055,.913001),float2(.408240,.788582),float2(.549808,.654733),
        float2(.691183,.523539),float2(.831678,.389068),float2(.972550,.239564)};
    constexpr float2 rear[]={
        float2(.029254,.653820),float2(.172173,.522918),float2(.314825,.394898),
        float2(.457924,.260207),float2(.600715,.130447),float2(.743786,.012866)};
    if (bits&1u) paint=signalLens(paint,(q-front[phase-1u])*size,footprint,float3(1.,.994,.959));
    if (bits&2u) paint=signalLens(paint,(q-rear[phase-1u])*size,footprint,float3(.81,.83,1.));
    return paint;
}
inline float3 approachMast(float3 paint,float2 pos,float2 footprint,uint lamps,bool damaged) {
    if (lamps>3u || pos.y>14. || pos.x>16.) return paint;
    if (lamps&1u) {
        float2 tip=damaged ? float2(5.45,2.08):float2(4.64,1.64);
        paint=signalLens(paint,(pos-tip)*1.68,footprint,float3(1.));
    }
    if (lamps&2u) {
        float2 tip=damaged ? float2(9.7,6.64):float2(9.75,7.37);
        paint=signalLens(paint,(pos-tip)*1.74,footprint,float3(1.));
    }
    return paint;
}
// The small beacon on the door pillar and the brass catch below it
// glint at different points in the same eight-position radar rotation.
inline float3 apronGlint(float3 paint,float2 p,uint phase,uint lamps) {
    if (!phase || phase>8u || !lamps || lamps>3u || p.x<59. || p.x>75. ||
        p.y<57. || p.y>79.) return paint;
    constexpr float brass[]={.58,.59,.57,.53,.50,.61,.82,.73};
    constexpr float beacon[]={.94,.89,.54,.28,.17,.43,.77,1.};
    if (lamps&1u) {
        float2 d=(p-float2(65.3,62.5))/float2(1.16,.93);
        float v=dot(d,d);
        paint+=beacon[phase-1u]*float3(.77,.216,.057)*(exp2(-v)+.31*exp2(-.24*v));
    }
    if (lamps&2u) {
        float2 d=(p-float2(68.,72.6))/float2(.94,1.38);
        paint+=brass[phase-1u]*float3(.57,.48,.305)*exp2(-dot(d,d));
    }
    return paint;
}
)metal"
