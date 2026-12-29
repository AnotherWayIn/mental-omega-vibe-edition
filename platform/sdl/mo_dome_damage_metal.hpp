// SPDX-License-Identifier: GPL-3.0-or-later
// After domePoses. All coordinates are native source pixels, before zoom.
R"metal(
constant ushort wornDomeHeight[]={
    140,142,144,146,148,150,151,154,157,165,168,169,169,170,171,170,169,169,
    168,167,167,167,166,167,167,168,136
};
inline bool wornDomeActor(uint4 info) {
    return info.x==149u && info.y==144u && info.w==2u &&
           !(info.z&1u) && info.z>=2u && info.z<=54u;
}
inline bool wornDomeSize(uint phase,float2 size) {
    return phase>0u && phase<=27u && size.x==125. && size.y==float(wornDomeHeight[phase-1u]);
}
inline ushort4 wornDomeSlide(uint phase) {
    return domePoses[phase==27u ? 0u : min(phase-1u,18u)];
}

// The folded actuator loses metal at the left side of the column.
// After separation the damaged side is the right jaw of the cage.
// Work on the packed premultiplied brass, leaving the energy, house
// paint, silhouette and the live phase from the simulation untouched.
inline float4 wornDomeMetal(float4 ink,float2 point,uint phase) {
    if (ink.a<=.004 || !phase || phase>27u) return ink;
    float3 c=ink.rgb/ink.a;
    if (c.b>c.r+.012 || c.r-max(c.g,c.b)>.39*c.r || min(c.r,min(c.g,c.b))>.78) return ink;
    float open=smoothstep(5.,10.,float(phase==27u ? 0u : phase));
    float2 pos=point-float2(0.,float(wornDomeHeight[phase-1u])-78.);
    float2 scar=(pos-mix(float2(57.,-41.),float2(90.,-29.),open)) / float2(15.,28.);
    float2 joint=(pos-float2(44.,-7.))/float2(9.,10.);
    float bruise=1.-smoothstep(.09,1.46,min(dot(scar,scar),dot(joint,joint)));
    float3 alloy=mix(c,c*float3(.56,.50,.45)+float3(.021,.014,.011),.20+.77*bruise);
    return float4(alloy*ink.a,ink.a);
}

// Both buildings share the same socket. With no superweapon clip the
// stock housing has a low, closed dome. Use the *existing* 3D six-rib
// cap in cell 101 only inside its own collar. Never borrow the plinth,
// front supports or team band below. The live hinge instead uses the
// cage's projection at y=-5 with exactly the same phase and scale.
inline float4 domeSocket(texture2d<float> structures,sampler smp,float4 ink,
                         float2 point,float2 px,uint cell,uint phase,bool damaged) {
    if (point.y>=30.5 || (cell!=87u && cell!=101u) || structures.get_width()!=3840u) return ink;
    if (!phase) {
        if ((!damaged && cell==101u) || point.x<42. || point.x>88.) return ink;
        float2 offset=point-float2(65.25,17.65);
        float2 shell=offset/float2(22.45,offset.y<0. ? 16.72 : 12.35);
        float gate=1.-smoothstep(.96,1.12,dot(shell,shell));
        if (gate<=0.) return ink;
        float4 cap=inlay(structures,smp,101u,point/float2(125.,103.),min(px,1.)/float2(125.,103.));
        if (damaged) {
            float2 scar=(offset-float2(8.,1.))/float2(9.,13.);
            float weather=1.-smoothstep(.10,1.48,dot(scar,scar));
            cap.rgb*=float3(.91,.88,.84)-weather*float3(.46,.49,.47);
        }
        return mix(ink,cap,gate);
    }
    if (!damaged || phase>27u || point.y>=25.) return ink;
    ushort4 slide=wornDomeSlide(phase);
    float h=float(wornDomeHeight[phase-1u]);
    float2 dim=float2(slide.z,h-78.+float(slide.w));
    float2 actor=point+float2(0.,h-103.);
    float2 pos=actor-float2(slide.y,0.);
    if (pos.x<0. || pos.x>=dim.x) return ink;
    float4 hinge=inlay(structures,smp,uint(slide.x),pos/dim,min(px,1.)/dim);
    return over(wornDomeMetal(hinge,actor,phase),ink);
}
)metal"
