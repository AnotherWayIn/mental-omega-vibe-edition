// SPDX-License-Identifier: GPL-3.0-or-later
// The 3x depot machine keeps its own pose, mask and foreground depth.
// Steel planes and rails are evaluated only on the surviving live draw.
R"metal(
inline bool depotCraneValid(uint mode,float2 size,float zoom) {
    constexpr int widths[]={88,87,87,87,88,89,90,90,90,89};
    uint stage=(mode-232u)%10u;
    return mode>=232u && mode<252u && zoom==3. && size.x==float(widths[stage]) &&
        size.y==(stage<6u ? 60. : 59.);
}
// Pigment centroids at each of the ten physical falls. Damage changes
// the operator's cabin, not the length or period of the hanging load.
constant float2 droneWeight[]={
    float2(85.73,49.41),float2(84.59,49.59),float2(84.50,49.50),float2(84.36,49.50),
    float2(84.77,49.50),float2(86.28,49.41),float2(87.07,49.33),float2(87.41,49.18),
    float2(87.25,49.29),float2(86.64,49.31)
};
inline float3 depotCrane(float3 live,float3 ref,float3 team,uint mode,float2 p,float2 px) {
    if (mode<232u || mode>=252u) return live;
    float aa=clamp(px.x*.65,.23,.84);
    float2 weight=droneWeight[(mode-232u)%10u];
    bool hit=mode>=242u;
    float lum=saturate(luma(live));
    float3 steel=float3(.37,.425,.497),edge=float3(.79,.85,.915);
    float3 pigment=any(team>0.) ? team : max(live,.08);
    // Exclude warm rust and the black antialiased outline from the two
    // remapped parts. The reference palette has a pure red paint ramp.
    float excess=ref.r-max(ref.g,ref.b);
    float dyed=smoothstep(.038,.105,excess)*smoothstep(.40,.76,excess/max(.045,ref.r));
    if (p.y>30. && p.x>78.) {
        float2 a=(p-weight)/float2(2.8,2.55);
        float d=dot(a,a);
        if (d<1.62) {
            float spec=saturate(.33-.42*a.x-.51*a.y+.47*sqrt(saturate(1.-d)));
            float3 c=clamp(pigment*(.46+.75*spec)+.38*edge*smoothstep(.85,.99,spec),0.,1.);
            return mix(live,c,.92*dyed);
        }
        // Preserve the individual cable, collar and hooked tip.
        float cable=mix(85.6,weight.x,saturate((p.y-30.)/17.));
        float spec=1.-smoothstep(.05,.45+.7*aa,abs(p.x-cable+.26));
        float3 cord=p.y<49. ? steel*(.32+spec*.81) : steel*(.24+lum+.37*spec);
        return mix(live,cord,.69);
    }
    if (p.x<32.5 && p.y>5.3) {
        // The motor pivots over a cast circular race. A lit chamfer ties
        // the lower edge to the support on the separately painted base.
        float x=(p.x-22.3)/6.6;
        float shine=saturate(.69-.41*x-.18*x*x-.018*(p.y-11.));
        float3 housing=pigment*(.36+shine*.78)+.17*edge*(1.-smoothstep(.08,.32,abs(x+.55)));
        float flange=abs(p.y-21.5-.72*(1.-x*x));
        float3 race=steel*(.39+.37*shine)+edge*(.43-.43*smoothstep(.02,.60+aa,flange));
        float3 hub=mix(housing,race,.48*smoothstep(20.1,22.7,p.y));
        float slope=p.y+.35*abs(p.x-8.);
        float cap=1.-smoothstep(8.3,9.4,slope);
        float slat=1.-smoothstep(.05,.25+.60*aa,abs(fract(slope/3.)-.5)*3.);
        float3 back=steel*(.28+.39*lum+.68*cap+.27*slat);
        if (hit && p.x<17. && p.y>11.) back*=float3(.74,.66,.58);
        return saturate(mix(live,mix(back,hub,dyed),.83));
    }
    // A tapered lattice truss with paired tension rods. Native openings
    // remain open; a single sub-pixel contact never spreads across them.
    float u=saturate((p.x-29.)/56.);
    float upper=mix(12.2,26.7,u),lower=mix(20.15,29.45,u);
    float rail=min(abs(p.y-upper),abs(p.y-lower));
    float wire=abs(p.y-(1.19+.42*abs(p.x-24.)));
    float tie=abs((p.y-upper)/max(2.,lower-upper)-abs(fract((p.x-28.)/11.5)*2.-1.));
    float bands=1.-smoothstep(.28,1.+aa,rail);
    float brace=1.-smoothstep(.16,.94+aa,tie*(lower-upper));
    float highlight=1.-smoothstep(.08,.45+.60*aa,min(abs(rail-.43),wire));
    float3 girder=steel*(.27+.31*brace+.29*bands+.27*lum)+edge*(.38*highlight);
    if (p.y<upper-1.) girder=steel*(.37+.45*highlight+.21*lum);
    if (hit) {
        float2 dent=(p-float2(43.,16.))/float2(11.,5.);
        girder*=mix(float3(.59,.52,.48),float3(1.),smoothstep(.1,1.2,dot(dent,dent)));
    }
    return saturate(mix(live,girder,.81));
}
inline float3 depotBearing(float3 paint,float2 p,float2 px) {
    if (p.x<30. || p.x>=45. || p.y<3. || p.y>=13.) return paint;
    float x=(p.x-37.1)/7.1;
    float taper=1.-smoothstep(.84,1.0,abs(x));
    float z=p.y-1.28*(1.-x*x);
    float ridge=min(abs(z-5.35),abs(z-8.85));
    float spec=1.-smoothstep(.15,.53+min(.67,px.y),ridge);
    float light=saturate(.82-.47*x-.28*x*x);
    float3 ring=float3(.29,.34,.405)*(.46+.68*light)+float3(.34,.36,.39)*spec;
    float rim=taper*(1.-smoothstep(9.4,11.1,z))*smoothstep(2.6,3.5,z);
    return mix(paint,ring,.84*rim);
}
)metal"
