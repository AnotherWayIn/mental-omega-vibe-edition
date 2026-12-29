// SPDX-License-Identifier: GPL-3.0-or-later
// FAYARD moving detail, evaluated on the visible, healthy 212 x 164 deck.
R"metal(
// Complex 16th harmonic of the supplied FGYARD_A vanes, in frame order.
// The nominal loop stops at 3. Retain the indexed fourth drawing as well.
constant float2 dockVanes[]={
    float2(.914678,.404184),float2(-.504829,.863219),
    float2(-.908945,-.416915),float2(.487860,-.872922)
};
inline float2 dockDouble(float2 a) {
    return float2(a.x*a.x-a.y*a.y,2.*a.x*a.y);
}
inline float dockLine(float d,float w,float aa) {
    return 1.-smoothstep(max(0.,w-aa),w+aa,abs(d));
}
inline float3 dockFan(float3 paint,float2 point,uint stage,float2 px) {
    if (stage==0u || stage>4u) return paint;
    // The new casting already has a polished lip. Fit the mechanism to
    // the inside of that ellipse and leave the surrounding rim in place.
    float2 p=point-float2(86.7,24.35);
    if (abs(p.x)>23. || abs(p.y)>11.) return paint;
    float2 plane=p*float2(1.,2.12);
    float rr=dot(plane,plane);
    if (rr>529.) return paint;
    float r=sqrt(max(rr,.0001));
    float2 n=plane/r;
    float2 size=clamp(abs(px),float2(.10),float2(2.))*float2(1.,2.12);
    float aa=clamp(.53*length(n*size),.11,1.4);
    float edge=1.-smoothstep(21.6-aa,21.6+aa,r);
    float3 steel=float3(.91,.96,1.);
    float light=saturate(.52-.42*n.x-.19*n.y);
    float3 dark=float3(.046,.056,.077)+steel*.060*light;
    float3 rotor=dark;

    if (r>3.7 && r<21.35) {
        // A repeated angle doubling avoids per-pixel atan and trig while
        // the screen-space sampling width keeps the small blades stable.
        float2 tooth=dockDouble(dockDouble(dockDouble(dockDouble(n))));
        float2 axis=dockVanes[stage-1u];
        float align=dot(axis,tooth);
        float across=axis.x*tooth.y-axis.y*tooth.x;
        float band=clamp(8.*length(n.yx*size)/r,.11,1.85);
        float cover=smoothstep(-.34-band,-.34+band,align);
        float fold=saturate(.49-.36*across+.14*align);
        float polish=dockLine(across+.51,.24,min(.66,.49*band))*saturate(align*2.);
        float spec=dockLine(n.x+.66,.19,.12)*saturate(.42-.57*n.y);
        float3 blade=steel*(.17+.36*light+.27*fold+.17*polish+.14*spec);
        blade*=.66+.34*smoothstep(4.3,8.8,r);
        blade*=1.-.42*smoothstep(16.4,20.0,r);
        float fade=1.-smoothstep(.83,1.75,band);
        rotor=mix(dark,blade,mix(.56,cover,fade)*(1.-smoothstep(19.4-aa,20.1+aa,r)));
    }
    // Turned inner bearing face and the shadow under the rolled edge.
    rotor+=steel*(.095+.34*light)*dockLine(r-20.65,.40,aa);
    if (r<10.) {
        float2 hub=plane+float2(0.,2.1);
        float h=length(hub);
        float base=1.-smoothstep(5.15-aa,5.15+aa,r);
        float cap=1.-smoothstep(4.55-aa,4.55+aa,h);
        float glint=dockLine(hub.x+1.85,.84,aa);
        float3 shaft=steel*(.16+.21*glint-.015*hub.x);
        rotor=mix(rotor,shaft,base);
        float3 lid=steel*(.52-.042*hub.x-.029*hub.y);
        lid+=steel*.34*dockLine(h-3.74,.45,aa);
        lid=mix(lid,dark,1.-smoothstep(1.5-aa,1.5+aa,h));
        rotor=mix(rotor,lid,cap);
    }
    return mix(paint,saturate(rotor),edge);
}

// Six travelling bulbs per frame. Each record is the measured centre in
// FGYARD_B, total lit pixels, and count of the cool mint (254) samples.
// The other samples are green (245), including the tiny entering lights.
constant float4 dockBulbs[]={
    float4(5,16,4,2),float4(15,16,4,4),float4(24,15,4,2),float4(32.9,12.3,5,5),float4(40,9,4,4),float4(44.5,5,2,0),
    float4(11,16,4,3),float4(20.9,15.3,5,5),float4(29.9,13.3,5,5),float4(37.5,10.5,3,3),float4(43.5,6,2,2),float4(46.5,2.5,1,0),
    float4(7,16,4,2),float4(17,16,4,4),float4(26.9,14.3,5,3),float4(35,11.5,4,4),float4(41.5,8,2,2),float4(45.5,3.5,1,0),
    float4(3.83,16.17,3,1),float4(14,16,4,2),float4(23,15,4,4),float4(32,13,4,4),float4(39.5,9,2,2),float4(44.5,5,2,2),
    float4(10,16,4,3),float4(19.75,15.5,4,3),float4(29,14,4,4),float4(36.5,10.5,3,2),float4(42.5,7,2,2),float4(46.5,2.5,1,1),
    float4(6,16,4,3),float4(16,16,4,4),float4(25.5,14.5,3,3),float4(34,12,4,4),float4(40.5,8,2,2),float4(45.5,4,2,2),
    float4(2.5,16.5,1,1),float4(12,16,4,2),float4(22,15,4,4),float4(31,13,4,4),float4(38.5,10,2,2),float4(43.5,6,2,0),
    float4(8.83,16.17,3,2),float4(18.5,16,2,2),float4(28,14,4,2),float4(35.83,10.83,3,3),float4(42.5,7,2,2),float4(46.5,2.5,1,1)
};
inline float3 dockLights(float3 paint,float2 point,uint stage,float2 px) {
    if (stage>8u || point.x<133. || point.x>189. ||
        point.y<77. || point.y>101.) return paint;
    // De-energize only the four cyan lenses in the existing steel soffit.
    // One sits just past the right end of the old animation rectangle.
    float2 socket=point.x<153. ? float2(147.3,97.5) :
                  point.x<165. ? float2(159.2,92.4) :
                  point.x<179. ? float2(172.5,86.2) : float2(185.5,80.7);
    float2 delta=point-socket;
    if (dot(delta,delta)<10.) {
        float cyan=smoothstep(.025,.095,min(paint.g,paint.b)-paint.r);
        float3 unlit=float3(.052,.064,.081)+paint.r*.52;
        paint=mix(paint,unlit,cyan);
    }
    if (!stage) return paint;
    float2 loc=point-float2(133.,80.);
    if (loc.x>49.7 || loc.y<-.7 || loc.y>19.7) return paint;
    uint first=(stage-1u)*6u;
    for (uint i=0u;i<6u;++i) {
        float4 bulb=dockBulbs[first+i];
        float2 q=loc-bulb.xy;
        float dist=dot(q,q);
        if (dist>9.) continue;
        float aa=clamp(.51*max(abs(px.x),abs(px.y)),.10,.89);
        float radius=.555*sqrt(bulb.z);
        float3 lit=mix(float3(.08,.94,.14),float3(.24,.98,.75),bulb.w/bulb.z);
        float glass=1.-smoothstep(radius-aa,radius+aa,sqrt(dist));
        float shine=1.-smoothstep(.10,.68+aa,length(q+float2(.20,.31)));
        paint+=lit*(.22*radius)*(1.-smoothstep(0.,8.9,dist))*(1.-saturate(paint));
        paint=mix(paint,mix(lit,float3(.90,1.,.93),.78*shine),glass);
    }
    return paint;
}
)metal"
