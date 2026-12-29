// SPDX-License-Identifier: GPL-3.0-or-later
// Only called on a registered, damaged static plate. No phase persists
// between draws. Power loss or a stopped loop holds the last observed pose.
R"metal(
inline bool furnaceDrive(uint cell,float2 size,uint motion) {
    return motion>0u && motion<=32u &&
           ((cell==109u && all(size==float2(181.,114.))) ||
            (cell==112u && all(size==float2(135.,85.))));
}
inline float2 furnaceUV(uint cell,float2 q,float2 size,uint n) {
    // The scanner rocks on its lower pin. The crown's front enamel
    // travels two original pixels to the left during each half-stroke.
    if (cell!=109u) return q;
    float2 p=q*size;
    float2 v=(p-float2(84.7,12.1))/float2(16.3,12.4);
    float r=dot(v,v);
    if (r>=1.) return q;
    float shift=(1.-cos(.392699082*float(n&15u)))*.5;
    float lever=(1.-smoothstep(.14,1.,r))*(1.-smoothstep(15.,22.,p.y));
    return q+float2(1.95,1.42)*(shift*lever)/size;
}
inline float3 furnaceLight(float3 paint,float3 source,uint cell,float2 p,uint n) {
    if (cell==109u) {
        // One clip drives two independent islands. The steel louvres
        // brighten on their outward stroke. The small pump cycles four
        // times per stroke, always inside its original collar.
        float2 v=(p-float2(84.7,12.1))/float2(16.5,12.);
        if (dot(v,v)<1.) {
            float tilt=.5-.5*cos(.392699082*float(n&15u));
            float face=1.-smoothstep(.32,1.,dot(v,v));
            float slit=1.-smoothstep(.8,2.8,abs(p.x+.86*p.y-93.8+3.1*tilt));
            float metal=smoothstep(.08,.42,luma(source));
            float flash=face*metal*tilt*(.105+.20*slit);
            return paint+(1.-saturate(paint))*float3(.70,.87,.99)*flash;
        }
        float2 cap=(p-float2(161.6,43.9))/float2(8.6,4.5);
        float r=dot(cap,cap);
        if (r>=1.) return paint;
        float t=float(n&3u)*1.570796327;
        float angle=dot(cap,float2(cos(t),sin(t)));
        float gleam=(1.-smoothstep(.32,1.,r))*smoothstep(.02,.62,angle);
        return paint+(1.-saturate(paint))*float3(.148,.165,.185)*gleam;
    }
    // The furnace has a fixed upper throat and three drive sectors.
    // In the damaged source the third angular harmonic turns clockwise
    // through one revolution per 32 stages. The broken lip stays still.
    float2 ring=(p-float2(41.6,16.7))/float2(22.2,10.6);
    float r=dot(ring,ring);
    if (r>=1.36 || r<=.29 || p.y<=9.) return paint;
    float2 a=ring*rsqrt(r);
    float2 lobes=float2(a.x*(4.*a.x*a.x-3.),a.y*(3.-4.*a.y*a.y));
    float phase=.589048623*float(n)-1.93;
    float sector=dot(lobes,float2(cos(phase),sin(phase)));
    float mask=smoothstep(.29,.53,r)*(1.-smoothstep(1.04,1.36,r))*
               smoothstep(9.,11.7,p.y)*smoothstep(.018,.14,luma(source));
    float fin=smoothstep(.27,.6,sector);
    float edge=1.-smoothstep(.07,.28,abs(sector-.59));
    float facing=smoothstep(-.96,.91,-a.x+.33*a.y);
    float3 gleam=fin*float3(.087,.092,.11)+edge*float3(.27,.268,.246);
    return paint*(1.-mask*.18*(1.-fin))+
           (1.-saturate(paint))*gleam*(.47+.53*facing)*mask;
}
)metal"
