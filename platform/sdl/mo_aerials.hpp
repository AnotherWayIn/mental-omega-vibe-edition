// SPDX-License-Identifier: GPL-3.0-or-later
// Only called for the exact foreground draw. The original actor owns its
// shape, tilt, damage holes, facing, depth, frame timing and coverage.
R"metal(
constant short4 aerialBox[]={
)metal"
#define MO_AERIAL_POSE(x,y,w,h) "short4(" #x "," #y "," #w "," #h "),\n"
#include "mo_aerial_shapes.inc"
#undef MO_AERIAL_POSE
R"metal(
};
struct DishSection { float4 upper,lower; float2 shear; };
constant DishSection aerialDish[]={
)metal"
#define MO_AERIAL_POSE(...)
#define MO_AERIAL_RADAR(x,y,a,b,t,u,v,c,d,s) "{float4(" #x "," #y "," #a "," #b "),float4(" #u "," #v "," #c "," #d "),float2(" #t "," #s ")},\n"
#include "mo_aerial_shapes.inc"
#undef MO_AERIAL_RADAR
R"metal(
};
constant float4 aerialTip[]={
)metal"
#define MO_AERIAL_POSE(...)
#define MO_AERIAL_TIP(a,b,c,d) "float4(" #a "," #b "," #c "," #d "),\n"
#include "mo_aerial_shapes.inc"
#undef MO_AERIAL_TIP
R"metal(
};
inline bool aerialValid(uint flags,float2 size,float zoom,float2 lower) {
    if (flags<8u || flags>=156u || zoom<2. || zoom>4.) return false;
    return all(size==float2(aerialBox[min(112u,flags-8u)].zw)) &&
           all(lower+size*zoom<=float2(4096.,12288.));
}
inline float aerialLip(float d,float aa) {
    return 1.-smoothstep(.06,.47+aa*.62,abs(d));
}
// A rolled lip, recessed channel and upper-left reflection measured in
// native pixels on the damaged bowl, including its smaller moving return.
inline float3 aerialBowl(float2 p,float4 ellipse,float shear,float aa,float3 live,float3 metalTint) {
    float2 q=p-ellipse.xy;
    q.x-=q.y*shear;
    q/=ellipse.zw;
    float r=length(q);
    if (r>1.14) return live;
    float2 n=q/max(r,.0001);
    float radius=min(ellipse.z,ellipse.w);
    float d=radius*(r-1.);
    float light=saturate(dot(n,float2(-.55,-.84)));
    float highlight=1.-smoothstep(.12,.63,length(q-float2(-.33,-.47)));
    float rim=aerialLip(d+.88,aa), trench=aerialLip(d+2.05,aa);
    float joint=aerialLip(min(abs(q.x),abs(q.y))*radius,aa);
    float3 tone=live*(.95+.10*light-.28*trench-.20*joint);
    tone+=metalTint*(.12*highlight+rim*(.12+.24*light));
    tone+=float3(.105,.081,.051)*aerialLip(d+2.95,aa)*light;
    return mix(live,tone,1.-smoothstep(.99,1.14,r));
}
// The damaged spire has one bent column. Its two arms turn in and
// out of the visible mask, so only the stationary core gets collars.
inline float3 aerialSpire(float2 p,float aa,float3 steel) {
    float x=p.x-(.317*p.y+5.15);
    float axial=p.y+.317*x;
    float radius=3.37+2.1*smoothstep(66.,77.,-p.y);
    float u=clamp(x/radius,-1.,1.);
    float bearing=fract((axial+2.4)/11.3+.5)*11.3-5.65;
    float shell=(1.-smoothstep(radius-aa,radius+aa,abs(x)))*
                smoothstep(-88.,-79.,p.y)*(1.-smoothstep(-22.,-15.,p.y));
    float shine=.58*sqrt(saturate(1.-u*u))-.42*u;
    float lit=saturate(.15+shine);
    float3 column=float3(.111,.109,.139)+float3(.24,.234,.258)*lit;
    column+=float3(.25,.268,.315)*aerialLip(x+.43*radius,aa);
    column*=1.-.47*aerialLip(bearing-.98,aa);
    column+=float3(.46,.34,.169)*aerialLip(bearing,aa)*(.36+.64*lit);
    float blue=max(0.,min(steel.r,steel.b)-steel.g);
    float3 alloy=steel+float3(.123,.051,.195)*smoothstep(.045,.22,blue);
    return mix(alloy,column,.80*shell);
}
// Follow the surviving prong, not the normal finial axis. The turning
// filigree keeps its source colour above the dark circular skirt.
inline float3 aerialCrown(float2 p,float top,uint step,float aa,float3 steel) {
    if (top<31.) {
        float4 line=aerialTip[step];
        float t=clamp(top*.10,0.,3.);
        uint k=min(2u,uint(t));
        float x=p.x-mix(line[k],line[k+1],t-float(k));
        float r=.87+.085*top;
        float spec=aerialLip(x+.43*r,aa);
        float3 tine=steel*(1.-.27*clamp(x/r,-1.,1.))+float3(.33,.278,.17)*spec;
        return mix(steel,tine,(1.-smoothstep(r,r+aa,abs(x)))*(1.-smoothstep(25.,31.,top)));
    }
    if (p.y< -44.) return steel;
    float2 q=(p+float2(.7,26.3))*float2(1.,1.44);
    float r=length(q);
    float glint=saturate(1.-abs(q.x+.37*r)/5.7);
    float3 shade=steel*(1.-.29*aerialLip(r-17.15,aa));
    shade+=float3(.36,.256,.106)*aerialLip(r-18.4,aa)*(.62+.61*glint);
    // Projected front of the bowl and its rolled lower edge. Use its
    // live taper so no segment extends into a hole or a hanging pennant.
    float u=clamp(q.x/20.5,-1.,1.);
    float z=sqrt(saturate(1.-u*u));
    float d=p.y+29.-9.*z;
    float line=aerialLip(d-.25,aa);
    float3 cup=float3(.17,.155,.176)*(.55+.59*z-.26*u+.47*glint);
    cup+=float3(.34,.286,.163)*line*(.71+.39*glint);
    return mix(shade,cup,smoothstep(-3.,-1.,d)*(.57-.30*smoothstep(.25,.53,luma(steel))));
}
// The fractured turbine has two rings turning in opposition, each
// projected off-centre. These angles come from the 36th spatial harmonic
// of each original stage, independently of the three upper vanes.
constant float2 impellerPhase[]={
    float2(-1.250,-3.125),float2(.802,1.008),float2(2.739,-.867),float2(-1.570,-2.880),
    float2(.389,1.416),float2(2.268,-.206),float2(-2.333,-2.075),float2(-.499,2.379),
    float2(1.239,.591),float2(2.926,-1.080),float2(-1.593,-2.712),float2(.186,1.603),
    float2(1.929,.066),float2(-2.666,-1.833),float2(-.795,2.621),float2(1.093,.658),
    float2(2.993,-1.105),float2(-1.184,-3.131),float2(.838,.966),float2(2.882,-1.028),
    float2(-1.249,-3.108),float2(.884,1.019),float2(2.947,-1.056),float2(-1.235,3.110),
    float2(.839,.995),float2(2.911,-1.078),float2(-1.246,-3.131),float2(.822,.962),
    float2(2.838,-1.072),float2(-1.332,-3.121),float2(.823,.961),float2(2.879,-1.039),
    float2(-1.290,-3.095),float2(.797,.972),float2(2.909,-1.054),float2(-1.242,-3.127)
};
inline float3 aerialCloud(float2 p,uint step,float2 px,float aa,float3 steel) {
    if (p.y< -51.) {
        float2 center=p+float2(46.,166.);
        center.x-=.99*(1.-smoothstep(1.,47.,center.y));
        return mix(steel,rotorPaint(center,step%18u,px,steel),.91);
    }
    float2 q=(p-float2(.875,-31.))*float2(1.,1.82);
    float r=length(q);
    float3 bright=float3(.74,.821,.91);
    float key=saturate(.40-.014*q.x-.011*q.y);
    float teal=smoothstep(.035,.23,min(steel.g-steel.r,steel.b-steel.r));
    // The surviving front rim covers most of the lower half. Limit
    // specular blade relief to the angular sectors still turning behind
    // it. The two source annuli deliberately have different pivots.
    bool inner=r<25.;
    float2 b=inner ? (p-float2(4.125,-32.25))*float2(1.,2.05) : q;
    float len=length(b);
    float gate=inner ? smoothstep(1.,4.,-b.x)*(1.-smoothstep(15.,20.,b.y)) :
                       (1.-smoothstep(-6.,2.,b.y-.44*b.x));
    float field=inner ? smoothstep(16.,18.,len)*(1.-smoothstep(21.,23.5,len)) :
                        smoothstep(25.,27.,len)*(1.-smoothstep(34.,36.,len));
    gate*=field*(1.-teal);
    if (gate>.001) {
        float d=inner ? impellerPhase[step].y : impellerPhase[step].x+.18*(len-30.);
        float blade=.5+.5*cos(36.*atan2(b.y,b.x)-d);
        float3 vane=bright*(.146+(.304+.39*key)*blade);
        vane+=bright*.091*smoothstep(.84,1.,blade);
        steel=mix(steel,vane,.76*gate);
    }
    float lip=aerialLip(r-36.6,aa)+.64*aerialLip(r-18.5,aa);
    steel*=1.-.35*aerialLip(r-34.9,aa);
    steel+=mix(float3(.241,.273,.31),float3(.06,.315,.259),teal)*lip*(.41+.70*key);
    // A continuous shaded hub where the upper shaft passes through
    // the reflector. Keep the live blue/mint strip in front of it.
    float x=p.x-1.35;
    if (abs(x)<4. && p.y< -27.) {
        float z=sqrt(saturate(1.-x*x/11.56));
        float3 sleeve=bright*(.136+.195*z-.037*x+.26*aerialLip(x+.93,aa));
        float cover=1.-smoothstep(2.8,3.9,abs(x));
        steel=mix(steel,sleeve,.79*cover*(1.-teal));
    }
    return steel;
}
// Read the crossed diagonals inside this exact animation shelf. Their
// premultiplied average estimates illumination only, never opacity, depth,
// owner or coverage. Limit fine contrast in dark, stippled palette ramps.
inline float3 brokenAerial(texture2d<float> bank,sampler smp,float2 center,float2 reach,
                          float2 hi,float2 lower,float4 nw,float4 se,float3 live,
                          float3 reference,uint pose,float2 p,float2 point,float2 px,float aa) {
    float2 crossStep=float2(reach.x,-reach.y);
    float4 sw=bank.sample(smp,(lower+clamp(center-crossStep,.5,hi))/float2(4096.,12288.),level(0));
    float4 ne=bank.sample(smp,(lower+clamp(center+crossStep,.5,hi))/float2(4096.,12288.),level(0));
    float4 around=nw+se+ne+sw;
    float3 local=around.rgb/max(.19,around.a);
    float ambient=luma(local);
    float source=luma(reference);
    float level=.44*ambient+.33*source+.23*luma(live);
    float relief=clamp(.58*(luma(se.rgb)-luma(nw.rgb))+.41*(se.a-nw.a),-.5,.5);
    float3 tint=pose<112u ? float3(.906,.868,.96) : float3(.795,.918,1.);
    float3 plate=tint*(.112+.71*level+.191*relief);
    // Warm brass and violet highlights belong to the damaged skin. The
    // teal marker is part of the turbine, independent of the player.
    float amber=smoothstep(.025,.141,reference.g-reference.b)*
                smoothstep(.025,.109,reference.r-reference.b);
    float3 brass=float3(.221,.128,.032)+float3(1.01,.848,.534)*(.82*level+.201*relief);
    float3 skin=mix(plate,brass,amber);
    float3 hue=live-luma(live);
    // At a thin rail the subpixel tap can touch a red reference stripe
    // on either side. Limit chroma spill on its neutral metal neighbour.
    if (pose<112u) {
        float3 cast=reference-source;
        hue=clamp(hue,cast-.073,cast+.073);
    }
    skin+=hue*(1.-.74*amber);
    float signal=smoothstep(.026,.24,min(reference.g-reference.r,reference.b-reference.r));
    skin=mix(skin,live*float3(.78,1.06,1.03)+float3(.025,.084,.070),.78*signal);
    if (pose<86u) return aerialSpire(p,aa,skin);
    if (pose<112u) return aerialCrown(p,point.y,pose-86u,aa,skin);
    return aerialCloud(p,pose-112u,px,aa,skin);
}
// Two taps inside this actor's shelf measure the live bevel. They cannot
// supply coverage, floor colour or a second copy of the upper mechanism.
__attribute__((noinline)) float3 aerialPaint(texture2d<float> bank,sampler smp,
        uint flags,float2 point,float2 size,float2 px,float zoom,float2 lower,
        float3 live,float3 team,float3 reference,float opacity) {
    if (!aerialValid(flags,size,zoom,lower) || any(point<0.) || any(point>=size) || opacity<=.005)
        return live;
    uint pose=flags-8u;
    float2 p=point+float2(aerialBox[min(pose,112u)].xy);
    float lum=luma(live);
    if (lum>.956 || (pose>=46u && pose<86u && p.y>=-9.)) return live;
    bool upper=pose>=46u;
    if (upper) {
        if (!any(live>0.)) return live;
        // In the dark end of the ramp the generic colour match can put
        // atlas red back over dark blue. The exact native centre isolates
        // indices 16..31 on all 102 poses, even at a one-pixel rail.
        if (reference.r>.090 && max(reference.g,reference.b)<.015) {
            float shade=reference.r;
            float3 enamel=team*(.114+.685*shade+.084*shade*shade);
            enamel+=float3(.034+.065*smoothstep(.53,.97,shade));
            return mix(live,saturate(enamel),smoothstep(.035,.88,opacity));
        }
    } else if (lum<.017) return live;
    // Remapped stripes and hot signal colours retain their actual hue.
    float3 saturation=live/max(.03,max(live.r,max(live.g,live.b)));
    float3 paint=team/max(.03,max(team.r,max(team.g,team.b)));
    float remap=smoothstep(.06,.21,reference.r-max(reference.b,reference.g))*
                (1.-smoothstep(.10,.50,length(saturation-paint)));
    float strength=(1.-.94*remap)*smoothstep(.017,.095,lum)*(1.-smoothstep(.76,.956,lum));
    if (!upper && strength<.005) return live;
    float aa=clamp(.53*max(px.x,px.y),.16,.76);
    float2 reach=float2(.40,.57)*zoom, hi=size*zoom-.5;
    float4 up=bank.sample(smp,(lower+clamp(point*zoom-reach,.5,hi))/float2(4096.,12288.),level(0));
    float4 down=bank.sample(smp,(lower+clamp(point*zoom+reach,.5,hi))/float2(4096.,12288.),level(0));
    if (upper) {
        float3 coat=brokenAerial(bank,smp,point*zoom,reach,hi,lower,up,down,live,
                                reference,pose,p,point,px,aa);
        return mix(live,saturate(coat),.932*smoothstep(.035,.88,opacity));
    }
    float slope=clamp(.61*(luma(down.rgb)-luma(up.rgb))+.74*(down.a-up.a),-1.,1.);
    float chroma=max(live.x,max(live.y,live.z))-min(live.x,min(live.y,live.z));
    float steel=1.-smoothstep(.09,.39,chroma);
    float3 alloy=float3(.80,.846,.91);
    float3 surface=live*(.947+.074*smoothstep(.13,.48,lum)+.29*min(slope,0.));
    surface+=alloy*(steel*(.020+.073*lum)+(.07+.139*steel)*max(slope,0.));
    float3 result=surface;
    DishSection section=aerialDish[pose];
    if (p.y< -10.) result=aerialBowl(p,section.upper,section.shear.x,aa,surface,alloy);
    else if (p.x>26. && p.y>0.) result=aerialBowl(p,section.lower,section.shear.y,aa,surface,alloy);
    float coverage=strength*smoothstep(.035,.88,opacity);
    return mix(live,saturate(result),coverage*(.54+.46*steel));
}
)metal"
