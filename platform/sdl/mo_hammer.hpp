// SPDX-License-Identifier: GPL-3.0-or-later
// Colour on the live, depth-tested NAHAMM head only. NAHAMM_C lamps and
// the separate stationary foundation have their own positions and timing.
R"metal(
constant ushort hammerHeights[]={
    81,81,40,76,44,46,47,49,51,53,54,56,58,60,62,63,65,67,68,70,72,74,76,77,79,81
};
constant ushort hitHammerHeights[]={
    80,80,42,43,45,47,48,50,51,53,55,56,58,60,61,63,64,65,67,69,70,72,74,75,77,79
};
inline bool hitHammerPose(uint phase,float2 size) {
    return phase>=26u && phase<52u && size.x==44. &&
           size.y==float(hitHammerHeights[phase-26u]);
}
inline float hammerLine(float x,float width,float aa) {
    return 1.-smoothstep(max(0.,width-aa),width+aa,abs(x));
}
// The cylindrical highlights are anchored to the local normal. The two
// sizes of guide rod should have different highlight widths on screen.
inline float3 hammerMetal(float u,float3 pigment,float gloss,float aa) {
    float v=clamp(u,-1.,1.);
    float z=sqrt(saturate(1.-v*v));
    float k=saturate(.72*z-.69*v);
    float3 metal=pigment*(.23+.53*k+.21*z);
    float strip=hammerLine(v+.36,.115,aa);
    float edge=hammerLine(v-.82,.082,aa);
    return metal+float3(.94,.97,1.)*gloss*(.48*strip+.17*edge+.18*k*k);
}
// Rear and front shafts share the two screen columns. The small caps
// project at different heights and the front sleeves stay on the plinth.
inline float3 hammerGuide(float x,float y,float foot,float aa) {
    float3 iron=float3(.29,.29,.30),brass=float3(.69,.54,.31);
    bool rear=y<15.95;
    float cap=rear ? 2.65 : 18.55;
    float d=y-cap;
    float depth=sqrt(saturate(1.-x*x*.0494));
    float seam=d-2.35*depth;
    float bottom=foot+27.3-2.8*depth;
    float collar=1.-smoothstep(7.35-aa,8.35+aa,seam);
    float sleeve=smoothstep(-.45-aa,.28+aa,bottom);
    float3 shaft=hammerMetal(x/3.66,float3(.46,.427,.344),.79,aa/3.66);
    float3 top=hammerMetal(x/4.43,iron,.48,aa/4.43);
    top+=brass*.67*hammerLine(seam-3.9,.51,aa);
    top*=1.-.68*hammerLine(seam-6.2,.46,aa);
    top+=float3(.22,.21,.20)*hammerLine(seam-7.12,.33,aa);
    shaft=mix(shaft,top,collar);
    if (!rear && bottom>-.9) {
        float3 boot=hammerMetal(x/5.2,float3(.369,.328,.264),.48,aa*.2);
        boot+=brass*.48*hammerLine(bottom-1.2,.83,aa);
        boot*=1.-.62*hammerLine(bottom-2.8,.41,aa);
        boot+=float3(.13,.13,.115)*hammerLine(bottom-4.0,.62,aa);
        boot*=1.-.49*hammerLine(bottom-17.65,.60,aa);
        boot+=brass*.32*hammerLine(bottom-19.1,.71,aa);
        shaft=mix(shaft,boot,sleeve*(1.-collar));
    }
    float2 p=float2(x,d*1.90);
    float r=length(p), radAA=aa*1.45;
    float3 disc=iron*(1.51-.066*x-.12*d);
    disc+=float3(.37,.35,.31)*hammerLine(r-3.68,.41,radAA);
    disc*=.48+.52*smoothstep(1.42-radAA,1.72+radAA,r);
    disc+=brass*.81*hammerLine(r,.89,radAA);
    shaft=mix(shaft,disc,1.-smoothstep(4.34-radAA,4.34+radAA,r));
    return shaft*(rear ? .83 : 1.);
}
inline float3 hammerSurface(float2 point,float h,float2 px,float3 live,
                            float3 team,float3 ref,float headShift,bool worn) {
    float x=point.x-22.,y=point.y+headShift,foot=point.y-h;
    float aa=clamp(.53*max(abs(px.x),abs(px.y)),.115,.86);
    float3 iron=float3(.308,.312,.321);
    float3 brass=float3(.71,.513,.267);
    float3 alloy=float3(.75,.745,.715);
    // Use the live house and its actual intensity. A neutral material
    // carries the old palette luminance as fine weathering, not a decal.
    float3 pigment=team/max(.68,max(team.r,max(team.g,team.b)));
    float3 house=worn ? float3(.29,.271,.236) : pigment;
    float luminance=dot(live,float3(.23,.68,.09));
    float source=dot(ref,float3(.23,.68,.09));
    float age=.93+.145*saturate(.58+2.8*(source-.34));
    float heightLight=.75+.25*saturate(1.-y/h);
    float3 part;
    float ax=abs(x);
    if (ax>10. || (y<16. && ax>8.5)) {
        float dx=point.x-(x<0. ? 6.55 : 37.5);
        part=hammerGuide(dx,y,foot,aa);
        // A yoke passes behind the forward guide caps.
        if (y>16. && y<23. && abs(dx)>4.1) {
            float3 yoke=iron*(.71+.30*hammerLine(y-18.9,.65,aa));
            part=mix(part,yoke,smoothstep(4.1-aa,4.8+aa,abs(dx)));
        }
    } else {
        // A fixed-diameter ram slides through the guides. Its seals stay
        // at fixed distances from the upper head or lower casing, even
        // in the compressed strike pose. Never scale the entire sprite.
        float u=x/8.0;
        part=hammerMetal(u,float3(.304,.299,.251),.39,aa/8.);
        float front=sqrt(saturate(1.-u*u));
        float d=y-3.85*front;
        float channel=hammerLine(abs(x)-5.78,.68,aa);
        part*=1.-.52*channel;
        part+=brass*.42*hammerLine(abs(x)-6.4,.48,aa);
        part+=alloy*.24*hammerLine(d-23.9,.55,aa);
        part*=1.-.66*hammerLine(d-25.1,.48,aa);
        part*=1.-.40*hammerLine(foot+32.4-2.9*front,.60,aa);
        part+=brass*.26*hammerLine(foot+31.45-2.9*front,.45,aa);
        if (ax>8.1) part=mix(part,iron*.46,smoothstep(8.1,9.6,ax));
    }
    if (foot>-21. && ax<12.35) {
        // Two bright front rings on the bearing and a narrow wrap of
        // house paint. This hinge stays registered at every stroke length.
        float bow=5.25*sqrt(saturate(1.-x*x/173.));
        float d=foot+16.28-bow;
        float3 joint=hammerMetal(x/12.,iron,.45,aa/12.);
        joint*=1.-.63*hammerLine(d-2.60,.75,aa);
        joint+=alloy*(.87*hammerLine(d-4.87,.90,aa)+.68*hammerLine(d-8.70,.69,aa));
        joint+=brass*.55*hammerLine(d+2.36,.58,aa);
        float stripe=hammerLine(d,1.09,aa);
        float3 trim=house*(.73-.014*x)+.16*hammerLine(d+.61,.38,aa);
        joint=mix(joint,trim,stripe);
        float extent=1.-smoothstep(10.91-aa,11.43+aa,abs(x+1.16));
        part=mix(part,joint,smoothstep(-4.65-aa,-3.60+aa,d)*extent);
    }
    if (y<27. && ax<14.5) {
        float arc=sqrt(saturate(1.-x*x/149.));
        float face=y-9.88-6.1*arc;
        float3 head=hammerMetal(x/12.,float3(.751,.626,.430),.75,aa/12.);
        head*=.94-.34*smoothstep(1.,7.6,face);
        head+=alloy*.39*hammerLine(face-1.,.60,aa);
        head*=1.-.75*hammerLine(face-7.66,.52,aa);
        head+=brass*.57*hammerLine(face-8.48,.45,aa);
        // The rear wall of the crossbar is behind the cap, not the
        // front guide pillars. A short bevel catches light at the join.
        float wall=1.-smoothstep(9.05-aa,9.46+aa,face);
        wall*=1.-smoothstep(11.61-aa,12.42+aa,ax);
        wall*=smoothstep(8.2-aa,9.4+aa,y);
        part=mix(part,head,wall);
        float2 p=float2(x+.14,(y-9.97)*1.92);
        float r=length(p);
        float radiusAA=aa*1.48;
        float lid=1.-smoothstep(11.56-radiusAA,11.56+radiusAA,r);
        lid*=1.-smoothstep(10.42-aa,10.89+aa,abs(x+.48));
        float glint=hammerLine(r-10.37,.53,radiusAA);
        float light=saturate(.58-.026*p.x-.023*p.y);
        float3 enamel=house*(.66+.46*light);
        enamel*=1.-.26*hammerLine(r-8.88,.38,radiusAA);
        enamel+=float3(.30,.295,.27)*glint*(.31+.67*light);
        enamel+=float3(.108,.106,.091)*hammerLine(p.x+3.25,.65,aa)*light;
        part=mix(part,enamel,lid);
    }
    float relief=(age+.085*(luminance-.35))*heightLight;
    if (worn) {
        // The broken actor still carries the enamel lid and a chipped
        // wrap at its foot. Follow the live indexed cutouts and black
        // scoring on the ram, including individual missing slivers.
        float contrast=ref.r-max(ref.g,ref.b);
        // Red remap paint keeps a high chroma down to palette index 31.
        // The dark exposed rust (index 111) has a similar red value.
        float trim=smoothstep(.042,.11,contrast)*smoothstep(.69,.91,contrast/max(.05,ref.r));
        float scar=(1.-smoothstep(.025,.148,source))*(1.-trim);
        float dent=hammerLine(x+1.4+.14*(foot+22.),.86,aa);
        float bevel=hammerLine(x+2.36+.14*(foot+22.),.33,aa);
        float exposed=scar*smoothstep(25.,32.,y)*(1.-smoothstep(-23.,-12.,foot));
        part*=mix(float3(.88,.843,.794),float3(.39,.364,.331),scar);
        part+=exposed*float3(.211,.159,.112)*bevel;
        part*=1.-.55*exposed*dent;
        part+=float3(.055,.061,.073)*scar*(.87-.006*x);
        float3 enamel=pigment*(.58+.37*saturate(.55-x*.036))+.12*min(part,float3(.95));
        part=mix(part,enamel,.82*trim);
        return saturate(mix(part*relief,live,.185));
    }
    // The two idle drawings differ only by a few silver highlights.
    // Carry their live appearance through along with the moving strokes.
    return saturate(mix(part*relief,live,.118));
}
inline float3 hammerPaint(float2 point,uint phase,float2 size,float2 px,
                          float3 live,float3 team,float3 ref) {
    if (phase>=26u || size.x!=44. || size.y!=float(hammerHeights[phase]) ||
        any(point<0.) || any(point>=size)) return live;
    // Firing pose 1 has a 76-row crop but a 42-row mechanism. Its two
    // isolated points at y=74,75 are outside the physical barrel.
    float h=phase==3u ? 42. : size.y;
    if (point.y>=h) return live;
    return hammerSurface(point,h,px,live,team,ref,0.,false);
}
inline float3 damagedHammerPaint(float2 point,uint phase,float2 size,float2 px,
                                 float3 live,float3 team,float3 ref) {
    if (!hitHammerPose(phase,size) || any(point<0.) || any(point>=size)) return live;
    // The first row of the enamel is at local y=3 except on these
    // eight stages (y=4). The lower bearing never leaves its socket.
    constexpr uint row4=(1u<<5)|(1u<<10)|(1u<<12)|(1u<<13)|(1u<<14)|
                        (1u<<15)|(1u<<22)|(1u<<25);
    float shift=(row4&(1u<<(phase-26u))) ? 0. : 1.;
    return hammerSurface(point,size.y,px,live,team,ref,shift,true);
}
)metal"
