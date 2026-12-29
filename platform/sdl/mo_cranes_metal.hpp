// SPDX-License-Identifier: GPL-3.0-or-later
// Cell 250 / machinery only. The original frame still supplies all
// coverage, motion and the precise depth-tested hook and cable.
R"metal(
constant short4 cranePose[]={
)metal"
#define MO_CRANE_POSE(x,y,w,h) "short4(" #x "," #y "," #w "," #h "),\n"
#include "mo_crane_poses.inc"
#undef MO_CRANE_POSE
R"metal(
};
inline bool craneValid(uint mode,float2 size,float zoom,float2 origin) {
    if (mode>=232u) return depotCraneValid(mode,size,zoom) && all(origin+size*zoom<=float2(4096.,12288.));
    if (mode<8u || ((mode&1u) && mode<201u) || zoom!=2. || any(size<1.) ||
        any(origin+2.*size>float2(4096.,12288.))) return false;
    return all(size==float2(cranePose[(mode-8u)>>1].zw));
}

// The palette's black steel and darkest remapped paint can both round
// to 565 zero. Accept only an opaque, dark pixel of this exact live pose
// with two short, unbroken paths to lit pixels of that same draw.
inline bool craneSeam(texture2d<float> tex,texture2d<float> map,texture2d<float> frames,
                      sampler smp,float2 coord,float2 lo,float2 hi,
                      uint instance,uint4 part,float2 offset) {
    bool idle=part.x==255u && (part.w==250u || part.w==252u || part.w==254u);
    bool bent=part.x==251u;
    if (instance<2048u || part.y!=144u || (!idle && !bent && part.x!=250u)) return false;
    uint2 address=uint2(4*(instance%128),map.get_height()-32+instance/128);
    float2 size=float2(unpack16(bytesAt(map,address+uint2(1,0)))&2047u);
    float2 origin=float2(unpack16(bytesAt(map,address+uint2(3,0))));
    float scale=float(part.z&7u);
    if (idle) {
        bool fit=part.w==250u ? size.y==136. && size.x>=121. && size.x<=130. :
                 part.w==252u ? size.y==171. && size.x>=166. && size.x<=173. :
                 (size.y==142. || size.y==144. || size.y==145.) && size.x>=129. && size.x<=130.;
        if (!fit || scale!=2. || any(origin+size*2.>float2(4096.,12288.))) return false;
    } else if (bent) {
        if (!aerialValid(part.w,size,scale,origin)) return false;
    } else if (!craneValid(part.w,size,scale,origin)) return false;
    int2 base=int2(unpack16(bytesAt(map,address)));
    base=select(base,base-65536,base>=32768);
    float2 point=coord+offset-float2(base);
    if (any(point<.5) || any(point>size-.5) ||
        frames.get_width()!=4096u || frames.get_height()!=12288u) return false;
    float4 source=frames.sample(smp,(origin+point*scale)/float2(4096.,12288.),level(0));
    if (source.a<.85 || source.r>.40 || any(source.gb>.32)) return false;
    constexpr int2 rays[]={int2(1,0),int2(-1,0),int2(0,1),int2(0,-1),
                           int2(1,1),int2(-1,-1),int2(1,-1),int2(-1,1)};
    uint lit=0;
    for (int i=0;i<8;++i) {
        // The curved reflector has a wider black strip at the lip.
        // Continue only along the same opaque actuator, never across
        // a second building, an effect, or any unowned/shrouded pixel.
        for (int step=1;step<=(bent?7:2);++step) {
            int2 at=int2(coord)+rays[i]*step;
            if (any(float2(at)<lo) || any(float2(at)>hi)) break;
            float4 tap=tex.read(uint2(at));
            if (uint(round(tap.a*255.))!=144u ||
                (unpack16(bytesAt(map,uint2(at))).y&4095u)!=instance) break;
            if (any(tap.rgb>0.)) {
                if (++lit==2u) return true;
                break;
            }
        }
    }
    return false;
}

// The blue/red weight swings through four rows as the cable retracts.
// The centre follows the indexed house pigment, never a wall clock.
constant float2 craneBlock[]={
    float2(163.4,98.6),float2(163.6,97.6),float2(163.8,96.9),float2(163.9,96.4),float2(164.,96.4),
    float2(163.9,96.4),float2(163.8,97.1),float2(163.6,98.1),float2(163.1,99.2),float2(163.,100.),
    float2(162.9,100.4),float2(162.9,100.7),float2(162.9,100.4),float2(163.,100.1),float2(163.2,99.7)
};
inline float3 craneLayerPaint(texture2d<float> sheet,texture2d<float> damage,sampler smp,
                              uint mode,float2 size,float2 point,float2 px,float3 live,float3 team) {
    if (any(point<0.) || any(point>=size) || all(live<=0.)) return live;
    uint slot=(mode-8u)>>1, group=slot>>4;
    if (group>=3u) {
        // The damaged Epsilon water pass is drawn last and also contains
        // the rear edge of the arched door. Continue the same casting as
        // the A pass only at that exact overlap on the companion plate.
        if (group==6u && (mode&1u)) {
            float2 at=point+float2(cranePose[slot].xy)+float2(62.,20.);
            if (at.x>=98. && at.x<124. && at.y<108.) {
                float4 rim=dockWing(damage,smp,at,px);
                if (rim.a>.42)
                    return mix(live,saturate(rim.rgb/rim.a),smoothstep(.42,.89,rim.a));
            }
        }
        // Separate C / CD ripples pass through the open slips. Follow
        // their actual luminance, with a cool reflection on the shaded
        // metal and a softer edge on the brighter wave crests.
        float v=saturate(luma(live));
        float3 water=group==6u ? float3(.082,.20,.25) : float3(.079,.206,.343);
        float3 reflected=mix(water*(.38+v),float3(.70,.862,.95),
                             smoothstep(.235,.86,v));
        return mix(live,reflected,.40+.16*smoothstep(.075,.32,v));
    }
    if (group==1u) {
        // NGYARD_A's broken frame is one pixel wider on the left. The
        // physical bearing did not move, and the arm is still full size.
        point.x-=1.;
        if (point.x<0.) return live;
        size=float2(size.x-1.,171.);
        uint stage=slot&15u;
        if (point.x>155. && point.y>89. && point.y<108. && stage<15u && any(team>0.)) {
            float2 p=(point-craneBlock[stage])/float2(5.65,5.35);
            float r=dot(p,p);
            if (r<1.22) {
                float shine=saturate(.37-.49*p.y-.29*p.x+.42*sqrt(saturate(1.-r)));
                float3 finish=team*(.48+.70*shine)+float3(.24,.26,.29)*smoothstep(.91,1.,shine);
                return mix(live,saturate(finish),.78*(1.-smoothstep(.78,1.22,r)));
            }
        }
    }
    if (group==2u) {
        // The two corners of YAYARD extend beyond the normal 98 x 108
        // body. The companion is painted from the same damaged source.
        float2 at=point+float2(46.,95.-size.y);
        if ((at.x>=98. || at.y<0.) && at.x<124. && at.y>=-10.) {
            float4 wing=dockWing(damage,smp,at,px);
            if (wing.a>.42) {
                float3 paint=wing.rgb/wing.a;
                float contrast=paint.r-max(paint.g,paint.b);
                float dye=smoothstep(.05,.19,contrast)*smoothstep(.55,.88,contrast/max(.02,paint.r-paint.b));
                if (any(team>0.)) paint=mix(paint,team*paint.r*1.075+.71*min(paint.g,paint.b),dye);
                return mix(live,saturate(paint),smoothstep(.42,.89,wing.a));
            }
        }
        point.y+=145.-size.y;
        size.y=145.;
    }
    float3 paint=dockGear(sheet,smp,250u+2u*group,size,point,px,live,team);
    // Native missing panels lie over the west winch, the east jib
    // support and the Epsilon bearing. Retain the bright exposed steps.
    float2 centre=group==0u ? float2(49.,35.) : group==1u ? float2(66.,56.) : float2(63.,90.);
    float2 d=(point-centre)/float2(19.,16.);
    float wear=1.-smoothstep(.09,1.24,dot(d,d));
    paint=mix(paint,paint*float3(.66,.59,.55)+float3(.027,.022,.017),wear);
    if (group==2u && point.y>80. && point.y<98.) {
        // The inclined ring and narrow spindle of the existing Epsilon
        // casting. Keep the recessed steel readable under the dark jib.
        float x=(point.x-68.6)/7.21;
        float front=saturate(1.-x*x);
        float ring=abs(point.y-(92.15+2.43*front));
        float glint=1.-smoothstep(.16,.53+min(1.,px.y),ring);
        float lit=saturate(.64-.47*x-.22*x*x);
        float3 shaft=float3(.17,.204,.243)*(.61+.69*lit)+float3(.28,.32,.35)*glint;
        float taper=front*smoothstep(80.,82.5,point.y)*(1.-smoothstep(94.5,98.,point.y));
        paint=mix(paint,shaft,taper*.62);
    }
    return saturate(paint);
}
)metal"
