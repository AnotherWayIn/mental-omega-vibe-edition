// SPDX-License-Identifier: GPL-3.0-or-later
// Colour only. The engine owns the GASPST_A/AD silhouette, depth and rotation.
R"metal(
constant uchar2 mercurySizes[]={
    uchar2(45,74),uchar2(44,75),uchar2(44,75),uchar2(45,75),
    uchar2(47,73),uchar2(48,72),uchar2(48,72),uchar2(46,73),
    uchar2(44,75),uchar2(44,75),uchar2(44,76),uchar2(44,75),
    uchar2(45,73),uchar2(47,72),uchar2(48,72),uchar2(48,73),
    uchar2(43,67),uchar2(42,68),uchar2(42,68),uchar2(42,68),
    uchar2(45,66),uchar2(46,65),uchar2(45,65),uchar2(43,66),
    uchar2(41,68),uchar2(41,69),uchar2(41,69),uchar2(41,68),
    uchar2(43,66),uchar2(45,65),uchar2(46,65),uchar2(45,66)
};
inline uint4 mercuryBytes(texture2d<float> map,uint2 p) {
    return uint4(round(map.read(p)*255.));
}
inline uint2 mercuryWords(texture2d<float> map,uint2 p) {
    uint4 v=mercuryBytes(map,p);
    return v.xz+(v.yw<<8);
}
// In every damaged drawing the last line of the shaft has seven solid
// palette-62/63 samples. The ordinary two-sided actor test cannot see
// through the joint into the *separate* sloping foundation. Require the
// real, lit collar directly above and a matched, lit damaged body below.
inline bool mercuryContact(texture2d<float> tex,texture2d<float> map,float2 coord,
                           float2 offset,float2 lo,float2 hi,uint instance) {
    if (instance<2048u || instance>=4096u || coord.y-3.<lo.y || coord.y+1.>hi.y ||
        coord.x<lo.x || coord.x>hi.x || map.get_width()<512u || map.get_height()<37u ||
        coord.x>=float(map.get_width()) || coord.y+33.>=float(map.get_height()) ||
        coord.x>=float(tex.get_width()) || coord.y+1.>=float(tex.get_height())) return false;
    uint2 rec=uint2(4*(instance%128),map.get_height()-32+instance/128);
    uint4 part=mercuryBytes(map,rec+uint2(2,0));
    if (part.x!=252u || part.y!=144u || (part.z&7u)!=3u ||
        part.w<8u || part.w>38u || (part.w&1u)) return false;
    uint2 extent=mercuryWords(map,rec+uint2(1,0)), wh=extent&2047u;
    if (any(wh!=uint2(mercurySizes[16u+(part.w-8u)/2u])) ||
        any(mercuryWords(map,rec+uint2(3,0))+3u*wh>uint2(4096u,12288u))) return false;
    int2 origin=int2(mercuryWords(map,rec));
    origin=select(origin,origin-65536,origin>=32768);
    int2 base=origin+int2(wh)-54;
    int2 pos=int2(floor(coord+offset))-base;
    if (pos.y!=15 || pos.x<17 || pos.x>23) return false;
    uint2 at=uint2(coord), below=at+uint2(0,1);
    uint body=mercuryWords(map,below).y&4095u;
    if (!body || body>=2048u) return false;
    uint4 foot=mercuryBytes(tex,below);
    if (foot.w!=32u || !any(foot.xyz!=0u)) return false;
    uint2 site=uint2(4*(body%128),map.get_height()-32+body/128);
    uint4 plate=mercuryBytes(map,site+uint2(2,0));
    if (plate.x!=22u || plate.y!=32u || plate.w!=1u ||
        any(mercuryWords(map,site+uint2(1,0))!=uint2(99u,69u)) ||
        any(mercuryWords(map,site)!=(uint2(base)&65535u)) ||
        any((mercuryBytes(map,site+uint2(3,0)).zyx>>3)!=uint3(extent>>11,part.z>>3))) return false;
    for (uint i=0;i<=3u;++i) {
        uint2 tap=at-uint2(0,i);
        uint4 source=mercuryBytes(tex,tap);
        if (source.w!=144u || (mercuryWords(map,tap).y&4095u)!=instance ||
            (i==0u && any(source.xyz!=0u)) || (i==3u && !any(source.xyz!=0u))) return false;
    }
    return true;
}
inline float mercuryLine(float x,float halfWidth,float aa) {
    return 1.-smoothstep(max(0.,halfWidth-aa),halfWidth+aa,abs(x));
}
inline float3 mercuryPaint(float2 pos,uint phase,float2 size,float2 px,float3 live,float3 team,float3 ref) {
    bool worn=size.y<=69.;
    if (phase>=16u || any(size!=float2(mercurySizes[phase+(worn ? 16u : 0u)])) ||
        any(pos<0.) || any(pos>=size)) return live;
    // Bottom-right anchors in foundation space are (53,64) healthy and
    // (54,54) damaged. The damaged seat moves (+4,-3) within its shorter
    // foundation. Leave the other two or three disconnected islands live.
    float2 b=pos-size+(worn ? float2(50.,57.) : float2(53.,64.));
    float x0=worn ? 4. : 5.;
    if (b.x<x0 || b.x>=x0+25. || b.y>=19.) return live;
    float2 p=b-float2(17.08,0.);
    if (worn) p.x+=.36*(1.-smoothstep(-3.,9.,p.y));
    float aa=clamp(.54*max(px.x,px.y),.175,.68);
    float3 silver=float3(.85,.90,1.);
    float light=dot(ref,float3(.23,.68,.09));
    float bow=sqrt(saturate(1.-p.x*p.x/67.));
    float lip=p.y-12.2-3.85*bow;
    // The source remap samples stay pure red in the packed reference,
    // including the darkest shade. Brass and warm glints have green too.
    if (p.y>=6. && ref.r>.09 && ref.g+ref.b<.025) {
        float sheen=mercuryLine(p.x+3.8,1.1,aa)+.47*mercuryLine(p.x-5.,.62,aa);
        float3 enamel=team*(.27+.60*ref.r+.14*bow-.013*p.x);
        enamel+=silver*(.13*sheen+.15*mercuryLine(lip+2.85,.43,aa));
        return saturate(mix(enamel,live,.115));
    }
    // A bearing turns within the blue collar. The dark lower lip meets
    // the stationary instrument column and remains anchored as bounds vary.
    float3 bearing=silver*(.123+.11*bow+.36*mercuryLine(p.x+3.3,.95,aa));
    bearing*=1.-.60*mercuryLine(lip-1.55,.48,aa);
    bearing+=silver*.29*mercuryLine(lip-.60,.46,aa);
    if (p.y>=15.) {
        // The exposed rim meets the inclined support under the damaged
        // shaft. Retain a dark contact line and a narrow burnished edge.
        if (worn) {
            float seam=p.y-16.55-1.53*bow-.07*p.x;
            bearing+=float3(.41,.35,.28)*mercuryLine(seam+.62,.36,aa);
            bearing*=1.-.58*mercuryLine(seam,.36,aa);
        }
        return saturate(mix(bearing,live,.17));
    }
    float r=length(float2(p.x,(p.y-8.63)*1.83));
    float3 ring=silver*(.22+.39*light+.25*mercuryLine(r-5.22,.64,aa*1.5));
    ring*=1.-.6*mercuryLine(r-3.52,.46,aa);
    // The pale feed cap traverses a 14 x 6.2 ellipse in the original
    // sixteen poses. Both its arm and the rear tilt axis follow that yaw.
    float c,s=sincos((float(phase)-5.58)*.392699082,c);
    float2 feed=float2(7.*s,-4.05+3.08*c);
    float2 hub=float2(-5.08*s,.53-2.25*c);
    float2 at=p-hub;
    float dx=at.x+hub.x*saturate(at.y/9.);
    float3 fork=silver*(.18+.22*light+.28*mercuryLine(dx+1.56,.64,aa));
    fork*=1.-.54*mercuryLine(dx-1.7,.54,aa);
    float cap=length(at);
    float3 axis=silver*(.42+.19*light-.065*(at.x+at.y));
    axis+=.28*mercuryLine(cap-1.91,.53,aa)-.35*mercuryLine(cap-2.79,.46,aa);
    fork=mix(fork,axis,mercuryLine(cap,3.,aa));
    float support=mercuryLine(dx,3.24,aa)*smoothstep(-3.18,-1.96,at.y);
    float3 head=mix(ring,fork,support*(1.-smoothstep(8.7,10.6,p.y)));
    if (p.y<8.5) {
        // Foreshorten the two curved skins together. The original warm
        // inner mesh gives way to a cool, much darker ribbed rear shield.
        float2 tangent=float2(c,-.5*s);
        float len=length(tangent);
        float2 v=p-float2(.34*s,-1.38);
        float u=dot(v,tangent)/(len*len);
        float k=dot(v,float2(-tangent.y,tangent.x))/len;
        float width=2.12+3.26*abs(c);
        float bend=clamp(u*u/148.,0.,1.);
        float band=k-.93*bend;
        float edge=max(abs(band)-width,(abs(u)-11.45)*len);
        float facing=smoothstep(-.29,.41,c);
        float warm=smoothstep(.016,.076,ref.g-ref.b);
        float3 panel=mix(float3(.135,.151,.181),float3(.53,.495,.398),.63*facing+.37*warm);
        panel*=.85+.25*bend-.038*p.x-.036*p.y;
        float rib=mercuryLine(abs(u)-6.10,.45,aa/len);
        panel*=1.-.42*rib-.30*mercuryLine(edge+.93,.38,aa);
        panel+=silver*(.22*light+.17*mercuryLine(abs(u)-6.91,.35,aa/len));
        panel+=silver*(.35-.011*p.x)*mercuryLine(edge,.49,aa);
        float cover=1.-smoothstep(3.25,7.64,p.y);
        cover*=1.-support*(1.-facing)*smoothstep(-3.69,-1.35,at.y);
        head=mix(head,panel,cover);
        float2 arm=feed+float2(0.,1.56);
        float2 tip=p-feed;
        float wire=length(tip-arm*clamp(dot(tip,arm)/dot(arm,arm),-1.,0.));
        float exposed=smoothstep(-.41,.08,c)+.9*smoothstep(.017,.085,ref.b-ref.r);
        head=mix(head,silver*(.34+.35*light),mercuryLine(wire,.79,aa)*saturate(exposed));
        float d=length(tip);
        float3 eye=silver*(.73-.19*(tip.x+tip.y)-.44*mercuryLine(d-1.63,.51,aa));
        head=mix(head,eye,mercuryLine(d,1.82,aa));
    }
    return saturate(mix(head,live,.20));
}
)metal"
// GASPST_B is the powered 33 x 36 overlay, anchored to (1,34).
// Five neon tubes, plus seven independent pairs of pearl signal lamps.
// These bit fields measure the warm centre column of each tube per draw.
// Rows run downwards from each machined cap. The source actor still owns
// the exact silhouettes, including asymmetric caps and unlit gaps.
R"metal(
constant ushort mercuryHot[]={
    0xc01eu,0x3806u,0x7ffeu,0x1eu,0x4006u,
    0x78f6u,0x6u,0x6u,0x1feu,0x787eu,
    0x3fe2u,0xe02u,0x2u,0x7ff0u,0x3ffau,
    0xc01eu,0x6u,0x7ffeu,0x7eu,0x4006u,
    0x78f6u,0x6u,0x6u,0x1feu,0x787eu,
    0x3fe2u,0x38e2u,0x2u,0x7ffeu,0x3ffau,
};
constant float4 mercuryTubesAt[]={
    float4(1.75,11.,29.,1.62), float4(7.40,17.,33.,1.43),
    float4(16.,19.,36.,1.87), float4(25.56,17.,33.,1.44), float4(31.19,11.,28.,1.57)
};
inline float3 mercuryTubes(float2 p,uint n,float2 extent,float2 px,float3 live) {
    if (n>=6u || any(extent!=float2(33.,36.)) || any(p<0.) || any(p>=extent))return live;
    uint2 q=uint2(p);
    if (q.y<11u || (q.y==12u && q.x>=15u && q.x<=16u)) {
        // Colour keys 240/242 alternate on two separate circuits.
        bool outer=(q.y==0u && (q.x==6u || q.x==7u || q.x==26u || q.x==27u)) ||
                   (q.y==10u && (q.x==6u || q.x==7u || q.x==24u || q.x==25u));
        bool other=(q.y==5u && (q.x==2u || q.x==3u || q.x==29u || q.x==30u)) || q.y==12u;
        if (!outer && !other)return live;
        bool on=n==4u || (outer ? n==0u : n==2u);
        float2 c=float2(q)+.5;
        c.x=floor(p.x*.5)*2.+1.;
        if (other)c.x=floor((p.x-1.)*.5)*2.+2.;
        if (q.y==5u && q.x<4u)c.x=3.;
        float k=1.-smoothstep(.32,1.04,length((p-c)*float2(.9,1.45)));
        return mix(float3(.40,.46,.59),float3(.84,.93,1.),on ? .57+.43*k : .21*k);
    }
    uint j=q.x<5u ? 0u : q.x<11u ? 1u : q.x<21u ? 2u : q.x<28u ? 3u : 4u;
    float4 lamp=mercuryTubesAt[j];
    if (p.y<lamp.y || p.y>=lamp.z || abs(p.x-lamp.x)>2.44)return live;
    float aa=clamp(max(px.x,px.y)*.51,.113,.67);
    float x=(p.x-lamp.x)/lamp.w;
    float bend=sqrt(saturate(1.-x*x));
    float t=p.y-lamp.y;
    float cap=min(t-.36*(1.-bend),lamp.z-p.y-.35*(1.-bend));
    float pulse=clamp(t-.5,0.,15.);
    uint bit=uint(pulse),m=uint(mercuryHot[5u*n+j]);
    float hot=mix(float((m>>bit)&1u),float((m>>(bit+1u))&1u),fract(pulse));
    float core=mercuryLine(p.x-lamp.x,.411,aa);
    float edge=mercuryLine(p.x-lamp.x+.53*lamp.w,.198,aa*.86);
    float3 glass=float3(.17,.012,.022)+float3(.43,.026,.026)*bend;
    glass+=float3(.59,.098+.433*hot,.05+.126*hot)*core;
    glass+=float3(.21,.144,.105)*edge+float3(.19,.117,.012)*hot*bend;
    float3 metal=float3(.47,.52,.61)*(.18+.55*bend+.70*edge);
    metal*=1.-.72*mercuryLine(cap-1.39,.29,aa);
    return saturate(mix(metal,glass,smoothstep(1.22-aa,1.22+aa,cap)));
}
)metal"
