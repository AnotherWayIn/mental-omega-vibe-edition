// SPDX-License-Identifier: GPL-3.0-or-later
// Concatenate inside the Metal program, after "using namespace metal".
R"metal(
// CAOILD_A, normal clip only. Indexed top edge at x=26 and its slope in
// native 61x69 texels. The four equal poses are the dwell at one end of
// the stroke. Other parts of the machine keep moving during that dwell.
constant float2 pumpRidge[]={
    float2(15.540,-0.5078), float2(15.535,-0.4026), float2(15.345,-0.3091), float2(15.212,-0.2338),
    float2(15.092,-0.1844), float2(14.917,-0.1195), float2(14.624,-0.0744), float2(14.624,-0.0744),
    float2(14.624,-0.0744), float2(14.624,-0.0744), float2(14.736,-0.0865), float2(14.968,-0.1260),
    float2(15.103,-0.2052), float2(15.320,-0.2584), float2(15.502,-0.3364), float2(15.546,-0.4247),
    float2(15.615,-0.4688), float2(15.661,-0.5597), float2(15.717,-0.6714), float2(15.771,-0.7805),
    float2(15.694,-0.9117), float2(15.500,-1.0000), float2(15.350,-1.1286), float2(15.200,-1.2000),
    float2(15.100,-1.2286), float2(15.100,-1.2075), float2(15.100,-1.1940), float2(15.450,-1.1195),
    float2(15.455,-1.0052), float2(15.702,-0.9286), float2(15.737,-0.8065), float2(15.715,-0.6675)
};

// CGOILD_A damaged bank. The individual bent upper edges are displaced
// relative to the intact cycle. Stage 32 is the stored lead-in pose.
constant float2 hitPumpRidge[]={
    float2(15.962,-0.4948), float2(15.683,-0.4130), float2(15.543,-0.3247), float2(15.403,-0.2351),
    float2(15.180,-0.1688), float2(15.013,-0.1221), float2(14.892,-0.1035), float2(14.763,-0.0632),
    float2(14.806,-0.0564), float2(14.763,-0.0632), float2(14.892,-0.1035), float2(15.013,-0.1221),
    float2(15.292,-0.2026), float2(15.465,-0.2623), float2(15.601,-0.3442), float2(15.683,-0.4130),
    float2(15.855,-0.4714), float2(15.945,-0.5571), float2(15.998,-0.6636), float2(15.908,-0.7688),
    float2(15.886,-0.9156), float2(15.500,-1.0000), float2(15.450,-1.1316), float2(15.300,-1.2000),
    float2(15.300,-1.2286), float2(15.400,-1.2165), float2(15.300,-1.1759), float2(15.450,-1.1195),
    float2(15.455,-1.0052), float2(15.895,-0.9338), float2(15.876,-0.8000), float2(15.998,-0.6636)
};
// Only call on the depth-tested visible fitting. point is q*size in the
// cropped frame. No texture fetch, displaced edge or extra coverage.
inline float3 pumpSurface(float2 point,float2 edge,float2 px,float3 live,bool worn) {
    float x=point.x, y=point.y;
    px=clamp(abs(px),float2(.18),float2(1.8));
    float lum=dot(live,float3(.2126,.7152,.0722));
    if (lum<=.055) return live;

    // Parallel plinth rails. The far one runs behind the support and the
    // counterweight, so grade only its short exposed end. Keep the shadows
    // of moving parts in the metal instead of painting a flat stripe.
    if (y>=47.) {
        bool nearRail=x>=29.;
        float end=nearRail ? min(x-29.,60.-x) : min(x-11.,26.-x);
        float d=y+.5*x-(nearRail ? 81.75 : 74.75);
        float rear=nearRail ? 2.75 : 1.9;
        if (end<=0. || d < -rear || d>=2.25) return live;
        float aa=length(float2(.5,1.)*px);
        float bevel=1.-smoothstep(.04,.39+.52*aa,abs(d));
        float face=smoothstep(.35-.5*aa,.35+.5*aa,d);
        float shade=.41+.65*smoothstep(.12,.78,lum);
        float3 steel=mix(float3(.715,.731,.718),float3(.265,.283,.312),face);
        steel*=.82+.18*saturate(1.+d/rear);
        steel+=float3(.263,.268,.26)*bevel;
        if (worn) steel*=mix(float3(.44,.372,.315),float3(.96,.94,.91),smoothstep(.18,.70,lum));
        float a=smoothstep(0.,1.35,end)*smoothstep(0.,aa,min(d+rear,2.25-d));
        a*=smoothstep(.055,.28,lum)*(nearRail ? .78 : .55);
        return mix(live,saturate(steel*shade),a);
    }

    // Measured top and web. Move the ends inwards to keep the two original
    // joints, horsehead, pitman and crank. Only shade within this face.
    float k=edge.y;
    float end=min(x-(17.+4.5*k),42.3+5.75*k-x);
    float d=y-(edge.x+k*(x-26.));
    float crown=1.30-3.045*k, depth=7.335-3.275*k;
    if (end<=0. || d<=0. || d>=depth) return live;
    float aa=length(float2(k,1.)*px);
    float a=smoothstep(0.,1.35,end)*smoothstep(0.,aa,min(d,depth-d));
    a*=smoothstep(.095,.38,lum);

    // Orthographic 30 degree view. Recover depth of the beam's long axis
    // from its screen slope. The axle points along the other ground axis.
    float3 axis=float3(1.,k,-.8660254-.5773503*(k+.5));
    float3 n=normalize(cross(axis,float3(1.,.5,.8660254)));
    float sun=saturate(dot(n,float3(-.313,-.746,.587)));
    float shine=saturate(dot(n,float3(-.226,-.483,.846)));
    shine*=shine; shine*=shine; shine*=shine;
    float3 top=float3(1.,.815,.381)*(.49+.50*sun);
    top+=float3(.082,.109,.157)*shine*shine;
    float wall=d-crown;
    float3 web=float3(.646,.465,.198)*(.77+.24*saturate(wall*.52));
    float lower=1.-smoothstep(.13,.44+.48*aa,abs(depth-d-1.05));
    web+=float3(.168,.157,.102)*lower;
    float3 metalColor=mix(top,web,smoothstep(-.5*aa,.5*aa,wall));
    float lip=1.-smoothstep(.07,.35+.46*aa,abs(wall+.40));
    metalColor=mix(metalColor,float3(1.,.961,.739),lip*.84);
    // A steel bearing on the fixed fulcrum. Shade the rounded head from
    // the upper left and leave its rim dark against the yellow web.
    float2 hub=(point-float2(28.6,21.85))/float2(1.33,1.47);
    float r2=dot(hub,hub);
    if (r2<2.60) {
        float r=sqrt(r2);
        float w=.36*max(px.x,px.y);
        float3 normal=float3(hub,sqrt(max(0.,1.-r2)));
        float h=saturate(dot(normal,float3(-.404,-.617,.675)));
        float3 pin=float3(.195,.196,.194)+float3(.636,.679,.717)*h*h;
        pin*=1.-.61*smoothstep(.72-w,.72+w,r);
        metalColor=mix(metalColor,pin,1.-smoothstep(1.-w,1.+w,r));
    }
    float shade=.81+.23*smoothstep(.13,.72,lum);
    if (worn) {
        // Leave the exposed web and broken edge dark where the original
        // damaged palette lost paint, retaining the active bearing glint.
        float bare=(1.-smoothstep(.19,.56,lum))*smoothstep(.93,2.2,r2);
        float3 iron=mix(float3(.185,.146,.108),float3(.43,.398,.328),lip);
        metalColor=mix(metalColor,iron,.73*bare);
        shade*=.83+.17*smoothstep(.53,.84,lum);
    }
    return mix(live,saturate(metalColor*shade),.86*a);
}
inline float3 pumpPaint(float2 point,uint stage,float2 px,float3 live) {
    if (stage>=32u || any(point<0.) || any(point>=float2(61.,69.))) return live;
    return pumpSurface(point,pumpRidge[stage],px,live,false);
}
inline float3 damagedPumpPaint(float2 point,uint stage,float2 size,float2 px,float3 live) {
    if (stage<32u || stage>=64u || any(size!=float2(61.,69.)) ||
        any(point<0.) || any(point>=size)) return live;
    return pumpSurface(point,hitPumpRidge[stage-32u],px,live,true);
}
)metal"
