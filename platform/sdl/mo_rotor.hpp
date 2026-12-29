// SPDX-License-Identifier: GPL-3.0-or-later
// Include between the Metal source literals, before fixedPart().
R"metal(
// The paired vanes turn through 180 degrees before their poses repeat.
// Angles are in the horizontal plane, before foreshortening.
constant float2 rotorAxes[]={
    float2(-.7071068, .7071068),float2(-.8191520, .5735764),float2(-.9063078, .4226183),
    float2(-.9659258, .2588190),float2(-.9961947, .0871557),float2(-.9961947,-.0871557),
    float2(-.9659258,-.2588190),float2(-.9063078,-.4226183),float2(-.8191520,-.5735764),
    float2(-.7071068,-.7071068),float2(-.5735764,-.8191520),float2(-.4226183,-.9063078),
    float2(-.2588190,-.9659258),float2(-.0871557,-.9961947),float2( .0871557,-.9961947),
    float2( .2588190,-.9659258),float2( .4226183,-.9063078),float2( .5735764,-.8191520)
};
// Centre and visible radii of the original teal inserts, in cropped
// FGCLDP_A coordinates. The three drive ratios are +3, -2 and +1.
constant float4 rotorOrbits[]={
    float4(47.30,45.91,17.70,9.40),float4(47.20,73.25,21.15,11.25),
    float4(47.25,100.30,24.65,13.80)
};
inline float rotorLine(float d,float halfWidth,float aa) {
    return 1.-smoothstep(max(0.,halfWidth-aa),halfWidth+aa,abs(d));
}
// Colour only. The caller has already authorized a visible frame pixel.
inline float3 rotorPaint(float2 point,uint phase,float2 px,float3 live) {
    if (phase>=18u || any(point<0.) || point.x>=94. || point.y>=115.) return live;
    float lum=dot(live,float3(.2126,.7152,.0722));
    // Keep black, bright flashes and house paint outside the steel grade.
    if (lum<.020 || lum>.96 || live.r>max(live.g,live.b)+.10 || live.b>live.g+.10)
        return live;
    float teal=smoothstep(.048,.36,min(live.g-live.r,1.65*(live.b-live.r)));
    if (point.y>=111. && teal<.05) return live;
    float aa=clamp(.52*max(abs(px.x),abs(px.y)),.095,.78);
    float x=point.x-47.1, y=point.y;
    float3 steel=float3(.73,.825,.91), aqua=float3(.096,.835,.652);
    float3 outColor=live;
    // A stationary turned shaft with collars at the measured nine-pixel
    // spacing and a short, glass-covered marker at the very top.
    if (abs(x)<3.75 && y<111.) {
        float u=clamp(x/2.86,-1.,1.);
        float z=sqrt(max(0.,1.-u*u));
        float light=saturate(.71*z-.65*u);
        float spec=rotorLine(x+.92,.41,aa);
        float cuff=fract((y-6.4)/9.06+.5)*9.06-4.53;
        float3 shaft=float3(.055,.077,.108)+steel*(.155*light+.14*spec);
        shaft+=aqua*.17*rotorLine(x-1.74,.27,aa);
        shaft*=1.-.6*rotorLine(cuff-1.07,.42,aa);
        shaft+=steel*(.12+.35*light)*rotorLine(cuff,.68,aa);
        shaft+=steel*.16*rotorLine(cuff+.52,.22,aa);
        if (y<6.) {
            float dome=saturate(.68*z-.57*u+.14*(2.-y));
            float3 top=steel*(.22+.59*dome)+.19*spec;
            float ring=rotorLine(y-4.28+.09*x*x,.89,aa);
            shaft=mix(top,aqua*(.60+.54*light)+float3(.42,.19,.24)*spec,ring);
        }
        float cover=rotorLine(x,2.8,aa)*smoothstep(.0,.053,lum);
        outColor=mix(live,saturate(shaft),.86*cover);
    }
    if (y<33. || abs(x)>26.5) return outColor;
    uint tier=y<58.25 ? 0u : (y<85.75 ? 1u : 2u);
    float4 orbit=rotorOrbits[tier];
    float2 p=point-orbit.xy;
    float k=orbit.z/orbit.w;
    float2 plane=p*float2(1.,k);
    float r=max(length(plane),.01);
    uint winding=tier==0u ? (3u*phase)%18u : (tier==1u ? (45u-2u*phase)%18u : phase);
    float2 axis=rotorAxes[winding];
    float2 across=float2(-axis.y,axis.x);
    float along=abs(dot(plane,axis));
    float side=dot(plane,across);
    // The lower spoke sits three quarters of a texel below the centre
    // of its projected trim. Keep the outer vane on its measured orbit.
    float webSide=side-(tier==2u ? .75*k*across.y : 0.);
    // The two opposite spokes use the same screen-space light even when
    // the lookup wraps by half a revolution.
    float inv=rsqrt(across.x*across.x+k*k*across.y*across.y);
    float d=webSide*inv;
    float incidence=(.54*across.x+.84*k*across.y)*inv;
    float barWidth=1.13+float(tier)*.15;
    float radial=r/orbit.z;
    float exposed=smoothstep(.19,.34,radial)*(1.-smoothstep(.72,.83,radial));
    if (p.y<0.) exposed*=smoothstep(2.05,3.25,abs(x));
    float bar=rotorLine(d,barWidth+.37,aa)*exposed;
    float bevel=rotorLine(d+barWidth*.68*incidence,.39,aa);
    float3 spoke=steel*(.32+.29*rotorLine(d,barWidth-.12,aa)+.40*bevel);
    spoke*=1.-.38*rotorLine(along-.54*orbit.z,.32,aa);
    float relief=.73+.36*smoothstep(.06,.61,lum);
    outColor=mix(outColor,spoke*relief,.88*bar);
    // Projected arc distance is measured along the screen-space normal,
    // so the polished lips stay the same width around the ellipse.
    if (radial>.47) {
        float2 normal=plane*float2(1.,k);
        float scale=rsqrt(max(.001,dot(normal,normal)));
        normal*=scale;
        float edge=(r-orbit.z)*r*scale;
        float end=along-.813*abs(side);
        float contact=smoothstep(-.65-aa,.42+aa,end);
        float outer=1.-smoothstep(1.46-aa,2.12+aa,edge);
        float inner=smoothstep(-4.2-aa,-3.0+aa,edge);
        if (tier==2u && p.y>0.) inner*=smoothstep(.68,.80,radial);
        float arc=contact*inner*outer;
        if (p.y<0.) arc*=smoothstep(2.16,3.17,abs(x));
        float sky=saturate(dot(normal,float2(-.48,-.88)));
        float gloss=rotorLine(normal.x+.355,.127,.04+aa*.08);
        float lip=rotorLine(edge+(p.y<0. ? -.76 : 1.61),.46,aa);
        float3 vane=steel*(.28+.23*sky+.21*gloss+.40*lip);
        vane*=1.-.48*smoothstep(.06,1.69,edge);
        vane*=1.-.36*rotorLine(end-1.,.36,aa);
        vane+=steel*.19*rotorLine(end-1.78,.22,aa);
        float strip=rotorLine(edge,.91+.09*float(tier),aa);
        float3 glass=aqua*(.78+.24*gloss+.19*strip);
        glass+=float3(.42,.17,.22)*rotorLine(edge+.48,.22,aa)*(.33+.67*gloss);
        // Only live coloured segments get a luminous band. The far half
        // stays metallic and the tower can still pass in front of it.
        float band=teal*(.67+.33*strip)*smoothstep(.0,.17,p.y);
        float3 material=mix(vane*relief,glass,band);
        outColor=mix(outColor,saturate(material),.89*max(arc,band));
    }
    // A shallow elliptical bearing, with a thin inner shadow around the
    // shaft. The farther blade is hidden by this fitting.
    float hub=length(p*float2(1.,1.43))-(3.68+.38*float(tier));
    if (abs(hub+.46)<1.83 && abs(x)>1.50) {
        float hit=rotorLine(hub+.46,.91,aa)*smoothstep(1.5,2.8,abs(x));
        float3 cap=steel*(.21+.33*rotorLine(hub+.72,.43,aa)+.18*saturate(-x*.3));
        outColor=mix(outColor,cap,.86*hit);
    }
    return saturate(outColor);
}
)metal"
