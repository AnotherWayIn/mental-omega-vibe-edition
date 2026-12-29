// SPDX-License-Identifier: GPL-3.0-or-later

#include <metal_stdlib>
using namespace metal;
struct Input {
    float4 color [[user(locn0)]];
    float2 uv [[user(locn1)]];
};
inline float luma(float3 c) { return dot(c, float3(.24, .67, .09)); }
inline float delta(float3 a, float3 b) { return luma(abs(a - b)); }

// Join like-coloured pixels along a diagonal rather than interpolating
// across it. The triangle weights sum to one, including at texel centres.
inline float3 reconstruct(float3 a, float3 b, float3 c, float3 d, float2 f, float edge) {
    float3 base = mix(mix(a,b,f.x), mix(c,d,f.x), f.y);
    float ad = delta(a,d), bc = delta(b,c);
    float confidence = smoothstep(.028,.22,abs(ad-bc)) * (1.0-smoothstep(.06,.24,min(ad,bc)));
    float w = ad<bc ? min(f.x,f.y)-f.x*f.y : max(f.x+f.y-1.0,0.0)-f.x*f.y;
    return base + (a+d-b-c) * (w * confidence * edge);
}

struct Params { float4 field; float4 world; float4 lights[8]; float4 sources[8]; float4 pressure;
                float4 grid; uchar cards[64]; uchar tiles[512]; };
inline float grain(float2 cell) {
    float3 q=fract(cell.xyx*float3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z)-.5;
}

// The last 32 rows carry instance data, addressed using integer reads.
// Texture coordinates below stay fractional at Retina resolution.
inline uint4 bytesAt(texture2d<float> map,uint2 coord) {
    return uint4(round(map.read(coord)*255.));
}
inline uint2 unpack16(uint4 c) { return c.xz+256u*c.yw; }

inline float3 landscape(texture2d<float> terrain,sampler linearSampler,int tile,float2 world,float3 surface) {
    // Vary the phase gradually, keeping both sides of every tile edge in the
    // same map space. Leave the expansion joints in paving perfectly straight.
    float2 p=world*float2(1.,1.55);
    if (tile!=5) {
        p+=float2(p.y,-p.x)*.19;
        p+=float2(9.,7.)*sin(p.yx*.021)+float2(2.,3.)*sin(p.yx*.057);
    }
    float2 repeat=abs(fract(p/(tile==5 ? 238. : 348.))*2.-1.);
    float2 uv=(float2(tile%3,tile/3)+.016+.968*repeat)/3.;
    float3 detail=terrain.sample(linearSampler,uv,level(0)).rgb;
    constexpr float3 palette[]={
        float3(.82,.87,.94),float3(.34,.39,.12),float3(.74,.51,.29),
        float3(.08,.28,.39),float3(.24,.24,.25),float3(.51,.49,.46),
        float3(.34,.25,.19),float3(.37,.36,.35),float3(.26,.29,.12)};
    float3 base=palette[tile];
    float value=luma(surface);
    float ratio=clamp((value+.06)/(luma(base)+.06),.28,1.75);
    float3 pigment=detail*ratio;
    // Keep theatre light, road paint, coastlines and local elevation shading.
    float3 adapted=surface+(detail-base)*mix(.67,ratio,.66);
    float strength=tile==4 ? .44 : tile==3 ? .67 : tile==0 ? .94 : .68;
    float match=1.-smoothstep(.065,.28,delta(surface,base*ratio));
    if (tile!=0 && tile!=3) strength*=.50+.50*match;
    return mix(surface,mix(adapted,pigment,.38*match),strength*smoothstep(.02,.21,value));
}
// Continuous, world-anchored pools of sunlight. The same field illuminates
// exposed terrain and the ground visible through cutouts in the sprite atlas.
inline float sunlight(float2 world) {
    float2 p=world*float2(.009,.014);
    float2 warp=sin(p.yx*float2(.89,.74)+p*float2(.53,-.37));
    float2 broad=sin(p+1.36*warp);
    float fine=sin(2.61*p.x-1.92*p.y+2.1*warp.x+warp.y);
    return smoothstep(-.88,.81,dot(broad,float2(.63,.47))+.23*fine);
}
inline float3 outdoor(float3 albedo,float2 world,int tile) {
    float value=luma(albedo);
    float lift=smoothstep(.032,.29,value);
    float sun=sunlight(world);
    float3 base=albedo;
    if (tile==0) {
        // Keep the blue of a winter shadow. Open snow picks up more sky.
        float ice=smoothstep(.07,.46,value);
        base=mix(albedo,float3(value)*float3(.97,1.02,1.085),.33*ice);
        base+=ice*(1.-saturate(base))*float3(.16,.15,.145);
    } else if (tile==3) {
        base=albedo*float3(.68,.98,1.04)+lift*float3(.002,.041,.041);
    } else {
        // Separate olive grass from sandstone. Only grade the soil pigment,
        // leaving cool road paint and neutral paving at their original hue.
        float yellow=smoothstep(.035,.26,min(albedo.r,albedo.g)-albedo.b);
        float grass=smoothstep(-.115,.052,albedo.g-albedo.r);
        float3 dry=float3(1.04,.91,.692);
        float3 green=float3(.75,.912,.57);
        float3 mineral=albedo*float3(.46,.46,.55)+value*mix(dry,green,grass)*.53;
        base=mix(albedo,mineral,yellow);
        base+=float3(-.038,.009,.033)*yellow*grass;
    }
    float3 sky=float3(.762,.825,.95);
    float3 beam=float3(1.097,1.075,1.025);
    float3 exposed=base*mix(sky,beam,sun);
    exposed+=float3(.017,.024,.05)*(1.-sun)*(1.-value);
    return mix(albedo,exposed,lift);
}
inline float4 miniature(texture2d<float> sheet,sampler filter,float2 uv,float2 radius) {
    // A rotated four-tap footprint reduces shimmer on helmets and roof lines.
    float2 a=radius*float2(.36,.13), b=radius*float2(-.13,.36);
    return .25*(sheet.sample(filter,uv+a,level(0))+sheet.sample(filter,uv-a,level(0))+
                sheet.sample(filter,uv+b,level(0))+sheet.sample(filter,uv-b,level(0)));
}
// All bounds are in texels. Limit the entire filter footprint to this cell,
// including the outer samples when rendering a tiny distant unit.
inline float4 detail(texture2d<float> bank,sampler smp,uint id,float2 q,float2 pixel) {
    if (id>=368 || any(q<0.) || any(q>1.)) return float4(0.);
    float2 low=float2(unpack16(bytesAt(bank,uint2(2*id,0))));
    float2 high=float2(unpack16(bytesAt(bank,uint2(2*id+1,0))));
    float2 texel=1./float2(bank.get_width(),bank.get_height());
    float2 r=(high-low)*min(pixel,.28);
    float2 at=clamp(mix(low,high,q),low+r*.37,high-r*.37);
    return miniature(bank,smp,texel*(at+.5),texel*r);
}
inline float4 over(float4 top,float4 base) {
    return top+base*(1.-top.a);
}
inline float2 structureOrigin(texture2d<float> sheet,uint cell) {
    if (cell>=144u) {
        uint4 packed=bytesAt(sheet,uint2(256u+cell,1279u));
        return float2(packed.x*16u,packed.y+packed.z*256u);
    }
    uint s=cell-16u;
    uint2 tile=s<32u ? uint2(4u+s%8u, s/8u) : uint2((s-32u)%12u,4u+(s-32u)/12u);
    return 320.*float2(tile)+160.;
}
inline float4 inlay(texture2d<float> sheet,sampler smp,uint cell,float2 uv,float2 pixel) {
    if (any(uv<0.) || any(uv>1.)) return float4(0.);
    float2 center=structureOrigin(sheet,cell);
    float2 dim=float2(bytesAt(sheet,uint2(cell,1279u)).xy);
    float2 r=2.*dim*min(pixel,.28);
    float2 reach=max(dim-.5-r*.37,0.);
    float2 pos=center+clamp((2.*uv-1.)*(dim-.5),-reach,reach);
    return miniature(sheet,smp,pos/3840.,r/3840.);
}
// Project an independent half span in each direction. The central
// material is periodic every map cell (30,15). End and corner posts
// belong to a fixed map point regardless of the current tight crop.
inline float4 rail(texture2d<float> sheet,sampler smp,uint variant,float2 pt,float slope,
                   float2 pixel) {
    constexpr float4 strip[]={
        float4( 5.0, 3.08,-51.,19.), float4(-4.5, 1.95,38.,14.),
        float4(-4.0,-.67, 49.,14.), float4( 7.5,-2.75,-30.,11.)};
    // Map rise intercept, vertical scale, seam phase and period. The
    // last style has two sets of closely spaced ribs in each tile.
    constexpr float4 run[]={
        float4( 5.,82.,15.,30.), float4(5.,76.,18.,30.),
        float4(-3.,83.,15.,30.), float4(5.,73.,7.5,15.)};
    float4 s=strip[variant], t=run[variant];
    float along=slope*pt.x;
    float u=fract((along-t.z)/t.w)-.5;
    float2 pitch=s.zw/float2(175.,95.);
    float2 uv=.5+s.xy/float2(175.,95.)+u*pitch;
    uv.y+=(pt.y-.5*along-t.x)/t.y;
    float2 footprint=pixel*float2(abs(pitch.x)/t.w,1./t.y);
    float4 a=inlay(sheet,smp,145u+variant,uv,footprint);
    // Only the last two source texels on either side need a second
    // sample. At the wrap the taps exchange places at equal weight.
    float inset=(.5-abs(u))*abs(s.z);
    if (inset>=2.) return a;
    float4 b=inlay(sheet,smp,145u+variant,uv-sign(u)*pitch,footprint);
    return mix(a,b,smoothstep(-2.,2.,-inset));
}

inline float4 fortification(texture2d<float> sheet,sampler smp,uint style,uint links,uint damage,
                            float2 q,float2 size,float2 pixel) {
    const uint cell=uint4(23u,59u,88u,114u)[style];
    uint start=512u+48u*style;
    uint4 dims=bytesAt(sheet,uint2(start+damage*16u+links,1279u));
    uint4 single=bytesAt(sheet,uint2(start,1279u));
    single.w=bytesAt(sheet,uint2(start+192u,1279u)).x;
    float2 pt=q*size+float2(dims.xy)-128.;
    float2 uv=(pt+128.-float2(single.xy))/max(float2(single.zw),1.);
    float4 post=inlay(sheet,smp,cell,uv,pixel/float2(single.zw));
    if (style==1u && post.a>.05) {
        // At play size the stone post's original trim was less than one
        // pixel and fell off the shaded side of the cap. Continue that
        // angled band around both faces, inside its existing silhouette.
        float2 cap=.5+uv*float2(69.,75.);
        float side=cap.x-34.8;
        float across=cap.y-24.2+.43*abs(side);
        float strap=(1.-smoothstep(1.63,2.65,abs(across)))*
                    (1.-smoothstep(11.0,12.4,abs(side)));
        float sheen=(side>0. ? .64 : .96)-.075*across;
        post.rgb=mix(post.rgb,post.a*float3(sheen,.035,.028),strap);
    }
    if (damage==2u && !links && (style==1u || style==2u) && post.a>.25) {
        // The broken, isolated post has lost its cap. A short remnant
        // of the house strap stays along the two surviving faces.
        float face=pt.x+.6;
        float hem=pt.y-9.+.45*abs(face);
        float chip=1.-smoothstep(1.3,1.65,abs(hem));
        chip*=1.-smoothstep(6.4,7.4,abs(face));
        chip*=smoothstep(.12,.89,abs(face-3.7-.4*hem));
        float light=(face<0. ? .91 : .68)-.095*hem;
        post.rgb=mix(post.rgb,post.a*float3(light,.055,.031),chip);
    }
    if (!links) return post;
    if (links==5u || links==10u) return rail(sheet,smp,style,pt,links==5u ? -1.:1.,pixel);
    float4 ink=float4(0.);
    if ((links&1u) && pt.x>=0.) ink=rail(sheet,smp,style,pt,-1.,pixel);
    if ((links&8u) && pt.x<=0.) ink=rail(sheet,smp,style,pt,1.,pixel);
    ink=over(post,ink);
    if ((links&4u) && pt.x<=-9.) ink=over(rail(sheet,smp,style,pt,-1.,pixel),ink);
    if ((links&2u) && pt.x>=9.) ink=over(rail(sheet,smp,style,pt,1.,pixel),ink);
    return ink;
}
inline float4 rampart(texture2d<float> bank,sampler smp,uint links,uint flags,float2 q,float2 pixel) {
    uint type=flags>>4, damage=flags&15u;
    float2 flipped=float2(1.-q.x,q.y);
    if (type==3) return detail(bank,smp,364+(links&1u),q,pixel);
    if (type==4) return detail(bank,smp,366+(links>>1),links&1u ? flipped:q,pixel);
    if (type==5) {
        links=links==0 ? 9u : links==1 ? 10u : 5u;
        type=0;
    }
    uint first=352+4*type;
    if (!links) return detail(bank,smp,first+2,q,pixel);
    if (links==9 && !damage) return detail(bank,smp,first+1,q,pixel);
    uint panel=first+(damage ? 3 : 0);
    if (links==5) return detail(bank,smp,panel,q,pixel);
    if (links==10) return detail(bank,smp,panel,flipped,pixel);
    // The original bounding box tightens around end posts and bends.
    // Rebuild each half-span, projecting rear arms before front arms.
    float left=(links&12u) ? 0. : .39, right=(links&3u) ? 1. : .61;
    float top=(links&9u) ? 0. : .20, bottom=(links&6u) ? 1. : .80;
    float2 pt=mix(float2(left,top),float2(right,bottom),q);
    float4 a=detail(bank,smp,panel,pt,pixel);
    float4 b=detail(bank,smp,panel,float2(1.-pt.x,pt.y),pixel);
    float4 ink=float4(0.);
    if ((links&1u) && pt.x>=.46) ink=a;
    if ((links&8u) && pt.x<=.54) ink=over(b,ink);
    if (type!=1) ink=over(detail(bank,smp,first+2,(pt-.5)/float2(.245,.70)+.5,pixel),ink);
    if ((links&4u) && pt.x<=.54) ink=over(a,ink);
    if ((links&2u) && pt.x>=.46) ink=over(b,ink);
    return ink;
}

// Static roofs, turrets and damaged walls without an atlas entry. Restrict
// the curved surface to the visible building. Shroud, live attachments and
// passing units cannot provide paint or normals for a neighbouring roof.
inline float3 redrawStructure(float4 c,float4 L,float4 R,float4 T,float4 B,float4 diagonal,
                              float2 v,float density,float3 shaded) {
    float3 m=c.rgb;
    float3 l=L.a==c.a?L.rgb:m, r=R.a==c.a?R.rgb:m;
    float3 t=T.a==c.a?T.rgb:m, b=B.a==c.a?B.rgb:m;
    float3 h=v.x<0.?l:r, k=v.y<0.?t:b;
    float3 d=diagonal.a==c.a ? diagonal.rgb : (h+k)*.5;
    float2 f=abs(v);
    // A long diagonal often crosses just the far corner of a texel.
    // Interpolate along that line, retaining the existing exposure pass.
    float3 patch=reconstruct(m,h,k,d,f,1.);
    float3 curveX=l+r-2.*m, curveY=t+b-2.*m;
    float3 curve=curveX*f.x*(1.-f.x)+curveY*f.y*(1.-f.y);
    patch-=clamp(.28*curve,-.035,.035);
    float2 gradient=.5*float2(luma(r-l),luma(b-t))+
                    v*float2(luma(curveX),luma(curveY));
    float slope=clamp(dot(gradient,float2(.35,.69)),-.25,.25);
    float ridge=clamp(-luma(curve),-.16,.16);
    float3 surface=patch+clamp(shaded-m,-.08,.08)*.34;
    surface+=float3(1.,.95,.86)*max(0.,slope)*.27+.21*ridge;
    surface*=1.+min(slope,0.)*.43;
    return mix(shaded,surface,.78*density);
}

// Separable cubic corrections to the four centre taps. A 12-tap cross
// handles photographic details without blurring the diagonal queue clock.
// Neither a neighbouring portrait nor the caption contributes a sample.
inline float3 portraitColor(texture2d<float> tex,float2 pixel,float2 uv,float2 f,
                            float3 a,float3 b,float3 c,float3 d) {
    float edge=min(min(uv.x,60.-uv.x),min(uv.y,36.-uv.y));
    float3 nearest=f.y<.5 ? (f.x<.5?a:b):(f.x<.5?c:d);
    constexpr float3 lift=float3(.014,.024,.04);
    if (edge<=.5) return saturate(nearest+lift);
    float2 origin=pixel-uv;
    float2 q=floor(pixel-.5)+.5;
    float2 p=clamp(q,origin+.5,origin+float2(58.5,34.5));
    float2 lo=max(q-1.,origin+.5), hi=min(q+2.,origin+float2(59.5,35.5));
    float3 l=mix(tex.read(uint2(lo.x,p.y)).rgb,tex.read(uint2(lo.x,p.y+1.)).rgb,f.y);
    float3 r=mix(tex.read(uint2(hi.x,p.y)).rgb,tex.read(uint2(hi.x,p.y+1.)).rgb,f.y);
    float3 t=mix(tex.read(uint2(p.x,lo.y)).rgb,tex.read(uint2(p.x+1.,lo.y)).rgb,f.x);
    float3 u=mix(tex.read(uint2(p.x,hi.y)).rgb,tex.read(uint2(p.x+1.,hi.y)).rgb,f.x);
    float3 left=mix(a,c,f.y), right=mix(b,d,f.y);
    float3 top=mix(a,b,f.x), bottom=mix(c,d,f.x);
    float2 weight=.5*f*(1.-f);
    float3 curvature=weight.x*mix(l-2.*left+right,left-2.*right+r,f.x)
                    +weight.y*mix(t-2.*top+bottom,top-2.*bottom+u,f.y);
    float3 patch=reconstruct(a,b,c,d,f,.96)-curvature;
    // Limit overshoot at white numerals and the boundaries of black masks.
    float3 floorColor=min(min(a,b),min(c,d)), ceiling=max(max(a,b),max(c,d));
    patch=clamp(patch,floorColor-.025,ceiling+.025);
    float detail=clamp(luma(patch-.25*(l+r+t+u)),-.16,.16);
    patch+=.19*detail;
    patch=mix(float3(luma(patch)),patch,1.065);
    return saturate(mix(nearest,patch,smoothstep(.5,1.5,edge))+lift);
}

// The radar carries one-pixel team pips and a camera outline. Reconstruct
// low-contrast terrain, keeping high-contrast markers on their own texel.
inline float3 radarColor(float3 a,float3 b,float3 c,float3 d,float2 f) {
    float3 centre=f.y<.5 ? (f.x<.5?a:b):(f.x<.5?c:d);
    if (all(centre==0.)) return centre;
    float3 range=max(max(a,b),max(c,d))-min(min(a,b),min(c,d));
    float mark=smoothstep(.18,.55,max(range.r,max(range.g,range.b)));
    float3 value=mix(reconstruct(a,b,c,d,f,1.),centre,mark);
    value=mix(float3(luma(value)),value,1.21);
    return saturate(value*float3(1.,1.035,1.085)+.013);
}

// Rebuild the paths between the current frame's palette regions at drawable
// resolution. Never use a neighbour behind the fog as a pigment or light.
inline float3 redrawFrame(float4 c, float4 L,float4 R,float4 T,float4 B,float4 corner,
                          float2 v,float2 footprint,int tag,float3 base) {
    float4 H=v.x<0.?L:R, V=v.y<0.?T:B;
    float4 J=v.x<0.?R:L, K=v.y<0.?B:T;
    float3 body=c.rgb;
    float2 f=abs(v);
    float aa=clamp(max(footprint.x,footprint.y)*.65,.16,.5);
    float dh=delta(H.rgb,body), dv=delta(V.rgb,body);
    bool hx=H.a==c.a, vy=V.a==c.a;
    // A quadratic join at a two-sided corner, a straight segment on a
    // single side. Suppress a join on solitary wires, spokes and barrels.
    float2 walls=float2(hx?smoothstep(.032,.16,dh):1.,vy?smoothstep(.032,.16,dv):1.);
    float join=walls.x*walls.y*(1.-smoothstep(.035,.21,delta(H.rgb,V.rgb)));
    join*=smoothstep(.04,.19,min(delta(J.rgb,H.rgb),delta(K.rgb,V.rgb)));
    float2 d=.5-f;
    float radius=join*.46;
    float2 arc=max(radius-d,0.);
    float edge=min(min(d.x,d.y),radius-length(arc));
    edge=mix(min(d.x,d.y),edge,smoothstep(.01,.12,radius));
    float3 nearInk=d.x<d.y?H.rgb:V.rgb;
    float3 outside=mix(nearInk,(H.rgb+V.rgb)*.5,join);
    float cover=smoothstep(-aa,aa,edge);
    float seam=max(walls.x*smoothstep(.28,.5,f.x),walls.y*smoothstep(.28,.5,f.y));
    float3 Lc=L.a==c.a?L.rgb:body*.42, Rc=R.a==c.a?R.rgb:body*.42;
    float3 Tc=T.a==c.a?T.rgb:body*.42, Bc=B.a==c.a?B.rgb:body*.42;
    // A height field across the actual moving plates gives a stable surface
    // normal. Coordinates stay local to a texel, even during camera pans.
    float2 g=float2(luma(Rc-Lc),luma(Bc-Tc));
    float2 bend=float2(luma(Lc+Rc-2.*body),luma(Tc+Bc-2.*body));
    float3 n=normalize(float3(-2.3*(g+v*bend),1.));
    float3 key=normalize(float3(-.43,-.71,.78));
    float diffuse=dot(key,n)-key.z;
    float gloss=pow(saturate(dot(n,normalize(key+float3(0.,0.,1.)))),20.);
    float lum=luma(body), relief=lum-.25*luma(Lc+Rc+Tc+Bc);
    // Fit a smooth colour patch between the four surrounding palette
    // samples. Diagonals detected by the two opposing pairs share a
    // tangent. Give the original high frequency detail a smaller weight
    // than the reconstructed surface, especially on a Retina drawable.
    float3 patch=reconstruct(body,H.rgb,V.rgb,corner.rgb,f,1.);
    float3 fill=mix(patch,base,.18);
    float2 ridge=abs(g);
    float3 connected=ridge.x>ridge.y?(Tc+Bc)*.5:(Lc+Rc)*.5;
    float agreement=1.-smoothstep(.038,.21,delta(connected,fill));
    fill=mix(fill,connected,.21*agreement);
    float2 coord=v-.12*normalize(g+float2(.000001));
    float convexity=saturate(4.*relief);
    float highlight=exp2(-18.*dot(coord,coord))*convexity;
    float3 light=float3(.77,.91,1.);
    float3 warm=float3(1.,.84,.56);
    float exposed=smoothstep(.014,.12,lum);
    if (tag==112 || tag==128 || tag==144) {
        // Brushed hulls, rolled armour edges, inset joints and specular
        // fasteners follow the assembled turret, gun, nacelles and wheels.
        float3 paint=mix(float3(lum),fill,1.12);
        float convex=smoothstep(.028,.17,relief);
        float inset=smoothstep(.03,.17,-relief);
        float bevel=exp2(-64.*(edge-.135)*(edge-.135))*max(walls.x,walls.y);
        float stud=(1.-smoothstep(.075,.20,length(v+.045)))*convex;
        float lens=smoothstep(.22,.54,max(body.r,max(body.g,body.b))-lum);
        float shine=(tag==128?.25:.17)*(gloss-.12)*smoothstep(.07,.46,lum);
        // Break up long serrated lines into lit and shaded facets. The
        // projected gradient determines each panel's angle and curvature.
        float strength=smoothstep(.045,.24,length(g));
        float3 normal=normalize(float3(g,.18));
        float tangent=dot(v,float2(-normal.y,normal.x));
        float sweep=dot(v,normal.xy);
        float shoulder=exp2(-44.*(sweep+.21)*(sweep+.21));
        float lip=exp2(-39.*(sweep-.19)*(sweep-.19));
        float groove=exp2(-105.*tangent*tangent)*strength*inset;
        paint*=1.+.32*diffuse-.11*inset-.055*seam-.16*groove-.16*lip*strength;
        paint+=light*(shine+.09*stud+.09*bevel*convex+.15*highlight+.085*shoulder*strength)+warm*.065*max(0.,diffuse);
        paint+=lens*body*(.07+.18*stud);
        fill=paint;
    } else if (tag==160) {
        // Preserve original projectile paths and animation timing. Bright
        // regions form a thin core with a softer coloured corona.
        float hot=smoothstep(.36,.9,max(body.r,max(body.g,body.b)));
        float core=smoothstep(.026,.19,relief)*exp2(-4.*dot(v,v));
        fill+=hot*core*(.14+.48*body)*(1.-fill)+.15*diffuse*fill;
    } else {
        // Soft materials and biological SHP vehicles use a broader rim.
        fill=mix(float3(lum),fill,1.10);
        fill+=.25*diffuse*body+.15*relief*light+.065*max(diffuse,0.)*warm;
    }
    return mix(base,mix(outside,fill,cover),.5+.5*exposed);
}

inline float stroke(float2 p,float2 a,float2 b,float width,float aa) {
    float2 dir=b-a;
    float t=saturate(dot(p-a,dir)/max(dot(dir,dir),.000001));
    return 1.-smoothstep(width-aa,width+aa,length(p-a-t*dir));
}
inline float2 projectBone(float3 joint,float2 axis) {
    // Forward, lateral, height. A foreshortened ground plane and vertical
    // lift distinguish a swinging foot from a planted one.
    return float2(.5,.92)+float2(dot(joint.xy,axis.xy),
                                  .48*dot(joint.xy,float2(-axis.y,axis.x))-joint.z);
}
__attribute__((noinline)) float3 specialistFrame(float2 uv,float2 pixel,uint seq,float cycle,uint cell,
                              float3 src,float3 fabric,float dye,float3 team,bool overlay) {
    uint action=(seq&63u)-1u, facing=(seq>>6)&7u;
    int role=int(cell/4)-4;
    bool human=role<32;
    float aa=clamp(.58*max(pixel.x,pixel.y),.005,.075);
    float turn=float(facing)*.785398163;
    float2 axis=float2(sin(turn),cos(turn));
    float2 forward=float2(axis.x,-.48*axis.y);
    float theta=cycle*6.2831853;
    float swing=sin(theta),lift=cos(theta);
    float energy=smoothstep(.035,.14,luma(src));
    float3 ice=float3(.47,.82,1.), brass=float3(1.,.73,.32);
    float3 trim=any(team>0.)?team:ice;
    bool low=action==2 || action==6 || action==8 || action==41;
    bool water=action>=16 && action<=22;
    bool flight=action>=23 && action<=26;
    bool falling=(action>=11 && action<=15) || action==20 || action==21 || (action>=34 && action<=36);
    bool firing=action==4 || action==8 || action==22 || action==26 || action==29 || action==40 || action==41;
    bool stride=action==3 || action==37 || action==39;
    // The source mask supplies the precise equipment, weapon and body
    // outline on every frame, including campaign-only image substitutions.
    // Use the role artwork for fabric grain, never as a replacement pose.
    float3 rgb=src;
    float pigment=saturate(1.-3.*(max(src.r,max(src.g,src.b))-min(src.r,min(src.g,src.b))));
    float3 cloth=fabric*(luma(src)+.08)/(luma(fabric)+.08);
    // Attach the painted head, pack and torso to the moving hips. The
    // lower body is drawn from projected joints and the source silhouette.
    // Restrict the kit to poses that actually have an upright spine.
    float torso=0.;
    if (human && !falling && !low && !water && (action<=4 || action==9 || action==10 ||
                flight || action==32 || action==33 || action>=37)) {
        float waist=stride?.55:flight?.67:.48;
        torso=1.-smoothstep(waist-.12,waist+.13,uv.y);
        if (firing || action==38 || action==32 || action==39) torso*=1.-smoothstep(.24,.52,uv.y);
    }
    // Due south has no portrait cell of its own. Keep that pose and
    // weapon angle from the actual south-facing frame.
    if (facing==4) torso*=.27;
    // Only validated free ground may receive a silhouette extension.
    if (overlay && !(human && stride)) return mix(src,fabric,torso*dye);
    float3 extension=mix(src,fabric,torso*dye);
    rgb=mix(src,cloth,dye*pigment*(human?.37:.23));
    rgb=mix(rgb,fabric,torso*dye*.97);
    if (human && stride) {
        for (int leg=0;leg<2;++leg) {
            float sign=leg==0?1.:-1.;
            float reach=sign*swing*(action==37?.285:action==39?.14:.205);
            float3 hip=float3(.0,sign*.083,.38+.022*abs(swing));
            float3 ankle=float3(reach,sign*.094,.04+.115*max(sign*lift,0.));
            float3 lower=ankle-hip;
            // Two equal links of length .23. Project the knee bend in
            // the direction of travel, perpendicular to the hip-ankle line.
            float3 knee=(hip+ankle)*.5+normalize(float3(-lower.z,0.,lower.x))*
                        sqrt(max(.0,.0529-dot(lower,lower)*.25));
            float2 a=projectBone(hip,axis), b=projectBone(knee,axis), c=projectBone(ankle,axis);
            float plate=stroke(uv,a,b,.061,aa);
            float boot=stroke(uv,b,c,.052,aa);
            float pad=stroke(uv,b,b+forward*.035,.057,aa);
            float lace=stroke(uv,mix(b,c,.56),mix(b,c,.68),.045,aa);
            float sole=stroke(uv,c,c+forward*.107,.046,aa);
            float2 bias=float2(.023,.012);
            float shin=stroke(uv+bias,b,c,.023,aa);
            float buckle=stroke(uv+bias,b,b+forward*.032,.018,aa);
            float side=.91+.15*sign*axis.x;
            float3 leather=side*(rgb*.49+float3(.055,.064,.08));
            float3 pants=side*(mix(rgb,cloth,dye*.32)+.085*trim);
            rgb=mix(rgb,pants,plate*.89);
            rgb=mix(rgb,leather,saturate(boot+sole));
            rgb+=ice*(.15*pad+.12*lace+.11*shin+.19*buckle);
            rgb+=brass*.09*stroke(uv+bias,a,b,.014,aa);
            if (overlay) {
                float3 clothTone=mix(float3(.105,.123,.149)+.084*trim,fabric,dye*.63);
                float3 gaiter=float3(.046,.053,.066)+.17*clothTone;
                float3 material=mix(clothTone*side,gaiter,saturate(boot+sole));
                material+=ice*(.15*pad+.12*lace+.11*shin+.19*buckle);
                extension=mix(extension,material,max(plate,max(boot,sole)));
            }
        }
    }
    if (overlay) return extension;
    if (!human && role!=39) {
        // Fur and feather strands follow the local sweep of the back. The
        // underlying limb and wing poses come from the correct species.
        float tilt=(uv.y-.54)*.65+.07*swing;
        float2 hair=float2(uv.x+tilt*uv.y,uv.y-.23*uv.x);
        float fibres=grain(floor(hair*float2(63.,27.)));
        float crest=1.-smoothstep(.08,.47,uv.y);
        rgb+=fibres*.09*(.36+rgb)+crest*float3(.08,.071,.04);
        if (role==35 || role==34) rgb+=ice*(.06+.025*lift)*max(0.,sin(uv.x*51.+uv.y*14.));
    }
    if (human && low) {
        float crawl=action==6?swing:.0;
        float2 shoulder=float2(.5,.52)+forward*(.13+.04*crawl);
        float2 elbow=shoulder+float2(.0,.20)+forward*(.13-.105*crawl);
        rgb+=trim*.11*stroke(uv,shoulder,elbow,.069,aa);
        rgb+=ice*.09*stroke(uv,elbow,elbow+forward*.19,.034,aa);
    }
    if (human && (action==27 || action==28 || action==29 || action==30 || action==31)) {
        float unfold=action==27?cycle:action==31?1.-cycle:1.;
        float2 hinge=float2(.5,.54);
        float2 reach=float2(.09+.24*unfold,.35-.10*unfold);
        float seam=stroke(uv,hinge,hinge+reach,.022,aa)+stroke(uv,hinge,hinge+float2(-reach.x,reach.y),.022,aa);
        rgb+=seam*.11*ice;
    }
    if (human && (action==32 || action==38 || action==39)) {
        float2 grip=float2(.5,.45)+forward*.16;
        float2 aim=action==32?float2(.19,-.37):action==38?float2(.31,.16-.26*lift):float2(.22,-.07);
        rgb+=brass*.16*stroke(uv,grip,grip+aim,.027,aa);
        rgb+=ice*.1*stroke(uv,grip+aim*.72,grip+aim,.05,aa);
    }
    if (flight || action==33 || (role==35 && stride)) {
        float vent=exp2(-52.*dot(uv-float2(.5,.78),uv-float2(.5,.78)));
        rgb+=ice*vent*(human && flight?.18:.07)*(.74+.26*lift);
    }
    if (water) {
        float wave=uv.y-.78-.054*sin(uv.x*12.+theta);
        rgb=mix(rgb,rgb*float3(.64,.89,1.05),smoothstep(-.06,.085,wave));
        rgb+=ice*.18*(1.-smoothstep(.009,.03+aa,abs(wave)));
    }
    if (firing) {
        float2 muzzle=float2(.5,low?.48:.39)+forward*(.41-.075*max(lift,0.));
        float shine=exp2(-31.*dot(uv-muzzle,uv-muzzle));
        float3 light=role==5 || role==6 || role==15?float3(.94,.54,1.):role==11 || role==18?ice:brass;
        rgb+=light*shine*(.07+.19*max(lift,0.));
    }
    if (falling) rgb*=1.-.19*cycle;
    return mix(src,rgb,energy);
}

inline float2 hubUV(float2 q,float2 center,float2 scale,float angle) {
    float2 d=(q-center)/scale;
    float r=dot(d,d);
    if (r>=1.) return q;
    float a=angle*(1.-smoothstep(.79,1.,r));
    return center+scale*(d*cos(a)+float2(-d.y,d.x)*sin(a));
}
inline float2 machineryUV(float2 q,uint cell,uint frame) {
    switch (cell) {
        case 56u: {
            // Two pistons run half a stroke apart. Keep their housings fixed.
            float2 d=q-float2(.538,.728);
            if (q.x>.605) d=q-float2(.658,.664);
            d/=float2(.062,.115);
            float stroke=sin(.523599*float(frame))*(q.x>.605?-1.:1.);
            q.y+=.016*stroke*(1.-smoothstep(.19,1.,dot(d,d)));
            return q;
        }
        case 109u: {
            // The small scanner rocks on its existing roof pivot.
            float2 d=(q-float2(.47,.102))/float2(.152,.226);
            q.x+=.016*sin(float(frame)*.19635)*(1.-smoothstep(.24,1.,dot(d,d)));
            return q;
        }
        case 126u: {
            // The two roof fans turn in opposite directions.
            float a=.206*float(frame%3u);
            q=hubUV(q,float2(.473,.298),float2(.046,.032),a);
            return hubUV(q,float2(.602,.198),float2(.053,.034),-a);
        }
        case 131u: {
            // The airfield top sweeps through eight shallow tilts. Only
            // move the reflector, leaving its post and tower in place.
            float tilt=-.052*cos(.78539816*float(frame));
            return hubUV(q,float2(.077,.146),float2(.042,.092),tilt);
        }
        case 129u: return hubUV(q,float2(.513,.107),float2(.113,.071),.115*float(frame%5u));
        case 104u: return hubUV(q,float2(.485,.652),float2(.087,.063),.112*float(frame%5u));
        default: return q;
    }
}
inline float3 machineryLight(float3 body,float3 source,float2 q,uint cell,uint frame) {
    float t=float(frame);
    float3 glow=0;
    if (cell==17u) {
        // Heat from the centre coil stays amber for every house.
        float2 d=(q-float2(.496,.418))/float2(.12,.065);
        float hot=saturate(1.-dot(d,d));
        glow=hot*(.13+.12*sin(t*.785398))*float3(1.,.52,.12);
    } else if (cell==144u) {
        // Light only the inset runway lamps, independent of house trim.
        float white=smoothstep(.39,.76,min(source.r,min(source.g,source.b)));
        float scan=fract(.8+q.x-(t/15.))-.5;
        glow=white*exp2(-94.*scan*scan)*float3(.31,.27,.20);
    } else if (cell>=160u && cell<=163u) {
        // Each native charge level is held for two ticks. The second
        // intensifies only the live ionized gas, leaving the arms dark.
        float spark=smoothstep(.10,.33,source.b-source.g)*smoothstep(.33,.8,source.b);
        glow=spark*float3(.13,.17,.30)*(.35+.65*float(frame&1u));
    } else if (cell==149u) {
        float2 p=(q-float2(.49,.505))/float2(.33,.316);
        float light=saturate(1.-dot(p,p));
        glow=light*float3(.22,.25,.48)*(.48+.37*cos(t*.897598 + 3.*p.x));
    } else if (cell==35u) {
        float band=smoothstep(.055,.35,source.g-max(source.r,source.b));
        float flash=smoothstep(.05,.30,source.b-source.r)*smoothstep(.45,.80,source.b);
        float energy=.5+.5*sin(t*1.57+q.y*20.);
        glow+=float3(.12,.54,.13)*band*energy;
        glow+=float3(.32,.52,1.)*flash*(1.-energy)*.43;
    } else if (cell==43u) {
        // Specular sweep on the three scanning reflectors follows their
        // 20-stage rotation, including a frozen pose under low power.
        float turn=t*.3141593;
        float2 arc=q-float2(.22,.224);
        if (q.y>=.32 && q.x<.66) arc=q-float2(.335,.424);
        else if (q.x>.575) arc=q-float2(.727,.246);
        float sweep=arc.x-.152*sin(turn);
        float hit=saturate(1.-dot(arc*float2(4.,9.),arc*float2(4.,9.)));
        glow=hit*exp2(-174.*sweep*sweep)*float3(.30,.35,.39)*smoothstep(.09,.42,source.b);
    } else if (cell==47u) {
        // The coloured glass and two electrodes are part of the housing.
        // The discharge between them is animated, with the original gaps.
        float2 d=(q-float2(.536,.354))/float2(.186,.207);
        float pulse=.14+.105*sin(t*.992);
        glow+=float3(.4,.60,1.)*pulse*saturate(1.-dot(d,d));
        if (q.y>.44 && q.y<.758 && q.x>.23 && q.x<.72) {
            float u=(q.y-.44)/.318;
            float fall=smoothstep(0.,.33,u)*(1.-smoothstep(.8,1.,u));
            float dx=(q.x-.522)+.123*u;
            float kink=.048*sin(u*14.+t*2.31)+.021*sin(u*37.+t);
            float e=min(abs(dx-kink),abs(dx+.067+.6*kink));
            glow+=float3(.45,.54,1.)*fall*(.3*exp2(-58.*dx*dx)+
                  1.45*exp2(-140.*e))*(.82+.18*sin(t*2.31));
        }
    } else if (cell==49u || cell==42u || cell==40u || cell==52u) {
        float lamp=smoothstep(.64,.88,source.r)*smoothstep(.08,.35,source.g-source.b);
        glow=lamp*float3(.6,.32,.1)*(.5+.5*sin(t*1.57));
    } else if (cell==54u || cell==72u || cell==143u) {
        // The visible interior of each cooling tower carries hot metal.
        float molten=smoothstep(.34,.65,source.r-source.b)*smoothstep(.2,.51,source.g);
        float high=1.-smoothstep(.24,.65,q.y);
        glow=molten*high*float3(1.,.45,.11)*(.43+.28*cos(t*1.7+q.x*13.));
    } else if (cell==56u) {
        float white=smoothstep(.25,.56,min(source.r,source.b));
        float strip=smoothstep(.47,.54,q.x)*(1.-smoothstep(.69,.74,q.x));
        float y=q.y+.52*q.x-1.+.018*cos(.523599*t);
        glow=white*strip*exp2(-1200.*y*y)*float3(.21,.2,.16);
    } else if (cell==57u) {
        float2 d=(q-float2(.501,.215))/float2(.174,.216);
        float r2=dot(d,d);
        if (r2>=1.21) return body;
        // Same enclosure and pipe geometry in the cool, warming and
        // ready states. Keep the real, reflected highlights on the glass.
        float strength=smoothstep(.065,.946,t/63.);
        float lift=sqrt(saturate(1.-r2));
        float high=smoothstep(.45,.89,min(source.g,source.b));
        float rim=1.-smoothstep(.20,1.,lift);
        float lamp=smoothstep(.13,.57,source.r-max(source.g,source.b));
        // A smoked-glass enclosure, reflecting sky, ground and the
        // original light. The gas at the bottom still catches the brass
        // rim from underneath after the emitter stops firing.
        float sky=smoothstep(.04,.26,-d.y+.13*d.x+.17*lift);
        float3 bronze=mix(float3(.057,.044,.032),float3(.143,.142,.126),sky);
        float2 gl=d+float2(.31,.435);
        float gleam=exp2(-5.5*dot(gl,gl));
        bronze+=gleam*float3(.124,.139,.142)+high*float3(.44,.49,.52);
        float line=lift+d.y*.45-d.x*.17;
        bronze+=float3(.087,.093,.105)*exp2(-198.*(line-.367)*(line-.367))*sky;
        float under=smoothstep(.03,.89,d.y-d.x*.13);
        bronze+=rim*mix(float3(.089,.086,.073),float3(.386,.162,.026),under);
        bronze+=exp2(-64.*(r2-.86)*(r2-.86))*under*float3(.21,.071,.009);
        bronze+=float3(.083,.054,.028)*lamp*(.34+.66*under);
        float core=(1.-smoothstep(.96,1.18,r2))*smoothstep(.009,.173,source.r-source.g+high*.6);
        body=mix(body,bronze,core*(1.-strength));
        glow=float3(.28,.091,.025)*lamp*strength*saturate(1.-r2);
    } else if (cell==69u) {
        float2 d=(q-float2(.5,.154))/float2(.148,.176);
        float energy=.31+.22*sin(.19635*t);
        glow=energy*float3(1.,.24,.11)*saturate(1.-dot(d,d))*.48;
    } else if (cell==73u) {
        float2 d=(q-float2(.483,.249))/float2(.23,.22);
        float charge=saturate(1.-dot(d,d))*(.47+.46*cos(t*2.356));
        glow=charge*float3(.36,.50,1.)*smoothstep(.12,.79,source.b);
    } else if (cell==38u) {
        float2 d=(q-float2(.50,.087))/float2(.12,.11);
        glow=.5*float3(.3,.75,1.)*saturate(1.-dot(d,d))*(.45+.45*sin(t*.785));
    } else if (cell==76u) {
        float band=smoothstep(.27,.45,q.y)*(1.-smoothstep(.57,.70,q.y));
        float warm=smoothstep(.23,.58,source.g)*smoothstep(.07,.42,source.r-source.b);
        glow=band*warm*float3(.42,.30,.09)*(.52+.48*cos(t*.785398-11.*q.y));
    } else if (cell==78u || cell==85u) {
        // The blue lenses and glass chamber have their own pigment.
        float glass=smoothstep(.06,.38,source.b-source.r);
        float y=q.y+(cell==78u?.42*q.x:0.);
        float scan=.5+.5*cos((cell==78u?.897598:.628319)*t-17.*y);
        glow=glass*float3(.23,.55,1.)*(.06+.33*scan);
    } else if (cell==83u || cell==100u || cell==109u || cell==112u) {
        float2 p=(cell==83u || cell==100u) ? float2(.386,.12) :
                 (cell==109u ? float2(.48,.11) : float2(.286,.083));
        float2 d=(q-p)/float2(.076,.09);
        glow=saturate(1.-dot(d,d))*float3(.23,.64,1.)*(.28+.26*cos(.392699*t));
    } else if (cell==104u || cell==129u) {
        float band=smoothstep(.025,.35,source.g-source.r);
        float energy=.5+.5*cos(t*.785398+q.x*11.+q.y*6.);
        body*=1.-.36*band*(1.-energy);
        glow=band*float3(.08,.52,.59)*energy;
    } else if (cell==127u || cell==128u || cell==99u) {
        // A glint passes across the copper beacon or aerial finial.
        float2 d=(q-(cell==127u?float2(.508,.117):float2(.77,.058)))/float2(.04,.08);
        glow=float3(.54,.34,.13)*saturate(1.-dot(d,d))*(.56+.44*cos(t*2.09));
    }
    return body+glow*(1.-.67*body);
}

inline float3 factoryFan(float3 surface,float2 pos,float2 footprint,uint phase,bool hit) {
    if (!phase || phase>6u) return surface;
    float2 p=pos-(hit ? float2(39.58,78.26) : float2(37.63,75.42));
    float2 d=p/(hit ? float2(7.02,3.20) : float2(7.48,3.18));
    float r=dot(d,d);
    if (r>=1. || r<.034) return surface;
    // Sixfold luminance coefficients of the observed source poses.
    // Preserve their small differences even on the near-repeat at +3.
    constexpr float2 wave[]={
        float2(-.780123,-.376069),float2(.991237,-.574514),float2(-.182109,.995491),
        float2(-.717942,-.432935),float2(.841871,-.555781),float2(-.152935,.943808)};
    d*=rsqrt(r);
    float2 d3=d*(4.*d*d-3.)*float2(1.,-1.);
    float2 d6=float2(d3.x*d3.x-d3.y*d3.y,2.*d3.x*d3.y);
    float blade=dot(d6,wave[phase-1u]);
    float aa=min(1.,max(footprint.x,footprint.y));
    float mask=smoothstep(.034,.10+.12*aa,r)*(1.-smoothstep(.86-.25*aa,1.,r));
    // Leave the post in front of the rear segment and the shaft above
    // the centre bearing. Fade fine reflections with distance.
    if (p.y<0.) mask*=smoothstep(.54,1.44,abs(p.x-(hit ? 1.23:.80)));
    float glint=mask*blade*(.98-.30*aa)*(hit?.87:1.);
    return saturate(surface*(1.+min(glint,0.)*.56)+max(glint,0.)*float3(.27,.30,.34)*(1.-.50*surface));
}

inline void receiverLayer(thread float4 &dst, thread float &depth, float z, float3 paint, float a) {
    if (a<=0.) return;
    float4 src=float4(saturate(paint)*a,a);
    if (z>=depth) {
        dst=src+dst*(1.-a);
        if (a>.35) depth=z;
    } else dst+=src*(1.-dst.a);
}

// Cylindrical joints on a rotating 3D bracket. Larger z is nearer.
inline void receiverArm(thread float4 &dst, thread float &depth, float2 p, float3 a, float3 b,
                        float radius, float aa, float3 tint) {
    float3 d=b-a;
    float u=saturate(dot(p-a.xy,d.xy)/max(.00001,dot(d.xy,d.xy)));
    float3 pt=a+u*d;
    float2 v=p-pt.xy;
    float d2=dot(v,v);
    if (d2>(radius+aa)*(radius+aa)) return;
    float z=sqrt(max(0.,radius*radius-d2));
    float3 n=float3(v,z)/max(radius,sqrt(d2));
    float diffuse=saturate(dot(n,float3(-.46,-.68,.57)));
    float shine=saturate(dot(n,float3(-.26,-.38,.887)));
    shine*=shine; shine*=shine; shine*=shine;
    float3 c=tint*(.31+.79*diffuse)+float3(.48,.52,.57)*shine*shine;
    receiverLayer(dst,depth,pt.z+z,c,saturate(.5+(radius-sqrt(d2))/aa));
}

constant float2 receiverHeading[]={
        float2(-.70710678,.70710678),float2(-.42261826,.90630779),float2(-.08715574,.99619470),
        float2(.25881905,.96592583),float2(.57357644,.81915204),float2(.81915204,.57357644),
        float2(.96592583,.25881905),float2(.99619470,-.08715574),float2(.90630779,-.42261826),
        float2(.70710678,-.70710678),float2(.42261826,-.90630779),float2(.08715574,-.99619470),
        float2(-.25881905,-.96592583),float2(-.57357644,-.81915204),float2(-.81915204,-.57357644),
        float2(-.96592583,-.25881905),float2(-.99619470,.08715574),float2(-.90630779,.42261826)};

// p = native screen pixels from the roof socket, pixel = native pixel footprint.
// Projection is orthographic at 30 degrees. U,V,A are expressed in screen
// right, screen down and camera depth. Stage two is 5 degrees left of front.
inline float4 receiver(float2 p,uint stage,float2 pixel) {
    if (stage>=18u || abs(p.x)>=33. || p.y<=-52. || p.y>=2.) return float4(0.);
    float s=receiverHeading[stage].x,c=receiverHeading[stage].y;
    float3 U=float3(c,-.5*s,-.8660254*s);
    float3 V=float3(-.34202014*s,-.17101007*c-.81379768,.46984631-.29619813*c);
    float3 A=float3(.93969262*s,.46984631*c-.29619813,.81379768*c+.17101007);
    float2 px=clamp(abs(pixel),float2(.18),float2(2.));
    float aa=max(px.x,px.y);
    float2 r=p+float2(0.,22.7);
    float depth=-100.;
    float4 color=float4(0.);
    constexpr float3 iron=float3(.32,.395,.49);
    constexpr float3 nickel=float3(.69,.76,.83);
    constexpr float3 brass=float3(.87,.565,.215);

    // The lower bearing is fixed. Its bottom lip overlaps the roof socket.
    if (abs(p.x)<8.) {
        receiverArm(color,depth,r,float3(0.,19.5,-11.2583),float3(0.),2.28,aa,iron);
        if (p.y>-10.) {
            float x=p.x/4.4;
            float z=sqrt(max(0.,1.-x*x));
            float top=p.y+5.1+2.2*z, bottom=1.5+ p.y-2.2*z;
            float edge=min(4.4-abs(p.x),min(top,-bottom));
            float side=saturate((top-4.4*z)/aa+.5);
            float band=1.-smoothstep(.28,.28+aa,abs(bottom+1.12));
            float3 paint=mix(iron,brass,band*.88)*(.42+.64*z-.33*x);
            paint=mix(nickel*.77,paint,side);
            receiverLayer(color,depth,-9.2+4.9*z,paint,saturate(.5+edge/aa));
        }
        receiverArm(color,depth,r,-4.15*U,4.15*U,2.35,aa,nickel);
        receiverArm(color,depth,r,-2.55*A,.8*A,3.3,aa,iron);
    }

    // Intersect the view ray with the *finite* elliptic paraboloid
    // P(u,v)=27.6u U + 13.65v V + 7.4(u²+v²) A. The larger root can
    // hide the front face near a grazing angle, but only within the rim.
    constexpr float2 inv=float2(1./27.6,1./13.65);
    constexpr float d=7.4;
    float2 uv0=float2(dot(r,U.xy),dot(r,V.xy))*inv;
    float2 ray=float2(U.z,V.z)*inv;
    float qa=max(.000001,d*dot(ray,ray));
    float qb=d*dot(ray,uv0)-.5*A.z;
    float qc=d*dot(uv0,uv0)-dot(r,A.xy);
    float disc=qb*qb-qa*qc;
    float2 gradB=d*(ray.x*inv.x*U.xy+ray.y*inv.y*V.xy);
    float2 gradC=2.*d*(uv0.x*inv.x*U.xy+uv0.y*inv.y*V.xy)-A.xy;
    float spread=max(.000001,length((2.*qb*gradB-qa*gradC)*px));
    if (disc>-.5*spread) {
        float root=sqrt(max(0.,disc));
        // Paint the two possible surfaces from back to front.
        for (int k=0;k<2;k++) {
            float t=((k==0 ? -root:root)-qb)/qa;
            float2 uv=uv0+ray*t;
            float rho2=dot(uv,uv);
            if (rho2>1.+.055*aa) continue;
            float3 N=A-2.*d*(uv.x*inv.x*U+uv.y*inv.y*V);
            float2 grad=(A.xy*N.z-N.xy*A.z)/(d*max(.001,abs(N.z)));
            float edge=(1.-rho2)/max(.006,length(grad));
            // At a grazing tangent the implicit derivative is unbounded.
            // Keep its fade local to the physical edge of the aperture.
            float coverage=saturate(.5+(1.-rho2)/clamp(length(grad*px),.001,.11*aa));
            coverage*=saturate(.5+disc/spread);
            if (coverage<=0.) continue;
            bool face=N.z>0.;
            float3 n=normalize(face ? N : -N);
            float diffuse=saturate(dot(n,float3(-.47,-.69,.55)));
            float spec=saturate(dot(n,float3(-.26,-.39,.883)));
            spec*=spec; spec*=spec; spec*=spec; spec*=spec;
            float radius=sqrt(rho2);
            float2 axis=uv/max(.001,radius);
            float wave=2.*axis.x*axis.y;
            wave=2.*wave*(axis.x*axis.x-axis.y*axis.y);
            wave=abs(2.*wave*(1.-2.*wave*wave));
            float seam=1.-smoothstep(.025,.025+.42*aa,wave*radius*2.26);
            float outer=1.-smoothstep(.76,.76+aa,edge);
            float rim=1.-smoothstep(.10,.10+.65*aa,abs(edge-.59));
            float grazing=(1.-n.z)*(1.-n.z);
            float3 base=face ? float3(.62,.714,.805) : float3(.215,.285,.382);
            float3 paint=base*(.43+.65*diffuse+.13*radius+.13*grazing);
            paint+=float3(1.,.96,.89)*(.29*spec+.21*spec*spec);
            if (face) {
                paint*=1.-.27*seam;
                paint*=.74+.26*smoothstep(.08,.55,radius);
            } else {
                float ring=1.-smoothstep(.012,.012+.049*aa,abs(radius-.61));
                paint=mix(paint,nickel*(.36+.53*diffuse),max(ring,seam)*.84);
            }
            paint=mix(paint,iron*.66,outer);
            paint=mix(paint,nickel*(.74+.43*diffuse),rim);
            receiverLayer(color,depth,t,paint,coverage);
        }
    }
    // Three feed struts, collar and focal horn. Rear parts are depth tested.
    float3 horn=15.1*A;
    receiverArm(color,depth,r,6.25*A+19.1*U-8.1*V,horn,.51,aa,iron);
    receiverArm(color,depth,r,6.25*A-19.1*U-8.1*V,horn,.51,aa,iron);
    receiverArm(color,depth,r,5.8*A+12.08*V,horn,.47,aa,iron);
    receiverArm(color,depth,r,13.6*A,15.9*A,1.88,aa,iron);
    receiverArm(color,depth,r,15.8*A,16.6*A,1.51,aa,brass);
    receiverArm(color,depth,r,16.8*A,17.2*A,1.03,aa,nickel);
    return color;
}

// Angular fit of the cutter pivots and measured twin rail end points.
// The rails have two identical positions at 16 and 17. A free-running
// rotation would put a highlight in the air one step before the muzzle.
constant float2 railEnd[]={
    float2(-0.2500,-76.5000),float2(-7.5000,-76.0000),float2(-14.2000,-75.4000),float2(-20.2000,-73.5000),
    float2(-25.7000,-71.1000),float2(-28.7143,-69.7679),float2(-32.0357,-66.2143),float2(-34.2083,-63.2083),
    float2(-35.5000,-59.2500),float2(-35.8778,-56.4000),float2(-34.7525,-52.8586),float2(-32.9091,-49.4773),
    float2(-29.2937,-46.1111),float2(-25.1875,-43.0625),float2(-19.5000,-40.5000),float2(-12.8929,-38.9286),
    float2(1.2557,-37.6080),float2(1.2557,-37.6080),float2(8.8929,-38.0000),float2(15.2833,-39.1833),
    float2(21.5000,-41.5000),float2(27.0000,-44.0000),float2(32.0000,-48.2143),float2(33.2250,-52.0875),
    float2(34.5694,-55.1528),float2(34.8333,-59.9444),float2(32.6339,-64.1429),float2(29.5000,-67.7143),
    float2(25.5000,-70.8333),float2(20.0000,-73.0000),float2(13.6000,-75.0571),float2(6.8500,-75.9500)
};
constant float cutterHeading[]={
    0.1250,1.0750,1.9750,2.9750,3.9000,4.7750,5.7250,6.6000,
    7.5250,8.4250,9.3250,10.2750,11.1250,12.0500,12.9250,13.9500,
    14.7750,15.8500,16.9000,17.9500,19.1000,20.2500,21.3000,22.4250,
    23.5250,24.6500,25.7750,26.8500,27.9250,29.0500,30.0750,31.2250
};
inline float ringAt(float t,float start,float end,float aa) {
    return smoothstep(start-aa,start+aa,t)*(1.-smoothstep(end-aa,end+aa,t));
}
// Local frame of a cylinder, in pixels along and across its projected
// centre-line. Flip the normal in the lower semicircle to keep the sun
// on the upper lip while the barrel moves through a full turn.
inline float2 frameAt(float2 pt,float2 v) {
    float2 axis=v*rsqrt(max(.001,dot(v,v)));
    return float2(dot(pt,axis),dot(pt,float2(-axis.y,axis.x))*(v.x<0. ? -1.:1.));
}
inline float3 castSteel(float d,float3 tint) {
    float depth=sqrt(saturate(1.-d*d));
    float k=saturate(.69*depth-.68*d);
    float shine=exp2(-43.*(d+.365)*(d+.365));
    float rim=exp2(-85.*(abs(d)-.873)*(abs(d)-.873));
    return tint*(.41+.47*depth+.36*k)+float3(.35,.38,.41)*shine+
           float3(.17,.18,.20)*rim;
}
inline float3 edgeRelief(uint slot,uint facing,float2 point,float2 pixel,
                         float3 live,float3 team,float3 palette) {
    constexpr float3 iron=float3(.217,.246,.288);
    constexpr float3 nickel=float3(.46,.513,.56);
    float aa=clamp(.72*max(pixel.x,pixel.y),.36,.95);
    float angle=(slot==3u ? cutterHeading[facing] : float(facing))*.19634954;
    float2 u=float2(-sin(angle),-.5*cos(angle));
    float red=smoothstep(.05,.25,palette.r-max(palette.g,palette.b));
    float l=luma(live);
    float2 response=slot>=2u ? float2(.115,.79) : float2(.044,.965);
    float3 cold=(response.x+response.y*l)*float3(.88,.95,1.08);
    float3 enamel=mix(cold,team*(.475+.63*palette.r)+float3(.041,.04,.037),red);
    float3 base=mix(live,enamel,.53);
    if (slot==0u) {
        // Short coaxial gun, with a steel shoulder and dark muzzle brake.
        float2 p=point-float2(.30,-5.75),tip=35.5*u;
        float2 v=frameAt(p,tip);
        float t=length(tip)-v.x;
        float width=1.68+.78*ringAt(t,-1.,5.,aa)+.65*smoothstep(10.,13.,t);
        float shell=ringAt(t,-.8,17.,aa)*(1.-smoothstep(width-aa,width+aa,abs(v.y)));
        float3 body=castSteel(v.y/width,iron*.72);
        body*=1.-.64*ringAt(t,.75,2.18,.32);
        body+=nickel*(.38*ringAt(t,3.4,4.7,.28)+.55*ringAt(t,10.3,11.6,.32));
        body*=mix(.28,1.,smoothstep(-.1,1.2,t));
        float2 dome=p/float2(15.5,6.4);
        float d=length(dome);
        float lip=exp2(-68.*(d-.85)*(d-.85));
        float3 cup=mix(base,castSteel(dome.y,nickel)*(.72+.22*l),.42*red+.33);
        cup+=float3(.25,.27,.3)*lip*saturate(.6-.33*dome.x);
        base=mix(live,cup,1.-smoothstep(.85,1.08,d));
        return mix(base,body,.93*shell);
    }
    if (slot==1u) {
        // The Hyperion cradle surrounds, but never closes, the two gaps
        // in the original fork. The front collar ends at its real tip.
        float2 p=point-float2(-1.,-22.);
        float2 tip=32.*u;
        float2 section=frameAt(p,tip);
        float t=length(tip)-section.x;
        float2 tube=frameAt(point-float2(-1.,9.),tip-float2(0.,31.));
        float d=abs(tube.y);
        float side=ringAt(d,7.4,15.9,aa);
        float3 barrel=castSteel(tube.y/9.,nickel*.90);
        float3 fork=castSteel((d-11.6)*.215,iron*1.15);
        float band=ringAt(tube.x,12.,14.8,aa)+ringAt(tube.x,29.,31.,aa);
        float groove=ringAt(d,8.,9.3,.55)+ringAt(d,13.8,14.8,.52);
        barrel=mix(barrel,fork,side)*(.83+.27*band-.35*groove);
        barrel+=float3(.11,.12,.14)*smoothstep(.56,.89,palette.g);
        float3 coat=team*(.57+.45*smoothstep(.18,.93,palette.r))+.125*barrel;
        barrel=mix(barrel,coat,red);
        float plate=ringAt(tube.x,-.5,length(tip-float2(0.,31.))-1.,1.7);
        float mask=plate*(1.-smoothstep(14.,18.,d))*(.37+.35*smoothstep(.08,.47,l));
        base=mix(base,barrel,mask);
        float rim=ringAt(t,-1.,9.,aa)*(1.-smoothstep(2.4,4.5,abs(section.y)));
        float3 tipSteel=castSteel(section.y/3.4,iron*.93);
        tipSteel*=.45+.55*smoothstep(0.,2.5,t);
        tipSteel+=nickel*.73*ringAt(t,3.8,6.9,aa);
        return mix(base,tipSteel,.81*rim);
    }
    if (slot==2u) {
        // Twin rails follow the measured ends. Never fill the air between
        // the emitters. Only their actual violet paint receives a glow.
        float2 tip=railEnd[facing];
        float2 axis=tip-float2(-.375,-57.0758);
        float2 s=frameAt(point-tip,axis);
        float d=abs(s.y);
        float3 blue=float3(.41,.48,1.);
        // Keep the violet gate tied to the actual pose. The continuously
        // sampled paint can soften an edge inside it, never extend it.
        float pigment=palette.b-max(palette.g,palette.r)-.07;
        float strip=saturate(4.*min(pigment,live.b-max(live.g,live.r)));
        float w=1.96+.94*smoothstep(.57,1.,abs(axis.y)/19.61);
        float bright=exp2(-1.16*(d-w)*(d-w));
        float rib=ringAt(-s.x,3.,5.,.53)+ringAt(-s.x,14.,16.,.47);
        float3 tube=castSteel((d-w)/2.81,iron)*(.81+.43*rib);
        float3 luminous=blue+float3(.405,.377,.105)*smoothstep(.39,.87,l);
        float beam=ringAt(-s.x,-1.7,length(axis)*.93,.95);
        float3 coat=mix(tube,luminous,strip);
        coat+=blue*bright*.133;
        float collar=ringAt(d,3.9,5.1,aa)*beam;
        coat+=nickel*.22*collar;
        return mix(base,coat,beam*(1.-smoothstep(4.8,7.,d))*(.52+.35*strip));
    }
    // Twin cutter heads. The green light strips are identifiers. Their
    // depth and the near/far ordering of the paired pods come from the game.
    float2 v=float2(cos(angle),-.5*sin(angle));
    float2 p=point+float2(.477,20.167);
    float3 green=float3(.13,1.,.62);
    float lamp=smoothstep(.07,.36,palette.g-max(palette.r,palette.b));
    float steel=0.,bead=0.,panel=0.;
    for (int k=-1;k<=1;k+=2) {
        float2 local=p-21.941*float(k)*v;
        float2 a=frameAt(local+20.861*u,u);
        float edge=length(26.92*u);
        float dist=abs(a.y);
        // Carry the satin finish back over the visible supports.
        float weight=ringAt(a.x,-.825*edge,edge+4.,2.7);
        float lip=exp2(-.9*(dist-5.5)*(dist-5.5));
        float cover=weight*(1.-smoothstep(7.7,13.5,dist));
        panel=max(cover,panel);
        steel=max(steel,cover*(.225+.235*saturate(.63-.08*a.y)+.18*lip));
        bead=max(bead,weight*exp2(-.37*(a.y+2.6)*(a.y+2.6)));
    }
    float3 plate=float3(.84,.95,1.10)*steel*(.72+.66*saturate(l));
    plate+=bead*float3(.16,.19,.23);
    // Steel already contains cover. Attenuating it twice darkens the joins.
    float blend=.54*(1.-red);
    float3 color=base*(1.-panel*blend)+plate*blend;
    return mix(color,green*(.73+.40*palette.g),lamp*.86);
}
// The offline model and the mask share the pivot of the actual drawing.
// This is reached only inside the measured moving metal. A recoil frame,
// a hole in the indexed sprite, a stationary rung or the edge of a shadow
// cannot acquire pixels from the model. Use the analytic finish for tiny
// uncovered details and older texture packs.
inline float3 movingHead(texture2d<float> sheet,sampler smp,uint slot,uint facing,
                         float2 point,float2 pixel,float3 live,float3 team,float3 palette) {
    uint i=slot*32u+facing;
    uint2 row=uint2(896u+3u*i,1279u);
    uint4 a=bytesAt(sheet,row), b=bytesAt(sheet,row+uint2(1u,0u)), c=bytesAt(sheet,row+uint2(2u,0u));
    uint2 low=uint2(a.x+256u*a.y,a.z+256u*b.x), size=b.yz;
    float2 local=2.*(point-float2(c.xy)+128.);
    if (c.z!=32u+i || any(low<2u) || any(low+size>3838u) ||
            any(local<0.) || any(local>=float2(size)))
        return edgeRelief(slot,facing,point,pixel,live,team,palette);
    float4 coat=miniature(sheet,smp,(float2(low)+local)/3840.,2.*min(pixel,1.)/3840.);
    float3 paint=coat.rgb/max(coat.a,.005);
    // Red enamel has nearly equal green and blue. Leave the warmer
    // bronze, retaining rings and amber lamps untouched by house paint.
    float red=paint.r-max(paint.g,paint.b);
    float mask=smoothstep(.064,.195,red)*smoothstep(.57,.875,red/max(.016,paint.r-paint.b));
    if (any(team>0.)) paint=mix(paint,team*(paint.r*1.075)+min(paint.g,paint.b)*.63,mask);
    float3 lit=paint*float3(.994,1.,1.014)*(.954+.115*smoothstep(.08,.68,luma(live)));
    if (coat.a>.987) return mix(lit,live,.035);
    float3 edge=edgeRelief(slot,facing,point,pixel,live,team,palette);
    return mix(edge,lit,.965*smoothstep(.04,.987,coat.a));
}
// The damage sheet reserves x=0..2047, y=4..19 for exact tight crops
// and visibility votes. Neither the source pivot nor the static plinth
// can be inferred from the intact SHP rectangle.
inline uint4 mountRecord(texture2d<float> damage,uint i) {
    return bytesAt(damage,uint2(i&2047u,4u+(i>>11)));
}
inline float3 damagedMountPaint(texture2d<float> structures,texture2d<float> damage,
                                sampler smp,uint4 info,uint2 extent,float2 q,float2 size,
                                float2 px,float3 live,float3 palette,float coverage) {
    if (coverage<=.5 || info.x!=255u || info.y!=160u || !(info.w&1u) ||
        (info.z&7u)<2u || (info.z&7u)>4u || any(q<0.) || any(q>=1.) ||
        structures.get_width()!=3840u || structures.get_height()!=3840u ||
        damage.get_width()!=2560u || damage.get_height()!=2048u) return live;
    uint slot=(info.w>>1)&3u, facing=info.w>>3;
    uint index=uint4(0u,2784u,13124u,18782u)[slot];
    uint cell=uint4(27u,45u,119u,123u)[slot];
    uint width=uint4(48u,94u,41u,105u)[slot];
    uint height=uint4(27u,53u,67u,58u)[slot];
    uint4 stage=mountRecord(damage,index+facing);
    uint4 check=mountRecord(damage,index+32u+facing);
    uint4 body=mountRecord(damage,index+2u*width);
    uint4 pad=mountRecord(damage,index+2u*width+1u);
    if (stage.w!=255u || any(size!=float2(stage.z,check.x)) ||
        any(check.yzw!=uint3(cell,128u+facing,255u)) ||
        any(body!=uint4(uint4(104u,80u,107u,75u)[slot],
                        uint4(128u,128u,86u,125u)[slot],width,255u)) ||
        any(pad!=uint4(height,cell,212u,255u))) return live;
    float2 point=q*size+float2(stage.xy)-128.;
    float2 pivot=point+128.-float2(body.xy),dim=float2(width,height);
    bool basePixel=false;
    if (all(pivot>=0.) && all(pivot<dim)) {
        uint2 uv=uint2(pivot);
        uint halfIndex=facing>>4;
        uint4 mask=mountRecord(damage,index+2u*((2u+uv.y)*width+uv.x)+halfIndex);
        if (mask.w!=255u || mask.z!=216u+2u*slot+halfIndex) return live;
        basePixel=((mask.x+256u*mask.y)&(1u<<(facing&15u)))!=0u;
    }
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    float3 coat;
    float opacity=1.;
    if (basePixel) {
        float4 steel=inlay(structures,smp,cell,pivot/dim,min(px,1.)/dim);
        if (steel.a<.005) return live;
        coat=steel.rgb/steel.a;
        float red=coat.r-max(coat.g,coat.b);
        float trim=smoothstep(.034,.135,red)*smoothstep(.14,.43,red/max(.04,coat.r));
        if (any(team>0.)) coat=mix(coat,team*(coat.r*1.14)+min(coat.g,coat.b)*.64,trim);
        opacity=steel.a;
    } else {
        if (point.y>=float4(14.,20.,-29.,24.)[slot]) return live;
        coat=movingHead(structures,smp,slot,facing,point,px,live,team,palette);
    }
    // Keep the real creases and dark impact marks. Scorched steel loses
    // its sheen, but team paint and the original emitters retain colour.
    float level=max(palette.r,max(palette.g,palette.b));
    float pigment=smoothstep(.055,.25,level-min(palette.r,min(palette.g,palette.b)));
    float relief=smoothstep(.03,.32,level);
    float3 finish=mix(float3(.82,.793,.764),float3(.96),pigment);
    float strength=opacity*relief*mix(basePixel ? .67 : .81,.58,pigment);
    return mix(live,coat*finish,strength);
}

inline bool hyperionRim(texture2d<float> sheet,texture2d<float> damage,sampler smp,
        uint4 info,uint2 extent,float2 at,float2 px,float3 palette,float alpha,
        thread float3 &live) {
    bool hit=info.y==160u;
    uint2 size=extent&2047u;
    float2 p=at+float2(0.,53.-float(size.y));
    if(info.x!=255u || (info.y!=144u && !hit) || (info.w&7u)!=3u ||
       (info.z&7u)<2u || (info.z&7u)>4u || alpha<.95 ||
       size.x!=94u || size.y<77u || size.y>94u ||
       p.x<14. || p.x>=80. || p.y<20. || p.y>=45. ||
       sheet.get_width()!=3840u || sheet.get_height()!=3840u ||
       !any(palette>0.))return false;
    // The packed high-resolution gun ends above row 20. This by itself
    // is insufficient as some lower pixels still carry moving shading.
    // Require a positive stationary vote for this actual source heading.
    uint f=info.w>>3;
    uint2 loc=uint2(p);
    uint bit=f>>4;
    uint4 stage,check,mask;
    if (hit) {
        if(damage.get_width()!=2560u || damage.get_height()!=2048u)return false;
        stage=mountRecord(damage,2784u+f);
        check=mountRecord(damage,2816u+f);
        mask=mountRecord(damage,2784u+2u*((2u+loc.y)*94u+loc.x)+bit);
        if(any(check.yz!=uint2(45u,128u+f))||mask.z!=218u+bit||
           any(mountRecord(damage,2972u)!=uint4(80,128,94,255))||
           any(mountRecord(damage,2973u)!=uint4(53,45,212,255)))return false;
    } else {
        uint2 a=uint2(structureOrigin(sheet,45u))-160u;
        stage=bytesAt(sheet,a+uint2(f,0));
        check=bytesAt(sheet,a+uint2(32u+f,0));
        mask=bytesAt(sheet,a+uint2(2u*loc.x+bit,loc.y+2u));
        if(any(check.yz!=uint2(1u,f))||
           any(bytesAt(sheet,a+uint2(0,1))!=uint4(80,128,94,255))||
           any(bytesAt(sheet,a+uint2(1,1))!=uint4(53,45,32,255)))return false;
    }
    if(any(stage!=uint4(80u,181u-size.y,94u,255u))||check.x!=size.y||
       check.w!=255u||mask.w!=255u||!((mask.x+256u*mask.y)&(1u<<(f&15u))))return false;
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    if(!any(team>0.))return false;
    float2 dims=float2(94.,53.);
    float4 ink=inlay(sheet,smp,45u,p/dims,min(px,1.)/dims);
    if(ink.a<.95)return false;
    float3 alloy=ink.rgb/ink.a;
    float red=alloy.r-max(alloy.g,alloy.b);
    float dye=smoothstep(.034,.135,red)*smoothstep(.14,.43,red/max(.04,alloy.r));
    alloy=mix(alloy,team*(alloy.r*1.14)+min(alloy.g,alloy.b)*.64,dye);
    // The old monochrome dither used both black and white for one
    // bevel. Keep the underlying highlight shape but cap its gain.
    float level=luma(saturate(live));
    if(hit) {
        float peak=max(palette.r,max(palette.g,palette.b));
        float chroma=peak-min(palette.r,min(palette.g,palette.b));
        float pigment=smoothstep(.055,.25,chroma);
        float3 finish=mix(float3(.82,.793,.764),float3(.96),pigment);
        // Retain dark impact marks on the damaged rim. A deep charcoal
        // source now receives some metal instead of losing it completely.
        float strength=mix(.46+.21*smoothstep(.03,.32,peak),.58,pigment);
        live=mix(live,alloy*finish,ink.a*strength);
    } else {
        float3 glaze=alloy*float3(.985,1.,1.043)*(.88+.18*smoothstep(.05,.43,level));
        float peak=max(glaze.r,max(glaze.g,glaze.b));
        glaze*=1.-.13*smoothstep(.72,1.05,peak)*(1.-dye);
        glaze+=float3(.027,.032,.038)*(1.-smoothstep(.012,.105,peak));
        live=mix(live,glaze,ink.a*.925);
    }
    return true;
}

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

// Signed registered offset, then exact crop size. Neither the damaged
// loop nor its shadow bank can select these normal poses.
constant short4 psychicBounds[]={
    short4(-25,-120,49,118),short4(-24,-120,47,117),short4(-22,-119,44,115),
    short4(-24,-118,44,113),short4(-25,-118,46,114),short4(-24,-118,46,115),
    short4(-23,-118,47,115),short4(-24,-118,48,115),short4(-25,-118,47,115),
    short4(-25,-118,45,114),short4(-24,-118,44,113),short4(-23,-118,45,114),
    short4(-24,-118,47,115),short4(-25,-118,48,116),short4(-25,-118,47,115),
    short4(-23,-117,44,113),short4(-21,-117,43,112),short4(-22,-117,45,113),
    short4(-24,-119,47,116),short4(-25,-120,47,118),short4(-25,-120,48,118),
    short4(-24,-121,48,118),short4(-22,-121,46,117),short4(-21,-121,43,116),
    short4(-23,-121,44,118),short4(-24,-121,47,119)
};
constant float2 psychicHeading[]={
    float2(1.0000000,0.0000000),float2(0.9709418,0.2393157),float2(0.8854560,0.4647232),
    float2(0.7485107,0.6631227),float2(0.5680647,0.8229839),float2(0.3546049,0.9350162),
    float2(0.1205367,0.9927089),float2(-0.1205367,0.9927089),float2(-0.3546049,0.9350162),
    float2(-0.5680647,0.8229839),float2(-0.7485107,0.6631227),float2(-0.8854560,0.4647232),
    float2(-0.9709418,0.2393157),float2(-1.0000000,-0.0000000),float2(-0.9709418,-0.2393157),
    float2(-0.8854560,-0.4647232),float2(-0.7485107,-0.6631227),float2(-0.5680647,-0.8229839),
    float2(-0.3546049,-0.9350162),float2(-0.1205367,-0.9927089),float2(0.1205367,-0.9927089),
    float2(0.3546049,-0.9350162),float2(0.5680647,-0.8229839),float2(0.7485107,-0.6631227),
    float2(0.8854560,-0.4647232),float2(0.9709418,-0.2393157)
};
inline bool psychicSize(uint stage,float2 size) {
    if (stage>=26u) return false;
    return all(size==float2(psychicBounds[stage].zw));
}

// Test a single upright's cap and sleeve in the rotating assembly. Keep
// the nearest one where two project to the same point. The uprights are
// asymmetric, hence the measured rest positions instead of a pentagon.
inline void psychicPost(thread float2 &best,float2 p,float2 h,float2 rest) {
    float2 local=p-float2(dot(h,rest),.5*dot(float2(-h.y,h.x),rest));
    if (abs(local.x)>3.86 || local.y< -1.85 || local.y>23.5) return;
    if (local.y<14. && abs(local.x)>3.20) return;
    if (local.y<0. && dot(local*float2(1.,2.),local*float2(1.,2.))>11.9) return;
    if (local.y<best.y) best=local;
}

inline float psychicGleam(float u,float aa) {
    return 1.-smoothstep(.03,.37+aa*.52,abs(u));
}

inline float3 psychicPaint(float2 point,uint stage,float2 px,float3 live,float3 team) {
    if (stage>=26u || any(point<0.) || any(point>=float2(psychicBounds[stage].zw))) return live;
    float3 color=saturate(live);
    float high=max(color.r,max(color.g,color.b));
    if (high<.012) return live;
    // Each arm, hoop, finial and team pennant keeps its engine silhouette.
    float2 p=point+float2(psychicBounds[stage].xy)+float2(.62,0.);
    float2 h=psychicHeading[stage];
    float aa=clamp(max(abs(px.x),abs(px.y)),.2,1.8);
    float warm=smoothstep(.02,.135,color.r-color.b)*smoothstep(.01,.075,color.g-color.b);
    float light=dot(color,float3(.213,.715,.072));

    // Tapered split finial. Register both passing curves in the projected
    // turn, keeping the original visible half at their crossing.
    if (p.y< -82.) {
        float s=clamp(p.y+117.,0.,35.);
        float turn=h.x+h.y;
        float spine=mix(-1.90,-.04,saturate(s/15.));
        spine+=2.81*smoothstep(14.,27.,s)-2.09*smoothstep(27.,35.,s);
        float hook=-4.72+1.34*smoothstep(17.,35.,s);
        float a=p.x-spine*turn,b=p.x-hook*turn;
        bool second=s>14. && abs(b)<abs(a);
        float width=second ? (.42+1.44*smoothstep(14.,32.,s)) :
                             (.68+1.54*smoothstep(0.,23.,s));
        float u=clamp((second?b:a)/width,-1.,1.);
        float roundness=sqrt(max(0.,1.-u*u));
        float flash=psychicGleam((u+.42)*width,aa);
        float3 silver=float3(.49,.522,.571)*(.31+.46*roundness-.17*u);
        silver+=float3(.27,.25,.215)*flash;
        silver+=float3(.20,.132,.035)*warm;
        return mix(live,saturate(silver*(.63+.68*light)),.73);
    }

    // The red enamel in the indexed original is a house remap, not an
    // extra gold fitting. Use the already lit colour and its own hue.
    float teamHigh=max(team.r,max(team.g,team.b));
    if (p.y> -51.) {
        float3 hue=color/high;
        float3 owner=teamHigh>.01 ? team/teamHigh : hue;
        float reach=length(hue-owner);
        float sat=1.-min(hue.r,min(hue.g,hue.b));
        if (teamHigh>.01 && min(owner.r,min(owner.g,owner.b))>.79 && sat<.22) return live;
        float match=1.-smoothstep(.20,.52,reach);
        if (sat>.56 && (match>.10 || sat>.89)) {
            float facing=saturate(.5-.022*p.x);
            float raised=.075+.12*facing;
            float3 enamel=mix(hue,owner,.32*match)*min(1.,high*1.15+raised);
            enamel+=float3(.106,.108,.118)*smoothstep(.65,1.,high);
            return mix(live,saturate(enamel),smoothstep(.56,.82,sat)*.84);
        }
    }

    // The suspended bowl has a bright rolled rim over a dark faceted
    // skirt. Stay off the moving coloured vanes which pass in front of it.
    if (p.y> -34.) {
        float r=p.x/21.3;
        float z=sqrt(max(0.,1.-r*r));
        float rim=p.y+31.55-10.85*z;
        float reflect=psychicGleam(7.*(r+.46),aa);
        float3 steel=float3(.29,.30,.34)*(.44+.46*z-.24*r+.28*reflect);
        steel*=.72+.68*smoothstep(.05,.34,light);
        steel+=float3(.14,.088,.005)*warm;
        float glint=psychicGleam(.78*rim,aa);
        float3 lip=mix(float3(.81,.83,.86),float3(1.,.79,.42),.34+.56*warm);
        steel=mix(steel,lip,glint*(.54+.46*light));
        float body=(1.-smoothstep(.88,1.,abs(r)))*smoothstep(-3.,-.68,rim);
        body*=smoothstep(7.,10.,-p.y)*smoothstep(.025,.16,light);
        if (body>.0) return mix(live,saturate(steel),body*.72);
    }

    // Gold filigree and moving hoops follow the live colour mask. The
    // inner face, far half of the hoops and collar retain their shadows.
    float3 gold=color*float3(1.23,1.175,1.075)+float3(.07,.037,.006);
    gold+=float3(.11,.13,.13)*smoothstep(.55,.91,high);
    float3 material=mix(color,saturate(gold),.85*warm);
    if (p.y>= -43. || abs(p.x)>17.) return material;

    float2 best=float2(0.,100.);
    float2 pp=p+float2(0.,73.91);
    psychicPost(best,pp,h,float2(.085,13.028));
    psychicPost(best,pp,h,float2(13.112,.704));
    psychicPost(best,pp,h,float2(5.536,-11.857));
    psychicPost(best,pp,h,float2(-7.897,-9.853));
    psychicPost(best,pp,h,float2(-12.490,1.988));
    if (best.y>24.) return material;
    // Orthographic cylinder. The end is an ellipse, and the foot and
    // collar wrap around the sleeve with that same projected curvature.
    float radius=best.y>14. ? 3.72 : 3.17;
    float u=clamp(best.x/radius,-1.,1.);
    float z=sqrt(max(0.,1.-u*u));
    float drop=best.y-.5*radius*z;
    float stripe=psychicGleam((u+.60)*radius,aa);
    float edge=psychicGleam((u-.84)*radius,aa);
    float3 gunmetal=float3(.259,.279,.32)*(.33+.48*z-.25*u);
    gunmetal+=float3(.27,.283,.307)*stripe+float3(.135,.12,.092)*edge;
    float collar=psychicGleam(drop-14.45,aa);
    gunmetal*=1.-.36*psychicGleam(drop-13.62,aa);
    gunmetal+=float3(.48,.449,.392)*collar;
    float cap=length(float2(best.x,2.*best.y));
    float3 nickel=float3(.65,.684,.73)*(.92-.19*u);
    nickel+=float3(.224,.19,.132)*psychicGleam(cap-2.46,aa);
    nickel*=.74+.26*smoothstep(.15,1.24,cap);
    float cone=1.-smoothstep(3.05-aa*.66,3.05+aa*.66,cap);
    float3 steel=mix(gunmetal,nickel,cone);
    float fade=smoothstep(0.,aa,radius-abs(best.x));
    fade*=1.-smoothstep(16.,22.,drop);
    fade*=1.-smoothstep(.32,.86,warm);
    // At the rear, leave the turning finial and central ornament in front.
    float back=smoothstep(1.,5.,best.y-pp.y);
    fade*=1.-back*(1.-smoothstep(4.4,8.6,abs(p.x)));
    return mix(material,saturate(steel*(.84+.29*smoothstep(.05,.65,light))),.87*fade);
}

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

constant short4 aerialBox[]={
short4(-31,-68,86,104),
short4(-30,-68,85,104),
short4(-29,-67,84,103),
short4(-28,-67,83,103),
short4(-27,-67,82,103),
short4(-26,-67,81,102),
short4(-25,-67,80,102),
short4(-24,-67,78,102),
short4(-23,-66,77,100),
short4(-23,-66,76,100),
short4(-22,-66,75,100),
short4(-22,-66,74,99),
short4(-22,-66,73,99),
short4(-22,-66,72,98),
short4(-22,-66,71,98),
short4(-22,-66,70,98),
short4(-23,-66,70,97),
short4(-24,-67,70,98),
short4(-25,-67,70,98),
short4(-26,-67,70,97),
short4(-27,-67,71,97),
short4(-28,-67,71,97),
short4(-30,-68,73,98),
short4(-31,-68,74,98),
short4(-32,-69,75,99),
short4(-33,-69,76,99),
short4(-34,-69,78,99),
short4(-35,-70,79,101),
short4(-36,-70,81,101),
short4(-37,-70,83,101),
short4(-38,-71,85,102),
short4(-38,-71,86,103),
short4(-38,-71,87,103),
short4(-39,-71,89,104),
short4(-39,-71,90,104),
short4(-39,-71,91,105),
short4(-38,-71,91,105),
short4(-38,-71,92,105),
short4(-38,-71,92,106),
short4(-37,-71,92,106),
short4(-37,-70,92,105),
short4(-36,-70,91,105),
short4(-35,-70,90,106),
short4(-35,-69,90,105),
short4(-34,-69,89,105),
short4(-33,-69,88,105),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-94,81,144),
short4(-42,-96,81,146),
short4(-42,-98,81,148),
short4(-42,-100,81,150),
short4(-42,-100,81,150),
short4(-42,-101,81,151),
short4(-42,-100,81,150),
short4(-42,-99,81,149),
short4(-42,-97,81,147),
short4(-42,-95,81,145),
short4(-42,-93,81,143),
short4(-44,-93,83,143),
short4(-51,-93,90,143),
short4(-57,-93,96,143),
short4(-62,-93,101,143),
short4(-65,-93,104,143),
short4(-68,-93,107,143),
short4(-69,-93,108,143),
short4(-69,-93,108,143),
short4(-68,-93,107,143),
short4(-66,-93,105,143),
short4(-62,-93,101,143),
short4(-57,-93,96,143),
short4(-52,-93,91,143),
short4(-46,-93,85,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-42,-93,81,143),
short4(-24,-106,48,103),
short4(-22,-104,45,100),
short4(-21,-102,43,97),
short4(-21,-101,42,94),
short4(-22,-101,46,96),
short4(-24,-102,52,98),
short4(-31,-104,61,101),
short4(-36,-106,66,103),
short4(-39,-108,67,104),
short4(-40,-110,66,105),
short4(-39,-113,62,108),
short4(-37,-115,60,112),
short4(-33,-118,56,116),
short4(-27,-119,50,117),
short4(-23,-121,46,118),
short4(-27,-120,49,116),
short4(-33,-121,53,116),
short4(-36,-122,57,118),
short4(-38,-121,60,119),
short4(-37,-121,62,119),
short4(-35,-119,64,117),
short4(-34,-117,66,114),
short4(-31,-115,64,110),
short4(-27,-113,60,109),
short4(-26,-110,56,107),
short4(-25,-108,51,106),
short4(-45,-166,93,168),

};
struct DishSection { float4 upper,lower; float2 shear; };
constant DishSection aerialDish[]={
{float4(-4.819,-38.403,26.894,28.765),float4(42.743,23.430,12.344,11.503),float2(0.125,-0.387)},
{float4(-3.970,-38.324,26.585,28.660),float4(42.792,23.365,12.339,11.564),float2(0.134,-0.396)},
{float4(-3.037,-38.216,26.473,28.275),float4(42.792,23.279,12.291,11.712),float2(0.136,-0.400)},
{float4(-2.173,-38.241,26.355,28.167),float4(42.817,23.143,12.211,11.924),float2(0.136,-0.390)},
{float4(-1.361,-38.232,26.220,28.116),float4(42.818,22.861,12.188,12.010),float2(0.137,-0.379)},
{float4(-0.592,-38.209,26.171,27.936),float4(42.685,22.619,12.121,12.236),float2(0.130,-0.376)},
{float4(0.036,-38.208,26.128,27.929),float4(42.417,22.317,12.021,12.447),float2(0.123,-0.363)},
{float4(0.643,-38.126,26.102,27.912),float4(42.144,21.978,11.945,12.651),float2(0.117,-0.335)},
{float4(1.145,-38.094,26.107,27.851),float4(41.636,21.411,11.894,12.858),float2(0.100,-0.328)},
{float4(1.510,-38.073,26.131,27.840),float4(41.004,20.969,11.914,13.133),float2(0.100,-0.283)},
{float4(1.875,-38.096,26.007,27.882),float4(40.275,20.498,12.065,13.314),float2(0.094,-0.235)},
{float4(2.135,-38.096,26.143,27.823),float4(39.459,19.899,12.139,13.425),float2(0.087,-0.199)},
{float4(2.352,-38.072,26.105,27.794),float4(38.614,19.443,11.930,13.644),float2(0.083,-0.154)},
{float4(2.405,-38.080,26.108,27.816),float4(37.841,18.859,11.676,13.740),float2(0.083,-0.117)},
{float4(2.229,-38.056,26.137,27.802),float4(37.083,18.382,11.330,13.963),float2(0.084,-0.085)},
{float4(1.969,-38.110,26.065,27.872),float4(36.386,17.947,10.822,14.184),float2(0.091,-0.066)},
{float4(1.499,-38.073,26.145,27.833),float4(35.878,17.476,10.386,14.162),float2(0.100,-0.051)},
{float4(0.874,-38.155,26.083,27.900),float4(35.329,17.153,9.911,14.126),float2(0.109,-0.051)},
{float4(0.216,-38.213,26.074,27.940),float4(34.887,16.702,9.433,14.321),float2(0.121,-0.043)},
{float4(-0.613,-38.235,26.191,27.955),float4(34.526,16.332,9.047,14.124),float2(0.130,-0.037)},
{float4(-1.552,-38.266,26.318,28.096),float4(34.302,16.220,8.814,14.155),float2(0.138,-0.033)},
{float4(-2.526,-38.212,26.383,28.275),float4(34.098,16.046,8.565,14.106),float2(0.134,-0.045)},
{float4(-3.572,-38.283,26.556,28.575),float4(33.979,15.965,8.462,14.121),float2(0.137,-0.040)},
{float4(-4.610,-38.375,26.750,28.758),float4(33.933,15.902,8.419,14.095),float2(0.127,-0.046)},
{float4(-5.422,-38.461,27.233,28.849),float4(33.979,15.965,8.462,14.121),float2(0.119,-0.040)},
{float4(-6.160,-38.619,27.483,29.035),float4(34.098,16.046,8.565,14.106),float2(0.108,-0.045)},
{float4(-7.002,-38.829,27.762,29.160),float4(34.326,16.210,8.852,14.141),float2(0.101,-0.034)},
{float4(-7.784,-39.006,27.866,29.324),float4(34.579,16.495,9.068,14.272),float2(0.095,-0.027)},
{float4(-8.488,-39.218,28.034,29.476),float4(34.978,16.836,9.494,14.296),float2(0.087,-0.044)},
{float4(-9.133,-39.387,28.106,29.583),float4(35.459,17.276,9.997,14.183),float2(0.081,-0.048)},
{float4(-9.595,-39.543,28.035,29.701),float4(35.982,17.546,10.478,14.144),float2(0.078,-0.050)},
{float4(-10.058,-39.743,28.015,29.839),float4(36.646,18.128,10.967,14.143),float2(0.071,-0.078)},
{float4(-10.292,-39.810,27.963,29.892),float4(37.329,18.577,11.400,13.940),float2(0.069,-0.097)},
{float4(-10.460,-39.842,27.955,29.988),float4(38.119,19.204,11.768,13.745),float2(0.069,-0.140)},
{float4(-10.545,-39.886,27.957,29.965),float4(38.939,19.707,11.972,13.627),float2(0.065,-0.166)},
{float4(-10.434,-39.848,27.953,29.980),float4(39.911,20.246,12.044,13.372),float2(0.070,-0.212)},
{float4(-10.283,-39.804,27.974,29.893),float4(40.768,20.796,11.993,13.290),float2(0.070,-0.245)},
{float4(-10.076,-39.748,28.009,29.846),float4(41.458,21.242,11.870,12.996),float2(0.072,-0.306)},
{float4(-9.714,-39.562,28.039,29.741),float4(42.042,21.812,11.911,12.831),float2(0.075,-0.325)},
{float4(-9.338,-39.454,28.070,29.675),float4(42.339,22.171,11.879,12.537),float2(0.079,-0.366)},
{float4(-8.877,-39.325,28.029,29.538),float4(42.662,22.564,12.121,12.209),float2(0.082,-0.380)},
{float4(-8.376,-39.182,28.023,29.475),float4(42.797,22.795,12.193,12.028),float2(0.090,-0.382)},
{float4(-7.784,-39.006,27.866,29.324),float4(42.817,23.143,12.211,11.924),float2(0.095,-0.390)},
{float4(-7.119,-38.841,27.765,29.177),float4(42.808,23.322,12.296,11.746),float2(0.101,-0.392)},
{float4(-6.477,-38.740,27.634,29.078),float4(42.771,23.383,12.335,11.572),float2(0.111,-0.399)},
{float4(-5.631,-38.539,27.304,28.917),float4(42.743,23.430,12.344,11.503),float2(0.120,-0.387)},

};
constant float4 aerialTip[]={
float4(-22.5,-16.5,-11.0,-4.0),
float4(-18.5,-13.0,-5.5,-4.5),
float4(-14.5,-10.0,-0.5,-2.0),
float4(-10.5,-6.0,-6.0,-4.5),
float4(-6.5,-4.0,-2.0,-7.5),
float4(-2.5,-1.0,-0.5,-5.0),
float4(2.5,1.5,1.5,0.0),
float4(5.5,3.5,2.0,-0.5),
float4(8.5,5.5,2.0,-0.5),
float4(10.5,6.5,2.5,-0.5),
float4(11.5,7.5,3.5,0.5),
float4(11.5,7.5,2.5,3.0),
float4(10.5,7.0,2.0,-1.0),
float4(7.5,5.0,1.0,-3.0),
float4(4.5,2.5,-1.0,-5.0),
float4(0.5,-0.5,-4.0,-6.5),
float4(-3.5,-4.0,-6.0,-9.5),
float4(-7.5,-7.0,-8.0,-10.0),
float4(-11.5,-10.5,-10.5,-12.0),
float4(-16.5,-14.0,-13.0,-13.0),
float4(-19.5,-16.5,-14.5,-13.0),
float4(-22.5,-18.5,-15.5,-13.0),
float4(-24.5,-20.0,-14.5,-10.0),
float4(-25.5,-20.5,-14.5,-10.0),
float4(-25.5,-19.5,-14.0,-8.0),
float4(-24.5,-18.5,-13.0,-7.0),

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

// Fits of the three moving upright centres and their top edges in the
// 40 original poses. The opposing arms have independent projected radii.
constant float4 relayX[]={
    float4(-10.682,-9.219, .228,-.272),float4(15.628,-17.171, .001,.421),
    float4( 28.765,25.079,-1.089,.100)
};
constant float4 relayY[]={
    float4(-4.505,5.214,-.102,.014),float4(8.004,7.161,-.248,-.011),
    float4(12.378,-14.174,.073,.359)
};
// Mean x and top y, upright height and half-width.
constant float4 relayArm[]={
    float4(41.850,11.452,17.25,1.73),float4(42.313,23.203,26.25,2.59),
    float4(41.918,20.187,43.80,2.82)
};
inline float relayLine(float d,float width,float aa) {
    return 1.-smoothstep(max(.0,width-aa),width+aa,abs(d));
}
inline float3 relayPaint(float2 point,uint phase,float2 px,float3 live,float3 team) {
    bool slide=phase==24u || phase==25u;
    float width=phase==3u ? 83. : (phase>=4u && phase<=6u ? 84. : (phase==7u || slide ? 82. : 81.));
    if (phase>=40u || any(point<0.) || point.x>=width || point.y>=84.) return live;
    float d=point.x-(slide ? 42. : 41.);
    // Slot 151 and the YAPSIS_B beacon have independent ownership.
    // Keep the fixed red warning lamps below the cap (rows 21–26)
    // outside the team-paint logic even as a boom crosses that area.
    float limit=point.y<27. || point.y>76. ? 10.5 : 4.75;
    if (abs(d)<=limit) return live;
    float peak=max(live.r,max(live.g,live.b));
    if (peak<.028 || min(live.r,min(live.g,live.b))>.81) return live;
    float angle=float(phase)*.15707963268;
    float c=cos(angle), s=sin(angle);
    float4 basis=float4(c,s,c*c-s*s,2.*c*s);
    float aa=clamp(.52*max(abs(px.x),abs(px.y)),.10,.84);
    float best=0., lateral=0., radius=1., cap=0., joint=0., lengthToFoot=0.;
    bool boom=false;
    // Select a single surface where two arms cross. A closer bearing
    // wins equal coverage. Never add a pixel to the live silhouette.
    for (uint k=0u;k<3u;++k) {
        float4 spec=relayArm[k];
        float2 tip=spec.xy+float2(dot(relayX[k],basis)+(slide ? 1. : 0.),dot(relayY[k],basis));
        float2 foot=tip+float2(0.,spec.z);
        float2 origin=float2(41.8+(slide ? 1. : 0.),spec.y+spec.z);
        float2 p=point-tip, v=foot-origin;
        float len=max(1.,length(v));
        float2 tangent=v/len;
        float2 normal=float2(-tangent.y,tangent.x)*(v.x<0. ? -1. : 1.);
        float run=dot(point-origin,tangent), crossbar=dot(point-origin,normal);
        float bar=spec.w*.83;
        float shaft=spec.w*(.73+.27*smoothstep(.5,4.,p.y)+.12*smoothstep(.59,.92,p.y/spec.z));
        float upright=relayLine(p.x,shaft+.15,aa)*smoothstep(-.35-aa,.2+aa,p.y)*
                      (1.-smoothstep(spec.z,spec.z+1.+aa,p.y));
        float arm=relayLine(crossbar,bar+.31,aa)*smoothstep(.2,1.5,run)*
                  (1.-smoothstep(len-.5,len+1.,run));
        float hinge=length((point-foot)*float2(.95,1.04));
        float pivot=relayLine(hinge,spec.w*1.31,aa);
        float score=max(pivot,max(upright,arm))*(.96+.04*saturate(.5+v.y/40.));
        if (score>best) {
            best=score;
            boom=arm>upright;
            lateral=boom ? crossbar : p.x;
            radius=boom ? bar : shaft;
            cap=p.y;
            lengthToFoot=spec.z-p.y;
            joint=hinge/(spec.w*1.31);
        }
    }
    if (best<.02) return live;
    float lum=dot(live,float3(.2126,.7152,.0722));
    float u=clamp(lateral/radius,-1.,1.);
    float z=sqrt(max(0.,1.-u*u));
    float light=saturate(.72*z-.58*u);
    float edge=relayLine(lateral+.37*radius,.35,aa);
    float brass=light*(.77+.23*smoothstep(.07,.48,lum));
    float3 metal=float3(.127,.089,.060)+float3(.75,.565,.224)*brass;
    metal+=float3(.42,.39,.27)*edge;
    metal+=float3(.20,.20,.18)*relayLine(lateral-.78*radius,.23,aa);
    if (!boom) {
        // Brass pole tips and the recessed steel sleeve above each pivot.
        float sleeve=relayLine(lengthToFoot-4.55,1.13,aa);
        metal=mix(metal,float3(.185,.213,.263)*(.64+light)+.23*edge,sleeve*.82);
        metal+=float3(.33,.27,.14)*relayLine(lengthToFoot-5.62,.21,aa);
        metal*=1.-.47*relayLine(cap-2.14,.32,aa);
        metal+=float3(.32,.31,.22)*relayLine(cap-.92,.42,aa);
    }
    float rim=relayLine(joint-.77,.086,.38*aa);
    float hub=1.-smoothstep(.72-.22*aa,1.+.22*aa,joint);
    float3 bearing=float3(.151,.172,.216)*(.63+light)+float3(.57,.49,.34)*rim;
    bearing+=float3(.56,.61,.67)*relayLine(joint,.28,.24*aa);
    metal=mix(metal,bearing,.81*hub);
    // The live pixels may contain either a dark red palette reference or
    // the already remapped house paint. Keep all other metallic areas warm.
    float3 hue=live/peak;
    float dye=max(team.r,max(team.g,team.b));
    float reference=smoothstep(.62,.795,hue.r-max(hue.g,hue.b));
    bool amber=team.r>=team.g*.98 && team.g>team.b*1.25 && team.g>team.r*.50;
    float error=length(hue-team/max(.02,dye));
    float match=1.-(amber ? smoothstep(.019,.063,error) : smoothstep(.17,.48,error));
    float colored=smoothstep(.20,.53,1.-min(hue.r,min(hue.g,hue.b)));
    float mask=dye>.03 ? max(reference,match*colored) : 0.;
    float3 enamel=team*(.43+.43*light+.20*edge)+float3(.25,.28,.32)*rim+.08*edge;
    float3 paint=mix(metal,enamel,mask);
    float weight=best*smoothstep(limit,limit+.85,abs(d));
    weight*=mix(.79,.94,mask)*smoothstep(.027,.11,peak);
    return mix(live,saturate(paint),weight);
}

inline float rampBand(float d,float halfWidth,float aa) {
    // Difference of two filtered edges keeps narrow lips quiet at 1:1.
    return smoothstep(-aa,aa,d+halfWidth)-smoothstep(-aa,aa,d-halfWidth);
}
inline float rampPhase(float d,float pitch) {
    return d-pitch*floor(d/pitch+.5);
}
inline float rampSeam(float d,float aa) {
    return .092*rampBand(d-.56,.31,aa)-.144*rampBand(d+.21,.41,aa);
}
inline float3 rampRail(float3 bed,float d,float w,float aa,float3 paint) {
    // Recess, painted shoulder and narrow skylight along the sunward edge.
    float profile=saturate(.52+.48*d/w);
    float3 finish=paint*(.55+.52*profile);
    finish+=float3(.37,.386,.41)*rampBand(d-.43*w,min(.44,.29*w),aa);
    float3 channel=mix(bed,float3(.056,.064,.08),rampBand(d,w+.85,aa));
    return mix(channel,finish,rampBand(d,w,aa));
}
inline float3 rampApron(float a,float b,float aa,float3 albedo,float lum) {
    float u=rampPhase(a+4.,17.6);
    float v=rampPhase(b-3.,18.);
    float seam=rampSeam(u,aa)+rampSeam(v,aa);
    float nail=rampBand(abs(u)-6.7,.45,aa)*rampBand(abs(v)-7.,.48,aa);
    return albedo*(.82+.39*saturate(lum*1.6)+.003*(u-v))+.61*seam+.16*nail;
}
inline float3 rampRunway(float a,float b,float aa,float3 team,float lum) {
    // GG AIRF BB. Four interrupted centre bars, recessed shoulders and six
    // short red/house-colour clamps on the near edge of the airstrip.
    float side=abs(a-104.25);
    float joint=rampPhase(b+.25,25.);
    float wear=rampBand(side-7.35,2.6,3.1)+.45*rampBand(side-14.3,1.2,2.);
    float shade=.305+.136*(lum-.30)-.044*wear+.024*rampBand(side,18.,7.);
    shade+=.28*rampSeam(joint,aa)+.27*rampSeam(side-14.8,aa);
    float3 asphalt=shade*float3(.955,.994,1.063);
    float3 shoulder=rampApron(a,b,aa,float3(.236,.251,.26),lum);
    asphalt=mix(asphalt,shoulder,smoothstep(21.9-aa,21.9+aa,side));
    asphalt+=rampSeam(side-22.,aa)+.12*rampBand(side-20.88,.38,aa);
    float dash=rampBand(a-104.18,1.02,aa)*rampBand(rampPhase(b+57.87,41.2),8.02,aa);
    asphalt=mix(asphalt,float3(.747,.763,.769)*(.85+.28*lum),dash);
    float edge=max(abs(b-1.)-73.6,side-27.7);
    asphalt=mix(asphalt,float3(.083,.093,.111),smoothstep(-aa,aa,edge));
    asphalt+=.145*rampBand(edge+.81,.36,aa);
    float stop=rampBand(rampPhase(b-16.25,30.),1.16,aa);
    float d=a-134.27+stop*.83;
    asphalt=rampRail(asphalt,d,1.05+.82*stop,aa,team*.89);
    asphalt+=float3(.69,.58,.34)*stop*rampBand(a-132.3,.49,aa);
    return asphalt;
}
inline float3 rampConcrete(bool factory,float a,float b,float aa,float3 team,float lum) {
    // Soviet aprons are the same pale pre-cast concrete. The refinery's
    // short paired curbs end well before the far lip of its loading pad.
    float end=factory ? 83.1 : 49.4;
    float c=factory ? b-.18+.178*(a-72.) : b+2.22+.36*(a-28.);
    float side=abs(c);
    float3 bed=rampApron(a,b,aa,float3(.484,.469,.428),lum);
    float rubber=rampBand(side-8.8,2.2,1.95);
    float3 deck=float3(.618,.61,.578)*(.87+.21*lum-.17*rubber);
    deck+=.58*rampSeam(a-end+12.,aa)+.41*rampSeam(c,aa);
    deck-=.105*rampBand(side-12.25,.84,aa);
    bed=mix(bed,deck,rampBand(c,14.2,aa));
    float arm=factory ? rampBand(a-72.48,9.84,aa) :
                        rampBand(a-(c<0. ? 29.94 : 26.2),5.92,aa);
    float rail=side-(factory ? 15.76 : 17.5);
    float3 enamel=rampRail(bed,-rail,c<0. ? 1.69 : 1.29,aa,team);
    bed=mix(bed,enamel,arm);
    bed=mix(bed,rampRail(bed,end-a,.93,aa,float3(.67,.606,.435)),
            rampBand(c,18.5,aa));
    return bed;
}
inline float3 rampBrassCap(float3 bed,float2 p,float aa,bool crushed) {
    // The original eight-pixel drum has a convex lid and two brass
    // hoops. Project each band around its front face. The rear one is
    // bent to the right in the second drawing of YZWEAPBB.
    if (p.x< -6. || p.x>9. || p.y< -4. || p.y>14.) return bed;
    float bend=crushed ? 1.-smoothstep(.5,10.,p.y) : 0.;
    p-=float2(2.93,2.21)*bend;
    float across=clamp(p.x*.247,-1.,1.);
    float arc=sqrt(max(0.,1.-across*across));
    float y=p.y-arc*1.69;
    float sky=.23+.54*arc-.24*across;
    float spec=rampBand(p.x+1.43,.68,aa);
    float face=rampBand(p.x,3.97,aa);
    float profile=rampBand(y-4.27,4.90,aa);
    float3 steel=float3(.113,.096,.089)+sky*float3(.21,.182,.149)
                 +spec*float3(.24,.206,.156);
    float3 gold=float3(.85,.534,.102)*sky+spec*float3(.43,.418,.261);
    float hoop=max(rampBand(y-1.16,1.15,aa),rampBand(y-6.72,.93,aa));
    float3 drum=mix(steel,gold,hoop);
    drum+=float3(.273,.229,.141)*(rampBand(y-.5,.35,aa)+rampBand(y-6.19,.43,aa))*arc;
    drum*=1.-.44*rampBand(y-3.22,.57,aa);
    bed*=1.-.38*rampBand(y-9.02,1.,aa)*rampBand(p.x,4.45,aa);
    bed=mix(bed,drum,face*profile);
    float r=length(float2(p.x,p.y*2.23));
    float3 cap=mix(float3(.982,.687,.204),float3(1.,.967,.771),
                   saturate(.86-.032*dot(p+1.,p+1.)));
    cap+=float3(.18,.16,.134)*rampBand(r-3.55,.42,aa);
    cap*=1.-.24*bend;
    bed=mix(bed,float3(.22,.128,.056),rampBand(r,4.53,aa));
    return mix(bed,cap,rampBand(r,3.92,aa));
}

inline float3 rampEpsilon(bool factory,float2 point,float a,float b,float aa,float lum,bool hit) {
    float3 bed=rampApron(a,b,aa,float3(.275,.212,.139),lum);
    constexpr float3 brass=float3(.72,.46,.152);
    if (factory) {
        // Carved steel kerb around the surviving dock. Keep the
        // centreline and guide rails in the original landing plane.
        float bevel=a-83.32;
        float edge=b-29.76;
        float3 paving=rampApron(a,b,aa,float3(.336,.283,.219),lum);
        float3 kerb=float3(.114,.087,.062)+
                    float3(.322,.266,.186)*rampBand(bevel+.42,.65,aa);
        bed=mix(paving,kerb,smoothstep(-1.5-aa,-.97+aa,bevel));
        bed+=.65*rampSeam(edge,aa);
        float c=b+16.93+.093*(a-74.);
        float side=abs(c);
        float3 centre=float3(.564,.542,.498)*(.88+.24*lum);
        centre+=.043*rampBand(a-75.,1.9,1.2);
        centre+=.48*rampSeam(a-77.,aa)-.066*rampBand(side-8.,1.76,1.34);
        float3 lane=mix(bed,centre,rampBand(c,14.82,aa));
        lane=rampRail(lane,side-15.2,.92,aa,brass*.81);
        lane=rampRail(lane,81.54-a,1.05,aa,brass*.87);
        bed=mix(bed,lane,rampBand(c,17.3,aa));
        bed+=.55*rampSeam(b-28.,aa);
        bed=rampBrassCap(bed,point-float2(66.,1.65),aa,hit);
        bed=rampBrassCap(bed,point-float2(78.98,27.02),aa,false);
    } else {
        float c=b+2.92+.163*(a-57.);
        float side=abs(c);
        float cleat=rampPhase(a-49.3,6.24);
        float3 track=float3(.243,.225,.205)+rampSeam(cleat,aa);
        track+=float3(.284,.231,.176)*rampBand(cleat-1.39,.75,aa);
        bed=mix(.78*bed,track,rampBand(c,6.6,aa));
        bed=rampRail(bed,side-7.54,1.27,aa,brass);
        bed+=.14*rampBand(side-10.48,.51,aa);
        bed=mix(bed,bed*.52,smoothstep(63.4,65.2,a));
    }
    return bed;
}
inline float3 rampBays(bool twin,float a,float b,float aa,float lum) {
    // Allied single lane and the pair of Foehn roll-out tracks. The middle
    // spine on the latter lines up with the divider between the doors.
    float c=twin ? b-1.54+.12*(a-58.) : b-3.4+.14*(a-62.);
    float end=twin ? 62.6 : 68.18;
    float side=abs(c);
    float lane=twin ? side-6.97 : c;
    float3 bed=rampApron(a,b,aa,twin ? float3(.14,.151,.18) : float3(.226,.238,.247),lum);
    float3 panel=float3(.383,.398,.436)*(.77+.45*lum);
    float teeth=rampPhase(a,3.64);
    panel+=.78*rampSeam(teeth,aa)-.079*rampBand(abs(lane)-(twin ? 3.73 : 8.36),1.16,aa);
    bed=mix(bed,panel,rampBand(c,14.68,aa));
    float track=twin ? min(side,abs(side-14.04)) : abs(side-14.75);
    bed=mix(bed,float3(.129,.143,.16),rampBand(track,2.06,aa));
    bed=mix(bed,float3(.63,.675,.73),rampBand(track,1.03,aa));
    bed=mix(bed,rampRail(bed,end-a,.87,aa,float3(.57,.58,.55)),rampBand(c,16.16,aa));
    return bed;
}
inline float3 rampOre(bool allied,float a,float b,float aa,float3 team,float lum) {
    // Both conveyors run downhill between enamel buffers. Their elevated
    // rails project at a different slope from the flat supporting slab.
    float c=allied ? b-6.1+.34*(a-75.) : b-3.29+.399*(a-60.);
    float side=abs(c), end=allied ? 96.03 : 66.91;
    float3 bed=rampApron(a,b,aa,allied ? float3(.235,.233,.219) : float3(.161,.172,.19),lum);
    float3 slat=float3(.493,.542,.61)*(.70+.32*lum);
    slat+=rampSeam(rampPhase(a-1.,4.47),aa);
    slat+=.23*rampBand(c,allied ? 4.65 : 1.38,aa);
    float width=allied ? 11.48 : 8.1;
    bed=mix(bed,slat,rampBand(c,width,aa));
    bed=rampRail(bed,side-width+.96,.9,aa,float3(.51,.534,.56));
    float stop=allied ? rampBand(a-75.33,6.6,aa) : rampBand(a-58.67,9.33,aa);
    float bumper=side-(allied ? 18.52 : 10.95);
    bed=mix(bed,rampRail(bed,-bumper,allied ? 2.92 : 1.44,aa,team),stop);
    if (allied) {
        float warning=rampBand(a-84.85,1.01,aa)+rampBand(a-89.41,1.01,aa);
        bed=mix(bed,float3(.922,.683,.186),warning*rampBand(side-19.,4.82,aa));
    }
    return mix(bed,rampRail(bed,end-a,.77,aa,float3(.409,.448,.49)),rampBand(c,width+1.29,aa));
}
// A worn recess with a chipped outer edge and an exposed metal lip. All
// coordinates are on the floor plane. The ash, split, and glint stay fixed
// to the original contact while scrolling, and fade at coarse footprints.
inline float3 rampStrike(float3 bed,float2 offset,float2 radii,float aa,float lum,float amount) {
    float2 p=offset/radii;
    float edge=dot(p,p);
    if (edge>=1.6) return bed;
    float grit=abs(rampPhase(offset.x+.78*offset.y,5.8))*.063
              -abs(rampPhase(offset.y-.32*offset.x,7.2))*.052;
    float detail=1.-smoothstep(.72,1.94,aa);
    float d=edge+grit*detail;
    float ash=1.-smoothstep(.20,1.34,d);
    float pit=1.-smoothstep(.01,.74,d);
    float split=offset.x+.39*offset.y+abs(rampPhase(offset.y+.93,6.2))*.72-1.1;
    float cut=rampBand(split,.52,aa)*ash;
    float light=rampBand(split-.95,.39,aa)*ash;
    float rim=rampBand(d-.49,.092,max(.086,aa*.16))*saturate(.39-p.x);
    float3 soot=mix(bed,bed*float3(.51,.376,.286),ash);
    float3 charred=float3(.092,.076,.063)+float3(.48,.349,.196)*lum*.36;
    soot=mix(soot,charred,pit*.78);
    soot*=1.-.59*cut;
    soot+=float3(.21,.156,.095)*(light+.72*rim)*detail;
    return mix(bed,soot,amount);
}
inline float3 rampDamage(uint cell,float3 bed,float a,float b,float aa,float lum) {
    // The two patches on GGAIRFBB frame 1 straddle the two inner dashes.
    // Preserve the centreline at both ends and the house-coloured curb.
    float2 ab=float2(a,b);
    if (cell==29u) {
        bed=rampStrike(bed,ab-float2(103.,-30.),float2(20.,28.),aa,lum,.92);
        return rampStrike(bed,ab-float2(104.,25.),float2(17.,21.),aa,lum,.84);
    }
    // The steel slats and buffer paint survive the broken side slabs.
    if (cell==18u) return rampStrike(bed,ab-float2(65.,-29.),float2(21.,21.),aa,lum,.92);
    if (cell==105u) return rampStrike(bed,ab-float2(42.,-26.),float2(16.,17.),aa,lum,.79);
    if (cell==20u) return rampStrike(bed,ab-float2(63.,9.),float2(7.,13.),aa,lum,.65);
    if (cell==106u) return rampStrike(bed,ab-float2(55.,15.),float2(10.,14.),aa,lum,.75);
    // Pre-cast concrete. A broad oil burn covers the Soviet loading pad,
    // while the factory's discharge lane has a fractured left shoulder.
    if (cell==48u) return rampStrike(bed,ab-float2(39.,-1.),float2(17.,15.),aa,lum,1.);
    if (cell==50u) return rampStrike(bed,ab-float2(55.,-33.),float2(19.,18.),aa,lum,.93);
    if (cell==79u) return rampStrike(bed,ab-float2(78.,-16.),float2(14.,22.),aa,lum,.98);
    // YGRIREFNBB has exactly the same indexed picture in both states.
    return bed;
}
inline float3 rampSurface(uint cell,float2 point,float2 px,float3 original,float3 team,bool hit) {
    float2 xy=point;
    float a=.5*xy.x+xy.y,b=.5*xy.x-xy.y;
    float aa=clamp(.63*(.5*px.x+px.y),.32,1.95);
    float lum=luma(original);
    float3 dye=any(team>0.) ? saturate(team) : original;
    float3 paint;
    if (cell==29u) paint=rampRunway(a,b,aa,dye,lum);
    else if (cell==48u || cell==50u) paint=rampConcrete(cell==50u,a,b,aa,dye,lum);
    else if (cell==77u || cell==79u) paint=rampEpsilon(cell==79u,xy,a,b,aa,lum,hit);
    else if (cell==20u || cell==106u) paint=rampBays(cell==106u,a,b,aa,lum);
    else if (cell==18u || cell==105u) paint=rampOre(cell==18u,a,b,aa,dye,lum);
    else return original;
    if (hit) paint=rampDamage(cell,paint,a,b,aa,lum);
    // Preserve the live shadows and contact shading at the very darkest
    // edges. Geometry, registration and elapsed time never enter the tint.
    float visibility=smoothstep(.004,.107,lum);
    if (cell==79u) visibility=max(visibility,.86*smoothstep(.004,.032,lum));
    return mix(original,saturate(paint),.92*visibility);
}
// The host must already have a live matching pavement fragment. Test the
// exact drawing before translating it back to the healthy pivot axes.
// Never stretch a cropped frame across the original lane or exit.
inline float3 registeredRamp(uint cell,float2 size,float2 point,float2 px,float3 original,float3 team,bool hit,bool joint=false) {
    if (any(point<0.) || any(point>=size) || (all(original==0.) && !joint)) return original;
    float2 expected;
    switch(cell) {
        case 18u: expected=hit ? float2(117.,61.) : float2(123.,63.); if(hit)point.x+=6.; break;
        case 20u: expected=float2(94.,48.); break;
        case 29u: expected=float2(210.,105.); break;
        case 48u: expected=float2(63.,36.); break;
        case 50u: expected=hit ? float2(105.,54.) : float2(104.,56.); if(hit)point+=float2(-1.,2.); break;
        case 77u: expected=float2(80.,39.); break;
        case 79u: expected=hit ? float2(92.,69.) : float2(91.,64.); if(hit)point.y+=1.; break;
        case 105u: expected=hit ? float2(86.,42.) : float2(87.,44.); break;
        case 106u: expected=float2(84.,43.); break;
        default: return original;
    }
    if (any(size!=expected)) return original;
    // Use a muted base only after both the world draw and the final
    // display prove an interior black palette joint of this exact ramp.
    float3 base=joint && all(original==0.) ? float3(.132,.119,.101) : original;
    return rampSurface(cell,point,px,base,team,hit);
}
inline float3 loadingRamp(uint cell,float2 size,float2 point,float2 px,float3 original,float3 team) {
    return registeredRamp(cell,size,point,px,original,team,false);
}
inline float3 damagedLoadingRamp(uint cell,float2 size,float2 point,float2 px,float3 original,float3 team) {
    return registeredRamp(cell,size,point,px,original,team,true);
}
// These two sites own a finished ground drawing rather than a separate
// loading lane. Take the lit, team-coloured atlas result after remapping.
// CAAIRP shares image 31 with the Allied Runway at a different size.
inline bool damagedGroundPose(uint4 info,float2 size) {
    return info.y==48u && info.z==0u && info.w==1u &&
        ((info.x==31u && all(size==float2(209.,109.))) ||
         (info.x==92u && all(size==float2(114.,61.))));
}
inline float3 damagedGroundPaint(float3 paint,uint cell,float2 point,float2 px,float3 original) {
    float2 ab=float2(.5*point.x+point.y,.5*point.x-point.y);
    float aa=clamp(.63*(.5*px.x+px.y),.32,1.95);
    float lum=luma(original);
    if (cell==31u) {
        // GGHPADBB frame 1 has two blast beds across the centreline.
        // The bright thresholds and long enamelled edges survive the hit.
        if (abs(ab.x-106.)>24. || abs(ab.y)>64.) return paint;
        float3 bed=rampStrike(paint,ab-float2(106.,-31.),float2(21.,29.),aa,lum,.98);
        bed=rampStrike(bed,ab-float2(105.,22.),float2(18.,25.),aa,lum,.88);
        float fade=rampBand(ab.x-106.,21.,3.)*rampBand(ab.y,59.,5.);
        return mix(paint,bed,fade);
    }
    if (cell==92u) {
        // NZTBNKBB frame 1. Two scored opposing tracks flank the centre
        // joint. Leave the house border and the separate lid actor alone.
        float inside=max(abs(ab.x-58.)-23.,abs(ab.y+1.)-20.);
        if (inside>=1.) return paint;
        float3 bed=rampStrike(paint,ab-float2(44.,8.),float2(11.,18.),aa,lum,.98);
        bed=rampStrike(bed,ab-float2(72.,-9.),float2(12.,14.),aa,lum,1.);
        float split=ab.x+.52*ab.y-59.+.72*abs(rampPhase(ab.y,6.8));
        float chip=rampBand(split,.58,aa);
        float light=rampBand(split+1.09,.46,aa);
        bed=bed*(1.-.62*chip)+light*float3(.115,.089,.052);
        return mix(paint,bed,1.-smoothstep(-2.,1.,inside));
    }
    return paint;
}

inline float aeroLine(float2 q,float2 end,float radius,float aa) {
    float2 d=q-end*saturate(dot(q,end)/dot(end,end));
    return 1.-smoothstep(radius-aa,radius+aa,length(d));
}
__attribute__((noinline)) float3 aerodomeField(float2 p,float2 px,float3 team,bool hit=false) {
    float aa=clamp(.61*(.5*px.x+px.y),.32,1.85);
    float a=.5*p.x+p.y, b=.5*p.x-p.y;
    float u=a-188.25;
    float crosswind=rampPhase(b+4.25,14.75);
    float groove=rampPhase(a-1.5,14.75);
    // Restrained variation in metal and concrete reads at 1x without
    // the moving checkerboard caused by high-frequency surface noise.
    float dirt=fract(dot(floor(p),float2(.35273,.61079)))-.5;
    float patina=.09*sin(.39*crosswind+.57*groove)+dirt*.15;
    float3 gold=float3(.836,.599,.244);
    float3 steel=float3(.74,.761,.802);
    float3 tar=float3(.146,.14,.15)+.024*dirt+.2*rampSeam(crosswind,aa);
    float3 apron=float3(.34,.268,.186)*(1.+patina)+.62*rampSeam(groove,aa)+.57*rampSeam(crosswind,aa);
    float nails=rampBand(abs(groove)-5.97,.35,aa)*rampBand(abs(crosswind)-5.95,.33,aa);
    apron+=steel*.30*nails;
    // Reflect the two buttresses in the side shoulders. Their contact
    // shadows and footplates end before any of the four blue discs.
    float foot=p.x<88. ? max(a-134.5,b+112.) : max(a-205.5,-b-21.);
    foot=max(foot,abs(p.x-105.)<61. ? 6. : -20.);
    float lit=smoothstep(-.3,5.,foot);
    apron*=.69+.31*lit;
    apron+=rampSeam(foot,aa)*.38+gold*.08*rampBand(foot+1.96,.41,aa);
    float bevel=max(-b-140.7,-a+131.85);
    apron*=.63+.37*smoothstep(-.32,2.93,-bevel);
    apron+=gold*.37*rampBand(bevel+1.7,.53,aa);
    // A short continuation of the white gangway leading to the hangar.
    float2 door=float2(p.x-130.,a-154.);
    float walk=max(abs(door.x)-9.32,door.y-8.8);
    float step=rampPhase(p.y+1.,4.);
    apron=mix(apron,steel*(.85+.09*patina+.83*rampSeam(step,aa)),
             1.-smoothstep(-aa,aa,walk));
    apron+=rampSeam(walk,aa);
    // Recessed graphite strip, two pale side rails, gold centre stripe.
    float shoulder=abs(u)-13.3;
    float along=max(-b-135.,b+27.);
    float field=max(shoulder,along);
    float3 pavement=mix(tar,apron,smoothstep(-aa,aa,field));
    pavement+=rampSeam(field,aa)*.8;
    float endcap=abs(b+81.)-54.1;
    pavement+=rampBand(endcap+.5,.51,aa)*rampBand(u,17.,aa)*gold*.73;
    float inside=abs(u)-17.1;
    float guide=max(abs(inside)-3.05,endcap);
    float3 rail=steel*(.82+.06*dirt+.035*inside+.5*rampSeam(crosswind,aa));
    pavement=mix(pavement,rail,1.-smoothstep(-aa,aa,guide));
    pavement+=1.1*rampSeam(guide,aa);
    pavement=mix(pavement,gold*.83,rampBand(u,.51,aa)*(1.-smoothstep(-aa,aa,along+.35)));
    float rim=max(u-30.2,max(-b-140.5,b+3.));
    pavement=mix(pavement,float3(.10,.074,.064),smoothstep(-.72-aa,-.72+aa,rim));
    pavement+=gold*rampBand(rim+1.85,.57,aa)*.67;
    if (hit) {
        // Both source rectangles cross these same streaks. Hold the
        // scorches to the decking and do not darken the touchdown discs.
        float2 near=(p-float2(89.,102.))/float2(34.,21.);
        float2 far=(p-float2(130.,105.))/float2(24.,18.);
        float zone=min(dot(near,near),dot(far,far));
        float stripe=rampPhase(.18*p.x+.48*p.y+.58*sin(p.y*.19),3.6);
        float drag=1.-smoothstep(.65,1.7,abs(stripe));
        float scorch=1.-smoothstep(.12,1.68,zone+.23*dirt);
        float abrasion=.115+.042*dirt+.051*drag+.32*scorch;
        pavement=pavement*(1.-abrasion)+float3(.059,.036,.022)*abrasion;
        pavement+=float3(.065,.045,.026)*smoothstep(.2,.4,dirt)*scorch;
    }
    // The four ring lights are supplied separately by YAAIRF_A. Centres
    // follow their measured 59 x 29 px spacing and the landing positions.
    float2 centre=float2(107.5,120.);
    if (u>0.) centre.x+=59.;
    if (b< -81.+(u>0. ? 14.75 : -14.75)) centre+=float2(-59.,29.);
    float2 v=p-centre;
    float2 pad=float2(v.x*.5+v.y,v.x*.5-v.y);
    float edge=max(abs(pad.x),abs(pad.y))-10.9;
    if (edge>5.) return saturate(pavement);
    float shadow=max(abs(pad.x-1.38),abs(pad.y+1.38))-11.8;
    pavement*=.57+.43*smoothstep(-.75,2.,shadow);
    float3 plate=steel*(.285+.055*patina-.005*pad.x+.002*pad.y);
    plate+=.06*rampSeam(abs(pad.y)-7.65,aa);
    plate=mix(plate,float3(.079,.066,.063),smoothstep(-1.06-aa,-1.06+aa,edge));
    plate+=gold*(.81-.014*pad.x)*rampBand(edge+1.,.60,aa);
    float2 disk=float2(.5*v.x,v.y);
    float r=length(disk);
    float3 dye=any(team>0.) ? team/max(.65,max(team.r,max(team.g,team.b))) : gold;
    plate=mix(plate,dye*(1.01-.029*disk.y)+.071+.08*patina,1.-smoothstep(6.05-aa,6.05+aa,r));
    plate=mix(plate,float3(.07,.06,.073),rampBand(r-6.42,.62,aa));
    plate+=steel*.47*rampBand(r-7.25,.32,aa);
    // Dark, forked navigation emblem foreshortened to the same projection.
    float fork=max(aeroLine(disk,float2(-5.3,3.35),.63,aa),
               max(aeroLine(disk,float2( .4,-4.46),.68,aa),
                   aeroLine(disk,float2( 4.25,-1.8),.66,aa)));
    plate=mix(plate,float3(.043,.041,.067),fork);
    float clamps=rampBand(abs(pad.x)-8.,.47,aa)*rampBand(abs(pad.y)-8.,.54,aa);
    plate+=steel*clamps;
    return saturate(mix(plate,pavement,smoothstep(-aa,aa,edge)));
}

inline float3 aerodomeTower(float3 paint,float2 p,float2 px,uint mast,uint globe,uint row) {
    // Keep the facets and ribs of the illustrated glass. The filtered
    // violet pulse follows the original six rising / falling exposures.
    if (globe>0u && globe<=6u && p.y<40. && abs(p.x-131.)<32.) {
        float2 q=(p-float2(131.,19.2))/float2(30.15,19.45);
        float d=dot(q,q);
        float phase=float(min(globe-1u,7u-globe))*.333333;
        float glass=(1.-smoothstep(.88,1.05,d))*(1.-smoothstep(.068,.186,paint.r-paint.b));
        float panel=smoothstep(.046,.119,luma(paint));
        float3 shine=float3(.136,.128,.364)+float3(.127,.127,.161)*phase;
        float2 flare=q-float2(-.21-.13*phase,-.24);
        float lens=1.-smoothstep(.0,.5,dot(flare,flare));
        shine+=float3(.377,.362,.326)*lens*(.53+.47*phase);
        paint+=glass*(.038+.73*panel)*shine;
    }
    if (mast>0u && mast<=8u && p.y>26. && p.y<60. && abs(p.x-185.5)<9.) {
        // The eight blade phases run at a different rate to the globe.
        float x=p.x-185.5;
        float profile=sin(.78539816*float(mast-1u));
        float spec=rampBand(x-3.6*profile,.74,max(.38,px.x*.66));
        float cap=rampBand(p.y-44.5,11.,3.)*rampBand(x,6.,1.2);
        paint+=cap*spec*float3(.31,.34,.393)*smoothstep(.06,.28,luma(paint));
    }
    // Seven recessed lamps pulse outwards from above the door. Dark
    // stages 6..8 remain dark while other attachments keep moving.
    if (row>0u && row<=6u && abs(p.y-61.)<3. && abs(p.x-130.5)<26.) {
        float n=round((p.x-130.5)/7.75);
        float stage=float(row-1u)-abs(n);
        float bright=stage==0. ? .65 : stage==1. ? 1. : (stage<4.) ? .105 : 0.;
        float bulb=rampBand(p.x-130.5-7.75*n,1.06,max(.4,.65*px.x))*
                   rampBand(p.y-61.,.51,max(.4,.65*px.y));
        paint+=float3(.75,.82,1.)*bright*bulb;
    }
    return saturate(paint);
}
inline float3 aerodomePaving(float2 p,float2 px,float3 team,float3 original,bool damaged) {
    if (p.y<98.) return original;
    return aerodomeField(p,px,team,damaged);
}
inline float3 aerodomeBody(float3 paint,float2 p,float2 px,float3 team,bool hit=false) {
    // Blend at the bases of the parapet vents and the stair, before
    // reaching the two old inlaid diamonds on the painted upper runway.
    float approach=min(.5*p.x+p.y-141.,p.y-86.5-.34*max(0.,p.x-153.));
    // Ease the stair and tower plinths into the matching runway apron.
    float apron=min(p.y-123.-p.x*.118,43.-p.x);
    float east=min(p.y-94.5-.24*(p.x-182.),p.x-173.);
    approach=max(approach,max(apron,east));
    if (approach<=0.) return paint;
    return mix(paint,aerodomeField(p,px,team,hit),smoothstep(0.,3.,approach));
}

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

// A and B have independent clocks. Values are the two actual actor
// frames plus one. An absent actor leaves the corresponding plate alone.
inline float3 vaultLights(float3 paint,float2 point,uint arch,uint doors,float2 px) {
    if (arch>0u && arch<=6u && point.x>24. && point.x<67. && point.y>18. && point.y<82.) {
        // Centres and axes of the glass teeth in the registered painting.
        // The two lower housings hide the wheel between y=58 and y=75.
        // Pick one socket only. There is no per-pixel loop over the rim.
        float4 lens;
        float2 span;
        float sign=1.;
        if (point.y>58.) {
            if (point.y<74.5 || point.x>27.55) return paint;
            float row=clamp(round((point.y-78.16)*.5),-1.,1.);
            lens=float4(26.37,78.16+2.*row,0.,1.);
            span=float2(.72,.39);
            sign=row<0. ? -1. : 1.;
        } else if (point.y>52.68) {
            lens=float4(28.88,55.94,1.,0.); span=float2(.91,.81);
        } else if (point.y>46.14) {
            lens=float4(29.41,49.43,1.,-.06); span=float2(1.84,.88); sign=-1.;
        } else if (point.y>40.10) {
            lens=float4(30.13,42.96,.98,.21); span=float2(2.32,1.10);
        } else if (point.y>35.) {
            lens=float4(33.31,37.57,.99,.11); span=float2(2.28,.96); sign=-1.;
        } else if (point.y>30.12) {
            lens=float4(37.04,32.52,1.,.10); span=float2(2.25,.94);
        } else if (point.x<43.25) {
            lens=float4(41.01,28.06,.96,.28); span=float2(1.89,1.08); sign=-1.;
        } else if (point.x<48.45) {
            lens=float4(46.14,25.14,.78,.62); span=float2(1.72,1.05);
        } else if (point.x<52.55) {
            lens=float4(50.38,22.95,.28,.96); span=float2(1.41,.87); sign=-1.;
        } else if (point.x<57.51) {
            lens=float4(55.14,21.84,.47,-.88); span=float2(2.04,1.02);
        } else if (point.x<62.24) {
            lens=float4(60.08,21.78,.23,-.97); span=float2(2.00,1.27); sign=-1.;
        } else {
            lens=float4(64.38,25.39,.23,.97); span=float2(1.89,1.18);
        }
        float2 q=point-lens.xy;
        if (dot(q,q)>9.) return paint;
        float2 local=float2(dot(q,lens.zw),dot(q,float2(-lens.w,lens.z)));
        float2 r=abs(local)-span+.55;
        float d=length(max(r,0.))+min(max(r.x,r.y),0.)-.55;
        float aa=clamp(.57*max(px.x,px.y),.17,.62);
        if (d>=aa+.61) return paint;
        // Neighbouring emitters are half a tooth pitch apart. Advance
        // by a sixth pitch from the crown towards the bottom on each
        // pose, keeping the moving highlight inside the fitted glass.
        float turn=(arch==1u ? 1. : arch==4u ? -1. : arch==2u || arch==6u ? .5 : -.5);
        float advance=arch==2u || arch==3u ? .8660254 : arch>=5u ? -.8660254 : 0.;
        float2 tangent=point.y>40. ? float2(.08,-.99) :
                       point.y>26.7 ? float2(.69,-.72) : float2(.97,-.21);
        float a=clamp(dot(q,tangent)*.52,-.82,.82);
        float pulse=saturate(.5+.5*sign*(turn*(1.-.48*a*a)-advance*a));
        // Fit the green excess of the six source poses. The final two
        // lose light at the foot of the original wheel as it turns out
        // of sight. Here those diodes remain painted, so fade them too.
        float power=arch==1u ? .9154 : arch==2u ? 1. : arch==3u ? .9301 :
                    arch==4u ? .8607 : arch==5u ? .638 : .575;
        float lamp=(.12+.88*pulse)*power;
        float core=1.-smoothstep(-.69-aa*.68,-.08+aa*.26,d);
        float cover=1.-smoothstep(-aa,aa,d);
        float halo=1.-smoothstep(-.12,aa+.61,d);
        float3 tint=mix(float3(.069,.53,.41),float3(.36,1.10,.99),core);
        float3 glass=float3(.025,.089,.081)+tint*lamp;
        float3 gleam=float3(.21,.25,.23)*core*(.73+.27*turn)*lamp*lamp;
        float3 base=paint+float3(.011,.061,.054)*halo*lamp*(1.-saturate(paint));
        return mix(base,saturate(glass+gleam),cover*.91);
    }
    if (doors>0u && doors<=4u && point.x>134. && point.x<175. && point.y>79. && point.y<107.) {
        // B is two grey moving insets, not the green door-frame strips.
        // Unskew their face planes and sweep a narrow reflection across
        // each of the paired bevels. The factory emblem is between them.
        bool left=point.x<155.;
        float2 q=point-(left ? float2(138.70,100.75) : float2(170.85,85.40));
        q.y+=q.x*.465;
        float2 halfSize=left ? float2(2.91,3.44) : float2(2.75,3.31);
        float aa=clamp(.58*max(px.x,px.y),.17,.62);
        float edge=max(abs(q.x)-halfSize.x,abs(q.y)-halfSize.y);
        if (edge>=aa) return paint;
        float2 t=q/halfSize;
        // Opposing phase of the two original castings. The fourth
        // coefficient preserves the small independent brightness drift.
        float4 k;
        if (left) {
            k=doors==1u ? float4(-.376,.474,.545,.73) : doors==2u ? float4(.32,-.351,.344,.622) :
              doors==3u ? float4(.266,-.314,-.259,-.494) : float4(-.096,.06,-.607,-.958);
        } else {
            k=doors==1u ? float4(.755,-.294,-.42,-.27) : doors==2u ? float4(-.384,-.268,-.34,-.90) :
              doors==3u ? float4(.593,.235,-.265,-.262) : float4(-.331,.032,.534,1.245);
        }
        float ridge=abs(t.x)-.44;
        float facet=(1.-smoothstep(.04,.34+aa*.16,abs(t.y+ridge)))*1.7-.42;
        float slope=dot(k.xy,t)+k.z*(2.4*t.x*t.y+facet);
        float light=(k.w+10.5*slope)/255.;
        float mask=1.-smoothstep(-aa,aa,edge);
        return saturate(paint+float3(.91,.985,1.06)*clamp(light,-.124,.124)*mask);
    }
    return paint;
}

inline float3 dockGear(texture2d<float> sheet,sampler smp,uint fit,float2 size,
                       float2 point,float2 px,float3 live,float3 team) {
    bool west=fit==250u, east=fit==252u, radio=fit==254u;
    if (!(west || east || radio)) return live;
    if (west && (size.y!=136. || size.x<121. || size.x>130.)) return live;
    if (east && (size.y!=171. || size.x<166. || size.x>173.)) return live;
    if (radio && ((size.y!=142. && size.y!=144. && size.y!=145.) || size.x<129. || size.x>130.)) return live;
    if (radio) point.y+=145.-size.y;
    bool hook=west ? point.x>=101. && point.y>51. :
              east ? point.x>=151. && point.y>60. && point.y<119. :
                     point.x>=110. && point.y>83.;
    if (hook) {
        // Only the highlights change. The sway, cable length, hook and
        // relative position against the water are the live pose.
        float lum=luma(live);
        float edge=smoothstep(.09,.58,lum);
        float3 steel=float3(.078,.087,.112)+float3(.47,.52,.57)*edge;
        float3 brass=float3(.29,.145,.035)+float3(.87,.695,.225)*edge;
        float3 metal=(west && point.y>=96.) ? brass : steel;
        if (east && point.y>=89. && point.y<104. && any(team>0.))
            metal=mix(metal,team*(.61+edge*.66),smoothstep(.07,.28,max(live.b,live.r)-min(live.g,live.b)));
        return mix(live,metal,.63);
    }
    uint k=west ? 0u : east ? 1u : point.y<50. ? 2u : 3u;
    if (k==3u) point-=float2(52.,60.);
    uint2 key=uint2(192u+3u*k,1279u);
    uint4 a=bytesAt(sheet,key), b=bytesAt(sheet,key+uint2(1u,0u)), c=bytesAt(sheet,key+uint2(2u,0u));
    uint2 corner=uint2(a.x+256u*a.y,a.z+256u*b.x);
    if (any(c.xyz!=uint3(21u,81u,131u)+k) || any(corner<2u) || any(corner+2u*b.zy>3838u) ||
        any(point<0.) || any(point>=float2(b.yz))) return live;
    float4 coat=miniature(sheet,smp,(float2(corner)+point.yx*2.)/3840.,2.*min(px.yx,1.)/3840.);
    float3 paint=coat.rgb/max(coat.a,.005);
    float excess=paint.r-max(paint.g,paint.b);
    float mask=smoothstep(.046,.178,excess)*smoothstep(.52,.886,excess/max(.02,paint.r-paint.b));
    if (any(team>0.)) paint=mix(paint,team*(paint.r*1.075)+min(paint.g,paint.b)*.71,mask);
    paint*=float3(.982,1.,1.043)*(.958+.129*smoothstep(.08,.62,luma(live)));
    float3 glint=live*1.14+float3(.041,.047,.06);
    return mix(glint,paint,.98*smoothstep(.028,.96,coat.a));
}

// Each of the 15 healthy poses has 19 cloth columns after the two-pixel
// mast. Each ten-bit pair holds first and exclusive end rows of the hem,
// blue-violet embroidery, and silver embroidery respectively. Missing
// spans collapse to a point during interpolation. No RGB sprite is stored.
constant uint foundrySpans[]={
    0x000001c2u,0x000311e2u,0x000391e2u,0x000411e2u,0x107391e2u,0x106315e2u,0x128415e3u,0x127399e3u,0x18b59a03u,0x20e6a665u,0x1ca52666u,0x1885a667u,0x18b5a667u,0x0005a667u,0x18b5a668u,0x0005a668u,0x00000269u,0x00000000u,0x00000000u,
    0x000001c2u,0x000311e2u,0x000391e2u,0x10739602u,0x104395e2u,0x000415e3u,0x127395e3u,0x125399e2u,0x149419c3u,0x149619c4u,0x18a52285u,0x18b5a687u,0x00062a88u,0x18b5aa88u,0x00062688u,0x18b5a668u,0x0005aa68u,0x0000028au,0x00000000u,
    0x000001c1u,0x00028dc2u,0x000391e2u,0x107391e2u,0x00041202u,0x12739603u,0x12739603u,0x125399e2u,0x145399c2u,0x124515c3u,0x1c6495e4u,0x18b5a286u,0x14962ac8u,0x1ac62aa8u,0x00062aa8u,0x00062688u,0x0005a688u,0x00000288u,0x0000026bu,
    0x000001c1u,0x00028dc1u,0x083311c2u,0x000391e2u,0x10739202u,0x12739a23u,0x12739a03u,0x12841a03u,0x16a419e3u,0x187515c3u,0x1a7515c3u,0x18b519c4u,0x168002a6u,0x0006aac8u,0x00062ac9u,0x00062ac8u,0x000002a8u,0x00000288u,0x0000026bu,
    0x000001c1u,0x00028dc1u,0x00030dc2u,0x000391c2u,0x083391e2u,0x12739602u,0x12739a23u,0x18449e23u,0x1ac49a03u,0x1a8595e3u,0x168519c3u,0x189419c3u,0x107399c4u,0x16a51e26u,0x000626e8u,0x0006aac8u,0x000002c8u,0x000002aau,0x0000022cu,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x0e6311c1u,0x0e6311c2u,0x107391e2u,0x12841602u,0x12841a23u,0x1cd59a23u,0x1e961a03u,0x1c859de3u,0x18b419e3u,0x127399c4u,0x000419c5u,0x00051e06u,0x000626c8u,0x000002e8u,0x000002abu,0x00000000u,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x0e6311c1u,0x0e5291c2u,0x0e5291c1u,0x0e6311c2u,0x12739602u,0x1cd59a23u,0x1e561a23u,0x1eb59e24u,0x18841e04u,0x127399e4u,0x000419e4u,0x128419e5u,0x00051e26u,0x00052287u,0x000002aau,0x00000000u,
    0x000001c1u,0x00028dc1u,0x0e630de2u,0x000391e2u,0x0e6311c2u,0x0e6311c1u,0x0e5291a1u,0x0e6315c2u,0x147395e2u,0x14961a23u,0x0006a244u,0x14800244u,0x14841e25u,0x12641e05u,0x12841de5u,0x00049e05u,0x00049e26u,0x00000288u,0x00000000u,
    0x000001c1u,0x00028dc1u,0x000391e2u,0x000391e2u,0x083391e2u,0x0e6311c2u,0x000391c2u,0x105291a1u,0x126311a2u,0x16a515e2u,0x1e961e43u,0x1494a265u,0x1694a265u,0x14949e46u,0x1474a226u,0x00049e26u,0x00049e06u,0x00000246u,0x0000022bu,
    0x000001c1u,0x00028dc1u,0x083311e2u,0x000391e2u,0x000411e2u,0x107395e2u,0x106315e2u,0x0a4315c2u,0x128311a1u,0x083491a2u,0x165519e3u,0x18949e44u,0x16a52286u,0x16a52686u,0x16a52267u,0x00052246u,0x00049e46u,0x00000226u,0x00000229u,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x000391e2u,0x000391e2u,0x12739602u,0x12631602u,0x103495e2u,0x000395c2u,0x000491a2u,0x187391a2u,0x18b499c3u,0x16841e65u,0x18b5a6a7u,0x000626a7u,0x0005a687u,0x00052287u,0x00000267u,0x00000249u,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x000391c2u,0x103391e2u,0x12841602u,0x12739a02u,0x16739a03u,0x18b41de3u,0x187511e2u,0x1a7515c2u,0x18b519a3u,0x12641de4u,0x188526a6u,0x000626c8u,0x00062ac8u,0x000002a8u,0x00000288u,0x0000024au,
    0x000001c1u,0x00028dc2u,0x00030dc2u,0x000391c2u,0x083391c2u,0x0e641602u,0x14739a23u,0x18949e23u,0x1cd59a23u,0x1c961603u,0x128599e3u,0x1ab419c3u,0x147399c4u,0x14949de6u,0x000626e8u,0x1ac62ae9u,0x000002c9u,0x000002abu,0x00000000u,
    0x000001c2u,0x0c528de2u,0x0e6311c2u,0x000391c2u,0x083391c2u,0x107395c2u,0x107395e3u,0x1cd51e43u,0x1ea69e44u,0x20a6a224u,0x1e95a224u,0x1a841e04u,0x14841e05u,0x12841de5u,0x16a52207u,0x00062ae8u,0x000002aau,0x00000230u,0x00000000u,
    0x000001c2u,0x000311e2u,0x000391e2u,0x000391e2u,0x083391e2u,0x107391c2u,0x000395c2u,0x10749a23u,0x22b69e64u,0x20f6a665u,0x1c94a245u,0x18a52246u,0x1494a226u,0x1474a226u,0x00052227u,0x0005a628u,0x0000026cu,0x00000000u,0x00000000u,
};
inline float2 foundryRows(uint a,uint b,float t) {
    float2 left=float2(a&31u,(a>>5)&31u);
    float2 right=float2(b&31u,(b>>5)&31u);
    if (left.y==0.) left=float2(.5*(right.x+right.y));
    if (right.y==0.) right=float2(.5*(left.x+left.y));
    return mix(left,right,t);
}
inline float foundryBand(float y,float2 span,float aa) {
    float halfWidth=.5*(span.y-span.x);
    float d=abs(y-.5*(span.x+span.y));
    return saturate(halfWidth/aa)*(1.-smoothstep(max(0.,halfWidth-aa),halfWidth+aa,d));
}
inline float3 foundryFlag(float2 point,uint phase,float2 size,float2 px,float3 live) {
    if (phase>=15u || any(size!=float2(22.,29.)) || any(point<0.) ||
        point.x>=21. || point.y>=24.) return live;
    float aa=clamp(.53*max(abs(px.x),abs(px.y)),.105,.84);
    if (point.x<2.) {
        // Upright steel hoist and small finial. The lower continuation
        // is on the painted building and must never borrow the cloth.
        float u=point.x-.97;
        float rim=sqrt(saturate(1.-u*u));
        float glint=1.-smoothstep(.04,.29+aa,abs(u+.28));
        float3 pole=float3(.46,.51,.62)*(.14+.22*rim-.085*u+.52*glint);
        float cap=1.-smoothstep(.63-aa,.90+aa,length(float2(u,point.y-.56)));
        return mix(pole,float3(.59,.61,.73)+.18*glint,cap);
    }
    uint col=uint(point.x)-2u, row=uint(point.y);
    uint start=19u*phase;
    uint here=foundrySpans[start+col];
    // The only through-hole between the measured upper and lower edges.
    if (row<(here&31u) || row>=((here>>5)&31u) ||
        (phase==11u && col==8u && row==6u)) return live;
    // Interpolate the measured fabric and stitch profiles. Preserve
    // the original bright roof sliver if its base could not be verified.
    float x=clamp(point.x-2.5,0.,18.);
    uint index=uint(x);
    uint a=foundrySpans[start+index],b=foundrySpans[start+min(18u,index+1u)];
    float t=fract(x);
    float2 hem=foundryRows(a,b,t);
    float2 wing=foundryRows(a>>10,b>>10,t);
    float2 silver=foundryRows(a>>20,b>>20,t);
    float y=point.y;
    float v=saturate((y-hem.x)/max(1.,hem.y-hem.x));
    float slope=4.*t*(1.-t)*(float(b&31u)-float(a&31u));
    float fold=saturate(.69-.16*hem.x+.05*x-.10*clamp(slope,-1.5,1.5));
    float edge=min(y-hem.x,hem.y-y);
    float seam=1.-smoothstep(.09,.42+aa,abs(edge-.50));
    float3 cloth=mix(float3(.009,.012,.021),float3(.054,.061,.105),fold);
    cloth*=1.12-.38*v;
    cloth+=float3(.048,.055,.082)*seam*(.53+.45*fold);
    float w=foundryBand(y,wing,aa);
    float s=foundryBand(y,silver,aa);
    float l=dot(live,float3(.23,.68,.09));
    // Retain the two different threads and the dark feather gaps in
    // their shared columns. Edge highlights follow the actual folds.
    float brightness=smoothstep(.02,.48,l);
    float stroke=1.-smoothstep(.07,.49+aa,abs(y-wing.x-.39));
    float3 violet=mix(float3(.235,.27,.53),float3(.58,.61,.97),fold);
    violet+=float3(.20,.20,.13)*stroke;
    float3 nickel=mix(float3(.28,.31,.42),float3(.71,.75,.85),fold);
    float3 dye=mix(cloth,nickel,s*(.085+.915*brightness));
    float blue=smoothstep(.055,.22,live.b-live.g);
    dye=mix(dye,violet,w*saturate(.09+.73*brightness+.30*blue));
    float detail=saturate(.11+.86*l);
    return saturate(mix(dye,live,detail*.48));
}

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

// Each aiming direction has its own tight crop. The coordinates are
// relative to the original draw pivot on the 460 by 340 source canvas.
constant short4 glacierBounds[]={
    short4(-46,-42,94,91),short4(-47,-42,99,92),short4(-59,-40,114,90),short4(-76,-37,132,86),
    short4(-89,-33,144,81),short4(-99,-37,151,86),short4(-106,-41,156,90),short4(-111,-46,161,94),
    short4(-110,-50,158,97),short4(-110,-53,160,100),short4(-106,-57,156,105),short4(-98,-60,149,116),
    short4(-88,-62,142,125),short4(-75,-64,130,132),short4(-58,-65,112,137),short4(-50,-65,101,139),
    short4(-48,-64,94,138),short4(-52,-65,98,139),short4(-56,-65,115,137),short4(-57,-64,132,132),
    short4(-56,-63,144,126),short4(-53,-61,151,117),short4(-50,-58,156,106),short4(-51,-54,161,101),
    short4(-49,-50,159,98),short4(-51,-46,160,96),short4(-51,-42,156,92),short4(-52,-38,149,88),
    short4(-55,-34,142,82),short4(-56,-37,130,85),short4(-55,-41,112,90),short4(-51,-42,100,92)
};
struct GlacierHit {
    float3 middle,extent;
    float depth;
    uint part;
};
// Resolve just the nearest face of the fitted solids at this existing
// actor sample. All pieces share one basis. No depth or mask is written.
inline void glacierSlab(thread GlacierHit &h,float3 o,float3 inverse,float3 center,float3 radii,uint part) {
    float3 t=(center-o)*inverse, d=radii*abs(inverse);
    float3 lo=t-d,hi=t+d;
    float end=min(hi.x,min(hi.y,hi.z));
    if (end>h.depth && max(lo.x,max(lo.y,lo.z))<=end) {
        h.middle=center; h.extent=radii; h.depth=end; h.part=part;
    }
}
inline GlacierHit glacierFaces(float3 o,float3 eye) {
    GlacierHit h={float3(0.),float3(0.),-999.,0u};
    float3 inv=copysign(1./max(abs(eye),float3(.00001)),eye);
    // Coiled drum, top insulation and the forward baffle.
    glacierSlab(h,o,inv,float3(-7.9,0.,.9),float3(12.5,25.54,13.65),1u);
    glacierSlab(h,o,inv,float3(-8.,0.,14.55),float3(12.96,6.85,2.42),2u);
    glacierSlab(h,o,inv,float3(18.8,0.,1.31),float3(16.76,21.78,12.06),3u);
    glacierSlab(h,o,inv,float3(39.5,0.,2.96),float3(6.44,25.4,7.44),3u);
    // Low saddle and the heel blocks behind the drum.
    glacierSlab(h,o,inv,float3(-7.9,0.,-10.8),float3(23.2,36.86,8.8),4u);
    glacierSlab(h,o,inv,float3(-28.,0.,.1),float3(9.8,19.35,7.86),5u);
    for (int k=-1;k<=1;k+=2) {
        float s=float(k);
        // Split muzzle, paired armatures and side trunnions. The four
        // rails on the white outer cheeks rotate with the assembly.
        glacierSlab(h,o,inv,float3(70.5,s*12.45,1.86),float3(38.65,8.46,6.28),6u);
        glacierSlab(h,o,inv,float3(17.5,s*9.6,14.76),float3(18.7,4.18,3.7),7u);
        glacierSlab(h,o,inv,float3(-8.6,s*41.51,.45),float3(23.32,5.27,9.06),8u);
        glacierSlab(h,o,inv,float3(-35.59,s*12.98,3.44),float3(11.64,6.16,13.85),9u);
        glacierSlab(h,o,inv,float3(-40.64,s*12.52,38.5),float3(1.47,1.47,31.85),10u);
    }
    return h;
}
inline float glacierStrip(float offset,float radius,float aa) {
    return 1.-smoothstep(max(0.,radius-aa),radius+aa,abs(offset));
}
// Screen coordinates here refer to the engine-selected tight crop.
// The warm team paint and violet lamps are gated by the sampled
// reference palette, independently of the player's live house colour.
__attribute__((noinline)) float3 glacierPaint(float2 point,uint stage,float2 px,
                                             float3 live,float3 team,float3 palette,bool enclosed=false) {
    if (stage>=32u || any(point<0.) || any(point>=float2(glacierBounds[stage].zw))) return live;
    float high=max(live.r,max(live.g,live.b));
    // External outlines and shroud stay black. The two graphite box
    // sections can recover a surface only after opposite lit samples
    // have been proven on this exact draw by the live compositor.
    if (high<.021 && !enclosed) return live;

    float aa=clamp(.57*max(px.x,px.y),.18,.65);
    float2 uv=point+float2(glacierBounds[stage].xy)-float2(-.58,16.8);
    float angle=float(stage)*.19634954085;
    float c=cos(angle),s=sin(angle);
    float3 right=float3(-s,c,0.),down=float3(-.5*c,-.5*s,-.8660254);
    float3 eye=float3(-.8660254*c,-.8660254*s,.5);
    float3 o=uv.x*right+uv.y*down;
    GlacierHit h=glacierFaces(o,eye);
    bool mark=palette.r>.081 && max(palette.g,palette.b)<.38*palette.r;
    bool violet=palette.b>.77 && palette.b-max(palette.r,palette.g)>.19 &&
                min(palette.r,palette.g)>.39 && abs(palette.r-palette.g)<.11;
    if (!h.part) return live;
    float3 p=o+h.depth*eye, v=p-h.middle, gap=h.extent-abs(v);
    float bevel=h.part==1u ? 5.2 : h.part==6u ? 1.68 : 2.36;
    float3 weight=saturate(1.-gap/bevel);
    float3 n=normalize(copysign(max(weight*weight,float3(.0001)),v));
    float3 view=float3(dot(n,right),dot(n,down),dot(n,eye));
    float face=saturate(view.z);
    float rim=1.-face;
    float3 key=normalize(float3(-.51,-.72,.57));
    float diffuse=.58+.44*saturate(dot(view,key))+.19*saturate(-view.y);
    float3 ray=2.*face*view-float3(0.,0.,1.);
    float sheen=.39*pow(saturate(dot(key,ray)),19.)+
                .19*pow(saturate(dot(ray,float3(.79,-.34,.50))),15.)+
                .19*exp2(-84.*(ray.y+.28)*(ray.y+.28))+.17*rim*rim;
    float3 metal=float3(.305,.343,.395);
    float tone=.70+high*.48;
    float inset=0.,lip=0.,winding=0.;
    if (h.part==1u) {
        // Four coils. White nickel edges wrap the dielectric rings.
        float roll=p.x-2.05;
        float line=roll-6.31*round(roll/6.31);
        winding=glacierStrip(line,1.81,aa);
        lip=glacierStrip(abs(line)-2.37,.33,aa);
        inset=glacierStrip(abs(line)-3.08,.35,aa);
        tone*=.66+.46*winding;
    } else if (h.part==6u) {
        // Three individual fittings on each long rail. A polished land
        // separates each sleeve from the dark recessed channel.
        float shoe=min(abs(p.x-57.4),min(abs(p.x-78.),abs(p.x-94.87)));
        float cuff=glacierStrip(shoe,4.1,aa);
        float end=glacierStrip(p.x-106.45,2.55,aa);
        float rail=mix(v.z,v.y,abs(n.z));
        float slot=glacierStrip(rail,2.24,aa);
        lip=glacierStrip(shoe-3.72,.46,aa)+.77*glacierStrip(p.x-104.22,.58,aa);
        lip+=.72*glacierStrip(abs(rail)-3.7,.55,aa)*(1.-cuff);
        inset=(1.-cuff)*(1.-end)*slot;
        tone*=.75+.35*cuff+.23*end;
        winding=max(cuff,end);
    } else if (h.part==8u) {
        // Two recessed hub faces at either end of the roller bearing.
        float x=min(abs(p.x+.18),abs(p.x+17.17));
        float r=length(float2(x,p.z-3.25));
        float disc=glacierStrip(r,6.78,aa)*abs(n.y);
        float inner=glacierStrip(r,4.58,aa);
        inset=disc*(1.-inner);
        lip=abs(n.y)*(glacierStrip(r-6.23,.52,aa)+.53*glacierStrip(r-4.1,.37,aa));
        tone*=.74+.52*disc*inner;
    } else if (h.part==7u || h.part==9u) {
        float y=mix(v.z,v.y,abs(n.z));
        inset=.49*glacierStrip(abs(y)-2.65,.43,aa);
        lip=.67*glacierStrip(abs(y)-3.36,.37,aa);
        tone*=.89;
    } else if (h.part==10u) {
        lip=glacierStrip(p.z-67.4,.73,aa)+.57*glacierStrip(v.x*right.x+v.y*right.y+.53,.33,aa);
        tone*=.88;
    } else if (h.part==3u) {
        float y=abs(n.z)>.55 ? p.y : p.z;
        float band=abs(y-6.*round(y/6.));
        inset=glacierStrip(band-.77,.68,aa);
        lip=glacierStrip(band-2.45,.48,aa);
        tone*=.89;
    } else {
        tone*=h.part==4u ? .62 : .78;
        lip=.42*glacierStrip(abs(v.x)-h.extent.x+2.,.56,aa);
    }
    float relief=max(0.,1.-.53*inset+.36*lip);
    float3 nickel=float3(.88,.95,1.);
    float3 finish=metal*diffuse*tone*relief+nickel*(.9*sheen+.19*lip);
    float amount=.76;
    if (violet) {
        // The source alone places the four violet coils, terminal
        // openings and small induction windows on both gun barrels.
        float charge=.73+.22*winding+.13*diffuse;
        finish=mix(float3(.38,.32,.92),float3(.83,.81,1.),.29+.58*winding)*charge;
        finish+=nickel*(sheen*.58+.10*lip);
        amount=.82;
    } else if (mark) {
        float peak=max(team.r,max(team.g,team.b));
        if (peak<.045) return live;
        float3 enamel=team/peak;
        finish=enamel*max(.21,.50*high+.40*palette.r+.09)*diffuse*relief;
        float shine=min(.43*sheen+.085*lip,.21*max(finish.r,max(finish.g,finish.b)));
        finish+=nickel*shine;
        amount=.69;
    } else {
        // Preserve dark recesses and the white orientation marks.
        float white=smoothstep(.40,.81,high);
        finish=mix(finish,nickel*(.56+.36*diffuse)+.21*sheen,.78*white);
        // Recesses in the stationary end plate and the twin keel
        // stay dark. Let a narrow reflection trace the junction of
        // the two surfaces instead of leaving a flat, black square.
        if (high<.172) {
            float3 graphite=metal*diffuse*(.264+.61*high)*relief;
            graphite+=nickel*(.124*lip+.194*sheen+.051*rim*rim);
            finish=mix(graphite,finish,smoothstep(.024,.172,high));
        }
        if (h.part==10u && high<.025) return live;
    }
    return mix(live,saturate(finish),amount);
}

struct SteelSurface {
    float2 sum;       // mass, luminance
    float2 gradMass;
    float2 gradLight;
    float2 opening;   // normal toward an exposed edge
};

inline void steelTap(texture2d<float> map,float2 at,float2 deltaUV,float4 tap,
                     uint id,float3 body,float y,float radius,
                     thread SteelSurface &s) {
    float falloff=max(0.,1.-radius*dot(deltaUV,deltaUV));
    if (falloff<=0.) return;
    float2 grad=4.*radius*deltaUV*falloff;
    // A different turret part, a shrouded sample, or even a projected
    // patch of floor with this same instance ID is a boundary, never ink.
    if (uint(tap.a*255.+.5)!=144u || !any(tap.rgb>0.) ||
        (unpack16(bytesAt(map,uint2(at))).y&4095u)!=id) {
        s.opening+=grad;
        return;
    }
    float sampleY=luma(tap.rgb);
    float gap=abs(y-sampleY);
    float3 chroma=abs((body-y)-(tap.rgb-sampleY));
    float edge=max(chroma.r,max(chroma.g,chroma.b));
    // Permit a small luminance gradient even on a dark-to-light joint.
    // Pigment always comes from the live centre, including thin markings.
    float joint=smoothstep(.09,.42,gap);
    float dye=smoothstep(.056,.23,edge);
    float weight=(1.-.85*joint)*(1.-.82*dye);
    float z=clamp(sampleY-y,-.29,.29);
    s.sum+=falloff*falloff*weight*float2(1.,z);
    s.gradMass+=grad*weight;
    s.gradLight+=grad*(weight*z);
}

__attribute__((noinline)) float3 steelHead(texture2d<float> tex,texture2d<float> map,
                 float2 coord,float2 v,float2 lo,float2 hi,float2 footprint,
                 float4 centre,float4 L,float4 R,float4 T,float4 B,uint id,float3 base) {
    if (id<2048u || id>=4096u || uint(centre.a*255.+.5)!=144u ||
        !any(centre.rgb>0.) || any(coord<lo) || any(coord>hi) ||
        coord.x>=float(map.get_width()) || coord.y+32.>=float(map.get_height()) ||
        any(hi>=float2(tex.get_width(),tex.get_height())) ||
        any(hi+float2(0.,32.)>=float2(map.get_width(),map.get_height()))) return base;
    uint2 address=uint2(4u*(id%128u)+2u,map.get_height()-32u+id/128u);
    if (address.x>=map.get_width() || (unpack16(bytesAt(map,uint2(coord))).y&4095u)!=id ||
        any(bytesAt(map,address).xy!=uint2(254u,144u))) return base;
    float3 body=centre.rgb;
    float y=luma(body);
    float aa=smoothstep(.32,1.22,max(footprint.x,footprint.y));
    float radius=mix(.434,.369,aa);
    float d=1.-radius*dot(v,v);
    SteelSurface patch={float2(d*d,0.),-4.*radius*d*v,float2(0.),float2(0.)};
    // Integrate the source regions, with their derivatives, over a small
    // radial kernel. The four axial neighbours are already in registers.
    for(int j=-1;j<=1;++j) for(int i=-1;i<=1;++i) {
        if (!i && !j) continue;
        float2 offset=float2(i,j);
        float2 at=coord+offset;
        if (any(at<lo) || any(at>hi)) continue;
        float4 tap=!i ? (j<0 ? T:B) : (!j ? (i<0 ? L:R) : tex.read(uint2(at)));
        steelTap(map,at,offset-v,tap,id,body,y,radius,patch);
    }
    float inv=1./patch.sum.x;
    float deltaY=patch.sum.y*inv;
    float2 grad=(patch.gradLight-deltaY*patch.gradMass)*inv;
    float2 outward=patch.opening*inv;
    float edge=smoothstep(.12,1.23,length(outward));
    float2 bevel=outward*rsqrt(.55+dot(outward,outward));
    // A wide steel reflection follows the normal of the actual sleeve.
    // It travels with the model, including when the barrel crosses its seat.
    float3 normal=normalize(float3(.78*bevel-3.45*grad,1.));
    float3 halfLight=normalize(float3(-.24,-.36,1.));
    float spec=saturate(dot(halfLight,normal));
    spec*=spec; spec*=spec; spec*=spec; spec*=spec; spec*=spec;
    float facet=smoothstep(.013,.112,length(grad)+.075*edge);
    float sun=dot(normal.xy,float2(-.57,-.82));
    float light=smoothstep(.016,.145,y);
    float gloss=spec*facet*(.112-.034*aa);
    float rim=edge*(.025+.135*sun);
    float lift=(.012+.046*(1.-smoothstep(.13,.54,y)))*(1.-y);
    float change=.84*deltaY+light*(lift+gloss+rim+.11*sun*(1.-edge));
    float target=clamp(y+change,y-min(.104,.29*y),y+min(.155,.62*y));
    // A single gain preserves the hue of every remapped plate. A neutral
    // shoulder carries only the excess reflection near the white point.
    float peak=max(max(body.r,body.g),body.b);
    float gain=min(min(1.32,target/max(.0001,y)),1./max(.0001,peak));
    float3 paint=body*gain;
    float white=clamp((target-y*gain)/max(.001,1.-y*gain),0.,.16);
    return saturate(mix(paint,float3(1.),white));
}

// Only the already visible voxel head can receive its own projected
// material. Its live silhouette, muzzle, pitch and recoil have priority.
__attribute__((noinline)) float3 fixedHead(texture2d<float> sheet,texture2d<float> map,sampler smp,
                        float2 pix,float2 world,float2 px,uint instance,float3 live,float3 steel) {
    if (instance<2048u || instance>=4096u || !any(live>0.) ||
        sheet.get_width()!=1536u || (sheet.get_height()!=1536u && sheet.get_height()!=2560u) ||
        map.get_width()<512u || map.get_height()<33u || any(pix<0.) ||
        pix.x>=float(map.get_width()) || pix.y+32.>=float(map.get_height()) ||
        (unpack16(bytesAt(map,uint2(pix))).y&4095u)!=instance) return steel;
    uint2 address=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 info=bytesAt(map,address+uint2(2,0));
    if (info.x!=254u || info.y!=144u || !info.z || (info.z&1u) || info.z>28u) return steel;
    uint row=(info.z>>1)-1u,yaw=info.w&31u;
    if ((info.w>>5)!=(row&7u) || any(bytesAt(sheet,uint2(0,0))!=uint4(70,72,1,255)) ||
        any(bytesAt(sheet,uint2(1,0))!=uint4(192,1,32,255))) return steel;
    uint i=2u+32u*row+yaw;
    uint4 spot=bytesAt(sheet,uint2(i,0)),size=bytesAt(sheet,uint2(i,1));
    uint4 box=bytesAt(sheet,uint2(i,2)),crop=bytesAt(sheet,uint2(i,3));
    uint4 foot=bytesAt(sheet,uint2(i,4));
    uint2 start=uint2(spot.x+((spot.y&15u)<<8),(spot.y>>4)+(spot.z<<4));
    uint2 span=uint2(crop.z,foot.x);
    uint2 rect=unpack16(bytesAt(map,address+uint2(1,0)));
    if (size.z!=yaw || box.z!=row || any(foot.yzw!=uint3(254,144,255)) ||
        any(uint4(spot.w,size.w,box.w,crop.w)!=255u) || any(box.xy!=rect) ||
        any(size.xy<4u) || any(span<2u) || any(crop.xy+span>rect) ||
        !start.x || start.y<7u || any(start+size.xy>=1536u)) return steel;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    float2 local=world-float2(anchor)-float2(crop.xy);
    if (any(local<0.) || any(local>=float2(span))) return steel;
    float2 scale=float2(size.xy)/float2(span);
    float2 center=clamp(local*scale,.5,float2(size.xy)-.5);
    float2 radius=min(px*scale,1.18);
    float2 resolution=float2(1536.,sheet.get_height());
    float4 film=miniature(sheet,smp,(float2(start)+center)/resolution,radius/resolution);
    // The SAM's original 565 splats include dark, still-visible points
    // just beyond the thin sleeve. Only soften that collar on a verified
    // live splat with two matching, independently opaque axial contacts.
    // Never read colour from the background or a neighbouring token.
    if (row<2u && film.a<.54 && all(live<.052)) {
        constexpr int2 axes[4]={int2(-1,0),int2(1,0),int2(0,-1),int2(0,1)};
        float4 sleeve=0.;
        uint links=0;
        for (uint j=0;j<4u;++j) {
            int2 at=int2(pix)+axes[j];
            float2 q=floor(local)+.5+float2(axes[j]);
            if (any(at<0) || any(uint2(at)>=uint2(map.get_width(),map.get_height()-32u)) ||
                any(q<0.) || any(q>=float2(span)) ||
                (unpack16(bytesAt(map,uint2(at))).y&4095u)!=instance) continue;
            float4 tap=sheet.read(start+min(uint2(q*scale),size.xy-1u));
            if (tap.a>=.60) { sleeve+=tap; ++links; }
        }
        if (links>=2u) film=mix(sleeve*(.54/sleeve.a),film,smoothstep(.18,.54,film.a));
    }
    if (film.a<.14) return steel;
    // House panels in the regular VXL compiler use a saturated mask.
    // The Gatling collars keep their own brass, as do warning stripes.
    float3 paint=film.rgb/film.a;
    float4 tint=map.read(address+uint2(3,0));
    float3 team=tint.bgr;
    float excess=paint.r-max(paint.g,paint.b);
    float remap=smoothstep(.07,.19,excess)*smoothstep(.35,.72,excess/max(.03,paint.r));
    if (remap>0. && !any(team>0.)) return steel;
    float3 pigment=team*(paint.r*1.21)+float3(.64*min(paint.g,paint.b));
    paint=mix(paint,pigment,remap);
    // Balance the specular shoulder with the static castings and retain
    // a small live component for local shading on the moving machinery.
    paint*=float3(.993,1.019,1.047)*(.71+.48*smoothstep(.035,.265,tint.a));
    paint+=float3(.048,.046,.042)*smoothstep(.36,.79,luma(paint));
    return saturate(mix(steel,paint,.94*smoothstep(.14,.80,film.a)));
}

inline float chamberBand(float q,float r,float aa) {
    return 1.-smoothstep(max(0.,r-aa),r+aa,abs(q));
}
inline float chamberGroove(float x,float pitch) {
    return abs(x-pitch*round(x/pitch));
}
// The cover pivots as it opens. At each step, fit its projected lip
// to the centre of the original continuous team stripe in each column.
// Outside its measured span, leave the fixed shell and platform alone.
inline float chamberLip(float2 p,uint phase) {
    float4 c;
    float2 span;
    switch (phase) {
    case 2:  c=float4(61.88,-2.76,-4.50,-2.00); span=float2(44,112); break;
    case 3:  c=float4(52.13,-11.34,-2.94,-.31); span=float2(41,109); break;
    case 4:  c=float4(38.77,-19.65,1.90,2.64); span=float2(37,101); break;
    case 5:  c=float4(23.66,-21.60,11.75,3.79); span=float2(34,95); break;
    case 6:  c=float4(11.82,-14.88,19.38,.39); span=float2(31,86); break;
    case 26: c=float4(11.03,-14.00,20.33,.34); span=float2(31,86); break;
    case 27: c=float4(21.15,-21.11,13.59,3.00); span=float2(34,93); break;
    case 28: c=float4(32.65,-22.22,5.98,3.41); span=float2(37,99); break;
    case 29: c=float4(43.21,-18.41,.70,1.97); span=float2(40,105); break;
    case 30: c=float4(52.04,-12.61,-2.75,.41); span=float2(42,109); break;
    case 31: c=float4(58.88,-6.63,-3.71,-1.03); span=float2(45,112); break;
    case 32: c=float4(64.26,-.91,-4.44,-2.22); span=float2(46,114); break;
    default: c=float4(68.49,3.69,-4.25,-3.61); span=float2(47,115); break;
    }
    if (p.x<span.x-3. || p.x>span.y+4.) return 999.;
    float t=(p.x-68.)/32.;
    float y=c.x+t*(c.y+t*(c.z+t*c.w));
    float slope=(c.y+t*(2.*c.z+3.*c.w*t))/32.;
    return (p.y-y)*rsqrt(1.+slope*slope);
}
// The two A caps are small exposed cylinders and their original
// bright flashes. The larger cap is nearest the left-hand condenser.
inline float3 chamberCap(float2 point,float aa,float3 live) {
    bool rear=point.x>53.;
    if (rear ? point.y>14. : point.x>23. || point.y<28.) return live;
    float2 q=point-(rear ? float2(60.53,6.22) : float2(11.24,37.62));
    float2 local=float2(q.x*.8944+q.y*.4472,q.y*.8944-q.x*.4472);
    float2 span=rear ? float2(8.45,6.21) : float2(12.32,7.68);
    float2 v=local/span;
    float highlight=exp2(-32.*(v.y+.48)*(v.y+.48));
    float collar=chamberBand(abs(local.x)-span.x*.67,.53,aa);
    float gasket=chamberBand(abs(local.x)-span.x*.53,.62,aa);
    float3 metal=float3(.45,.49,.57)*(.62-.31*v.y+.13*v.y*v.y-.36*gasket);
    float3 nickel=float3(.87,.93,1.)*(.58*highlight+.22*collar);
    float tone=max(live.r,max(live.g,live.b));
    float mixin=.57*smoothstep(.023,.17,tone)*(1.-smoothstep(.57,.89,tone));
    return mix(live,saturate(metal+nickel+.15*live),mixin);
}
inline float3 chamberPaint(float2 point,uint phase,float2 px,float3 live,float3 team,float3 palette) {
    if (phase>=46u || any(point<0.)) return live;
    float aa=clamp(.59*max(px.x,px.y),.17,.66);
    float level=max(live.r,max(live.g,live.b));
    if (level<.021) return live;
    bool enamel=palette.r>.086 && max(palette.g,palette.b)<.12*palette.r;
    // All violet, cyan and white discharges retain their real colour
    // and intensity. A blue house is still allowed a lit enamel rim.
    if (!enamel && (max(palette.g,palette.b)>.83 || max(live.g,live.b)>.83 ||
                    palette.b-max(palette.r,palette.g)>.16 ||
                    live.b-max(live.r,live.g)>.16 ||
                    (palette.g-palette.r>.19 && palette.b>.43) ||
                    (live.g-live.r>.19 && live.b>.43))) return live;
    if (phase>=34u) {
        if (any(point>=float2(69.,46.)) || enamel) return live;
        return chamberCap(point,aa,live);
    }
    if (any(point>=float2(128.,82.))) return live;

    // Invert the projected arch at (39.3,35.8). Each rib is an
    // ellipse of radii 26.3 and 33.33 on the same isometric plane.
    // Centre displacement along the guide is (depth, .5*depth).
    float2 q=point-float2(39.3,35.8);
    float2 p=float2(q.x,q.y+.5*q.x);
    constexpr float2 invR=float2(1./26.3,1./33.33);
    constexpr float2 metric=invR*invR;
    float mid=dot(p,metric)/(metric.x+metric.y);
    float2 b=(p-mid)*invR;
    float d=mid+sqrt(max(0.,(1.-dot(b,b))/(metric.x+metric.y)));
    float2 normal=(p-d)*invR;
    float tangent=normal.x*.55-normal.y*.83;
    bool pivot=phase<7u || phase>25u;
    float travel=pivot ? chamberLip(point,phase) : d-(phase==7u ? 17.7 : 16.35);
    bool lip=pivot && abs(travel)<5.4;
    float nearRail=point.y-.5*point.x;
    float farRail=point.y+.5*point.x;
    bool nearFoot=point.x<46. && nearRail>44.;
    bool farFoot=point.x>94. && farRail>99.;
    bool floorPlate=point.y>68. && point.x>=45.;
    float3 metal=float3(.352,.392,.46);
    float3 glint=float3(.924,.959,1.);
    float bright=0.,shadow=0.,light=1.,mixAmount=.67;
    if (!lip && (nearFoot || farFoot || floorPlate)) {
        // Rail flanges, a recessed runner and bevelled plate edges.
        // Keep the animated discharge spreading across the apron.
        if (phase>=7u && phase<=25u && !enamel && !nearFoot && level>.35) return live;
        float strip=nearFoot ? nearRail-49.55 : farFoot ? farRail-113.7 : point.y-74.1;
        float along=floorPlate ? point.x : point.x+(nearFoot?.5:-.5)*point.y;
        float pair=abs(strip);
        float seam=chamberGroove(along-3.,12.);
        shadow=.56*chamberBand(strip,2.5,aa)+.32*chamberBand(pair-5.63,.49,aa);
        bright=.39*chamberBand(pair-3.08,.63,aa)+.22*chamberBand(pair-6.37,.45,aa);
        bright+=.43*chamberBand(length(float2(seam,pair-3.31)),.74,aa);
        light=.89+.26*chamberBand(strip+2.,2.6,aa)-.36*smoothstep(3.8,6.7,strip);
        mixAmount=nearFoot ? .73 : .54;
    } else if (lip) {
        float band=abs(travel);
        shadow=.44*chamberBand(band-3.93,.55,aa)+.18*chamberBand(travel-1.89,.68,aa);
        bright=.43*chamberBand(travel+2.6,.64,aa)+.24*chamberBand(travel-3.03,.53,aa);
        light=.78+.34*smoothstep(-2.,2.7,-travel);
        float reflection=point.x-.34*point.y-49.;
        bright+=.28*exp2(-.006*reflection*reflection);
    } else if (d<23. || abs(travel)<5.4) {
        // The polished back hoop stays fixed. Its inner shutter and
        // trim can slide right up to the throat of the active chamber.
        float rim=d<11. ? d-4.18 : pivot ? d-16.35 : travel;
        float band=abs(rim);
        float tooth=chamberGroove(26.3*normal.x-33.33*normal.y,5.85);
        float rimEdge=chamberBand(band-3.61,.67,aa);
        shadow=.49*chamberBand(band-4.65,.59,aa)+.21*chamberBand(rim-2.63,.50,aa);
        bright=.45*rimEdge+.24*chamberBand(rim+2.16,.50,aa);
        bright+=.34*chamberBand(length(float2(tooth,rim+2.8)),.59,aa);
        light=.76+.45*saturate(-normal.y)+.13*saturate(-normal.x);
        float reflection=tangent-.27+.041*rim;
        bright+=.41*exp2(-49.*reflection*reflection);
        if (enamel) {
            shadow+=.30*chamberBand(tooth,.44,aa);
            bright+=.18*chamberBand(tooth-.82,.36,aa);
        }
    } else {
        // Exposed inner energy field is the original effect. Only
        // shade the closed or partially retracted metal cover.
        if (travel>4.9 || (phase>=7u && phase<=25u)) return live;
        float seam=chamberGroove(d-4.18,10.68);
        light=.75+.46*saturate(-normal.y);
        shadow=.34*chamberBand(seam,.61,aa);
        bright=.17*chamberBand(seam-1.03,.53,aa);
        float edge=tangent-.19+.014*travel;
        bright+=.25*exp2(-41.*edge*edge);
        mixAmount=.54;
    }
    float3 finish;
    if (enamel) {
        float peak=max(team.r,max(team.g,team.b));
        if (peak<.05) return live;
        float sheen=saturate(.43*level+.43*palette.r+.14);
        float coat=sheen*light*(1.-.62*shadow);
        finish=team*(coat/peak)+glint*min(.34*bright,.17*coat);
    } else {
        float shade=.52+.86*level;
        finish=metal*shade*light*(1.-shadow)+glint*bright;
        mixAmount*=smoothstep(.021,.115,level);
    }
    return mix(live,saturate(finish),mixAmount);
}
// The darkest blue in the live discharge (index 199) can lose most of
// its saturation at the packed frame's centre tap. Confirm it on the
// live surface too, so that cool grey steel keeps its relief.
inline bool chamberIndigo(float3 mid,float3 palette) {
    float blue=palette.b-max(palette.r,palette.g);
    bool fringe=blue>.102 || (blue>.047 && palette.r-palette.g>.028);
    return mid.b>.205 && mid.b<.46 && mid.b>2.*max(mid.r,mid.g) &&
           abs(mid.r-mid.g)<.024 && fringe;
}
inline bool chamberLight(float3 c) {
    bool arc=c.b>.16 && c.b-max(c.r,c.g)>.116 && abs(c.r-c.g)<.056;
    bool cyan=min(c.g,c.b)>.44 && abs(c.g-c.b)<.10 && min(c.g,c.b)-c.r>.19;
    bool pale=min(c.g,c.r)>.61 && c.b+.015>=max(c.g,c.r);
    return arc || cyan || pale;
}
inline float3 chamberTap(texture2d<float> surface,texture2d<float> map,uint instance,
                         int2 pos,float3 fallback) {
    if (any(pos<0) || pos.x>=int(surface.get_width()) || pos.y>=int(surface.get_height()) ||
        pos.x>=int(map.get_width()) || pos.y+32>=int(map.get_height())) return fallback;
    float4 hit=surface.read(uint2(pos));
    if (uint(round(hit.a*255.))!=144u || !chamberLight(hit.rgb)) return fallback;
    uint2 stamp=uint2(round(map.read(uint2(pos)).zw*255.));
    return stamp.x+((stamp.y&15u)<<8)==instance ? hit.rgb : fallback;
}
// Interpolate chroma only at discharge edges inside the same actor.
// Project the change onto the constant-luma plane and limit it to the
// RGB cube. This leaves white peaks, dark cut-outs and coverage intact.
inline float3 chamberDisplay(texture2d<float> surface,texture2d<float> map,uint instance,
                            float2 pix,float2 point,uint phase,float2 px,
                            float3 live,float3 team,float3 palette) {
    float3 finish=chamberPaint(point,phase,px,live,team,palette);
    if (!instance || phase>=34u || any(point<0.) || any(point>=float2(128.,82.)) ||
        any(pix<0.) || pix.x>=float(surface.get_width()) || pix.y>=float(surface.get_height()) ||
        (palette.r>.086 && max(palette.g,palette.b)<.12*palette.r)) return finish;
    int2 pos=int2(pix);
    float4 mid=surface.read(uint2(pos));
    if (uint(round(mid.a*255.))!=144u) return finish;
    if (chamberIndigo(mid.rgb,palette)) return live;
    if (phase<4u || phase>29u || !chamberLight(mid.rgb) || any(finish!=live)) return finish;
    float2 f=fract(pix)-.5;
    float2 w=abs(f);
    if (max(w.x,w.y)<.04 || any(live<0.) || any(live>1.)) return finish;
    float3 h=chamberTap(surface,map,instance,pos+int2(f.x<0.?-1:1,0),mid.rgb);
    float3 v=chamberTap(surface,map,instance,pos+int2(0,f.y<0.?-1:1),mid.rgb);
    float3 shift=(h-mid.rgb)*w.x+(v-mid.rgb)*w.y;
    if (dot(shift,shift)<.000025) return finish;
    // The HD tap has already interpolated part of the edge. Correct the
    // residual chroma toward the measured transition only once. Avoid
    // converting a change in brightness to a stripe of a different hue.
    shift+=.70*(mid.rgb-live);
    shift-=dot(shift,float3(.24,.67,.09));
    // The final lighting pass drives its halo from the strongest channel.
    // Hold that channel as well as luma, and keep the others below it.
    float peak=max(live.r,max(live.g,live.b));
    float3 direction=peak==live.b ? float3(.67,-.24,0.) :
                     peak==live.g ? float3(.09,0.,-.24) : float3(0.,.09,-.67);
    shift=direction*(dot(shift,direction)/dot(direction,direction));
    float3 extent=select(live,peak-live,shift>0.);
    float3 bounds=extent/max(abs(shift),float3(.00001));
    float amount=min(.72,min(bounds.r,min(bounds.g,bounds.b)));
    float3 change=amount*shift;
    float3 next=live+change;
    float3 gain=max(mid.rgb,next)*(1.-next)-max(mid.rgb,live)*(1.-live);
    float error=abs(dot(gain,float3(.24,.67,.09)));
    return saturate(live+change*min(1.,.007/max(error,.0001)));
}

inline float4 assemblyTile(texture2d<float> sheet,sampler smp,uint first,uint across,
                           float2 pos,float2 pixel) {
    if (any(pos<0.)) return 0.;
    float2 span=first>=955u ? float2(26.,21.) : float2(34.,32.);
    uint2 index=uint2(pos/span);
    uint4 address=bytesAt(sheet,uint2(first+across*index.y+index.x,1278u));
    if (address.w==0u) return 0.;
    uint2 corner=uint2(address.x+((address.y&15u)<<8),(address.y>>4)+(address.z<<4));
    float2 at=float2(corner)+2.*(pos-span*float2(index));
    if (any(corner<2u) || any(at>=3839.)) return 0.;
    // .36 * 2 * .6875 + the half-texel interpolation support is
    // .995 texel. Even the smallest window stays inside the bleed.
    return miniature(sheet,smp,at/3840.,2.*min(pixel,.6875)/3840.);
}
inline float3 assemblyCoat(float4 ink,float3 team,float3 live) {
    float3 c=ink.rgb/max(.005,ink.a);
    float red=c.r-max(c.g,c.b);
    float enamel=smoothstep(.064,.193,red)*smoothstep(.57,.875,red/max(.016,c.r-c.b));
    if(any(team>0.)) c=mix(c,team*(1.08*c.r)+min(c.g,c.b)*.62,enamel);
    return mix(live,c,.979*smoothstep(.044,.97,ink.a));
}
inline float3 assemblyPaint(texture2d<float> sheet,sampler smp,uint flags,float2 pos,
                            float2 size,float2 pixel,float3 live,float3 team) {
    if (flags<8u || (flags&1u) || any(bytesAt(sheet,uint2(0u,1278u))!=uint4(161u,37u,2u,255u)))
        return live;
    uint k=(flags-8u)>>1;
    if(k>=54u || any(size>float2(68.,96.)) || any(pos>=size)) return live;
    float4 layer=assemblyTile(sheet,smp,1u+6u*k,2u,pos,pixel);
    return assemblyCoat(layer,team,live);
}

inline float3 bentReceiver(texture2d<float> damage,sampler smp,uint flags,float2 point,
                           float2 size,float2 pixel,float3 team,float3 live) {
    if (flags<8u || flags>=54u || damage.get_width()!=2560u || damage.get_height()!=2048u ||
        any(bytesAt(damage,uint2(0u,1759u))!=uint4(53u,46u,92u,255u)) ||
        any(point<0.) || any(point>=size) || !any(live>0.)) return live;
    uint pose=flags-8u;
    short4 crop=aerialBox[pose];
    if (any(float2(crop.zw)!=size)) return live;
    float2 local=point+float2(crop.xy);
    bool upper=local.y< -10.;
    if(!upper && (local.x<16. || local.y<0.)) {
        // The crushed pedestal and the mechanical stop belong to
        // neither paraboloid, including the exposed broken supports.
        float metal=1.-smoothstep(.07,.20,max(live.r,live.b)-min(live.r,live.b));
        float rib=aerialLip(abs(local.x+.7)-6.8,max(.25,pixel.x));
        return saturate(live+float3(.110,.116,.131)*metal*(.28+.41*rib));
    }
    uint2 address;
    float2 at;
    if (upper) {
        address=uint2(100u*(pose%23u),1760u+100u*(pose/23u));
        at=point+float2(2.,1.);
    } else {
        address=pose<40u ? uint2(64u*pose,1960u) :
            uint2(2300u+64u*((pose-40u)%3u),1760u+100u*((pose-40u)/3u));
        at=local-float2(16.,-2.);
    }
    if(any(at<0.) || any(at>=float2(upper ? 64.:40.)))return live;
    float2 texel=1./float2(2560.,2048.);
    float2 uv=(float2(address)+2.+1.5*at)*texel;
    float4 cast=miniature(damage,smp,uv,min(pixel,1.5)*1.5*texel);
    if(cast.a<=.01)return live;
    float3 clean=cast.rgb/cast.a;
    float patina=1.-smoothstep(.075,.24,clean.r-max(clean.g,clean.b));
    float bronze=smoothstep(.055,.39,luma(live))*(1.-smoothstep(.48,.95,luma(live)));
    // Keep the heat-darkened alloy distinct from the polished healthy
    // receiver. The band of enamel around the feed still takes house dye.
    float3 tarnish=mix(float3(.717,.673,.646),float3(.927,.906,.895),bronze);
    cast.rgb*=mix(float3(1.),tarnish,patina);
    float3 finish=assemblyCoat(cast,team,live);
    return saturate(mix(finish,live,.06+.044*patina));
}

// Two cylindrical actuators straddle the fixed and animated cuts.
// The same coordinate on either draw gives the same position on the rod.
inline float3 chamberJoint(float2 point,float2 px,float3 live,uint phase) {
    bool rear=point.x>42.;
    float2 q=point-(rear ? float2(60.53,6.22) : float2(11.24,37.62));
    float2 local=float2(q.x*.8944+q.y*.4472,q.y*.8944-q.x*.4472);
    float2 extent=rear ? float2(8.45,6.21) : float2(12.32,7.68);
    float2 dist=abs(local)-float2(extent.x-extent.y*.67,0.);
    float sdf=length(float2(max(0.,dist.x)*1.46,dist.y))-extent.y;
    if (sdf>1.) return live;
    float a=clamp(.51*max(px.x,px.y),.24,.71);
    float v=local.y/extent.y;
    float rim=local.x+1.1*v*v;
    float bevel=chamberBand(abs(rim)-extent.x*.56,.71,a);
    float seal=chamberBand(abs(rim)-extent.x*.72,.8,a);
    float clip=chamberBand(abs(rim)-extent.x*.39,.79,a);
    float ring=chamberBand(abs(rim)-extent.x*.47,.38,a);
    float3 metal=float3(.29,.32,.39)*(.79-.54*v+.17*clip-.6*seal);
    float sheen=.34*exp2(-21.*(v+.43)*(v+.43))+.09*exp2(-80.*(v-.72)*(v-.72));
    float collar=bevel*(.56-.34*v)+.35*ring+.16*clip;
    float3 coat=metal+float3(.83,.89,.98)*(sheen*(1.-.41*seal)+collar);
    float3 centre=float3(.068,.095,.13)+float3(.52,.74,.95)*sheen;
    float band=1.-smoothstep(.32,.32+a/extent.x,abs(rim)/extent.x);
    coat=mix(coat,centre,band);
    coat+=float3(.65,.82,1.)*(.6+.4*cos(.5236*float(phase)))*band
          *chamberBand(v+.02,.115,a/extent.y);
    coat*=1.-.62*smoothstep(-1.16,.63,sdf);
    return mix(live,saturate(coat),.97*(1.-smoothstep(-.46,.85,sdf)));
}
// Four flasher strips move through six measured states. The housing
// between the live strips is part of the fixed body on the layer below.
inline float3 chamberRails(float2 p,float2 px,float3 live,uint phase) {
    float u=dot(p,float2(.894427,-.447214));
    float v=dot(p,float2(.447214,.894427));
    if(v<4. || v>23.25 || u< -2.8 || u>17.) return live;
    uint k=v<8.72 ? 0u : v<14.09 ? 1u : v<19.01 ? 2u : 3u;
    constexpr float4 centre=float4(5.815,11.627,16.546,21.467);
    constexpr float4 start=float4(-1.12,-.67,4.7,7.83);
    constexpr float4 end=float4(8.72,11.4,12.3,15.43);
    float height=abs(v-centre[k]);
    float span=max(start[k]-u,u-end[k]);
    float a=clamp(.53*max(px.x,px.y),.23,.62);
    float edge=length(float2(max(span,0.),height));
    float rim=1.-smoothstep(1.38-a,1.52+a,edge);
    float3 back=float3(.12,.14,.18)*(.82+.54*chamberBand(height-1.85,.49,a));
    float3 bevel=float3(.50,.54,.59)*chamberBand(edge-1.01,.36,a);
    float3 hardware=back+bevel*.57;
    if (phase<6u) {
        constexpr float cycle[]={1.,1.,.78,.51,.38,1.};
        float power=cycle[(phase+6u-k)%6u];
        float filament=1.-smoothstep(.46-a,.55+a,edge);
        hardware+=float3(.82,.91,.99)*power*(filament*.73+.16*rim);
    }
    return mix(live,hardware,rim);
}
// Relative counts of field pixels on the sphere, apron and coils in
// each original pose. A stopped or reversed animation freezes/reverses
// the field too. No separate wall clock or extra simulation state.
inline float3 chamberEnergy(uint phase) {
    constexpr float3 pixels[]={
        float3(11,0,257),float3(19,0,237),float3(76,0,269),float3(40,8,425),
        float3(95,15,408),float3(152,13,282),float3(211,41,309),float3(200,73,413),
        float3(278,178,542),float3(250,227,599),float3(253,254,602),float3(625,296,640),
        float3(735,314,692),float3(760,341,684),float3(607,271,649),float3(579,143,537),
        float3(609,106,459),float3(604,140,504),float3(653,264,613),float3(1121,896,911),
        float3(1117,892,896),float3(1104,887,900),float3(1042,871,862),float3(954,858,788),
        float3(770,855,719),float3(738,766,661),float3(657,427,577),float3(373,99,550),
        float3(211,17,395),float3(55,12,398),float3(47,7,379),float3(76,0,318),
        float3(102,0,232),float3(19,0,237)};
    return saturate((pixels[phase]-float3(43.,12.,236.))/float3(1078.,884.,675.));
}
// The projected enamel rim occludes the field on the way up and down.
inline float chamberExposure(float2 pos,uint phase) {
    if (phase<7u || phase>=26u) return smoothstep(1.35,5.45,chamberLip(pos,phase));
    float2 q=pos-float2(39.3,35.8);
    float2 p=float2(q.x,q.y+.5*q.x);
    constexpr float2 invR=float2(1./26.3,1./33.33);
    constexpr float2 metric=invR*invR;
    float mid=dot(p,metric)/(metric.x+metric.y);
    float2 b=(p-mid)*invR;
    float d=mid+sqrt(max(0.,(1.-dot(b,b))/(metric.x+metric.y)));
    return smoothstep(16.75,22.15,d);
}
inline float3 chamberPulse(float2 pos,uint phase,float3 shell,float3 live,float3 palette) {
    float show=chamberExposure(pos,phase);
    if (show<.002) return shell;
    float3 energy=chamberEnergy(phase);
    float t=float(phase);
    float2 p=pos-float2(80.29,51.62);
    float radius=length(p*float2(1.,p.y>0.?1.96:1.));
    float ellipse=length(p*float2(1.,1.96));
    float glass=1.-smoothstep(18.6,20.2,radius);
    float bed=(1.-glass)*smoothstep(-7.6,1.5,p.y);
    float2 q=p*.051;
    float ripple=sin(radius*.73-t*1.91+sin(q.x*4.+t));
    float crest=chamberBand(ellipse-26.7-2.6*sin(1.3*t),.93,.85);
    float blue=energy.x*(.55+.2*ripple+.12*sin(.47*p.x+1.6*t-.18*p.y));
    float glow=exp2(-.011*dot(p+float2(2.,7.),p+float2(2.,7.)));
    float3 light=float3(.27,.38,1.)*(blue+energy.x*.41*glow)*glass;
    light+=float3(.36,.92,1.)*(.35+.58*glow+.12*ripple)*energy.x*energy.x*glass;
    light+=float3(.16,.62,1.)*sqrt(energy.y)*(.49+.64*crest+.23*ripple)*bed;
    light+=float3(.36,.58,1.)*(.27*energy.x+.42*energy.y)*exp2(-.004*(radius-20.)*(radius-20.));
    constexpr float2 tips[]={float2(45.5,48.7),float2(52.6,31.2),float2(69.8,20.7),float2(85.7,20.8)};
    constexpr float2 ends[]={float2(63.7,50.5),float2(67.4,40.),float2(75.,34.),float2(86.6,34.4)};
    // Form each discharge along a short local axis. Pins orbit only
    // within the original opening and the cover can hide them again.
    if (pos.x>32. && pos.x<105. && pos.y>9. && pos.y<61.) {
        float emission=sqrt(energy.z);
        float edge=0.,spark=0.;
        for(uint i=0u;i<4u;i++) {
            float2 u=pos-tips[i];
            float2 axis=ends[i]-tips[i];
            float span=rsqrt(dot(axis,axis));
            float along=saturate(dot(axis,u)*span*span);
            float2 off=u-along*axis;
            float wobble=(1.48*sin(.93*t+float(i)*3.74+11.1*along)+
                          .57*sin(2.19*t+25.*along))*along*(1.-along)*4.;
            float2 arc=off+wobble*float2(axis.y,-axis.x)*span;
            float d=dot(arc,arc);
            float core=dot(u,u);
            edge+=exp2(-.033*core)+.47*exp2(-.049*d);
            spark+=exp2(-.21*core)+emission*exp2(-1.55*d);
        }
        light+=float3(.53,.5,1.)*emission*edge+float3(.98,.99,1.)*spark*emission;
    }
    float3 field=shell+(1.-shell)*(1.-exp2(-light*float3(.94,1.20,2.11)));
    float violet=smoothstep(.064,.21,palette.b-max(palette.r,palette.g));
    float aqua=smoothstep(.14,.32,min(palette.b,palette.g)-palette.r);
    float peak=smoothstep(.62,.95,min(live.b,min(live.r,live.g)));
    float signal=max(peak,max(violet,aqua));
    field=mix(field,max(field,live),(.087+.04*peak)*signal);
    return mix(shell,field,show);
}
inline float3 chamberCover(texture2d<float> sheet,sampler smp,float2 pos,uint phase,
                           float2 px,float3 live,float3 team,float3 palette) {
    if (phase>=52u || any(pos<0.) || any(pos>=float2(128.,82.)) ||
        any(bytesAt(sheet,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return live;
    if (phase>=46u) {
        if (any(pos>=float2(25.,17.))) return live;
        return chamberRails(pos,px,live,phase-46u);
    }
    if (phase>=34u) {
        if(any(pos>=float2(69.,46.)) || (palette.r>.086 && max(palette.g,palette.b)<.12*palette.r)) return live;
        return chamberJoint(pos,px,live,phase-34u);
    }
    uint step=phase==0u || phase==33u ? 0u : phase<=7u ? phase-1u :
              phase<26u ? 7u : phase-18u;
    float4 coat=assemblyTile(sheet,smp,955u+20u*step,5u,pos,px);
    bool pocket=pos.x>24. && pos.x<104. && pos.y>5. && pos.y<69.;
    bool skirt=phase>=8u && phase<=27u && pos.x>26. && pos.x<113. && pos.y>=66.;
    if (coat.a<.005 && !pocket && !skirt) return live;
    // Where the registered original owns a pixel beneath the raised
    // rim, a recessed casing fills the gap between the two components.
    float3 backing=live;
    if (coat.a<.99 && pocket) {
        float flute=chamberBand(chamberGroove(pos.x-.33*pos.y,4.),.62,.56);
        backing=float3(.077,.098,.147)*(.88+.48*flute+.18*sin(.43*pos.y));
    }
    if (skirt && coat.a<.99) {
        // The advancing field briefly clears the front plate. Keep
        // its native outer cut and carry light past the fixed rails.
        float2 off=(pos-float2(66.,48.1))*float2(1.,1.92);
        float dist=length(off);
        float wave=exp2(-.05*(dist-57.)*(dist-57.));
        float pulse=chamberEnergy(phase).y;
        float3 rail=float3(.085,.104,.15)+float3(.18,.21,.23)*chamberBand(dist-53.8,.76,.66);
        backing=mix(rail,live,.21)+float3(.095,.41,.52)*wave*pulse;
    }
    float3 shell=assemblyCoat(coat,team,backing);
    if (phase<=3u || phase>=30u) return shell;
    return chamberPulse(pos,phase,shell,live,palette);
}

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

inline float millBand(float distance,float radius,float aa) {
    return 1.-smoothstep(radius-aa,radius+aa,abs(distance));
}
inline float3 millHead(float2 p,uint n,float3 ref,float3 live,float3 team,float aa) {
    float x=p.x-24.76;
    float3 gold=float3(.87,.583,.199),silver=float3(.883,.92,.998);
    float l=luma(ref);
    float3 body;
    bool remap=ref.r>.09 && ref.g+ref.b<.025;
    // The lower gold socket, its diamond-shaped flange and the double
    // bearing are stationary. The tall vanes turn above this joint.
    if (p.y>-.45) {
        float d=p.y-.41*min(21.,abs(x));
        float edge=p.y+.43*abs(x);
        float seam=millBand(edge-14.15,.47,aa);
        float shine=millBand(edge-11.64,.49,aa)+.43*millBand(d+1.47,.39,aa);
        float side=x<0. ? .98:.76;
        body=gold*(.29+.87*l+.37*side-.036*p.y);
        if (remap || (edge>8. && edge<13.7 && d<10.6))
            body=team*(side*.82+l*.22)+.035;
        body+=shine*silver*.44-seam*.13;
        if (abs(x)<5.15 && p.y<5.) {
            float rounding=sqrt(saturate(1.-x*x/25.));
            body=mix(body,gold*(.25+.56*rounding-.048*x)+.43*silver*millBand(x+2.52,.56,aa),
                     millBand(x,4.37,aa));
        }
    } else if (p.y>-9.25) {
        float collar=p.y-.38*sqrt(max(0.,42.-x*x));
        body=gold*(.46+.54*l-.04*x)+silver*.59*millBand(x+2.65,.65,aa);
        body*=1.-.6*millBand(collar+6.35,.57,aa);
        body+=silver*.40*millBand(collar+7.65,.46,aa);
    } else {
        float spin=float(n)*.523598776;
        float2 ball=float2(x,(p.y+14.29)*1.22)/5.66;
        float r=length(ball);
        float gloss=length(ball-float2(-.268,-.345));
        float3 globe=silver*(.088+.5*max(0.,1.-r)+.68*millBand(gloss,.285,.2)+.26*l);
        globe+=gold*.54*millBand(r,.885,.09)*smoothstep(.47,.79,r);
        globe-=silver*(.39*millBand(r-.81,.115,.115));
        float bevel=abs(x)-6.65-.163*(p.y+38.);
        float facet=.5+.49*cos(x*1.53+p.y*.273+spin);
        float rim=millBand(bevel,.54,aa)+.81*millBand(abs(x)-1.14,.42,aa);
        float3 blades=gold*((.17+.58*facet+.80*l)*(.89-.019*x));
        blades+=silver*(.29*rim+.77*smoothstep(.61,.99,l));
        blades*=1.-.46*millBand(bevel+1.42,.47,aa);
        body=mix(blades,globe,1.-smoothstep(.94,1.12,r));
    }
    if (remap) body=team*(.38+.61*ref.r)+.11*body;
    return saturate(mix(body,live,.235));
}

// Keep the team enamel, lighting and normal-map scale continuous across
// the original holes in a drawing. Never sample a neighbouring slot.
inline float4 millSkin(texture2d<float> sheet,sampler smp,uint cell,float2 p,
                       float2 dims,float2 px,float3 team) {
    if (any(p<0.) || any(p>=dims)) return float4(0.);
    uint4 rect=bytesAt(sheet,uint2(cell,1279u));
    if (rect.z!=1u || rect.w!=255u || any(rect.xy==0u))return float4(0.);
    float2 radius=float2(rect.xy),centre=structureOrigin(sheet,cell);
    float2 reach=2.*radius*min(px/dims,.28);
    float2 bound=radius-.5-reach*.37;
    float2 at=centre+clamp((2.*p/dims-1.)*(radius-.5),-bound,bound);
    float4 ink=miniature(sheet,smp,at/3840.,reach/3840.);
    float3 c=ink.rgb/max(.004,ink.a);
    float v=c.r-min(c.g,c.b);
    float m=smoothstep(.12,.43,(c.r-max(c.g,c.b))/max(.035,c.r))*smoothstep(.03,.13,v);
    m*=smoothstep(.52,.81,(c.r-c.g)/max(.01,v));
    if (any(team>0.)) {
        float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
        c=mix(c,min(c.g,c.b)+dye*v*(1.24-.23*c.r),m);
    }
    c*=1.02*float3(.963,1.,1.057);
    c+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(c));
    return float4(c,ink.a);
}
constant uchar millHeights[]={172,171,171,172,171,172,176,176,177,176,171,170};

// Return the placement in native coordinates. The four resource stock
// levels are separate tracks even when their original bounds match.
inline uint millRegistration(uint k,float2 dim,thread uint &n,thread uint &load,
                             thread float2 &origin,thread float2 &span) {
    if (k<16u) return 0u;
    if (k<24u) {
        n=k-16u;
        if (any(dim!=float2(100.,n ? 92.:130.))) return 0u;
        origin=float2(0.,141.-dim.y); span=float2(177.,154.);
        return 79u;
    }
    if (k<33u) {
        n=(k-24u)%3u; load=(k-24u)/3u;
        float2 d=load==0u ? float2(19.,23.) : load==1u ? float2(29.,27.) : float2(41.,30.);
        if (any(dim!=d)) return 0u;
        origin=load==0u ? float2(104.,79.) : load==1u ? float2(100.,78.) : float2(94.,78.);
        span=float2(141.,116.); return 18u;
    }
    if (k<45u) {
        n=(k-33u)%3u; load=(k-33u)/3u;
        if (any(dim!=float2(71.,63.)))return 0u;
        origin=float2(57.,64.); span=float2(128.,127.);return 48u;
    }
    if (k<77u) {
        n=(k-45u)&7u; load=(k-45u)>>3;
        if (any(dim!=(load ? float2(45.) : float2(128.,87.)))) return 0u;
        origin=load ? float2(95.,68.) : float2(12.,26.);
        span=float2(156.,124.); return 105u;
    }
    if (k<113u) {
        n=(k-77u)%12u; load=(k-77u)/12u;
        if (load==2u && dim.x==151.)load=3u;
        if (dim.x!=(load==3u ? 151.:load==2u ? 143.:140.) ||
            dim.y!=float(millHeights[n])+(load==3u ? 1.:0.)) return 0u;
        origin=float2(4.,120.-float(millHeights[n]));
        span=float2(149.,121.); return 77u;
    }
    return 0u;
}

// Space the raised facets in two interleaved rows. One complete native
// cycle advances the ore a whole pitch, including at a paused game tick.
inline float3 millOre(float3 coat,float2 p,float width,float flow,float load,
                      float3 ref,float aa,bool belt) {
    float w=millBand(p.x,width,aa);
    if (w<=0.)return coat;
    float2 t=p/float2(3.35,3.78);
    t.y-=flow+.47*floor(t.x);
    float2 u=fract(t)-.5;
    float bevel=length(u*float2(.92,1.22));
    float glint=length((u+float2(.108,.136))*float2(.94,1.33));
    float ridge=millBand(bevel,.391,aa*.274);
    float gleam=millBand(glint,.120,aa*.223);
    float light=1.03-.77*u.x-1.12*u.y+.23*grain(floor(t));
    float3 grainColor=float3(.90,.55,.105)*light+.52*float3(1.,.945,.72)*gleam;
    float3 rail=float3(.143,.128,.126)*(.79+.52*millBand(u.y,.265,.11));
    float strength=load*.137+.49;
    if (belt) {
        float plate=millBand(fract(p.y/4.72-flow)-.5,.39,aa*.17);
        float3 iron=float3(.39,.405,.436)*(.63+.56*plate);
        rail=mix(iron,float3(.141,.102,.058),.35);
        strength=load*.17+.37;
    }
    float silver=smoothstep(.62,.99,min(ref.g,ref.b));
    float3 bits=mix(rail,grainColor,ridge);
    return mix(coat,bits+float3(.215,.169,.083)*silver,w*strength);
}

__attribute__((noinline)) float3 processingPaint(texture2d<float> sheet,sampler smp,uint flags,
        float2 xy,float2 size,float2 px,float3 live,float3 team,float3 ref) {
    if (flags<8u || flags>244u || (flags&1u) || any(xy<0.) || any(xy>=size) ||
        any(bytesAt(sheet,uint2(0u,1278u))!=uint4(161u,37u,2u,255u)))return live;
    uint k=(flags-8u)>>1;
    if (k<16u) return mercuryPaint(xy,k,size,px,live,team,ref);
    if (k>=113u) return mercuryTubes(xy,k-113u,size,px,live);
    float2 origin=0.,span=0.;
    uint load=0u,n=0u;
    uint cell=millRegistration(k,size,n,load,origin,span);
    if (!cell) return live;
    float2 p=xy+origin;
    float aa=clamp(max(px.x,px.y)*.52,.17,.64);
    if (cell==77u && p.y<19. && p.x<48.)
        return millHead(p,n,ref,live,team,aa);

    float4 steel=millSkin(sheet,smp,cell,p,span,px,team);
    if (steel.a<.016)return live;
    float3 paint=steel.rgb;
    float3 hot=float3(1.,.806,.38);
    float luminance=luma(ref);
    float glint=smoothstep(.51,.94,luminance);
    float loadLevel=float(load);
    if (cell==79u) {
        // Preserve the original two blinking rooftop lamps and three
        // alternating chase lights along the Epsilon factory wall.
        if (n==0u && (p.y<13. || (p.y>=39. && p.y<41.))) {
            float2 at=p.y<13. ? float2(87.32,12.13) : float2(29.74,40.13);
            float glow=millBand(length(p-at),1.08,aa);
            return saturate(mix(paint,float3(1.,.66,.054)+.26*glow,.64+.36*glow));
        }
        if (n>=2u) {
            float2 at=n<4u ? float2(13.,89.5) : n<6u ? float2(41.,111.5) : float2(73.,121.5);
            float radiance=millBand(length((p-at)*float2(.76,1.)),1.34,aa);
            // Five white pixels and five lilac pixels travel together.
            // The upper corners are steel. Use the actual ten-sample
            // silhouette because linear filtering darkens the outer rim.
            float2 d=floor(p)-floor(at);
            if (abs(d.y)<=1. && d.x>=-2. && d.x<=1. &&
                (d.y>=0. || (d.x>=-1. && d.x<=0.))) {
                bool rim=d.y==1. || d.x==1.;
                float3 bulb=rim ? float3(.709,.747,.988) : float3(.927,.945,.998);
                return saturate(bulb+radiance*(rim ? .109:.069));
            }

        }
        // Metallic flecks follow the eight source frames. Do not shift
        // the solid drum, the ramp or its fixed bolts when a lamp changes.
        float warm=smoothstep(.07,.37,paint.r-paint.b)*smoothstep(.09,.34,paint.g);
        float turn=fract((p.x-1.8*p.y)/21.+float(n)*.125);
        float shine=millBand(turn-.5,.078,.08);
        paint*=1.+warm*(.31*(luminance-.33)+.12*shine);
        paint+=warm*hot*(.084*shine+glint*.138);
    } else if (cell==18u) {
        // Vertical chute over a short brass receiver.
        float dist=p.x-110.16-.096*(p.y-82.);
        float flow=float(n)/3.;
        if (p.y>=81. && p.y<93.9 && abs(dist)<2.23) {
            float k=fract(p.y/4.55-flow);
            float bead=length(float2(dist,4.55*(k-.5)));
            paint=mix(paint,hot*(1.32-.45*bead)+.12*glint,millBand(bead,1.27,aa));
        }
        float2 heap=p-float2(110.43,92.46);
        float basin=length(heap*float2(.66,1.43));
        float3 ore=millOre(paint,heap,10.58,flow,loadLevel,ref,aa,false);
        paint=mix(paint,ore,1.-smoothstep(5.24,8.+loadLevel*.7,basin));
    } else if (cell==48u || cell==77u) {
        // Sloping ore feed with the stationary brass pan below it.
        bool east=cell==48u;
        float2 run=p-(east ? float2(72.12,71.13):float2(111.75,88.37));
        float2 dir=east ? float2(.534,.845):float2(.724,.690);
        float2 uv=float2(dot(run,float2(dir.y,-dir.x)),dot(run,dir));
        float flow=float(n)/(east ? 3.:6.);
        if (uv.y>=.5 && uv.y<=(east ? 46.6:33.37)) {
            paint=millOre(paint,uv,east ? 3.22:4.63,flow,loadLevel,ref,aa,false);
        }
        if (east) {
            float2 pile=(p-float2(104.4,111.6))*float2(.87,1.76);
            float rim=length(pile);
            float flash=millBand(rim,8.37+1.61*loadLevel,aa);
            float loose=millBand(fract((1.2*pile.x+pile.y)*.143-flow)-.5,.094,.065);
            paint+=hot*flash*(.073*loose+.134*glint);
            paint*=1.+flash*.093*(loadLevel-1.);
        }
    } else {
        // Foehn's double rolls sit behind two separately lit rails.
        float2 uv=p-float2(103.48,82.90);
        float2 path=float2(dot(uv,float2(.607,-.795)),dot(uv,float2(.795,.607)));
        if (path.y>0. && path.y<33.2) {
            float flow=float(n)*.125;
            paint=millOre(paint,path,4.12,flow,loadLevel,ref,aa,true);
            float rail=millBand(abs(path.x)-7.55,.71,aa);
            float shine=millBand(fract(path.y/8.37-flow)-.5,.156,.083);
            paint+=hot*(rail*(.077+.16*shine));
        } else {
            float brass=smoothstep(.12,.46,paint.r-paint.b);
            float shine=.5+.5*cos(.31*p.x-.046*p.y+float(n)*.785398163);
            paint*=1.+brass*(.175*(shine-.43)+.14*(luminance-.4));
        }
    }
    return saturate(mix(live,paint,.995*smoothstep(.06,.905,steel.a)));
}

// Standalone function for the existing airbase painting. Apply only on
// visible NAAIR_A roof samples, before compositing with the existing ink.a.
// The stage is NAAIR_C's live frame + 1. A zero mask or stage keeps the roof.
inline float3 airbaseLamps(float3 paint,float2 point,uint stage,uint mask,float2 footprint) {
    if (!mask || !stage || stage>3u || point.y>63.6) return paint;
    float2 centre;
    float2 phases;
    uint bit;
    if (point.y<3.5) {
        centre=float2(78.04,1.16); bit=1u;
        phases=float2(.7804,.5098);
    } else if (point.y>27.5 && point.y<36.4) {
        bool inner=point.x<113.8;
        centre=inner ? float2(110.58,29.86) : float2(117.01,34.);
        phases=inner ? float2(.8000,.4714) : float2(.8264,.4618);
        bit=inner ? 2u : 4u;
    } else if (point.y>55.) {
        bool inner=point.x<34.;
        centre=inner ? float2(29.82,57.38) : float2(38.54,61.26);
        phases=inner ? float2(.7593,.4612) : float2(.7526,.4622);
        bit=inner ? 8u : 16u;
    } else return paint;
    if (!(mask&bit)) return paint;
    float2 v=point-centre;
    float d2=dot(v,v);
    if (d2>=4.) return paint;
    // The small glass lens replaces the baked white highlight on the cap.
    // A purely additive pulse cannot dim that highlight on the third frame.
    float pulse=stage==1u ? 1. : stage==2u ? phases.x : phases.y;
    float r=sqrt(d2);
    float aa=clamp(.5*max(footprint.x,footprint.y),.22,.61);
    float core=1.-smoothstep(.86-aa,.86+aa,r);
    float rim=1.-smoothstep(1.37-aa,1.37+aa,r);
    float3 reflected=bit==1u ? float3(1.,.76,.32) : float3(.53,.78,1.);
    float3 lens=mix(reflected,float3(1.),.85)*pulse*1.08;
    float3 coat=paint+reflected*(.28*pulse*pulse*rim)*(1.-saturate(paint));
    return mix(coat,lens,.97*core);
}

// Only the actual visible 2x2 marks from NANRCT_B stage 4 set these bits.
// Apply to the painted cooling tower's 166x129 local space, before ink alpha.
inline float3 reactorLamps(float3 paint,float2 point,uint mask,float2 footprint) {
    if (!mask || point.y>56.5) return paint;
    float2 centre;
    uint bit;
    if (point.y<7.5) {
        bool left=point.x<77.;
        centre=left ? float2(57.57,4.48) : float2(96.13,5.35);
        bit=left ? 4u : 8u;
    } else if (point.y>51.) {
        if (point.x<83.) {
            bool left=point.x<34.;
            centre=left ? float2(17.20,53.65) : float2(50.14,54.17);
            bit=left ? 1u : 2u;
        } else {
            bool left=point.x<132.;
            centre=left ? float2(116.59,54.47) : float2(148.70,53.19);
            bit=left ? 16u : 32u;
        }
    } else return paint;
    if (!(mask&bit)) return paint;
    float2 v=point-centre;
    float d2=dot(v,v);
    if (d2>=2.56) return paint;
    float aa=clamp(.5*max(footprint.x,footprint.y),.22,.61);
    float core=1.-smoothstep(.93-aa,.93+aa,sqrt(d2));
    // The original two-by-two light has one orange texel in the upper right.
    float glint=smoothstep(-.02,.85,v.x-v.y);
    return mix(paint,float3(1.,.036+.46*glint,.025),.98*core);
}

// Resolve a registered mount at its native pivot. The two-byte
// visibility field applies to exactly the engine-selected heading. A
// malformed draw, recoil frame or absent registration keeps its live art.
inline float3 mountPaint(texture2d<float> structures,sampler smp,uint4 info,uint2 extent,
                         float2 q,float2 size,float2 px,float3 live,float3 palette,float coverage) {
    if (structures.get_width()!=3840u) return live;
    uint slot=(info.w>>1)&3u, facing=info.w>>3;
    // With a dynamically indexed local array the SDL Metal fragment
    // can read the wrong cell even when the same compute test succeeds.
    const uint cell=uint4(27u,45u,119u,123u)[slot];
    uint2 origin=uint2(structureOrigin(structures,cell))-160u;
    uint4 stage=bytesAt(structures,origin+uint2(facing,0u));
    uint4 check=bytesAt(structures,origin+uint2(32u+facing,0u));
    uint4 body=bytesAt(structures,origin+uint2(0u,1u));
    uint4 pad=bytesAt(structures,origin+uint2(1u,1u));
    if (any(uint2(size)!=uint2(stage.z,check.x)) || check.y!=slot || check.z!=facing ||
            pad.y!=cell || pad.z!=32u) return live;
    float2 dim=float2(body.z,pad.x);
    float2 pivot=q*size+float2(stage.xy)-float2(body.xy);
    bool basePixel=false;
    if (all(pivot>=0.) && all(pivot<dim)) {
        uint2 xy=uint2(pivot);
        uint4 mask=bytesAt(structures,origin+uint2(2u*xy.x+(facing>>4),xy.y+2u));
        basePixel=((mask.x+256u*mask.y)&(1u<<(facing&15u)))!=0u;
    }
    if (!basePixel) {
        float2 point=q*size+float2(stage.xy)-128.;
        if (coverage>.5 && point.y<float4(14.,20.,-29.,24.)[slot]) {
            float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
            live=movingHead(structures,smp,slot,facing,point,px,live,team,palette);
        }
        return live;
    }
    float4 steel=inlay(structures,smp,cell,pivot/dim,min(px,1.)/dim);
    float3 p=steel.rgb/max(steel.a,.005);
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    float red=p.r-max(p.g,p.b);
    float trim=smoothstep(.034,.135,red)*smoothstep(.14,.43,red/max(.04,p.r));
    if (any(team>0.)) p=mix(p,team*(p.r*1.14)+min(p.g,p.b)*.64,trim);
    // Keep the scene light and a little of the original edge relief.
    p*=float3(.985,1.,1.043)*(.78+.36*smoothstep(.05,.43,luma(live)));
    return mix(live,p,steel.a*(slot==0u ? .68 : .88));
}
// The blue pennant is only twenty native pixels wide. Use the measured
// moving crease and the live palette for the icy blue embroidery. These
// values shade the existing cloth only. Holes, mast and roof keep their
// own visible paints, including on diagonally overlapping buildings.
constant float4 clothRidge[]={
    float4(5.,5.5,11.,10.5),float4(5.5,5.5,10.5,10.5),
    float4(5.,6.,8.5,11.),float4(4.,6.5,8.,11.),
    float4(4.,6.5,8.5,10.),float4(4.,6.5,9.5,7.),
    float4(4.,5.,10.,10.),float4(4.,5.,10.5,7.5),
    float4(4.,5.,9.,8.5),float4(4.,5.,7.5,9.5),
    float4(4.,5.5,7.5,10.5),float4(4.,6.,8.,10.),
    float4(4.,7.5,10.5,8.5),float4(4.5,7.5,10.5,8.),
    float4(4.,4.,10.,7.5),float4(5.5,6.,11.5,9.5)
};
inline float3 clothPaint(float2 pt,uint phase,float3 live) {
    if (phase>=16u || pt.x<1.5 || pt.x>21. || pt.y<1. || pt.y>21.) return live;
    float4 ridge=clothRidge[phase];
    float d=clamp((pt.x-4.5)*.25,0.,3.);
    uint j=min(2u,uint(d));
    float dy=pt.y-mix(ridge[j],ridge[j+1u],smoothstep(0.,1.,d-float(j)));
    float fold=.5+.5*cos(pt.x*.78+dy*.16-float(phase)*.39269908);
    float high=max(live.r,max(live.g,live.b));
    float weave=clamp(.16+.53*fold+.45*luma(live)-.068*dy,0.,1.);
    float3 base=mix(float3(.023,.061,.157),float3(.164,.424,.799),weave);
    float crest=smoothstep(.21,.70,high)*smoothstep(.069,.31,max(live.b,live.g)-live.r);
    float3 embroidery=mix(float3(.39,.82,.86),float3(.92,.967,1.),fold);
    float3 cloth=mix(base,embroidery,crest);
    float seam=1.-smoothstep(2.8,6.3,abs(dy));
    return mix(live,cloth,(.36+.45*seam)*smoothstep(.002,.098,high));
}
__attribute__((noinline)) float3 fixedPart(texture2d<float> structures,sampler smp,uint4 info,uint2 extent,
                        float2 q,float2 size,float2 px,float3 live) {
    if (structures.get_width()!=3840u) return live;
    if (info.w>=250u)
        return dockGear(structures,smp,info.w,size,q*size,px,live,float3(extent.x>>11,extent.y>>11,info.z>>3)/31.);
    if (info.w==88u && size.x==22. && size.y==29. && (info.z>>3)<15u)
        return foundryFlag(q*size,info.z>>3,size,px,live);
    if (info.w==248u && size.x>=14. && size.x<=16. && size.y>=25. && size.y<=28. && (info.z>>3)<16u) {
        // The outlines of the torn cloth come from its actual damage loop.
        // Only relight its existing folds. Keep the loose lower threads.
        float2 pt=q*size;
        float phase=float(info.z>>3)*.39269908;
        float fold=.5+.5*cos(pt.x*.815-pt.y*.22-phase);
        float3 weave=mix(float3(.042,.10,.21),float3(.105,.29,.55),fold);
        float crest=smoothstep(.089,.42,max(live.b,live.g)-live.r);
        return mix(weave,mix(live,float3(.58,.86,.91),.23*fold),.23+.77*crest);
    }
    if (info.w==248u && size.x>=20. && size.x<=22. && size.y>=18. && size.y<=24.)
        return clothPaint(q*size,info.z>>3,live);
    if (info.w>=196u) {
        uint stage=(info.w-196u)>>1;
        if (!psychicSize(stage,size)) return live;
        return psychicPaint(q*size,stage,px,live,float3(extent.x>>11,extent.y>>11,info.z>>3)/31.);
    }
    if (info.w>=132u) {
        if (size.x!=61. || size.y!=69.) return live;
        return pumpPaint(q*size,(info.w-132u)>>1,px,live);
    }
    bool mast=info.w<96u;
    uint phase=(info.w-(mast ? 8u : 96u))>>1;
    float2 point=q*size;
    float2 dim=mast ? float2(46.,84.) : float2(94.,53.);
    float2 at;
    float opacity;
    if (mast) {
        if (phase>=40u || size.y!=150. || size.x<81. || size.x>84.) return live;
        live=relayPaint(point,phase,px,live,float3(extent.x>>11,extent.y>>11,info.z>>3)/31.);
        // The original arms pass in front of and behind the pivot.
        // Keep those moving pixels and register only the central column.
        float d=point.x-((phase==24u || phase==25u) ? 42. : 41.);
        float radius=point.y<20. || point.y>76. ? 10.5 : 4.75;
        if (abs(d)>radius || point.y>84.) return live;
        at=float2(d+12.2,point.y)/dim;
        opacity=(1.-smoothstep(radius-2.,radius,abs(d)))*.90;
    } else {
        if (phase>=18u || any(size!=float2(94.,164.))) return live;
        live=rotorPaint(point,phase,px,live);
        if (point.y<111.) return live;
        at=(point-float2(0.,111.))/dim;
        // The central shaft passes through the opening in the turbine.
        float2 hub=(at-float2(.49,.457))/float2(.17,.136);
        if (dot(hub,hub)<.78 || (abs(point.x-46.)<3.8 && point.y<136.)) return live;
        at=hubUV(at,float2(.49,.43),float2(.411,.304),.041*float(phase%6u));
        opacity=.94;
    }
    float4 part=inlay(structures,smp,mast?151u:150u,at,min(px,1.)/dim);
    float3 steel=part.rgb/max(.005,part.a);
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    float red=steel.r-max(steel.g,steel.b);
    float strip=smoothstep(.08,.29,red)*smoothstep(.50,.75,(steel.r-steel.g)/max(.018,steel.r-steel.b));
    if (any(team>0.)) steel=mix(steel,team*steel.r*1.18+.6*min(steel.g,steel.b),strip);
    return mix(live,steel,opacity*part.a);
}
// First ten poses close and raise the arms, followed by an electrical
// discharge of increasing radius and the eight steady powered poses.
// Program coordinates follow each native crop, never presentation time.
constant ushort4 domePoses[]={
    // packed component, left in the original frame, width, rows hidden by the plinth
    ushort4(152,35,60,16),ushort4(152,35,60,16),ushort4(156,35,60,15),ushort4(156,35,60,15),
    ushort4(153,35,60,15),ushort4(157,35,60,14),ushort4(154,35,62,11),ushort4(158,27,75,9),
    ushort4(155,22,83,6),ushort4(159,20,87,4),
    ushort4(160,22,82,0),ushort4(160,22,82,0),ushort4(161,22,82,0),ushort4(161,22,82,0),
    ushort4(162,22,82,0),ushort4(162,22,82,0),ushort4(163,22,82,0),ushort4(163,22,82,0),
    ushort4(149,22,82,0)
};
constant ushort domeHeight[]={
    144,146,148,150,151,152,153,156,159,165,168,169,169,170,171,170,169,169,
    168,167,167,167,166,167,167,168,142
};
 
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

inline bool domeFitting(uint4 info) {
    return wornDomeActor(info) ||
        (info.x==149u && info.y==144u && (info.z>>1)>0u && (info.z>>1)<=26u && info.w==0u);
}
 
constant uchar4 hitGeometry[]={
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,84,0,1),
uchar4(61,84,0,1),
uchar4(61,83,0,2),
uchar4(61,83,0,2),
uchar4(61,83,0,2),
uchar4(61,82,0,3),
uchar4(61,81,0,4),
uchar4(61,80,0,5),
uchar4(61,79,0,6),
uchar4(61,79,0,6),
uchar4(61,79,0,6),
uchar4(61,79,0,6),
uchar4(61,81,0,4),
uchar4(61,82,0,3),
uchar4(61,84,0,1),
uchar4(61,84,0,1),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,84,0,1),
uchar4(61,83,0,2),
uchar4(61,84,0,1),
uchar4(61,84,0,1),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,84,0,1),
uchar4(61,84,0,1),
uchar4(61,83,0,2),
uchar4(61,83,0,2),
uchar4(61,83,0,2),
uchar4(61,82,0,3),
uchar4(61,81,0,4),
uchar4(61,80,0,5),
uchar4(61,79,0,6),
uchar4(61,79,0,6),
uchar4(61,79,0,6),
uchar4(61,79,0,6),
uchar4(61,81,0,4),
uchar4(61,82,0,3),
uchar4(61,84,0,1),
uchar4(61,84,0,1),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,85,0,0),
uchar4(61,84,0,1),
uchar4(61,83,0,2),
uchar4(61,84,0,1),
uchar4(61,84,0,1),
uchar4(61,85,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(82,101,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(126,71,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(157,148,0,0),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,133,0,0),
uchar4(147,133,0,0),
uchar4(147,133,0,0),
uchar4(147,133,0,0),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,132,0,1),
uchar4(147,131,0,2),
uchar4(147,130,0,3),
uchar4(147,128,0,5),
uchar4(74,68,0,7),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,69,0,6),
uchar4(74,71,0,4),
uchar4(74,73,0,2),
uchar4(74,74,0,1),
uchar4(74,75,0,0),
uchar4(74,75,0,0),
uchar4(74,75,0,0),
uchar4(74,75,0,0),
uchar4(74,74,0,1),
uchar4(74,73,0,2),
uchar4(74,71,0,4),
uchar4(74,68,0,7),
uchar4(74,69,0,6),
uchar4(75,70,0,5),
uchar4(74,70,0,5),
uchar4(74,71,0,4),
uchar4(74,71,0,4),
uchar4(74,71,0,4),
uchar4(74,70,0,5),
uchar4(74,70,0,5),
uchar4(74,69,0,6),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,67,0,8),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(74,68,0,7),
uchar4(63,110,1,2),
uchar4(65,109,2,3),
uchar4(63,108,5,4),
uchar4(58,109,10,3),
uchar4(58,109,9,3),
uchar4(56,109,8,3),
uchar4(55,109,8,3),
uchar4(56,109,9,3),
uchar4(55,109,11,3),
uchar4(56,109,10,3),
uchar4(58,110,7,2),
uchar4(57,110,6,2),
uchar4(61,110,5,2),
uchar4(63,110,5,2),
uchar4(64,111,6,1),
uchar4(63,111,8,1),
uchar4(64,112,6,0),
uchar4(64,111,4,1),
uchar4(62,111,3,1),
uchar4(58,110,3,2),
uchar4(57,109,4,3),
uchar4(56,109,6,3),
uchar4(54,109,8,3),
uchar4(55,109,6,3),
uchar4(56,108,4,4),
uchar4(57,107,4,5),
uchar4(58,109,5,3),
uchar4(58,110,7,2),
uchar4(61,111,5,1),
uchar4(64,111,2,1),
uchar4(63,112,1,0),
uchar4(62,111,0,1),
uchar4(59,107,3,0),
uchar4(58,107,4,0),
uchar4(58,107,3,0),
uchar4(58,107,3,0),
uchar4(53,107,5,0),
uchar4(56,107,5,0),
uchar4(59,107,4,0),
uchar4(61,107,3,0),
uchar4(60,107,3,0),
uchar4(55,107,5,0),
uchar4(54,107,4,0),
uchar4(58,107,2,0),
uchar4(59,107,2,0),
uchar4(59,107,1,0),
uchar4(54,107,3,0),
uchar4(53,107,3,0),
uchar4(60,107,0,0),
uchar4(61,107,0,0),
uchar4(59,107,1,0),
uchar4(57,107,2,0),
uchar4(55,107,4,0),
uchar4(58,107,3,0),
uchar4(58,107,3,0),
uchar4(57,107,4,0),
uchar4(127,89,0,1),
uchar4(127,89,0,1),
uchar4(127,89,0,1),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,90,0,0),
uchar4(127,89,0,1),
uchar4(127,89,0,1),
uchar4(178,107,0,0),
uchar4(178,107,0,0),
uchar4(178,107,0,0),
uchar4(178,107,0,0),
uchar4(178,107,0,0),
uchar4(178,107,0,0),
uchar4(178,107,0,0),
uchar4(164,128,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(49,37,0,0),
uchar4(44,109,0,2),
uchar4(44,110,0,1),
uchar4(44,110,0,1),
uchar4(44,111,0,0),
uchar4(44,111,0,0),
uchar4(44,111,0,0),
uchar4(44,111,0,0),
uchar4(44,110,0,1),
uchar4(92,129,0,2),
uchar4(92,129,0,2),
uchar4(92,129,0,2),
uchar4(92,129,0,2),
uchar4(92,130,0,1),
uchar4(92,130,0,1),
uchar4(92,130,0,1),
uchar4(92,130,0,1),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,131,0,0),
uchar4(92,130,0,1),
uchar4(92,130,0,1),
uchar4(92,130,0,1),
uchar4(92,130,0,1),
uchar4(92,129,0,2),
uchar4(92,129,0,2),
uchar4(92,129,0,2),
uchar4(90,110,0,3),
uchar4(90,111,0,2),
uchar4(90,112,0,1),
uchar4(90,112,0,1),
uchar4(90,112,0,1),
uchar4(90,113,0,0),
uchar4(90,113,0,0),
uchar4(90,113,0,0),
uchar4(90,113,0,0),
uchar4(90,113,0,0),
uchar4(90,112,0,1),
uchar4(90,112,0,1),
uchar4(90,112,0,1),
uchar4(90,111,0,2),
uchar4(90,110,0,3),
uchar4(90,109,0,4),

};
inline uint sweptCrown(uint cell) {
    switch(cell) {
case 38u: return 55u;
case 69u: return 34u;
case 93u: return 75u;
case 94u: return 77u;
case 121u: return 44u;
case 124u: return 53u;
case 138u: return 55u;

        default:return 0u;
    }
}
inline bool wornActor(uint4 info) {
    return info.y==144u && info.x>=38u && info.x<=138u && info.x!=113u &&
           (info.w&129u)==129u && (info.z&7u)>=2u && (info.z&7u)<=4u;
}
inline uint4 hitLayout(uint cell, uint step) {
    switch(cell) {
case 38u: if (step<64u-0u) return uint4(61,85,0u+step,0); break;
case 40u: if (step<32u-0u) return uint4(82,101,64u+step,5185); break;
case 42u: if (step<16u-8u) return uint4(126,71,96u+step,13467); break;
case 52u: if (step<16u-0u) return uint4(157,148,104u+step,22413); break;
case 58u: if (step<32u-16u) return uint4(147,133,120u+step,45649); break;
case 69u: if (step<64u-0u) return uint4(75,75,136u+step,65200); break;
case 93u: if (step<32u-0u) return uint4(71,112,200u+step,70825); break;
case 94u: if (step<24u-0u) return uint4(64,107,232u+step,78777); break;
case 104u: if (step<18u-0u) return uint4(127,90,256u+step,85625); break;
case 110u: if (step<7u-0u) return uint4(178,107,274u+step,97055); break;
case 113u: if (step<2u-1u) return uint4(164,128,281u+step,116101); break;
case 116u: if (step<10u-0u) return uint4(49,37,282u+step,137093); break;
case 121u: if (step<8u-0u) return uint4(44,111,292u+step,138906); break;
case 124u: if (step<48u-24u) return uint4(92,131,300u+step,143790); break;
case 138u: if (step<16u-0u) return uint4(90,113,324u+step,155842); break;

        default:break;
    }
    return uint4(0u);
}
// R is the moving silhouette, G the frequency of palette changes in a
// full cycle. A true moving edge always belongs to the live pose. Relight
// from its own high-resolution bank, preserving colour and depth already
// tested by the game. This never projects moving metal onto bare ground.
__attribute__((noinline)) float3 movingInlay(texture2d<float> frames,sampler smp,
                       uint2 lower,uint zoom,float2 pos,float2 size,float3 live) {
    float2 span=float2(4096.,12288.);
    float2 extent=size*float(zoom);
    float2 base=float2(lower);
    if (any(base+extent>span)) return live;
    float2 one=clamp(pos*float(zoom),.5,extent-.5);
    float2 axis=clamp((floor(pos)+.5)*float(zoom),.5,extent-.5);
    float4 ink=frames.sample(smp,(base+one)/span,level(0));
    float4 from=frames.sample(smp,(base+axis)/span,level(0));
    if (ink.a<=.005 || from.a<=.005) return live;
    float3 paint=ink.rgb/ink.a;
    float3 ref=from.rgb/from.a;
    float match=1.-smoothstep(.07,.32,length(live-ref));
    float gain=clamp((luma(live)+.1)/(luma(ref)+.1),.4,1.2);
    float3 colour=mix(live+(paint-ref)*gain,paint,.94*match);
    // A little cool reflected light follows the moving metal, including
    // shadowed pivots inside the original opaque outline.
    float a=smoothstep(.01,.45,luma(colour));
    colour+=float3(.031,.046,.069)*(1.-a);
    return mix(live,saturate(colour),ink.a*.98);
}

// Relight metal whose silhouette really turns in the indexed animation.
// Sample inside this pose's two opposite bevels, never from a neighbouring
// allocation. Only the moving plate's colour is changed. The live owner
// and its test against the terrain stay exactly the same.
__attribute__((noinline)) float3 wornHinge(texture2d<float> frames,sampler smp,
        uint2 lower,uint zoom,float2 pos,float2 size,float3 live,float3 inlay,
        float3 plate,float alpha,float3 motion,uint cell,float2 p) {
    float2 span=float2(4096.,12288.);
    float2 base=float2(lower);
    float z=float(zoom);
    float2 extent=size*z;
    if (any(base+extent>span)) return live;
    // Exact sixteenths match the bank's fixed subpixel grid at 1.6x.
    // Decimal offsets can tip texture interpolation one unit on a row
    // change, even if the stored images are identical.
    constexpr float2 offset=float2(.4375,.6875);
    float4 up=frames.sample(smp,(base+clamp((pos-offset)*z,.5,extent-.5))/span,level(0));
    float4 down=frames.sample(smp,(base+clamp((pos+offset)*z,.5,extent-.5))/span,level(0));
    float bevel=clamp(down.a-up.a+1.45*(luma(down.rgb)-luma(up.rgb)),-1.,1.);
    float shade=luma(live);
    float hi=max(live.r,max(live.g,live.b));
    float lo=min(live.r,min(live.g,live.b));
    float chroma=(hi-lo)/(.08+hi);
    float3 edge=float3(.785,.91,1.);
    float3 bounce=float3(.039,.052,.068);
    if (cell==93u || cell==94u) {
        // Brass hinges, blue or red coils and the black iron spars all
        // rotate together. Separate the colour of the metal from its edge.
        float brass=smoothstep(.03,.26,live.r-live.b)*(1.-smoothstep(.13,.38,live.r-live.g));
        edge=mix(float3(1.,.96,.91),float3(1.,.82,.52),brass);
        bounce=mix(float3(.051,.045,.054),float3(.107,.066,.018),brass);
    }
    float soft=1.-smoothstep(.26,.72,shade);
    float3 relief=live*(1.01+.14*bevel)+bounce*soft*(1.-.63*chroma);
    relief+=edge*(.12*max(bevel,0.)+.10*smoothstep(.58,.92,shade));
    // A constantly covered axle retains its detailed enamel between
    // flickers. A swinging arm can borrow a highlight only if the
    // same material occupies this point and the underlying ink agrees.
    float3 l=live/(hi+.13);
    float3 d=plate/(max(plate.r,max(plate.g,plate.b))+.13);
    float match=(1.-smoothstep(.16,.54,length(l-d)))*
                (1.-smoothstep(.15,.39,abs(shade-luma(plate))));
    float stable=smoothstep(.35,1.,motion.b);
    float donor=match*smoothstep(.35,.98,alpha)*stable;
    float glint=clamp(.18+luma(plate),.22,1.);
    relief=mix(relief,plate+edge*(.067*bevel*glint),.44*donor);
    float pulse=smoothstep(.48,.91,hi);
    float flicker=min(.47,motion.g*1.36);
    float moving=max(motion.r,flicker*(1.-.36*donor));
    if (motion.g>0.) moving=max(moving,.88*pulse);
    // The centre of the orb stays put while the arms and mast rise.
    // Keep real flashes and occlusions in front of the polished glass.
    if (cell==69u) {
        float2 lens=(p-float2(39.9,18.95))/float2(11.75,11.55);
        float glass=(1.-smoothstep(.53,1.12,dot(lens,lens)))*smoothstep(.65,.96,alpha);
        moving*=1.-glass*.89*(1.-pulse);
    }
    return mix(inlay,saturate(relief),moving);
}

inline bool movingHouse(uint4 info) {
    if (wornActor(info)) return true;
    return info.y==144u && info.x>=16u && info.x<144u && (info.z>>1)>0u &&
           (info.w&0x81u)==0x80u && (!(info.w&0x70u) || info.x==93u || info.x==94u);
}
// The health of the visible draw selects the original damaged frame.
// Each cell has an independent crop, native shape and team-paint key.
// The loader verifies all bounds before this texture can be bound.
inline uint2 damagePair(uint4 c) {
    return uint2(c.x|((c.y&15u)<<8),(c.y>>4)|(c.z<<4));
}
inline uint damageKey(texture2d<float> sheet,uint cell,float2 size) {
    if (sheet.get_width()!=2560u || sheet.get_height()!=2048u ||
        !all(bytesAt(sheet,uint2(0,0))==uint4(68u,77u,4u,255u))) return 0u;
    uint4 key=bytesAt(sheet,uint2(cell,3));
    if (key.x<1u || key.x>3u || !all(key.yzw==uint3(cell,1u,255u))) return 0u;
    uint2 source=damagePair(bytesAt(sheet,uint2(cell,2)));
    uint2 screen=uint2(size);
    if (all(source==screen)) return key.x;
    switch (cell) {
case 29u: return all(source==uint2(112,164)) && all(screen==uint2(112,115)) ? key.x : 0u;
case 33u: return all(source==uint2(157,124)) && all(screen==uint2(157,121)) ? key.x : 0u;
case 55u: return all(source==uint2(154,163)) && all(screen==uint2(154,162)) ? key.x : 0u;
case 75u: return all(source==uint2(136,137)) && all(screen==uint2(136,133)) ? key.x : 0u;
case 79u: return all(source==uint2(194,165)) && all(screen==uint2(194,154)) ? key.x : 0u;
case 99u: return all(source==uint2(223,146)) && all(screen==uint2(223,145)) ? key.x : 0u;
case 128u: return all(source==uint2(223,146)) && all(screen==uint2(223,145)) ? key.x : 0u;
case 131u: return all(source==uint2(230,94)) && all(screen==uint2(217,94)) ? key.x : 0u;

        default: return 0u;
    }
}
inline float4 damageArt(texture2d<float> sheet,sampler linearSampler,uint cell,float2 q,float2 pixel) {
    float2 start=float2(damagePair(bytesAt(sheet,uint2(cell,0))));
    float2 dim=float2(damagePair(bytesAt(sheet,uint2(cell,1))));
    float2 radius=min(pixel,.28)*dim;
    float2 pad=.5+.37*radius;
    float2 pos=start+clamp(.5+q*(dim-1.),pad,dim-pad);
    return miniature(sheet,linearSampler,pos/float2(2560.,2048.),radius/float2(2560.,2048.));
}
// The right garage and short upper dome are separate draw calls in the
// game. Read their continuation of the same picture as the registered
// plinth. Deliberately keep them out of the plinth's depth footprint.
inline float4 dockWing(texture2d<float> damage,sampler smp,float2 point,float2 footprint) {
    if (point.x<0. || point.x>=124. || point.y< -10. || point.y>=108. ||
        !damageKey(damage,80u,float2(98.,108.)) ||
        !all(bytesAt(damage,uint2(240,3))==uint4(80u,124u,118u,255u))) return float4(0.);
    float2 start=float2(damagePair(bytesAt(damage,uint2(80,0))));
    float2 dim=float2(damagePair(bytesAt(damage,uint2(80,1))));
    float2 extra=float2(damagePair(bytesAt(damage,uint2(240,0))));
    if (any(extra>float2(56.,22.)) || any(extra<float2(26.,10.)) || start.y<extra.y ||
        any(start+dim+float2(extra.x,0.)>float2(2560.,2048.))) return float4(0.);
    float2 radius=min(footprint,1.)*dim/float2(98.,108.);
    float2 pad=.5+.37*radius;
    float2 pos=start+clamp(.5+point*(dim-1.)/float2(98.,108.),
                  pad-float2(0.,extra.y),dim+float2(extra.x,0.)-pad);
    return miniature(damage,smp,pos/float2(2560.,2048.),radius/float2(2560.,2048.));
}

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

constant short4 cranePose[]={
short4(-39,-95,126,136),
short4(-39,-95,127,136),
short4(-39,-95,129,136),
short4(-39,-95,130,136),
short4(-39,-95,130,136),
short4(-39,-95,130,136),
short4(-39,-95,128,136),
short4(-39,-95,127,136),
short4(-39,-95,124,136),
short4(-39,-95,123,136),
short4(-39,-95,121,136),
short4(-39,-95,121,136),
short4(-39,-95,121,136),
short4(-39,-95,122,136),
short4(-39,-95,124,136),
short4(0,0,0,0),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,170,169),
short4(-76,-110,169,169),
short4(-76,-110,169,169),
short4(-76,-110,169,169),
short4(-76,-110,169,169),
short4(-76,-110,169,169),
short4(-76,-110,169,169),
short4(-76,-110,169,169),
short4(0,0,0,0),
short4(-16,-67,130,142),
short4(-16,-70,130,145),
short4(-16,-69,130,144),
short4(-16,-69,130,144),
short4(-16,-68,130,143),
short4(-16,-66,130,141),
short4(-16,-69,130,144),
short4(-16,-70,130,145),
short4(-16,-69,130,144),
short4(-16,-70,130,145),
short4(-16,-68,129,143),
short4(-16,-69,129,144),
short4(-16,-70,129,145),
short4(-16,-67,130,142),
short4(-16,-69,130,144),
short4(-16,-70,130,145),
short4(-70,18,138,85),
short4(-70,17,138,86),
short4(-71,17,140,86),
short4(-71,17,140,86),
short4(-72,17,142,86),
short4(-73,16,143,87),
short4(-73,16,144,87),
short4(-74,16,146,87),
short4(-74,16,146,87),
short4(-75,15,148,88),
short4(-76,15,149,88),
short4(-76,15,150,88),
short4(-77,15,152,88),
short4(-77,14,152,89),
short4(-78,14,154,89),
short4(0,0,0,0),
short4(-70,18,138,85),
short4(-70,18,138,85),
short4(-71,17,140,86),
short4(-71,17,140,86),
short4(-72,17,142,86),
short4(-73,17,143,86),
short4(-73,16,144,87),
short4(-74,16,146,87),
short4(-74,16,146,87),
short4(-75,16,148,87),
short4(-76,15,149,88),
short4(-76,15,150,88),
short4(-77,15,152,88),
short4(-77,14,152,89),
short4(-78,14,154,89),
short4(0,0,0,0),
short4(-86,34,172,78),
short4(-87,34,174,78),
short4(-88,33,175,79),
short4(-88,33,176,79),
short4(-89,33,177,79),
short4(-89,33,178,79),
short4(-90,32,180,80),
short4(-91,32,181,80),
short4(-91,32,182,80),
short4(-92,31,183,81),
short4(-92,31,184,81),
short4(-93,30,186,82),
short4(-94,30,187,82),
short4(-94,28,188,84),
short4(-95,27,189,85),
short4(0,0,0,0),
short4(-65,30,129,84),
short4(-65,30,129,84),
short4(-65,30,129,84),
short4(-65,29,129,85),
short4(-65,28,130,86),
short4(-66,28,131,86),
short4(-66,28,132,86),
short4(-67,27,133,87),
short4(-67,27,134,87),
short4(-68,26,135,88),
short4(-68,26,136,88),
short4(-69,26,137,88),
short4(-69,25,138,89),
short4(-70,25,139,89),
short4(-70,24,140,90),
short4(-71,24,141,90),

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

constant uchar2 siloCuts[]={
uchar2(132,16),
uchar2(132,16),
uchar2(132,16),
uchar2(132,16),
uchar2(132,16),
uchar2(132,16),
uchar2(133,17),
uchar2(133,18),
uchar2(133,19),
uchar2(133,20),
uchar2(132,5),
uchar2(132,4),
uchar2(132,3),
uchar2(131,2),
uchar2(130,1),
uchar2(128,0),
uchar2(128,0),
uchar2(130,1),
uchar2(131,2),
uchar2(132,3),
uchar2(132,4),
uchar2(132,5),
uchar2(133,6),
uchar2(133,7),
uchar2(133,8),
uchar2(133,9),
uchar2(132,10),
uchar2(132,11),
uchar2(132,12),
uchar2(145,13),
uchar2(160,14),
uchar2(178,15),

};
// Sine and cosine of the front face. The first six steps turn the
// linked shutters by nine degrees per step. They then open outwards.
constant float2 siloYaw[]={
    float2(-.70710678,.70710678),float2(-.58778525,.80901699),float2(-.4539905,.89100652),
    float2(-.30901699,.95105652),float2(-.15643447,.98768834),float2(0.,1.),
    float2(.15643447,.98768834),float2(.30901699,.95105652),float2(.4539905,.89100652),
    float2(.58778525,.80901699),float2(.70710678,.70710678)
};
inline float siloPlinth(float2 p) {
    // The moving skirts reach down to y=59 near the front. Outside
    // them the exposed octagonal service platform slopes up to each
    // side. Keep the scar and exposed wiring on that fixed surface.
    return smoothstep(58.5,61.,p.y+.5*max(0.,abs(p.x)-21.));
}
inline float3 siloLeaf(float3 metal,float2 p,uint pose,float aa) {
    uint door=pose<16u ? min(pose,10u) : 26u-pose;
    float2 angle=siloYaw[door];
    float spread=saturate((float(door)-5.)*.2);
    // Invert the front skin of siloDoor at depth -19.4. This keeps the
    // narrow chipped edge on the same steel panel as it turns and splits.
    float signX=p.x+.84-19.4*angle.x<0. ? -1. : 1.;
    float sn=door<6u ? angle.x : angle.x*signX;
    float v=signX*(p.x+.84-23.25*spread*signX-19.4*sn)/angle.y;
    float z=(41.-4.7*spread+9.7*angle.y-.5*v*signX*sn-p.y)*1.15470054;
    if (v>1. && v<18. && z>38. && z<78.) {
        float2 t=float2(v,z)-(signX>0. ? float2(10.8,49.) : float2(8.3,70.));
        float heat=saturate(1.-dot(t*float2(.094,.07),t*float2(.094,.07)));
        float d=t.x+.58*t.y+.63*abs(t.y+1.3)-.81*abs(t.y-1.2);
        float line=1.-smoothstep(.12,.28+aa,abs(d));
        float edge=1.-smoothstep(.08,.23+aa,abs(d-.95));
        metal=metal*(1.-heat*(.38+.5*line))+float3(.27,.21,.16)*edge*heat;
    }
    return metal;
}
__attribute__((noinline)) float3 damagedSilo(texture2d<float> structures,texture2d<float> damage,
                texture2d<float> frames,sampler smp,uint4 info,uint2 extent,uint2 bank,
                float2 point,float2 footprint,float3 live,bool overlay) {
    uint step=(info.w>>1)&63u;
    if (step>=32u || (info.w&129u)!=129u || (info.z&7u)!=2u ||
        damage.get_width()!=2560u || damage.get_height()!=2048u ||
        any(bytesAt(damage,uint2(255,1))!=uint4(77u,86u,1u,255u)) ||
        any(bytesAt(structures,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return live;
    uint2 cut=uint2(siloCuts[step]);
    uint2 shape=uint2(147u,cut.x);
    constexpr float2 plate=float2(147.,133.);
    if (any((extent&2047u)!=shape) || any(point>=float2(shape)) || any(point<0.) ||
        any(bank+2u*shape>uint2(4096u,12288u)) || !damageKey(damage,58u,plate)) return live;
    // All dimensions are relative to the common lower edge at +80.
    // The motion tape contains only H. Never project another door or
    // the projectile into territory the native draw did not reach.
    float2 pos=point+float2(0.,133.-float(shape.y));
    if (step<16u) {
        uint4 layout=hitLayout(58u,step);
        if (any(layout.xy!=uint2(147u,133u)) ||
            any(uint4(hitGeometry[layout.z])!=uint4(shape,0u,133u-shape.y))) return live;
        if (overlay) {
            uint k=layout.w+uint(pos.y)*147u+uint(pos.x);
            if (damage.read(uint2(k%2560u,20u+k/2560u)).r>.995) return live;
        }
    } else if (overlay) return live;
    float2 p=pos-float2(74.,53.);
    float2 px=min(footprint,1.);
    float base=siloPlinth(p);
    float3 concrete=live;
    if (base>0.) {
        float4 chip=damageArt(damage,smp,58u,pos/plate,px/plate);
        concrete=mix(live,chip.rgb/max(.005,chip.a),smoothstep(.025,.98,chip.a));
        if (base>=1.) return concrete;
    }
    uint pose=cut.y;
    float4 layer=assemblyTile(structures,smp,325u+30u*pose,5u,pos+float2(0.,59.),footprint);
    // The broken rims have a few exposed original teeth outside the
    // full-strength 3D silhouette. Use only the current live bank there.
    float3 edge=live;
    if (layer.a<.97 && !overlay && frames.get_width()==4096u && frames.get_height()==12288u)
        edge=movingInlay(frames,smp,bank,2u,point,float2(shape),live);
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    float3 colour=assemblyCoat(layer,team,edge);
    float3 worn=colour*float3(1.025,.97,.945);
    // Darken the shutter grate only when it is exposed after launch.
    if (pose>=16u) {
        float2 q=(p-float2(-.7,40.))/float2(26.,13.);
        worn*=mix(float3(.66,.56,.51),float3(1.),smoothstep(.70,1.,dot(q,q)));
    }
    worn=siloLeaf(worn,p,pose,max(.38,max(px.x,px.y)));
    // Project the impact on the inside roller door from the open damage
    // art. Undo the actual translation and yaw of that leaf at every
    // step. The nose, boosters and the iris are always in front of it.
    uint door=pose<16u ? min(pose,10u) : 26u-pose;
    if (door>=7u && p.x>9. && p.x<36. && p.y<19. && p.y> -31.) {
        float2 angle=siloYaw[door];
        float spread=(float(door)-5.)*.2;
        float u=(23.25*spread-.84-p.x)/angle.x;
        float2 open=float2(22.41-.70710678*u,p.y-4.7*(1.-spread)+.5*(angle.y-.70710678)*u);
        float2 q=(open-float2(26.3,-2.8))/float2(7.,15.);
        float mask=(1.-smoothstep(.66,1.,dot(q,q)))*smoothstep(8.8,11.,p.x);
        if (mask>0.) {
            float4 mark=damageArt(damage,smp,58u,(open+float2(74.,53.))/plate,
                                  px*float2(.70710678/angle.x,1.)/plate);
            worn=mix(worn,mark.rgb/max(.005,mark.a),mask*mark.a);
        }
    }
    return mix(mix(colour,saturate(worn),smoothstep(.06,.95,layer.a)),concrete,base);
}

constant uchar oreBrokenHeights[]={169,171,174,173,171,175,179,180,180,179,174,169};
inline uint orePose(uint flags,float2 dim,thread uint &n,thread uint &load,
                    thread float2 &origin,thread float2 &span) {
    if (flags<74u || flags>232u || (flags&1u)) return 0u;
    uint k=(flags-8u)>>1;
    if (k<45u) {
        if (any(dim!=float2(110.,101.))) return 0u;
        n=(k-33u)%3u; load=(k-33u)/3u;
        origin=float2(16.,26.);
        span=float2(127.,128.);
        return 48u;
    }
    if(k<77u) {
        n=(k-45u)%8u; load=(k-45u)/8u;
        if (any(dim!=(load ? float2(45.) : float2(128.,87.)))) return 0u;
        span=float2(156.,123.);
        origin=load ? float2(95.,67.):float2(12.,25.);
        return 105u;
    }
    n=(k-77u)%12u; load=(k-77u)/12u;
    float row=float(oreBrokenHeights[n]);
    float extra=n==6u ? 1. : 0.;
    if (load==2u && dim.x==151.+extra) load=3u;
    if (dim.x!=extra+(load==3u ? 151.:load==2u ? 143.:140.) ||
        dim.y!=row+float(load==3u)) return 0u;
    origin=float2(4.-extra,119.-row);
    span=float2(149.,119.);
    return 77u;
}

__attribute__((noinline)) float3 wornOrePaint(texture2d<float> damage,sampler smp,
        uint flags,float2 xy,float2 size,float2 px,float3 live,float3 team,float3 ref) {
    uint n=0u,load=0u;
    float2 origin=0.,span=0.;
    uint cell=orePose(flags,size,n,load,origin,span);
    if (!cell || any(xy<0.) || any(xy>=size) || damageKey(damage,cell,span)!=1u)
        return live;
    float2 p=xy+origin;
    float aa=clamp(max(px.x,px.y)*.52,.17,.64);
    // Both kinds of rotor have the same socket. The damaged blades
    // have their own asymmetric sweep. Keep that silhouette and preserve
    // the live expression of the bent tips and house-painted bearing.
    if (cell==77u && p.y<19. && p.x<48.) {
        float3 cap=millHead(p+float2(0.,1.),n,ref,live,team,aa);
        return mix(cap,live,.155*smoothstep(9.,34.,-p.y));
    }
    if (any(p<0.) || any(p>=span)) return live;
    float4 ink=damageArt(damage,smp,cell,p/span,px/span);
    if (ink.a<=.06) return live;
    // The same enamel threshold and silver shoulder as plate type 1.
    float3 coat=ink.rgb/ink.a;
    float v=coat.r-min(coat.g,coat.b);
    float enamel=smoothstep(.12,.43,(coat.r-max(coat.g,coat.b))/max(.035,coat.r))*
        smoothstep(.03,.13,v)*smoothstep(.52,.81,(coat.r-coat.g)/max(.01,v));
    if (any(team>0.)) {
        float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
        coat=mix(coat,min(coat.g,coat.b)+dye*v*(1.24-.23*coat.r),enamel);
    }
    coat*=1.02*float3(.963,1.,1.057);
    coat+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(coat));
    float3 hot=float3(1.,.728,.277);
    float3 finish=coat;
    if (cell==48u) {
        // The damaged loop repeats a dithered drawing of the tank,
        // stack rim and chute. Only the stock and the belt move. The
        // original ore travels up the incline by about (-1,-2) per step.
        if (p.x>=68. && p.y>=67.) {
            float2 d=p-float2(73.,70.8);
            float2 uv=float2(dot(d,float2(.838,-.546)),dot(d,float2(.546,.838)));
            float step=float(n)/3.;
            if (abs(uv.x)<3.5 && uv.y>0. && uv.y<47.) {
                float k=smoothstep(0.,3.2,uv.y)*(1.-smoothstep(42.,47.,uv.y));
                // Three phases per ~6.5 px course. Stay inside the two
                // stationary guide rails and use the native silver flecks.
                float3 feed=millOre(coat,float2(uv.x,uv.y*.58),2.34,-step,float(load),ref,aa,false);
                finish=mix(coat,feed,k);
            }
            if (p.y>98.) {
                float2 pile=(p-float2(103.,112.))*float2(.88,1.72);
                float rim=length(pile);
                float glint=millBand(rim,7.2+1.62*float(load),aa);
                float fleck=millBand(fract((pile.x+pile.y)*.14+step)-.5,.102,.075);
                finish+=hot*glint*(.094*fleck+.126*smoothstep(.54,.94,luma(ref)));
                finish*=1.+glint*.079*(float(load)-1.);
            }
        }
    } else if (cell==77u) {
        // The mouth of the worn hopper is two pixels further east.
        float2 d=p-float2(113.72,85.60);
        float2 uv=float2(dot(d,float2(.670,-.742)),dot(d,float2(.742,.670)));
        if (uv.y>=0. && uv.y<31.) {
            float spanWeight=smoothstep(0.,3.,uv.y)*(1.-smoothstep(27.8,31.,uv.y));
            float3 feed=millOre(coat,uv,4.4,float(n)/6.,float(load),ref,aa,false);
            finish=mix(coat,feed,spanWeight);
        }
    } else if (p.x>=95. && p.y>=67.) {
        // Two polished rollers between the brass rails. Preserve their
        // steel when nearly empty. Higher ore levels cover both tracks.
        float2 d=p-float2(108.6,79.5);
        float2 uv=float2(dot(d,float2(.582,-.813)),dot(d,float2(.813,.582)));
        if (uv.y>=0. && uv.y<33.2) {
            float flow=float(n)*.125;
            float k=smoothstep(0.,2.5,uv.y)*(1.-smoothstep(30.,33.2,uv.y));
            float seam=millBand(uv.x,.47,aa);
            float shine=millBand(fract(uv.y/7.62-flow)-.5,.139,.082);
            float rail=millBand(abs(uv.x)-9.36,.66,aa);
            float3 feed=millOre(coat,uv,5.28,flow,float(load),ref,aa,true);
            finish=mix(coat,feed,k*(1.-seam*.54));
            finish+=hot*k*(rail*(.072+.154*shine)+.027*shine*millBand(uv.x,5.1,aa));
        }
    } else {
        // Only L1 carries the amber furnace openings and indicator
        // reflections. Keep the actual frame's light on the metal.
        float pulse=saturate(.17+1.24*luma(ref));
        float window=smoothstep(.045,.23,coat.r-coat.b)*smoothstep(.08,.3,coat.g);
        float glass=smoothstep(.055,.24,coat.b-coat.r)*smoothstep(.16,.42,coat.g);
        float wave=.5+.5*cos(.285*p.x-.084*p.y+float(n)*.785398163);
        float chute=p.y>=86. && p.x<=32. ? 1. : 0.;
        finish+=hot*window*(.057*wave+.147*pulse+chute*.058);
        finish+=float3(.025,.31,.38)*glass*(.18+.37*pulse);
    }
    return saturate(mix(live,mix(finish,coat,enamel),smoothstep(.06,.905,ink.a)));
}

constant float barracksRed[]={
    0.,0.,.976,.987,1.,.659,0.,0.,
    0.,0.,.421,.986,1.,.489,.486,0.
};
inline float3 barracksLight(float3 paint,float3 src,float2 p,float2 size,uint step,bool hit) {
    if (step>=8u || any(size!=(hit ? float2(136.,133.) : float2(120.,147.))) ||
        p.y<(hit ? 50.:59.) || p.x<49. || p.x>107.) return paint;
    float blue=smoothstep(.045,.24,src.b-src.r)*smoothstep(.055,.35,src.b);
    if (p.y<(hit ? 62.:73.)) {
        // Only the actual blue glass lights up. The small far socket
        // remains foreshortened and the metal brow masks its upper rim.
        float2 nearEye=hit ? float2(73.5,58.) : float2(69.,68.9);
        float2 farEye=hit ? float2(90.,53.) : float2(84.8,62.5);
        float2 d=abs(p-nearEye),f=abs(p-farEye);
        if ((d.x>5. || d.y>2.7) && (f.x>2.1 || f.y>2.7)) return paint;
        float red=barracksRed[step+(hit ? 8u:0u)];
        float cool=step==1u || step==6u ? .94 : .46;
        float3 ruby=float3(min(1.,src.b*1.18+.09),.21*src.g+.048*src.r,.092*src.b);
        return mix(paint,mix(paint*cool,ruby,red),blue);
    }
    // The paired signal is part of the blue lamp glass, separate
    // from the player's coloured railings and the white specular core.
    bool throat=all(abs(p-(hit ? float2(64.,86.):float2(65.,107.)))<float2(8.,8.));
    bool pad=all(abs(p-(hit ? float2(100.,85.):float2(97.,101.)))<float2(7.,9.));
    bool foot=!hit && all(abs(p-float2(57.,128.))<float2(8.,7.));
    if (throat || pad || foot) {
        bool active=((step&2u)!=0u)!=pad;
        return paint*(1.+blue*(active ? .16 : -.39));
    }
    return paint;
}

// The source body includes a thin strip of pavement beyond its sill.
// Preserve only these direct original building fragments. No change to
// projected ground, footprint ownership or the separate runway draw.
inline float4 hangarBacking(float4 ink,float2 pos,bool hurt) {
    if (ink.w>=.999 || pos.x<21. || pos.x>=171.) return ink;
    float depth=pos.y+(hurt?3.:0.)+.455*pos.x-105.;
    if (depth<0. || depth>9.75) return ink;
    float stud=abs(fract((pos.x-23.)/12.+.5)-.5)*12.;
    float rail=1.-smoothstep(.18,.69,abs(depth-1.84));
    float light=.119+.027*smoothstep(1.,6.,depth)+.147*rail;
    light*=.64+.36*smoothstep(.065,.51,stud);
    float3 plate=float3(light,light+.006,light+.014)*(hurt?.83:1.);
    return ink+float4(plate,1.)*(1.-ink.a);
}
inline float3 signalLens(float3 paint,float2 d,float2 footprint,float3 white) {
    if (any(abs(d)>6.)) return paint;
    float area=max(.36,.38*(footprint.x+footprint.y));
    float q=dot(d,d);
    float core=1.-smoothstep(1.25-area,1.52+area,sqrt(q));
    float glow=exp2(-.157*q);
    return mix(paint,white,core)+glow*float3(.26,.27,.34);
}
inline float3 approachGlow(float3 paint,float2 q,float2 size,float2 footprint,uint phase,uint bits) {
    bool tech=all(size==float2(210.,104.));
    if (!phase || phase>6u || !bits || bits>(tech?1u:3u) ||
        (!tech && any(size!=float2(209.,109.)))) return paint;
    constexpr float2 front[]={
        float2(.268055,.913001),float2(.408240,.788582),float2(.549808,.654733),
        float2(.691183,.523539),float2(.831678,.389068),float2(.972550,.239564)};
    constexpr float2 rear[]={
        float2(.029254,.653820),float2(.172173,.522918),float2(.314825,.394898),
        float2(.457924,.260207),float2(.600715,.130447),float2(.743786,.012866)};
    if (bits&1u) paint=signalLens(paint,(q-front[phase-1u])*size,footprint,float3(1.,.994,.959));
    if (bits&2u) paint=signalLens(paint,(q-rear[phase-1u])*size,footprint,float3(.81,.83,1.));
    return paint;
}
inline float3 approachMast(float3 paint,float2 pos,float2 footprint,uint lamps,bool damaged) {
    if (lamps>3u || pos.y>14. || pos.x>16.) return paint;
    if (lamps&1u) {
        float2 tip=damaged ? float2(5.45,2.08):float2(4.64,1.64);
        paint=signalLens(paint,(pos-tip)*1.68,footprint,float3(1.));
    }
    if (lamps&2u) {
        float2 tip=damaged ? float2(9.7,6.64):float2(9.75,7.37);
        paint=signalLens(paint,(pos-tip)*1.74,footprint,float3(1.));
    }
    return paint;
}
// The small beacon on the door pillar and the brass catch below it
// glint at different points in the same eight-position radar rotation.
inline float3 apronGlint(float3 paint,float2 p,uint phase,uint lamps) {
    if (!phase || phase>8u || !lamps || lamps>3u || p.x<59. || p.x>75. ||
        p.y<57. || p.y>79.) return paint;
    constexpr float brass[]={.58,.59,.57,.53,.50,.61,.82,.73};
    constexpr float beacon[]={.94,.89,.54,.28,.17,.43,.77,1.};
    if (lamps&1u) {
        float2 d=(p-float2(65.3,62.5))/float2(1.16,.93);
        float v=dot(d,d);
        paint+=beacon[phase-1u]*float3(.77,.216,.057)*(exp2(-v)+.31*exp2(-.24*v));
    }
    if (lamps&2u) {
        float2 d=(p-float2(68.,72.6))/float2(.94,1.38);
        paint+=brass[phase-1u]*float3(.57,.48,.305)*exp2(-dot(d,d));
    }
    return paint;
}

// A palette-zero run in a damaged body can end exactly where the same
// object's HD paint continues onto a visible ground sample. The normal
// body-only witness cannot cross that material boundary. Never infer a
// continuation from position or colour alone.
inline uint seamEnd(texture2d<float> tex,texture2d<float> map,float2 at,float2 dir,
                    float2 lo,float2 hi,uint instance) {
    for (uint step=1u;step<=7u;++step) {
        at+=dir;
        if (any(at<lo) || any(at>hi)) break;
        uint2 key=unpack16(bytesAt(map,uint2(at)));
        if ((key.y&4095u)!=instance) break;
        uint4 tap=bytesAt(tex,uint2(at));
        // A verified monument seam is traversable only as the same
        // unlit body. It cannot count as a lit endpoint.
        if (tap.w==32u || (tap.w==33u && all(tap.xyz==0u))) {
            if (any(tap.xyz!=0u)) return step;
            uint floorID=key.y>>12;
            if (!key.x || !floorID || floorID>9u) break;
        } else {
            // Projected ground stores its exact pre-paint RGB565 value.
            // An occluder, fire, fog, a stale pass or a different material
            // must stop the ray, even if the old token is still present.
            uint raw=((tap.x&248u)<<8)|((tap.y&252u)<<3)|(tap.z>>3);
            if (tap.w>=176u && tap.w<=184u && raw && key.x==raw) return 8u|step;
            break;
        }
    }
    return 0u;
}

__attribute__((noinline)) bool projectedSeam(texture2d<float> tex,texture2d<float> map,
        texture2d<float> structures,texture2d<float> damage,float2 coord,float2 offset,
        float2 lo,float2 hi,uint instance) {
    if (!instance || instance>=2048u || structures.get_width()!=3840u ||
        structures.get_height()!=3840u || any(coord<lo) || any(coord>hi) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0u,0u,0u,32u))) return false;
    uint2 saved=unpack16(bytesAt(map,uint2(coord)));
    if (!saved.x || !(saved.y>>12) || (saved.y>>12)>9u || (saved.y&4095u)!=instance) return false;
    uint2 address=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 info=bytesAt(map,address+uint2(2,0));
    uint cell=info.x;
    if (info.y!=32u || info.w!=1u || cell<16u || cell>=144u) return false;
    // The hydraulic and fan strokes distort their texture coordinates.
    // Only test ordinary stationary body coordinates here.
    if ((info.z>>1) && (cell==56u || cell==126u || cell==129u || cell==131u)) return false;
    float2 size=float2(unpack16(bytesAt(map,address+uint2(1,0)))&2047u);
    if (any(size<1.) || !damageKey(damage,cell,size) ||
        any(bytesAt(structures,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return false;
    uint2 origin=damagePair(bytesAt(damage,uint2(cell,0)));
    uint2 extent=damagePair(bytesAt(damage,uint2(cell,1)));
    uint reserved=all(bytesAt(damage,uint2(255u,1u))==uint4(77u,86u,1u,255u)) ? 85u:4u;
    if (origin.y<reserved || any(extent<3u) || any(origin+extent>uint2(2560u,2048u))) return false;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    float2 point=coord+offset-float2(anchor);
    float2 scale=(float2(extent)-1.)/size;
    constexpr float2 axes[]={float2(1,0),float2(0,1),float2(1,1),float2(1,-1)};
    for (uint i=0u;i<4u;++i) {
        uint first=seamEnd(tex,map,coord,axes[i],lo,hi,instance);
        if (!first) continue;
        uint last=seamEnd(tex,map,coord,-axes[i],lo,hi,instance);
        // Exactly one lit native body endpoint and one matching projection.
        if (!last || !((first^last)&8u)) continue;
        bool solid=true;
        for (int step=-int(last&7u);step<=int(first&7u) && solid;++step) {
            float2 q=point+axes[i]*float(step);
            if (any(q<.5) || any(q>size-.5)) { solid=false; break; }
            uint2 p=uint2(.5+q*scale);
            if (any(p<1u) || any(p+1u>=extent)) { solid=false; break; }
            // Inspect a full 3x3 patch at each native sample including
            // the endpoints. A transparent lip is never an interior seam.
            uint2 start=origin+p-1u;
            for (uint y=0u;y<3u && solid;++y)
                for (uint x=0u;x<3u;++x)
                    if (damage.read(start+uint2(x,y)).a<239.5/255.) { solid=false; break; }
        }
        if (solid) return true;
    }
    return false;
}
// The old silhouette can exceed the new one by a few source pixels.
// This separate check handles partial coverage. A roof and a projection
// of the same building must bound the sample on one straight line. A
// purely native pair was handled earlier. Around a corner require a
// strictly enclosing triangle of three lit pixels of this same roof.
// Never treat effects, uncovered ground or the edge of the map as proof.
__attribute__((noinline)) bool edgeFinish(texture2d<float> tex,texture2d<float> map,
        float2 coord,float2 lo,float2 hi,uint instance) {
    if (!instance || instance>=2048u || any(coord<lo) || any(coord>hi) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0u,0u,0u,32u))) return false;
    uint2 saved=unpack16(bytesAt(map,uint2(coord)));
    if ((saved.y&4095u)!=instance || !saved.x || !(saved.y>>12) || (saved.y>>12)>9u) return false;
    constexpr float2 axes[]={float2(1,0),float2(1,1),float2(0,1),float2(-1,1)};
    uint ends=0u;
    for (uint i=0u;i<4u;++i) {
        uint a=seamEnd(tex,map,coord, axes[i],lo,hi,instance);
        uint b=seamEnd(tex,map,coord,-axes[i],lo,hi,instance);
        if (a && b && ((a^b)&8u)) return true;
        if (a && a<8u) ends|=1u<<i;
        if (b && b<8u) ends|=16u<<i;
    }
    // Three positive angular steps of under four eighth-turns can
    // sum to a full turn only as a rotation of 2,3,3. No open half-plane.
    ends|=ends<<8;
    return (ends & (ends>>2) & (ends>>5) & 255u)!=0u;
}
// A few solid black pixels can survive along a moving flame. Only
// borrow light from a confirmed, visible flame facing a lit portion of
// this very roof. Never fetch hidden art or use fire as proof of a
// projected silhouette. Both paths stop at the first change in coverage.
__attribute__((noinline)) float3 reflectedFlame(texture2d<float> tex,texture2d<float> map,
        float2 coord,float2 offset,float2 lo,float2 hi,uint instance) {
    if (!instance || instance>=2048u || any(coord<lo) || any(coord>hi) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0u,0u,0u,32u))) return float3(0.);
    uint2 saved=unpack16(bytesAt(map,uint2(coord)));
    if ((saved.y&4095u)!=instance || !saved.x || !(saved.y>>12) || (saved.y>>12)>9u) return float3(0.);
    uint2 base=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 roof=bytesAt(map,base+uint2(2u,0u));
    if (roof.x<16u || roof.x>=144u || roof.y!=32u || roof.w!=1u) return float3(0.);
    int2 corner=int2(unpack16(bytesAt(map,base)));
    corner=select(corner,corner-65536,corner>=32768);
    uint2 roofSize=unpack16(bytesAt(map,base+uint2(1u,0u)))&2047u;
    float2 pos=coord+offset-float2(corner);
    if (any(roofSize<uint2(4u,6u)) || roofSize.y>1024u ||
        any(pos<0.) || any(pos>=float2(roofSize))) return float3(0.);
    constexpr int2 axes[]={int2(1,0),int2(0,1),int2(1,1),int2(-1,1)};
    float hottest=0.;
    for (int k=0;k<8;++k) {
        float2 d=float2(axes[k&3])*(k>=4 ? -1. : 1.);
        for (int s=1;s<=4;++s) {
            float2 at=coord+float(s)*d;
            if (any(at<lo) || any(at>hi)) break;
            uint2 key=unpack16(bytesAt(map,uint2(at)));
            uint4 tap=bytesAt(tex,uint2(at));
            if ((tap.w==32u || tap.w==33u) && (key.y&4095u)==instance && !any(tap.xyz!=0u) &&
                all(pos+float(s)*d>=0.) && all(pos+float(s)*d<float2(roofSize)) &&
                key.x && (key.y>>12) && (key.y>>12)<=9u) continue;
            uint id=key.y&4095u;
            if (tap.w!=160u || id<2048u || tap.x<176u || tap.y<54u || tap.z*10u>=tap.x*7u) break;
            uint2 address=uint2(4u*(id%128u),map.get_height()-32u+id/128u);
            uint4 info=bytesAt(map,address+uint2(2u,0u));
            if ((info.x&~3u)!=4u || info.y!=160u || info.z || info.w) break;
            int2 origin=int2(unpack16(bytesAt(map,address)));
            origin=select(origin,origin-65536,origin>=32768);
            float2 point=at+offset-float2(origin);
            uint2 extent=unpack16(bytesAt(map,address+uint2(1u,0u)));
            if (any(point<0.) || any(extent<uint2(4u,6u)) || any(extent>64u) || any(point>=float2(extent))) break;
            for (int j=1;j<=18;++j) {
                float2 other=coord-float(j)*d;
                float2 witness=pos-float(j)*d;
                if (any(other<lo) || any(other>hi) || any(witness<0.) || any(witness>=float2(roofSize))) break;
                uint2 mark=unpack16(bytesAt(map,uint2(other)));
                uint4 body=bytesAt(tex,uint2(other));
                if ((mark.y&4095u)!=instance || (body.w!=32u && !(body.w==33u && all(body.xyz==0u)))) break;
                if (any(body.xyz!=0u)) {
                    float heat=(float(tap.x)+.35*float(tap.y))/344.;
                    hottest=max(hottest,heat/(1.+.15*float(s*s)*dot(d,d)));
                    break;
                }
                if (!mark.x || !(mark.y>>12) || (mark.y>>12)>9u) break;
            }
            break;
        }
    }
    return hottest*float3(.26,.114,.053);
}

__attribute__((noinline)) bool loadingJoint(texture2d<float> tex,texture2d<float> map,
        float2 coord,float2 lo,float2 hi,float2 worldOffset) {
    if (map.get_width()<512u || map.get_height()<=32u || any(coord<lo) || any(coord>hi) ||
        any(coord<0.) || coord.x>=float(map.get_width()) || coord.y+32.>=float(map.get_height()) ||
        any(bytesAt(tex,uint2(coord))!=uint4(0,0,0,48))) return false;
    uint2 key=unpack16(bytesAt(map,uint2(coord)));
    uint instance=key.y&4095u;
    if (!instance || instance>=2048u || !key.x || !(key.y>>12) || (key.y>>12)>9u) return false;
    uint2 address=uint2(4u*(instance%128u),map.get_height()-32u+instance/128u);
    uint4 info=bytesAt(map,address+uint2(2,0));
    if (info.y!=48u || info.z || info.w>1u ||
        (info.x!=18u && info.x!=20u && info.x!=29u && info.x!=48u && info.x!=50u &&
         info.x!=77u && info.x!=79u && info.x!=105u && info.x!=106u)) return false;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    float2 size=float2(unpack16(bytesAt(map,address+uint2(1,0))));
    float2 at=coord+worldOffset-float2(anchor);
    if (any(size<3.) || any(size>210.) || any(at<0.) || any(at>=size)) return false;
    constexpr int2 axes[]={int2(1,0),int2(0,1),int2(1,1),int2(1,-1)};
    for (uint axis=0;axis<4;++axis) {
        bool both=true;
        for (int side=-1;side<=1;side+=2) {
            bool lit=false;
            for (int step=1;step<=4;++step) {
                float2 delta=float2(axes[axis]*(side*step));
                float2 q=coord+delta;
                if (any(q<lo) || any(q>hi) || any(at+delta<0.) || any(at+delta>=size) ||
                    q.x>=float(map.get_width()) || q.y+32.>=float(map.get_height())) break;
                uint2 next=unpack16(bytesAt(map,uint2(q)));
                if ((next.y&4095u)!=instance || !next.x || !(next.y>>12) || (next.y>>12)>9u) break;
                uint4 tap=bytesAt(tex,uint2(q));
                if (tap.w!=48u) break;
                uint rgb=((tap.x&248u)<<8)|((tap.y&252u)<<3)|(tap.z>>3);
                if (any(tap.xyz!=0u)) { lit=rgb!=0u && rgb!=next.x; break; }
            }
            if (!lit) { both=false; break; }
        }
        if (both) return true;
    }
    return false;
}

constant short4 pulseCrops[]={
short4(46,44,0,0),short4(184,172,-34,-3),
short4(46,47,1,0),short4(184,180,-24,0),
short4(46,45,2,0),short4(184,188,-22,-12),
short4(44,46,3,0),short4(176,188,-22,9),
short4(44,44,4,0),short4(184,180,4,-7),
short4(44,44,5,0),short4(184,180,-20,-23),
short4(48,45,6,0),short4(200,188,0,6),
short4(48,47,7,0),short4(200,188,16,-8),
short4(46,46,8,0),short4(184,180,-21,-13),
short4(47,46,9,0),short4(192,180,9,10),
short4(47,43,10,0),short4(200,172,9,-13),
short4(45,45,11,0),short4(184,180,-20,-12),
short4(45,43,12,0),short4(184,172,1,9),
short4(43,42,13,0),short4(184,164,5,-6),
short4(43,46,14,0),short4(184,196,-12,3),
short4(43,44,15,0),short4(176,188,4,4),
short4(42,43,16,0),short4(176,180,-6,8),
short4(44,44,17,0),short4(184,188,1,2),
short4(46,43,18,0),short4(184,180,-3,-8),
short4(45,43,19,0),short4(184,180,-15,4),
short4(452,239,0,0),short4(0,0,0,0),
short4(451,235,1,0),short4(0,0,0,0),
short4(451,238,2,0),short4(0,0,0,0),
short4(449,237,3,0),short4(0,0,0,0),
short4(451,243,4,0),short4(0,0,0,0),
short4(452,242,5,0),short4(0,0,0,0),
short4(453,238,6,0),short4(0,0,0,0),
short4(451,240,7,0),short4(0,0,0,0),
short4(452,236,8,0),short4(0,0,0,0),
short4(450,236,9,0),short4(0,0,0,0),
short4(452,238,10,0),short4(0,0,0,0),
short4(451,235,11,0),short4(0,0,0,0),
short4(451,233,12,0),short4(0,0,0,0),
short4(450,235,13,0),short4(0,0,0,0),
short4(450,235,14,0),short4(0,0,0,0),
short4(452,235,15,0),short4(0,0,0,0),
short4(453,237,16,0),short4(0,0,0,0),
short4(453,237,17,0),short4(0,0,0,0),
short4(451,236,18,0),short4(0,0,0,0),
short4(452,240,19,0),short4(0,0,0,0),
short4(453,241,20,0),short4(0,0,0,0),
short4(452,238,21,0),short4(0,0,0,0),
short4(452,240,22,0),short4(0,0,0,0),
short4(449,241,23,0),short4(0,0,0,0),
short4(55,57,0,0),short4(0,0,0,0),
short4(59,57,1,0),short4(0,0,0,0),
short4(62,60,2,0),short4(0,0,0,0),
short4(64,57,3,0),short4(0,0,0,0),
short4(66,60,4,0),short4(0,0,0,0),
short4(66,55,5,0),short4(0,0,0,0),
short4(63,60,6,0),short4(0,0,0,0),
short4(63,54,7,0),short4(0,0,0,0),
short4(35,26,0,0),short4(0,0,0,0),
short4(35,26,1,0),short4(0,0,0,0),
short4(35,26,2,0),short4(0,0,0,0),
short4(35,26,3,0),short4(0,0,0,0),
short4(35,26,4,0),short4(0,0,0,0),
short4(35,26,5,0),short4(0,0,0,0),
short4(43,22,0,0),short4(0,0,0,0),
short4(63,32,1,0),short4(0,0,0,0),
short4(85,44,2,0),short4(0,0,0,0),
short4(107,54,3,0),short4(0,0,0,0),
short4(127,64,4,0),short4(0,0,0,0),
short4(127,64,5,0),short4(0,0,0,0),
short4(127,64,6,0),short4(0,0,0,0),
short4(127,64,7,0),short4(0,0,0,0),
short4(127,64,8,0),short4(0,0,0,0),

};
__attribute__((noinline)) float3 pulsePaint(uint2 extent,uint4 info,uint2 origin,float2 point,
        float2 footprint,float3 live,float3 native,float3 bank,float alpha,uint old) {
    uint family=extent.y>>11,stage=extent.x>>11;
    if (family==27u || family==28u) {
        if (info.w!=6u || stage>=(family==27u?6u:9u))return live;
        const uint index=2u*((family==27u?52u:58u)+stage);
        const uint zoom=family==27u||stage==0u?4u:stage<3u?3u:2u;
        const uint2 dim=uint2(pulseCrops[index].xy);
        if (any(dim!=(extent&2047u)) || info.z!=zoom*2u || any(origin+dim*zoom>uint2(4096u,12288u)) ||
            any(point<0.) || any(point>=float2(dim)) || all(native==0.))return live;
        // Native 25% translucent flashes. For pixels on the actual prong,
        // the final layer adds this flash back over the moving HD casting.
        if (family==27u) {
            float2 p=(point-.5*float2(dim))/float2(16.5,12.);
            float spark=pow(saturate(luma(bank)),4.);
            float halo=1.-smoothstep(.0,.28,abs(length(p)-.75));
            float core=1.-smoothstep(.0,.58,dot(p,p));
            float3 charge=float3(.025,.105,.08)*(core+.52*halo+.92*spark);
            return live+(1.-live)*charge;
        }
        float2 p=point/float2(dim)-.5;
        float band=1.-smoothstep(.018,.083,abs(length(p)-.455));
        return live+(1.-live)*float3(.071,.055,.18)*(.28+.72*band)*alpha;
    }
    if (family<29u || family>31u || stage>=(family==29u?20u:family==30u?24u:8u) ||
        (info.w&249u) || (family==29u && info.w) ||
        info.z!=(family==29u?8u:family==30u?4u:6u)) return live;
    uint row=2u*(stage+(family==29u?0u:family==30u?20u:44u));
    uint2 shape=uint2(pulseCrops[row].xy);
    if(any(shape!=(extent&2047u)) || any(origin+shape*(info.z>>1)>uint2(4096u,12288u)) ||
       any(point<0.) || any(point>=float2(shape)) || alpha<.012 || all(native==0.)) return live;
    float density=smoothstep(.0,.8,alpha);
    if (family==29u) {
        // Cool-white plasma around a stationary electrode. Subpixel arcs
        // follow the blue-white bands and centre of the source flash.
        float4 aperture=float4(pulseCrops[row+1u])*.125;
        float2 p=point-aperture.xy;
        float r=length(p);
        float2 axis=(p-.55*aperture.zw)/20.;
        float plasma=smoothstep(.64,1.,luma(bank));
        float z=sqrt(saturate(1.-dot(axis,axis)));
        float filament=abs(axis.y+.31*axis.x+.44*z-.15);
        float fil2=abs(axis.x-.69*axis.y+.38*z-.23);
        float core=saturate(1.-dot(axis,axis));
        float light=1.-smoothstep(.26,.95,length(axis));
        float beam=exp2(-44.*filament)+.71*exp2(-37.*fil2);
        float shell=1.-smoothstep(.22,1.74,abs(r-19.4));
        float3 gas=mix(float3(.31,.34,.72),float3(.66,.695,.987),plasma);
        gas+=float3(.27,.225,.13)*core+float3(.172,.212,.07)*light;
        gas+=float3(.41,.44,.23)*saturate(beam+.73*shell);
        // Feather the outside against the pre-draw RGB565 at this exact
        // position, avoiding taps across a roof edge or shroud boundary.
        float3 under=float3(old>>11,(old>>5)&63u,old&31u)/float3(31,63,31);
        float aa=clamp(max(footprint.x,footprint.y),.37,1.2);
        float outer=smoothstep(18.-aa,22.7+aa,r);
        float strength=1.-outer*(.95-.17*plasma);
        return mix(under,saturate(gas),strength*(.68+.32*density));
    }
    // The two red discharges have independent crops and blend factors.
    // Their source bank is pale even for red lightning. Keep the actual
    // field colour and fade, using the bank only for fine arc structure.
    float red=saturate(native.r-max(native.g,native.b));
    float strength=(1.-.125*float(info.w))*(.36+.64*density);
    float impulse=smoothstep(.56,.96,luma(bank));
    float spark=smoothstep(.48,.97,red+.26*impulse);
    float3 glow=float3(.34+.31*impulse,.022+.035*impulse,.009+.020*impulse);
    glow+=float3(.45,.274,.085)*spark;
    float3 arc=live+(1.-saturate(live))*glow;
    return mix(live,arc,strength*(family==30u?.93:.84));
}

constant ushort2 damagedDishSize[]={
    ushort2(53,60),ushort2(58,61),ushort2(59,61),ushort2(56,61),
    ushort2(50,59),ushort2(52,58),ushort2(52,58),ushort2(50,59)
};
inline float3 damagedDishPaint(texture2d<float> sheet,texture2d<float> damage,sampler smp,
        uint flags,float2 pos,float2 size,float2 px,float zoom,float3 live,float3 team,float3 ref) {
    if (flags<116u || flags>130u || (flags&1u) || zoom!=3. ||
        any(pos<0.) || any(pos>=size)) return live;
    uint phase=(flags-116u)>>1;
    if (any(float2(damagedDishSize[phase])!=size) ||
        sheet.get_width()!=3840u || sheet.get_height()!=3840u ||
        any(bytesAt(sheet,uint2(0,1278))!=uint4(161u,37u,2u,255u)) ||
        damageKey(damage,29u,float2(112.,115.))!=1u) return live;
    float4 layer=assemblyTile(sheet,smp,1u+6u*(46u+phase),2u,pos,px);
    float3 steel=assemblyCoat(layer,team,live);
    // The damaged palette is effectively unchanged on the reflector.
    // The lower grille (last 17 native rows) is about two levels darker.
    float base=smoothstep(size.y-19.,size.y-12.,pos.y);
    float shade=base*(1.-smoothstep(.4,.82,luma(ref)))*smoothstep(.044,.97,layer.a);
    return steel*(1.-float3(.025,.029,.026)*shade);
}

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

constant uchar4 researchCrops[]={
uchar4(119,91,65,51),
uchar4(124,85,68,45),
uchar4(121,83,66,43),
uchar4(122,83,67,43),
uchar4(123,89,65,47),
uchar4(124,99,66,47),
uchar4(123,95,66,49),
uchar4(123,93,67,47),
uchar4(122,97,65,49),
uchar4(123,107,67,57),
uchar4(124,109,65,57),
uchar4(124,113,65,57),
uchar4(125,117,65,59),
uchar4(125,123,64,63),
uchar4(130,129,67,65),
uchar4(136,135,70,69),
uchar4(140,139,72,71),
uchar4(146,145,75,73),
uchar4(151,151,78,77),
uchar4(128,127,66,65),
uchar4(136,135,70,69),
uchar4(126,125,65,63),
uchar4(128,127,66,65),
uchar4(132,131,68,67),
uchar4(135,135,70,69),
uchar4(138,137,71,69),
uchar4(142,141,73,71),
uchar4(124,115,62,59),
uchar4(126,121,63,61),
uchar4(127,125,65,63),
uchar4(130,129,67,65),
uchar4(134,133,69,67),
uchar4(138,137,71,69),
uchar4(144,143,74,73),
uchar4(148,147,76,75),
uchar4(152,151,78,77),
uchar4(156,155,80,79),
uchar4(162,161,83,81),
uchar4(166,165,85,83),
uchar4(169,169,87,85),
uchar4(124,123,64,63),
uchar4(128,127,66,65),
uchar4(132,131,68,67),
uchar4(134,133,69,67),
uchar4(138,137,71,69),
uchar4(142,141,73,71),
uchar4(144,143,74,73),
uchar4(148,147,76,75),
uchar4(152,151,78,77),
uchar4(154,153,79,77),
uchar4(158,157,81,79),
uchar4(160,159,82,81),
uchar4(164,163,84,83),
uchar4(167,167,86,85),
uchar4(170,169,87,85),
uchar4(156,155,80,79),
uchar4(161,161,82,81),
uchar4(166,165,85,83),
uchar4(170,169,87,85),
uchar4(140,139,72,71),
uchar4(142,141,73,71),
uchar4(146,145,75,73),
uchar4(148,147,76,75),
uchar4(152,151,78,77),
uchar4(154,153,79,77),
uchar4(158,157,81,79),
uchar4(160,159,82,81),
uchar4(162,161,83,81),
uchar4(156,155,80,79),
uchar4(123,93,61,45),
uchar4(124,99,62,51),
uchar4(124,109,61,55),
uchar4(125,119,62,61),
uchar4(128,127,66,65),
uchar4(138,137,71,69),
uchar4(146,145,75,73),
uchar4(124,107,62,51),
uchar4(124,107,61,57),
uchar4(129,109,67,55),
uchar4(121,115,60,59),
uchar4(123,119,62,61),
uchar4(128,125,65,63),
uchar4(132,131,68,67),
uchar4(138,137,71,69),
uchar4(142,141,73,71),
uchar4(148,147,76,75),
uchar4(152,151,78,77),
uchar4(134,133,69,67),
uchar4(138,137,71,69),
uchar4(140,139,72,71),
uchar4(144,143,74,73),
uchar4(146,145,75,73),
uchar4(150,149,77,75),
uchar4(152,151,78,77),
uchar4(156,155,80,79),
uchar4(158,157,81,79),
uchar4(161,161,83,81),
uchar4(164,163,84,83),
uchar4(157,157,80,79),
uchar4(160,159,82,81),
uchar4(148,147,76,75),
uchar4(134,133,69,67),
uchar4(139,139,71,71),
uchar4(144,143,74,73),
uchar4(148,147,76,75),
uchar4(154,153,79,77),
uchar4(158,157,81,79),
uchar4(162,161,83,81),
uchar4(168,167,86,85),
uchar4(172,171,88,87),
uchar4(176,175,90,89),
uchar4(121,93,60,47),
uchar4(124,97,61,49),
uchar4(122,101,61,51),

};
// The original pulse controls motion. Restrict highlights to its occupied
// scan lines. The native frame is neither scrolled nor resampled here.
__attribute__((noinline)) float3 researchPaint(uint2 extent,uint4 info,uint2 origin,float2 point,
        float2 footprint,float3 live,float3 native,float3 paint,float alpha) {
    uint slot=extent.y>>11;
    if (slot<16u || slot>26u || any(info!=uint4(255,144,4,2))) return live;
    uint key=((slot-16u)<<5)|(extent.x>>11);
    if (key>=342u) return live;
    uint4 crop=uint4(researchCrops[key%114u]);
    if (any(crop.xy!=(extent&2047u)) || any(origin+2u*crop.xy>uint2(4096u,12288u)) ||
        any(point<0.) || any(point>=float2(crop.xy)) || (uint(point.y)&1u) ||
        alpha<=.005 || all(native==0.))return live;
    // Use the measured emitter, not the centre of the moving bounding box.
    // A fine highlight in each line falls away towards the transparent gap.
    float2 p=point-float2(crop.zw)+float2(1.5,1.);
    float rr=dot(p,p);
    float core=1.-smoothstep(160.,1750.,rr);
    float rim=1.-smoothstep(80.,480.,abs(rr-760.));
    float line=1.-smoothstep(.06,.5,abs(fract(point.y)-.5));
    float resolved=1.-smoothstep(.44,1.1,footprint.y);
    float glow=smoothstep(.22,.94,luma(paint));
    float gain=(.021+.060*core+.064*rim)*(.35+.65*glow);
    gain+=resolved*(line-.52)*.115;
    // Modulate all three channels together on the already blended pixel.
    // No new alpha, texture access, hue shift or channel clipping.
    float peak=max(live.r,max(live.g,live.b));
    return live*(1.+.68*gain*alpha*(1.-smoothstep(.78,1.,peak)));
}

// Outlines and lit sprites enter here separately. Share this block so that
// the common landscape path does not carry two copies of the atlas program.
__attribute__((noinline)) float3 spriteColor(texture2d<float> tex,texture2d<float> terrain,texture2d<float> structures,texture2d<float> troops,texture2d<float> blasts,
                          texture2d<float> map,texture2d<float> bank,texture2d<float> frames,texture2d<float> damage,sampler linearSampler,int tag,float2 pix,float2 world,float2 footprint,float3 original,bool groundOnly,bool enclosed=false) {
    if (pix.x>=float(map.get_width()) || pix.y+32.>=float(map.get_height())) return original;
    uint2 entry=unpack16(bytesAt(map,uint2(pix)));
    uint idx=entry.y&4095u;
    if (idx==0 || idx>=4096) return original;
    uint2 address=uint2(4*(idx%128),map.get_height()-32+idx/128);
    uint4 info=bytesAt(map,address+uint2(2,0));
    bool overlay=tag==0;
    if (overlay) tag=int(info.y);
    if (info.y!=uint(tag) || (tag==32 && info.x>=(structures.get_width()==3840u ? 144u : 16u))) return original;
    bool moving=movingHouse(info) && structures.get_width()==3840u;
    if (groundOnly && !moving && (tag!=32 || info.x<16u)) return original;
    int2 anchor=int2(unpack16(bytesAt(map,address)));
    anchor=select(anchor,anchor-65536,anchor>=32768);
    uint2 extent=unpack16(bytesAt(map,address+uint2(1,0)));
    uint seq=tag==96?((extent.x>>11)|((extent.y>>11)<<5)):0u;
    float2 size=float2(extent&2047u);
    float2 q=(world-float2(anchor))/max(size,float2(1.));
    if (any(q<0.) || any(q>1.)) return original;
    const bool worn=moving && wornActor(info);
    float2 actorSize=size;
    float2 actorPoint=world-float2(anchor);
    float3 movement=0.;
    uint hitKey=0u;
    if (info.x==58u && info.y==144u && (info.w&1u)) {
        if (!worn || idx<2048u || groundOnly) return original;
        return damagedSilo(structures,damage,frames,linearSampler,info,extent,
                           unpack16(bytesAt(map,address+uint2(3,0))),actorPoint,footprint,original,overlay);
    }
    if (worn) {
        if (idx<2048u || damage.get_width()!=2560u || damage.get_height()!=2048u ||
            any(bytesAt(damage,uint2(255,1))!=uint4(77u,86u,1u,255u))) return original;
        uint4 cut=hitLayout(info.x,(info.w>>1)&63u);
        if (!cut.x) return original;
        uint4 crop=uint4(hitGeometry[cut.z]);
        if (any(crop.xy!=uint2(size))) return original;
        size=float2(cut.xy);
        hitKey=damageKey(damage,info.x,size);
        if (!hitKey) return original;
        float2 pos=actorPoint+float2(crop.zw);
        if (any(pos<0.) || any(pos>=size)) return original;
        q=pos/size;
        uint addressInTape=cut.w+uint(pos.y)*cut.x+uint(pos.x);
        movement=damage.read(uint2(addressInTape%2560u,20u+addressInTape/2560u)).rgb;
        if ((overlay || groundOnly) &&
            (movement.r>.995 || (movement.b==0. && uint(pos.y)<sweptCrown(info.x)))) return original;
    }
    if (moving && !worn && info.x==58u) {
        // Each pose has an absolute projection into a 147 x 192 canvas.
        // Only pixels already owned by the game can reach this path.
        uint phase=info.z>>1;
        if (info.w!=0x80u || idx<2048u || phase==0u || phase>21u ||
            size.x!=147. || size.y>178. || size.y<129. ||
            any(q>=1.) || groundOnly ||
            any(bytesAt(structures,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return original;
        float2 pos=q*size+float2(0.,192.-size.y);
        float4 layer=assemblyTile(structures,linearSampler,325u+30u*(phase-1u),5u,pos,footprint);
        return assemblyCoat(layer,map.read(address+uint2(3,0)).bgr,original);
    }
    if (moving && !worn && (info.w&14u)) {
        // A change of upper bounds should never displace a foundation.
        float extra=float((info.w>>1)&7u);
        if (extra>=size.y) return original;
        size.y-=extra;
        q.y=(world.y-float(anchor.y)-extra)/size.y;
        if (q.y<0.) groundOnly=true;
    }
    if (moving && !worn && (info.x==93u || info.x==94u)) {
        size.x=info.x==93u ? 52. : 57.;
        q.x=(world.x-float(anchor.x)-float((info.w>>4)&7u))/size.x;
        if (q.x<0. || q.x>1.) groundOnly=true;
    }
    bool assembly=info.x==253u && tag==144 && idx>=2048u;
    bool accent=info.x==252u && tag==144 && idx>=2048u;
    bool aerial=info.x==251u && tag==144 && idx>=2048u;
    bool swivel=info.x==248u && tag==144 && idx>=2048u;
    bool fittedKit=info.x==249u && tag==144 && idx>=2048u;
    bool crane=info.x==250u && tag==144 && idx>=2048u;
    if (swivel || fittedKit || crane || aerial || accent || assembly || (info.x==255u && (tag==144 || tag==160))) {
        uint2 raw=unpack16(bytesAt(map,address+uint2(3,0)));
        bool stepped=info.x==255u && tag==144 && (info.w==90u || info.w==92u || info.w==94u);
        const bool wornOre=accent && (raw.x&0xf000u)==0x1000u;
        float2 low=float2(stepped ? raw&uint2(4095u,16383u) : wornOre ? uint2(raw.x&4095u,raw.y) : raw);
        bool mounted=!aerial && !crane && tag==144 && (info.w&1u);
        mounted=mounted || (tag==160 && info.x==255u && (info.w&1u));
        bool fitting=swivel || (tag==144 && !mounted && info.w>=8u);
        float zoom=float((mounted || fitting) ? info.z&7u : info.z>>1);
        if (aerial && (overlay || !aerialValid(info.w,size,zoom,low))) return original;
        if (crane && (overlay || !craneValid(info.w,size,zoom,low))) return original;
        float2 wh=size*zoom;
        float2 uv=(low+clamp(q*wh,.5,wh-.5))/float2(4096.,12288.);
        float4 ink=frames.sample(linearSampler,uv,level(0));
        if (ink.a<.005) return original;
        // Compare against the painting at the source pixel centre. Where
        // the live palette differs, carry over the high-resolution relief
        // without replacing a team colour, a translucent field or a flash.
        float2 centre=clamp((floor(q*size)+.5)*zoom,.5,wh-.5);
        float4 base=frames.sample(linearSampler,(low+centre)/float2(4096.,12288.),level(0));
        float3 paint=ink.rgb/ink.a;
        float3 ref=base.rgb/max(base.a,.005);
        float match=1.-smoothstep(.07,.32,length(original-ref));
        float3 graded=original+(paint-ref)*clamp((luma(original)+.13)/(luma(ref)+.13),.4,1.15);
        float amount=(mounted || fitting || info.w==0u) ? .95 : 1.-.125*float(info.w);
        float3 movingPart=mix(original,mix(graded,paint,.96*match),amount*ink.a);
        if (info.x==255u && tag==144 && idx>=2048u && (extent.y>>11)==15u && info.z==6u &&
            structures.get_width()==3840u && base.a>.20 && any(original>0.)) {
            // Retain the live alpha gate. The screen is an isometric
            // 20 by 20 plane with its midline 15 rows below the rear edge.
            uint stage=extent.x>>11;
            if (info.w==6u && stage<4u && all(size==float2(20.,29.))) {
                float2 point=q*size;
                float y=point.y-.5*point.x;
                float edge=min(min(y,19.5-y),min(point.x,20.-point.x));
                float border=1.-smoothstep(.31,.89+.34*footprint.y,abs(edge-.35));
                float line=1.-smoothstep(.2,.66+.32*footprint.y,abs(y-15.3));
                float sheen=1.-smoothstep(.5,3.5,abs(point.x-.42*y-5.));
                constexpr float brightness[]={.35,.24,.14,.29};
                float3 light=float3(.15,.71,.89)*(brightness[stage]*(.61+.39*sheen)+.26*border+.24*line);
                float3 glass=original*float3(.44,.60,.75)+float3(.014,.029,.047);
                return mix(movingPart,glass+light,.80*ink.a);
            }
            if (info.w==4u && stage<5u && all(size==float2(101.,34.))) {
                float3 tint=stage==4u ? float3(.24,.94,.68) : float3(.50,.84,1.);
                float intensity=.12+.33*saturate(luma(paint));
                return mix(movingPart,movingPart*.63+tint*intensity,ink.a);
            }
        }
        if (info.x==255u && tag==144 && idx>=2048u && info.w==2u &&
            (extent.y>>11)>=16u && (extent.y>>11)<=26u && structures.get_width()==3840u && base.a>.20)
            return researchPaint(extent,info,raw,q*size,footprint,movingPart,original,paint,ink.a);
        // Pulse markers use even blend flags. On a turning weapon the
        // same extent bits encode player green, so a lime or white first
        // heading must still reach the mounted paint pass.
        if (!mounted && info.x==255u && tag==144 && idx>=2048u && info.w<=6u && (extent.y>>11)>=27u &&
            structures.get_width()==3840u && base.a>.20)
            return pulsePaint(extent,info,raw,q*size,footprint,movingPart,original,paint,ink.a,entry.x);
        if (crane || aerial || assembly || accent) {
            if (base.a<=.5 || structures.get_width()!=3840u || any(low+wh>float2(4096.,12288.)))
                return movingPart;
            float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
            if (crane && info.w>=232u) return depotCrane(movingPart,ref,team,info.w,q*size,footprint);
            if (crane) return craneLayerPaint(structures,damage,linearSampler,
                                     info.w,size,q*size,footprint,movingPart,team);
            if (aerial) {
                // A dark neighbour from the lit side of a folded strut
                // can subtract the whole centre colour in a linear tap.
                // A zero centre still needs the same-actor visibility test.
                movingPart=max(movingPart,.28*saturate(original));
                float3 live=aerialPaint(frames,linearSampler,info.w,q*size,size,footprint,zoom,low,
                                        movingPart,team,ref,ink.a);
                return info.w<54u ? bentReceiver(damage,linearSampler,info.w,q*size,size,
                                               footprint,team,live) : live;
            }
            if (wornOre)
                return wornOrePaint(damage,linearSampler,info.w,q*size,size,footprint,movingPart,team,ref);
            if (accent)
                return processingPaint(structures,linearSampler,info.w,q*size,size,footprint,movingPart,team,ref);
            if (assembly && info.w>=116u && info.w<=130u)
                return damagedDishPaint(structures,damage,linearSampler,info.w,q*size,size,footprint,zoom,movingPart,team,ref);
            return assemblyPaint(structures,linearSampler,info.w,q*size,size,footprint,movingPart,team);
        }
        if (stepped) {
            uint phase=(raw.x>>12)|((raw.y>>14)<<4);
            if (base.a<=.5 || structures.get_width()!=3840u || any(low+wh>float2(4096.,12288.)))
                return movingPart;
            float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
            if (info.w==90u) {
                if (!enclosed && all(original==0.)) return original;
                return glacierPaint(q*size,phase,footprint,movingPart,team,ref,enclosed);
            }
            if (info.w==94u) {
                float3 lit=chamberDisplay(tex,map,idx,pix,q*size,phase,footprint,movingPart,team,ref);
                return chamberCover(structures,linearSampler,q*size,phase,footprint,lit,team,ref);
            }
            // Step 92 preserves the original bank position and ownership.
            // The 61x69 pump has no overlap with the 44-wide hammer.
            if (phase>=26u) {
                if (size.x==61.) return damagedPumpPaint(q*size,phase,size,footprint,movingPart);
                return damagedHammerPaint(q*size,phase,size,footprint,movingPart,team,ref);
            }
            return hammerPaint(q*size,phase,size,footprint,movingPart,team,ref);
        }
        if (swivel || fittedKit) return movingPart;
        if (fitting) return fixedPart(structures,linearSampler,info,extent,q,size,footprint,movingPart);
        if (mounted && idx>=2048u && (info.w&7u)==3u && !overlay && all(low+wh<=float2(4096.,12288.)) &&
            hyperionRim(structures,damage,linearSampler,info,extent,q*size,footprint,ref,
                        min(base.a,ink.a),movingPart)) return movingPart;
        if (mounted && tag==160) {
            if (idx<2048u || any(low+wh>float2(4096.,12288.))) return movingPart;
            return damagedMountPaint(structures,damage,linearSampler,info,extent,q,size,footprint,movingPart,ref,base.a);
        }
        return mounted ? mountPaint(structures,linearSampler,info,extent,q,size,footprint,movingPart,ref,base.a) : movingPart;
    }
    // The depth-tested engine silhouette is authoritative. Only sample
    // layers belonging to this exact picture, including barrel and turret.
    if (info.x==255u && idx>=2048u && (tag==96 || tag==112 || tag==120 || tag==128)) {
        float4 ink=float4(0.);
        uint2 base=uint2((idx%256u)*16u,(idx-2048u)/256u);
        for (uint i=0;i<min(info.z>>1,4u);++i) {
            uint2 a=base+uint2(i*4,0);
            float2 low=float2(unpack16(bytesAt(frames,a)));
            float2 wh=float2(unpack16(bytesAt(frames,a+uint2(1,0))));
            int2 rel=int2(unpack16(bytesAt(frames,a+uint2(2,0))));
            rel=select(rel,rel-65536,rel>=32768);
            float2 dim=float2(unpack16(bytesAt(frames,a+uint2(3,0))));
            float2 coord=(world-float2(anchor+rel))/max(dim,float2(1.));
            if (any(coord<0.) || any(coord>1.)) continue;
            float2 uv=(low+clamp(coord*wh,.5,wh-.5))/float2(4096.,12288.);
            ink=over(frames.sample(linearSampler,uv,level(0)),ink);
        }
        if (ink.a<.005) return original;
        float3 paint=ink.rgb/ink.a;
        float3 team=map.read(address+uint2(3,0)).bgr;
        float accent=smoothstep(.08,.32,paint.r-max(paint.g,paint.b));
        paint=mix(paint,team*(.12+1.08*paint.r)+paint.g*.18,accent);
        paint*=.79+.40*smoothstep(.018,.32,luma(original));
        return mix(original,paint,.94*ink.a);
    }
    float2 local=q;
    if (!worn && (info.z&1u)) q.x=1.-q.x;

    if (tag==48) {
        if (structures.get_width()!=3840u) return original;
        if (info.x==81u) {
            bool damaged=info.w==1u;
            if (info.z || info.w>1u || size.x!=205. || size.y!=(damaged ? 152. : 77.)) return original;
            float2 p=local*size+float2(6.,damaged ? 24. : 99.);
            return aerodomePaving(p,footprint,map.read(address+uint2(3,0)).bgr,original,damaged);
        }
        if (info.x!=31u && info.x!=92u && info.x!=144u) {
            if (info.w>1u || info.z) return original;
            float3 team=map.read(address+uint2(3,0)).bgr;
            // The ordinary path keeps unproven black samples untouched.
            // A verified seam still has to pass the exact frame check.
            if (enclosed && !overlay && idx<2048u && all(original==0.))
                return registeredRamp(info.x,size,local*size,footprint,original,team,info.w==1u,true);
            if (info.w==1u) return damagedLoadingRamp(info.x,size,local*size,footprint,original,team);
            return loadingRamp(info.x,size,local*size,footprint,original,team);
        }
        tag=32;
    }
    uint cell=info.x;
    bool dome=tag==144 && domeFitting(info) && structures.get_width()==3840u;
    float2 cagePoint=q*size;
    if (dome) {
        if (info.w==2u ? !wornDomeSize(info.z>>1,size) :
                (size.x!=125. || size.y<142. || size.y>171.)) return original;
        ushort4 slide=info.w==2u ? wornDomeSlide(info.z>>1) : domePoses[min(18u,(info.z>>1)-1u)];
        float2 pos=q*size-float2(slide.y,0.);
        if (pos.y>=size.y-78.) return original;
        cell=uint(slide.x);
        size=float2(slide.z,size.y-78.+float(slide.w));
        q=pos/size;
        tag=32;
    }
    if (moving) tag=32;
    if (tag==144 || tag==112 || tag==120 || tag==128) return original;
    float2 pixel=min(footprint,1.)/max(size,float2(1.));
    if (tag==160) {
        float4 fx=detail(bank,linearSampler,288+cell,q,pixel);
        // The original animated color remains visible, especially on the
        // translucent fringes of smoke and short-lived electrical arcs.
        float fade=1.-smoothstep(.38,.5,max(abs(q.x-.5),abs(q.y-.5)));
        float power=(cell<8 || (cell>=16 && cell<28)) ? 1.26 : 1.;
        float3 paint=mix(original,fx.rgb*(power/max(fx.a,.004)),fx.a*fade*.87);
        if (cell>=16 && cell<28) {
            float2 d=q-.5;
            float stage=float(cell&3u);
            float r=length(d);
            float pulse=exp2(-28.*r*r);
            float3 aura;
            if (cell<20) {
                float arc=d.x+.08*sin(23.*d.y+stage*9.)+.04*sin(63.*d.y);
                aura=float3(.28,.72,1.)*(.38+1.7*exp2(-950.*arc*arc));
            } else if (cell<24) {
                float ring=r-(.1+.085*stage);
                aura=float3(.82,.29,1.)*(.28+1.26*exp2(-650.*ring*ring));
            } else {
                aura=float3(.17,1.,.83)*(.32+.95*pulse)+float3(1.,.85,.55)*exp2(-820.*d.y*d.y);
            }
            paint+=(1.-saturate(paint))*aura*fade*sqrt(fx.a);
        }
        return paint;
    }
    if (tag==192) {
        float2 uv=(float2(cell%4,cell/4)+.021+.958*q)*.25;
        float4 fx=blasts.sample(linearSampler,uv,level(0));
        float weight=1.-smoothstep(12.,16.,float(cell));
        float edge=1.-smoothstep(.41,.5,length(q-.5));
        return mix(original,fx.rgb*(1.12/max(fx.a,.004)),fx.a*weight*edge*.92);
    }

    // The artists' individual cells have different gutters. These rectangles
    // fit the painted extents, excluding antennas and boots in adjacent rows.
    constexpr float4 buildings[]={
        float4(14,76,299,302),float4(386,3,553,313),float4(644,62,917,304),float4(949,56,1252,312),
        float4(3,357,305,608),float4(320,325,620,616),float4(638,316,932,611),float4(951,321,1251,620),
        float4(29,626,289,932),float4(348,620,589,923),float4(640,681,931,902),float4(949,646,1246,925),
        float4(16,953,298,1247),float4(316,966,625,1238),float4(635,933,931,1247),float4(949,956,1246,1237)};
    constexpr float4 people[]={
        float4(40,1,119,153),float4(197,2,282,154),float4(352,2,441,154),float4(504,2,592,154),
        float4(43,159,114,293),float4(183,158,289,306),float4(323,157,450,295),float4(502,158,601,307),
        float4(35,313,121,462),float4(188,312,290,462),float4(337,313,452,463),float4(497,312,605,462),
        float4(41,469,122,616),float4(195,468,273,613),float4(349,468,408,612),float4(492,466,581,614)};
    uint motion=worn ? 1u+((info.w>>1)&63u):info.z>>1;
    // Single-frame ready/guard cells use the painted portrait. Every other
    // real engine action is articulated on its current, depth-tested pose.
    if (seq!=0u && ((seq&63u)>2u || (seq&512u) || ((seq>>6)&7u)==4u)) {
        float4 tint=map.read(address+uint2(3,0));
        float4 cloth=cell>=16u ? detail(bank,linearSampler,cell-16u,q,pixel) :
            miniature(troops,linearSampler,mix(people[cell].xy,people[cell].zw,q)/620.,pixel*.2);
        float3 dye=cloth.rgb/max(cloth.a,.004);
        if (cell<144 && any(tint.rgb>0.)) {
            float trim=smoothstep(.055,.24,dye.r-max(dye.g,dye.b));
            dye=mix(dye,tint.bgr*dye.r*1.38+.32*min(dye.g,dye.b),trim);
        }
        if (cell>=8 && cell<12 && (info.w>>6)>0) {
            uint weapon=info.w>>6;
            float3 pigment=weapon==1?float3(1.,.41,.08):weapon==2?float3(.53,1.,.14):float3(.76,.79,.84);
            dye=mix(dye,pigment*dye.b,smoothstep(.06,.26,dye.b-dye.r)*smoothstep(.15,.50,dye.b));
        }
        dye*=1.23*(.41+.59*smoothstep(.025,.20,tint.a))*float3(.963,1.,1.057);
        return specialistFrame(local,pixel,seq,float(motion)/128.,cell,original,dye,cloth.a,tint.bgr,overlay);
    }
    uint paintKey=0u;
    uint injury=hitKey;
    if (tag==32 && info.y==32u && info.w==1u && cell>=16u && cell<144u)
        injury=damageKey(damage,cell,size);
    float4 ink;
    if (tag==64) {
        ink=detail(bank,linearSampler,320+cell,q,pixel);
    } else if (tag==80) {
        if (motion>=1u && motion<=4u && info.w<=2u && structures.get_width()==3840u) {
            ink=fortification(structures,linearSampler,motion-1u,cell,info.w,q,size,pixel*size);
            paintKey=1u;
        } else ink=rampart(bank,linearSampler,cell,info.w,q,pixel);
    } else if (tag==96 && cell<144 && motion>=9 && motion<=16 &&
               !(cell>=8 && motion==9)) {
        ink=detail(bank,linearSampler,256+4*(motion-9)+(cell&3u),q,pixel);
    } else {
        if (tag==96 && cell>=16) {
            ink=detail(bank,linearSampler,cell-16,q,pixel);
        } else if (injury) {
            paintKey=injury;
            float2 hitLocal=local;
            if (worn && cell==69u) {
                // The cracked dome sits at (40,19) in the union. Only
                // the mast reaches its first seven rows on lift-off.
                float2 p=local*size;
                float2 d=(p-float2(39.9,18.95))/float2(13.,12.);
                float weight=1.-smoothstep(.94,1.5,dot(d,d));
                float2 glass=float2(37.85,11.95)+d*float2(11.7,11.5);
                hitLocal=mix(hitLocal,glass/size,weight);
            }
            if (cell==56u && motion && motion<=13u && all(size==float2(161.,158.))) {
                // NAINDP_AD 13..25. The opposed rods reverse after a
                // two-stage dwell. Keep the stroke inside each cylinder,
                // clear of the broken wall, fixed pipework and indicator.
                float2 pos=local*size;
                bool left=pos.x<98.;
                float2 d=(pos-(left ? float2(87.,101.) : float2(110.,92.)))/float2(9.,16.);
                if (dot(d,d)<1.) {
                    constexpr float travel[]={-1.,-.875,-.5,0.,.5,.875,1.};
                    float stroke=travel[min(motion-1u,14u-motion)];
                    hitLocal.y+=(left ? 2.2 : -2.2)*stroke*(1.-smoothstep(.11,1.,dot(d,d)))/size.y;
                }
            } else if (cell==126u && motion && motion<=3u) {
                float turn=.206*float(motion-1u);
                hitLocal=hubUV(hitLocal,float2(.461,.292),float2(.049,.036),turn);
                hitLocal=hubUV(hitLocal,float2(.596,.192),float2(.05,.034),-turn);
            } else if (cell==129u && motion && motion<=64u)
                hitLocal=hubUV(hitLocal,float2(.518,.089),float2(.083,.058),.112*float((motion-1u)%5u));
            if (cell==131u && motion && motion<=8u)
                hitLocal=machineryUV(hitLocal,cell,motion-1u);
            if (tag==32 && info.w==1u && injury==1u && furnaceDrive(cell,size,motion))
                hitLocal=furnaceUV(cell,local,size,motion-1u);
            ink=damageArt(damage,linearSampler,cell,hitLocal,pixel);
        } else if (tag==32 && cell>=16u) {
            uint4 rect=bytesAt(structures,uint2(cell,1279u));
            float2 halfExtent=float2(rect.xy);
            paintKey=rect.z;
            if (paintKey && motion) q=machineryUV(q,cell,motion-1u);
            float2 center=structureOrigin(structures,cell);
            float2 r=2.*halfExtent*min(pixel,.28);
            float2 at=center+(2.*q-1.)*max(halfExtent-.5,0.);
            at=clamp(at,center-halfExtent+.5+r*.37,center+halfExtent-.5-r*.37);
            ink=(moving || dome) && (q.y<0. || q.x<0. || q.x>1.) ? float4(0.) :
                miniature(structures,linearSampler,at/3840.,r/3840.);
            if (dome && info.w==2u) ink=wornDomeMetal(ink,cagePoint,info.z>>1);
            if ((cell==87u || cell==101u) && !(info.w&1u) && motion && motion<=27u &&
                all(size==float2(125.,103.)) && local.y*103.<25.) {
                // The stock lower joint is a mixture of unchanged housing
                // and moving metal. Use the same world-space projection
                // on both, never relying on a palette change at the seam.
                uint stage=motion-1u;
                ushort4 slide=domePoses[stage==26u ? 0u : min(stage,18u)];
                float h=float(domeHeight[stage]);
                float2 dim=float2(slide.z,h-78.+float(slide.w));
                float2 pos=local*size+float2(-float(slide.y),h-103.);
                if (pos.x>=0. && pos.x<dim.x) {
                    float4 hinge=inlay(structures,linearSampler,uint(slide.x),pos/dim,footprint/dim);
                    ink=over(hinge,ink);
                }
            }
        } else {
            float4 bounds=tag==32 ? buildings[cell]/float(structures.get_width()) : people[cell]/620.;
            float2 uv=mix(bounds.xy,bounds.zw,q);
            float2 radius=(bounds.zw-bounds.xy)*pixel;
            ink=tag==32 ? miniature(structures,linearSampler,uv,radius) : miniature(troops,linearSampler,uv,radius);
        }
        if (tag==32) {
            if (cell==142u && info.y==32u && paintKey && motion && motion<=18u &&
                size.x==161. && ((!info.w && size.y==156.) || (injury && info.w==1u && size.y==154.))) {
                // The damaged crop loses two rows at the top. Both
                // reflectors turn in live 20-degree steps on the same
                // bearing, 91 native pixels above the bottom edge.
                float2 offset=world-(float2(anchor)+float2(37.,size.y-91.));
                if (abs(offset.x)<33. && offset.y>-52. && offset.y<2.)
                    ink=over(receiver(offset,motion-1u,min(footprint,1.)),ink);
            }
            if ((cell==87u || cell==101u) && paintKey && info.w<=1u && (!info.w || injury) &&
                all(size==float2(125.,103.)))
                ink=domeSocket(structures,linearSampler,ink,local*size,footprint,cell,motion,info.w==1u);
            // The illustrated roof ends before the original foundation.
            // Its last two corners still have native body pixels between
            // the roof and the bib. Use only that body's actual ground
            // samples, never a projected edge or an untouched neighbour.
            if (cell==81u && paintKey && info.w<=1u && !groundOnly && !overlay &&
                size.x==211. && size.y==(info.w ? 141. : 144.) && ink.a<.999) {
                float2 apron=local*size+float2(0.,info.w ? 3. : 0.);
                if ((apron.y>=116. || (apron.x>185. && apron.y>=96.)) && apron.x*.5+apron.y>125.) {
                    float3 tint=map.read(address+uint2(3,0)).bgr;
                    ink.rgb+=(1.-ink.a)*aerodomeField(apron,footprint,tint,info.w==1u);
                    ink.a=1.;
                }
            }
        }
        if (tag==96 && cell<144 && motion>0 && motion<=9) {
            // The first stance follows the eight walk frames. Keep the
            // specialist's torso, weapon and headgear when kneeling too.
            float4 stride=detail(bank,linearSampler,224+4*(motion-1)+(cell&3u),q,pixel);
            ink=mix(ink,stride,smoothstep(.47,.63,q.y));
        }
    }
    // A narrow black remnant of an earlier silhouette can expose only
    // confirmed floor. Never draw a wall, roof or fitting on this path.
    if (groundOnly && ink.a>.001) return original;
    bool stripTower=tag==32 && info.y==32u && cell==131u && info.w<=1u && !groundOnly &&
        all(size==float2(217.,info.w==1u ? 94.:97.)) && (info.w==1u ? injury==1u : paintKey==1u);
    if (stripTower && !overlay) ink=hangarBacking(ink,local*size,info.w==1u);
    float4 tint=map.read(address+uint2(3,0));
    float3 team=worn ? float3(extent.x>>11,extent.y>>11,info.z>>3)/31. : tint.bgr;
    float3 paint=ink.rgb/max(ink.a,.004);
    // A neutral Tech Protector can appear without a valid owner during
    // a transition. Preserve its live colour on the enamel in that case.
    if (worn && cell==138u && !any(team>0.) && paint.r-max(paint.g,paint.b)>.04)
        return original;
    // Derive both masks from the unmodified artwork. A blue uniform is
    // not a coil, and an orange flame is not a patch of house trim.
    float3 sourcePaint=paint;
    if (tag==96 && cell>=8 && cell<12) {
        // The heavy suit is shared. Keep flame, chemical and conventional
        // weapons distinct from the electric coils, independent of team tint.
        float coil=smoothstep(.06,.26,paint.b-paint.r)*smoothstep(.15,.50,paint.b);
        uint weapon=info.w>>6;
        float3 color=weapon==1 ? float3(1.,.41,.08) : weapon==2 ? float3(.53,1.,.14) : float3(.76,.79,.84);
        if (weapon>0) paint=mix(paint,color*paint.b,coil);
    }
    if (paintKey!=0u) {
        // The polished team paint can be cobalt or scarlet. Preserve
        // neutral reflections, the amber coil and gold vehicle cranes.
        if (paintKey<3u && any(team>0.)) {
            float3 v=paintKey==2u ? sourcePaint.bgr : sourcePaint;
            float contrast=v.r-min(v.g,v.b);
            float chroma=(v.r-max(v.g,v.b))/max(.035,v.r);
            float mask=smoothstep(.12,.43,chroma)*smoothstep(.03,.13,contrast);
            if(paintKey==1u) mask*=smoothstep(.52,.81,(v.r-v.g)/max(.01,contrast));
            // The hospital emblems and the Iron Curtain's glowing core
            // are identification marks. Only the surrounding trim remaps.
            if ((cell==136u && q.x>.353 && q.x<.45 && q.y>.57 && q.y<.76) ||
                (cell==137u && ((q.x>.56 && q.x<.86 && q.y>.174 && q.y<.38) ||
                               (q.x>.434 && q.x<.533 && q.y>.5 && q.y<.66))) ||
                (cell==69u && length((q-(worn ? float2(.532,.253) : float2(.506,.152)))/float2(.182,.179))<1.) ||
                (cell==57u && length((q-float2(.49,.217))/float2(.184,.22))<1.))
                mask=0.;
            float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
            float glint=min(v.g,v.b);
            float3 painted=glint+dye*contrast*(1.24-.23*v.r);
            paint=mix(sourcePaint,painted,mask);
        }
    } else if (any(team>0.) && ((tag==96 && cell<144) || (tag==32 && ((cell!=2 && cell<12) || cell>=16)) || (tag==80 && info.w<16))) {
        float mask=smoothstep(.055,.24,sourcePaint.r-max(sourcePaint.g,sourcePaint.b));
        paint=mix(paint,team*(sourcePaint.r*1.38)+.32*min(sourcePaint.g,sourcePaint.b),mask);
    }
    float exposure=tag==96 ? 1.23 : 1.02;
    // A registered damaged animation stores the two bank coordinates
    // in that word. Neither its colour nor its exposure comes from it.
    float ambient=worn ? 1. : .41+.59*smoothstep(.025,.20,tint.a);
    paint*=exposure*ambient*float3(.963,1.,1.057);
    paint+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(paint));
    if (injury && cell==67u && ink.a>.005 && all(size==float2(82.,87.)))
        paint=depotBearing(paint,local*size,footprint);
    if (injury && cell==54u && motion && motion<=11u && ink.a>.005 && all(size==float2(166.,133.))) {
        // NANRCT_AD 11..21. The paired furnace openings flare then cool.
        // Sampled from the two orange palette regions in the live cycle.
        // The red tower indicators are separate depth-tested drawings.
        float2 p=local*size;
        float2 d=(p-(p.x<83. ? float2(30.,111.) : float2(135.,111.)))/float2(28.,11.);
        float band=saturate(1.-dot(d,d));
        if (band>0.) {
            constexpr float heat[]={0.,1.,.954,.813,.708,.591,.434,.246,.186,.019,.006};
            float hot=smoothstep(.16,.45,sourcePaint.r-sourcePaint.b)*smoothstep(.03,.14,sourcePaint.g);
            paint+=float3(1.,.40,.075)*band*(.075+.44*hot)*heat[motion-1u];
        }
    }
    if (injury && cell==17u && motion>0u && motion<=8u && ink.a>.005) {
        float2 ember=(local*size-float2(41.85,37.))/float2(8.4,4.4);
        float heat=(1.-smoothstep(.04,1.,dot(ember,ember)))*smoothstep(.03,.35,paint.r-paint.b);
        paint+=heat*float3(.16,.055,.007)*(.68+.32*cos(.785398*float(motion-1u)));
    }
    if (injury && motion && ink.a>.005 &&
        ((cell==43u && motion<=20u) || (cell==47u && motion<=19u) || (cell==76u && motion<=8u) ||
         (cell==129u && motion<=64u) || (cell==35u && motion<=12u) ||
         (cell==78u && motion<=8u) || (cell==85u && motion<=11u) ||
         ((cell==83u || cell==100u) && motion<=64u) || (cell==143u && motion<=12u))) {
        float3 lit=machineryLight(paint,sourcePaint,local,cell,motion-1u);
        paint=mix(paint,lit,cell==47u ? .61 : .72);
    }
    if (injury && cell==57u && ink.a>.005) {
        // The charge state follows measured heat, including the unpowered
        // housing. Let some surface scarring show through the lit glass.
        float3 bulb=machineryLight(paint,sourcePaint,local,cell,motion ? motion-1u : 0u);
        paint=mix(paint,bulb,motion>16u ? .65:.92);
    }
    if (injury && cell==98u && motion && motion<=16u && ink.a>.005) {
        float2 lens=(local-float2(.525,.095))/float2(.1,.055);
        float glint=saturate(1.-dot(lens,lens));
        paint+=glint*float3(.17,.33,.45)*(.5+.5*cos(.392699*float(motion-1u)));
    }
    if (injury && (cell==128u || cell==99u) && motion && motion<=3u && ink.a>.005) {
        float2 tip=(local-float2(.817,.083))/float2(.065,.052);
        float sweep=saturate(1.-dot(tip,tip))*(.42+.39*cos(float(motion)*2.0943951));
        paint+=float3(.55,.38,.16)*sweep;
    }
    if (tag==32 && info.w==1u && injury==1u && ink.a>.005 && furnaceDrive(cell,size,motion))
        paint=furnaceLight(paint,sourcePaint,cell,local*size,motion-1u);
    if (tag==32 && !injury && paintKey && (motion || cell==57u))
        paint=machineryLight(paint,sourcePaint,q,cell,motion ? motion-1u : 0u);
    if (cell==20u && tag==32 && !groundOnly && motion && info.z==2u*motion && ink.a>.005 &&
        all(extent==uint2(199u,info.w==1u ? 133u:128u)) &&
        ((!info.w && paintKey==1u) || (info.w==1u && injury==1u)))
        paint=factoryFan(paint,local*size,footprint,motion,info.w==1u);
    if (tag==32 && info.y==32u && cell==75u && motion && motion<=8u && ink.a>.005 &&
        ((!info.w && paintKey==1u) || (info.w==1u && injury==1u)))
        paint=barracksLight(paint,sourcePaint,local*size,size,motion-1u,info.w==1u);
    if (tag==32 && cell==81u && paintKey && ink.a>.005 && !info.w && all(size==float2(211.,144.))) {
        paint=aerodomeTower(paint,local*size,footprint,motion,extent.x>>11,extent.y>>11);
        paint=aerodomeBody(paint,local*size,footprint,team);
    } else if (tag==32 && cell==81u && paintKey && ink.a>.005 && info.w==1u && all(size==float2(211.,141.))) {
        float2 origin=local*size+float2(0.,3.);
        if (injury) paint=aerodomeTower(paint,origin,footprint,motion,0u,extent.y>>11);
        paint=aerodomeBody(paint,origin,footprint,team,true);
    }
    if (tag==32 && (cell==106u || cell==107u) && paintKey && !(info.w&1u) && ink.a>.005) {
        // Each moving drawing owns a phase of its own. A partial frame
        // or a cached previous phase cannot advance another attachment.
        uint first=extent.x>>11, second=extent.y>>11;
        if (cell==107u && all(size==float2(212.,164.))) {
            paint=dockFan(paint,local*size,first,footprint);
            paint=dockLights(paint,local*size,second,footprint);
        }
        if (cell==106u && all(size==float2(199.,150.)))
            paint=vaultLights(paint,local*size,first,second,footprint);
    }
    if (injury && tag==32 && ink.a>.005 && info.w==1u && (cell==106u || cell==107u)) {
        uint first=extent.x>>11,second=extent.y>>11;
        if (cell==107u && all(size==float2(213.,168.))) {
            float2 deck=local*size-float2(0.,4.);
            paint=dockFan(paint,deck,first,footprint);
            paint=dockLights(paint,deck,second,footprint);
        }
        if (cell==106u && all(size==float2(200.,151.)))
            paint=vaultLights(paint,local*size-float2(1.),first,second,footprint);
    }
    if (moving && cell==52u && motion<=16u && all(size==float2(157.,152.)) && ink.a>.005)
        paint=airbaseLamps(paint,q*size,(extent.x>>11)&3u,extent.y>>11,footprint);
    if (tag==32 && cell==34u && paintKey &&
        ((!info.w && all(size==float2(100.,84.))) || (injury && info.w==1u && all(size==float2(100.,85.)))) &&
        ink.a>.005 && all(bytesAt(structures,uint2(0u,1278u))==uint4(161u,37u,2u,255u)))
    {
        float2 housing=q*size-float2(0.,info.w==1u ? 1. : 0.);
        paint=chamberJoint(housing-float2(39.,29.),footprint,paint,0u);
        paint=chamberRails(housing-float2(56.,35.),footprint,paint,6u);
    }
    if (tag==32 && cell==54u && paintKey && !(info.w&1u) && all(size==float2(166.,129.)) && ink.a>.005)
        paint=reactorLamps(paint,q*size,(extent.x>>11)|((extent.y>>11)<<5),footprint);
    if (tag==32 && (info.w&1u) && !injury) {
        // Scorched metal and exposed damage from the actual damaged frame.
        if (damagedGroundPose(info,size) && !overlay && paintKey) {
            if (ink.a>.005) paint=damagedGroundPaint(paint,cell,local*size,footprint,original);
        } else paint=mix(paint*.66,original,.45);
    }
    if (stripTower && (extent.y>>11) && ink.a>.005)
        paint=apronGlint(paint,local*size+float2(0.,info.w?3.:0.),motion,extent.y>>11);
    if (stripTower && (extent.x>>11) && ink.a>.005)
        paint=approachMast(paint,local*size,footprint,extent.x>>11,info.w==1u);
    if (info.y==48u && cell==31u && info.w<=1u && !info.z && (extent.x>>11) && ink.a>.005)
        paint=approachGlow(paint,local,size,footprint,extent.x>>11,extent.y>>11);
    uint old=entry.x;
    float3 behind=float3(old>>11,(old>>5)&63u,old&31u)/float3(31.,63.,31.);
    int underneath=int(entry.y>>12);
    if (overlay || (underneath==12 && (old>>12)==12u)) behind=original;
    else if (underneath>0 && underneath<=9 && ink.a<.995)
        behind=outdoor(landscape(terrain,linearSampler,underneath-1,world,behind),world,underneath-1);
    // Keep the deep window recesses distinct from the unlit shroud.
    // A small skylight contribution fades out by the lower midtones.
    // Retain the warmer soot on the Epsilon construction yards. This
    // path only has colour authority inside an accepted metal surface.
    if (tag==32 && (paintKey || injury) && ink.a>.96) {
        bool soot=injury && (cell==99u || cell==128u);
        float3 sky=soot ? float3(.045,.038,.043) : float3(.031,.037,.049);
        paint+=sky*(1.-smoothstep(.005,.102,luma(paint)));
    }

    float3 result=mix(behind,paint,ink.a);
    if (worn && !overlay && !groundOnly && any(movement.rg>0.)) {
        uint2 lower=unpack16(bytesAt(map,address+uint2(3,0)));
        float3 live=movingInlay(frames,linearSampler,lower,info.z&7u,actorPoint,actorSize,original);
        result=wornHinge(frames,linearSampler,lower,info.z&7u,actorPoint,actorSize,live,
                         result,paint,ink.a,movement,cell,local*size);
    }

    if (tag==80 && (info.w&15u) && !overlay) result=mix(result,original,.26);
    if (tag==96 && cell>=144 && motion!=0) {
        // Animal legs, wings, swimming and collapse poses retain their
        // species-specific articulation from this exact simulation step.
        float nativeWeight=motion<=8 ? .84*smoothstep(.52,.84,q.y) : motion==16 ? .85 : .54;
        result=mix(result,original,nativeWeight);
    }
    if (tag==96 && (info.w&4u)) result=mix(result,original,((info.w>>3)&7u)<2u ? .34 : .19);
    return result;
}

// Work in source pixel units. Derivatives keep the line and texture widths
// sensible when dragging the window across displays with different density.
inline float3 trails(float2 pix,float4 source) {
    float age=(source.z+1.)/13.;
    constexpr float2 path[]={float2(-.70,-1.14),float2(.72,-.67),
        float2(-.91,-.35),float2(.41,-1.29),float2(-.14,-.94)};
    float2 point=pix-source.xy;
    float best=64.;
    for (int n=0;n<5;++n) {
        float2 velocity=path[n]*source.w;
        velocity.x*=sin(source.x*.21+source.y*.37)<0.?-1.:1.;
        float2 q=point-age*(velocity+float2(0.,age*52.));
        float2 step=(velocity+float2(0.,age*104.))*.044;
        float2 toTrail=q-step*clamp(dot(q,step)/max(.01,dot(step,step)),-1.,0.);
        best=min(best,dot(toTrail,toTrail));
    }
    float spark=exp2(-best*1.6)+.12*exp2(-best*.12);
    return float3(3.6,1.92,.46)*spark*(1.-age);
}

// An old palette outline can extend a few pixels into an HD cutout.
// Stop at a changed owner, shroud, another object or the viewport edge.
inline bool litSide(texture2d<float> tex,texture2d<float> map,float2 coord,
                    float2 stepDir,float2 lo,float2 hi,uint instance,int kind) {
    for (int i=0;i<5;++i) {
        coord+=stepDir;
        if (any(coord<lo) || any(coord>hi)) return false;
        uint2 at=uint2(coord);
        float4 tap=tex.read(at);
        int type=int(tap.a*255.+.5);
        if (type==33 && all(tap.rgb==0.)) type=32;
        if (type!=kind) return type>=240 && type<=248 && any(tap.rgb>0.);
        uint2 sample=unpack16(bytesAt(map,at));
        if ((sample.y&4095u)!=instance) return false;
        if (any(tap.rgb>0.)) return true;
        if (!sample.x || !(sample.y>>12) || (sample.y>>12)>9u) return false;
    }
    return false;
}
__attribute__((noinline)) bool litCutout(texture2d<float> tex,texture2d<float> map,
                                       float2 coord,float2 lo,float2 hi,uint instance,int kind) {
    constexpr float2 axes[]={float2(1,0),float2(0,1),float2(1,1),float2(1,-1)};
    for (int i=0;i<4;++i)
        if (litSide(tex,map,coord,axes[i],lo,hi,instance,kind) &&
            litSide(tex,map,coord,-axes[i],lo,hi,instance,kind)) return true;
    return false;
}
inline float3 directLight(constant Params &p,float2 pix,float3 color,float exposure,bool shaded) {
    // Only emit from the visible hot fragments of a blast. Two falloffs
    // keep the white core tight while reflecting firelight on the ground.
    // The CPU bins every visible emitter into conservative bounds. Process
    // the intersecting lights in the original order, including the entire
    // particle trajectory and both light falloffs.
    // No emitters means zero contribution from both exponential falloffs.
    if (p.pressure.w==0.) return saturate(color);
    uint2 tile=min(uint2(pix*p.pressure.w),uint2(31,15));
    uint bits=p.tiles[tile.y*32+tile.x];
    if (bits==0u) return saturate(color);
    // Exposure for replacement metal comes from the visible new metal.
    // Using the old palette here imprints its black seams onto firelight.
    if (shaded) {
        float surface=luma(color);
        exposure=smoothstep(.0,.033,surface)*(.40+.60*smoothstep(.018,.255,surface));
    }
    float3 light=0.;
    while (bits!=0u) {
        uint j=ctz(bits);
        bits&=bits-1u;
        float4 emitter=p.lights[j];
        float2 d=(pix-emitter.xy)/emitter.z;
        float d2=dot(d,d);
        if (d2<1.) {
            float falloff=1.-d2;
            float broad=falloff*falloff*emitter.w;
            float core=exp2(-d2*18.)*emitter.w;
            light+=float3(1.,.40,.096)*(.47*broad+.8*core);
            // A few bright fragments in the initial burst. Their streaks
            // follow the current tangent of each short ballistic trajectory.
            float4 source=p.sources[j];
            if (emitter.w>.32 && source.z<12.) {
                light+=trails(pix,source);
            }
        }
    }
    color+=exposure*(1.-saturate(color))*(1.-exp2(-1.6*light));
    return saturate(color);
}

 
inline uint4 spinPlan(uint cell,bool hit,uint stage) {
    switch (2u*cell+uint(hit)) {
case 38u*2u+0u: if(stage<16u) return uint4(0u+stage,61,58,0u+61u*58u*stage);break;
case 38u*2u+1u: if(stage<64u) return uint4(16u+stage,61,58,56608u+61u*58u*stage);break;
case 69u*2u+0u: if(stage<32u) return uint4(80u+stage,74,48,283040u+74u*48u*stage);break;
case 69u*2u+1u: if(stage<64u) return uint4(112u+stage,75,55,396704u+75u*55u*stage);break;
case 93u*2u+0u: if(stage<8u) return uint4(176u+stage,63,71,660704u+63u*71u*stage);break;
case 93u*2u+1u: if(stage<32u) return uint4(184u+stage,71,78,696488u+71u*78u*stage);break;
case 94u*2u+0u: if(stage<24u) return uint4(216u+stage,59,85,873704u+59u*85u*stage);break;
case 94u*2u+1u: if(stage<24u) return uint4(240u+stage,64,87,994064u+64u*87u*stage);break;
case 121u*2u+0u: if(stage<6u) return uint4(264u+stage,44,48,1127696u+44u*48u*stage);break;
case 121u*2u+1u: if(stage<8u) return uint4(270u+stage,44,48,1140368u+44u*48u*stage);break;
case 124u*2u+0u: if(stage<24u) return uint4(278u+stage,92,71,1157264u+92u*71u*stage);break;
case 124u*2u+1u: if(stage<24u) return uint4(302u+stage,92,71,1314032u+92u*71u*stage);break;
case 138u*2u+0u: if(stage<16u) return uint4(326u+stage,90,58,1470800u+90u*58u*stage);break;
case 138u*2u+1u: if(stage<16u) return uint4(342u+stage,90,58,1554320u+90u*58u*stage);break;

        default: break;
    }
    return uint4(0);
}
// One undercoat strip per consecutive band, in the exact packer order.
inline uint spinColumn(uint i) {
    uint column=0u;
if(i<0u+16u)return column; ++column;
if(i<16u+64u)return column; ++column;
if(i<80u+32u)return column; ++column;
if(i<112u+64u)return column; ++column;
if(i<176u+8u)return column; ++column;
if(i<184u+32u)return column; ++column;
if(i<216u+24u)return column; ++column;
if(i<240u+24u)return column; ++column;
if(i<264u+6u)return column; ++column;
if(i<270u+8u)return column; ++column;
if(i<278u+24u)return column; ++column;
if(i<302u+24u)return column; ++column;
if(i<326u+16u)return column; ++column;
if(i<342u+16u)return column; ++column;

    return 0u;
}

__attribute__((noinline)) float3 movingCrown(texture2d<float> sheet,texture2d<float> map,sampler smp,
        float2 pix,float2 world,float3 live,float3 housing,bool overlay) {
    if (sheet.get_width()!=2048u || sheet.get_height()!=2304u ||
        pix.x>=float(map.get_width()) || pix.y+32.>=float(map.get_height()))return housing;
    const uint2 link=unpack16(bytesAt(map,uint2(pix)));
    uint key=link.y&4095u;
    if(key<2048u)return housing;
    uint lamp=0;
    if ((link.y>>12)==10u && (link.x>>12)==10u) {
        // One and only one 25% light, already drawn over its own head.
        // No neighbouring or hidden actor may supply the underpainting.
        const uint2 a=uint2(4u*(key%128u),map.get_height()-32u+key/128u);
        const uint4 flash=bytesAt(map,a+uint2(2,0));
        const uint2 ext=unpack16(bytesAt(map,a+uint2(1,0)));
        lamp=ext.y>>11;
        if(flash.x!=255u || flash.y!=144u || flash.w!=6u ||
           (lamp!=27u && lamp!=28u) || (link.x&4095u)>=key ||
           (ext.x>>11)>=(lamp==27u?6u:9u))return housing;
        key=link.x&4095u;
        if(key<2048u)return housing;
    }
    uint2 a=uint2(4u*(key%128u),map.get_height()-32u+key/128u);
    uint4 info=bytesAt(map,a+uint2(2,0));
    if(!movingHouse(info) || (lamp && info.x!=(lamp==27u?121u:94u)))return housing;
    bool hit=wornActor(info);
    uint n=hit ? (info.w>>1)&63u:(info.z>>1)-1u;
    uint4 d=spinPlan(info.x,hit,n);
    if (!d.y) return housing;
    uint2 extent=unpack16(bytesAt(map,a+uint2(1,0)));
    uint4 crop=bytesAt(sheet,uint2(d.x,1));
    uint4 shape=bytesAt(sheet,uint2(d.x,2));
    if (any((extent&2047u)!=crop.xy) || d.y!=shape.y || d.z!=shape.z ||
        any(bytesAt(sheet,uint2(d.x,0))!=uint4(info.x,n+1u,1u+uint(hit),255u)))return housing;
    int2 origin=int2(unpack16(bytesAt(map,a)));
    origin=select(origin,origin-65536,origin>=32768);
    float2 raw=world-float2(origin);
    float2 q=raw+float2(crop.z,shape.x);
    if (any(raw<0.) || any(raw>=float2(crop.xy)) || q.y>=float(d.z))return housing;
    // The bank stores exactly the same occupancy as the CPU depth mask.
    // A gap is neither a contact nor a route into a neighbouring part.
    uint bit=d.w+uint(q.y)*d.y+uint(q.x);
    uint word=bit/24u;
    uint4 slice=bytesAt(sheet,uint2(word%2048u,6u+word/2048u));
    if (!(slice[(bit/8u)%3u]&(1u<<(bit&7u))))return overlay ? live : housing;
    uint4 tile=bytesAt(sheet,uint2(d.x,3));
    uint2 start=tile.xy+uint2(tile.z&15u,tile.z>>4)*256u;
    float2 region=ceil(1.5*float2(d.yz));
    if (start.x<1u || start.y<140u || any(float2(start)+region>=float2(2048.,2304.))) return housing;
    float2 uv=(float2(start)+clamp(q*1.5,.5,region-.5))/float2(2048.,2304.);
    float4 ink=sheet.sample(smp,uv,level(0));
    float fixed=sheet.read(uint2(spinColumn(d.x)*96u+uint(q.x),40u+uint(q.y))).r;
    float3 steel=ink.rgb/max(.004,ink.a);
    float3 team=hit ? float3(extent.x>>11,extent.y>>11,info.z>>3)/31. :
                      map.read(a+uint2(3,0)).bgr;
    float dye=smoothstep(.065,.27,steel.r-max(steel.g,steel.b));
    float warmth=steel.r-min(steel.g,steel.b);
    dye*=smoothstep(.48,.79,(steel.r-steel.g)/max(.013,warmth));
    // The red optical field and exposed electrode faces are fixed colours.
    if (info.x==69u && q.y<(hit?30.75:23.75))dye=0.;
    if (dye>.01 && !any(team>0.))return live;
    float3 pigment=team/max(.7,max(team.r,max(team.g,team.b)));
    steel=mix(steel,pigment*warmth*(1.28-.21*steel.r)+min(steel.g,steel.b),dye);
    steel=steel*float3(.99,1.,1.046)+.027*smoothstep(.42,.85,luma(steel));
    // Only the little gaps where the casting turns over an exposed
    // shoulder may inherit enamel from the stationary illustration.
    float3 behind=overlay ? housing : mix(live,housing,fixed);
    if (lamp) {
        float3 tint=lamp==27u ? float3(.50,1.,.88) : float3(.68,.57,1.);
        float bright=saturate(.54*luma(housing)+.22);
        steel=mix(steel,tint*bright,.11)+.13*tint*bright;
    }
    return mix(behind,saturate(steel),ink.a);
}

// Purchased equipment is a separate draw in the same pass as the live
// machinery. Only its tagged pixels and the paired roof receive this layer.
// No rectangular precomposite, extra scene pass or simulation clock.
inline float3 equipmentSteel(float3 paint,float3 team,bool blue) {
    float3 v=blue ? paint.bgr : paint;
    float contrast=v.r-min(v.g,v.b);
    float mask=smoothstep(.12,.43,(v.r-max(v.g,v.b))/max(.035,v.r))*smoothstep(.03,.13,contrast);
    if (!blue) mask*=smoothstep(.52,.81,(v.r-v.g)/max(.01,contrast));
    float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
    if (any(team>0.)) paint=mix(paint,min(v.g,v.b)+dye*contrast*(1.24-.23*v.r),mask);
    paint*=1.02*float3(.963,1.,1.057);
    return paint+float3(.04,.038,.015)*smoothstep(.43,.76,luma(paint));
}
inline float3 equipmentRoof(texture2d<float> structures,texture2d<float> damage,sampler smp,
        uint cell,bool hit,float2 point,float2 size,float2 footprint,float3 team,float3 lower) {
    if (any(size<1.) || any(point<0.) || any(point>=size)) return lower;
    float4 finish;
    if (hit) {
        if (!damageKey(damage,cell,size)) return lower;
        finish=damageArt(damage,smp,cell,point/size,footprint/size);
    } else finish=inlay(structures,smp,cell,point/size,footprint/size);
    if (finish.a<=.004) return lower;
    return mix(lower,equipmentSteel(finish.rgb/finish.a,team,cell==17u),finish.a);
}
inline float3 capacitorGlass(float3 coat,float2 p,uint step,float2 px) {
    // A replacement for precisely the heated cup, the live tube in the
    // rear stack and the three coil rings. Both states retain their own
    // pipe bends, team enamel, dents, carbon deposits and split rims.
    bool hit=step>=8u;
    constexpr float current[]={.18,.41,.72,.92,1.,.76,.54,.31};
    float pulse=current[step&7u];
    float2 v=p-(hit ? float2(41.8,37.) : float2(41.6,37.5));
    float2 shape=v/(hit ? float2(10.65,5.7) : float2(10.6,5.9));
    float d=length(shape);
    float aperture=1.-smoothstep(.81,1.05,d);
    if (hit) aperture*=.40+.60*smoothstep(.04,.27,luma(coat));
    float glow=exp2(-3.75*dot(shape-.12,shape-.12));
    float bevel=1.-smoothstep(.015,.145,abs(d-.82));
    float3 glass=float3(.09,.11,.27)+float3(.145,.18,.36)*min(1.,1.45*luma(coat))+
                 float3(.68,.70,.92)*glow*(.74+.31*pulse)+float3(.17,.22,.52)*bevel;
    float s=max(.41,.55*px.x);
    float t=max(.48,.48*px.y);
    float height=smoothstep(5.-t,6.+t,p.y)*(1.-smoothstep(24.8-t,25.2+t,p.y));
    float tube=(1.-smoothstep(.48,1.26+s,abs(p.x-44.4)))*height;
    if (!hit) {
        float rails=min(abs(p.x-26.8),abs(p.x-54.1));
        tube+=.66*(1.-smoothstep(.30,.92+s,rails))*smoothstep(24.,26.,p.y)*(1.-smoothstep(32.,34.,p.y));
    }
    float rings=1.-smoothstep(.40,.74+t,abs(abs(v.y-.039*v.x*v.x-13.4)-2.35));
    rings*=1.-smoothstep(3.,5.,abs(v.x));
    float3 charge=float3(.56,.65,1.)*(.57+.43*pulse);
    coat=mix(coat,glass,aperture);
    coat+=charge*((hit ? .52 : .78)*rings+.83*tube+.19*exp2(-1.25*d*d));
    return saturate(coat);
}
inline float indicator(float2 p,float2 centre,float radius) {
    float2 q=(p-centre)/radius;
    return exp2(-1.92*dot(q,q));
}
__attribute__((noinline)) float3 equipmentPaint(texture2d<float> structures,texture2d<float> damage,
        texture2d<float> sheet,texture2d<float> map,sampler smp,float2 pix,float2 world,
        float2 footprint,uint key,float3 native,float3 live) {
    if (key<2048u || key>=4096u || sheet.get_width()!=1536u || (sheet.get_height()!=1536u && sheet.get_height()!=2560u) ||
        structures.get_width()!=3840u || any(bytesAt(sheet,uint2(0,1264))!=uint4(77,79,9,255))) return live;
    uint2 a=uint2(4u*(key%128u),map.get_height()-32u+key/128u);
    uint4 info=bytesAt(map,a+uint2(2,0));
    if (info.x!=249u || info.y!=144u || info.w<8u || info.w>148u || (info.w&1u))return live;
    uint2 extent=unpack16(bytesAt(map,a+uint2(1,0)));
    float2 dims=float2(extent&2047u);
    float3 team=float3(extent.x>>11,extent.y>>11,info.z>>3)/31.;
    int2 o=int2(unpack16(bytesAt(map,a)));
    o=select(o,o-65536,o>=32768);
    float2 p=world-float2(o);
    if (any(p<0.) || any(p>=dims))return live;
    uint k=(info.w-8u)>>1;
    uint2 link=unpack16(bytesAt(map,uint2(pix)));
    bool same=(link.y>>12)==12u && link.x==(0xc000u|key);
    bool paired=link.y==(0xb000u|key) && (link.x>>12)==11u;
    uint id=link.x&4095u;
    if (!same && (link.y&4095u)!=key) return live;
    float3 lower=same ? live : paired ? native :
        float3(link.x>>11,(link.x>>5)&63u,link.x&31u)/float3(31.,63.,31.);
    if (k<16u) {
        bool hit=k>=8u;
        if (any(dims!=(hit?float2(43,80):float2(44,83)))) return live;
        float2 where=p+float2(hit ? 17. : 20.,0.);
        float2 size=float2(84.,hit ? 90.:92.);
        float3 paint=equipmentRoof(structures,damage,smp,17u,hit,where,size,footprint,team,lower);
        if (hit && any(team>0.)) {
            // A small strip of the upgrade's painted conduit survives
            // beside the fractured coil. Its L-shaped flange is present
            // in the indexed damage cycle, below the live cup.
            float2 at=where-float2(50.3,56.);
            float2 strip=abs(at-float2(1.1,3.9))-float2(1.1,3.9);
            float2 tab=abs(at-float2(2.35,.64))-float2(2.35,.64);
            float bevel=min(max(strip.x,strip.y),max(tab.x,tab.y));
            float mask=1.-smoothstep(-.34,.41,bevel);
            float3 enamel=team/max(.68,max(team.r,max(team.g,team.b)));
            float rim=1.-smoothstep(.12,.52,abs(bevel+.17));
            float value=.45+.29*saturate(.83-at.x*.43)+.26*luma(paint);
            paint=mix(paint,enamel*value+float3(.16,.154,.15)*rim,mask*.93);
        }
        return capacitorGlass(paint,where,k,footprint);
    }
    uint index=k<27u?0u:k<38u?1u:k<40u?k-36u:k<42u?4u:k<49u?5u:k<51u?6u:k<56u?7u:8u;
    uint4 pos=bytesAt(sheet,uint2(2u*index+1u,1264u));
    uint4 wh=bytesAt(sheet,uint2(2u*index+2u,1264u));
    float2 start=float2(pos.x+256u*pos.y,1270.);
    float2 size=float2(wh.yz), artSize=float2(pos.z,wh.x);
    if (pos.w!=255u || wh.w!=255u || any(artSize<1.) || any(size<1.) ||
        any(start+artSize>1535.) || size.x!=dims.x ||
        (index==8u ? (dims.y<53. || dims.y>63. || size.y!=53.) : dims.y!=size.y)) return live;
    if (index==8u) p.y-=dims.y-53.;
    // Preserve the telescoping lip as it rises through the open hatch.
    if (p.y<0.) return live;
    float2 r=min(footprint/size,.28)*artSize;
    float2 pad=.5+.37*r;
    float2 texel=start+clamp(.5+p/size*(artSize-1.),pad,artSize-pad);
    float2 resolution=float2(1536.,sheet.get_height());
    float4 ink=miniature(sheet,smp,texel/resolution,r/resolution);
    if (ink.a<.998 && paired && id && id<2048u) {
        uint2 base=uint2(4u*(id%128u),map.get_height()-32u+id/128u);
        uint4 roof=bytesAt(map,base+uint2(2,0));
        uint host=index<2u?54u:index<4u?29u:index<7u?83u:103u;
        if (roof.x!=host || roof.y!=32u || roof.w>1u) return live;
        int2 b=int2(unpack16(bytesAt(map,base)));
        b=select(b,b-65536,b>=32768);
        float2 dim=float2(unpack16(bytesAt(map,base+uint2(1,0)))&2047u);
        lower=equipmentRoof(structures,damage,smp,host,roof.w==1u,world-float2(b),dim,footprint,team,native);
    }
    if (ink.a<=.004) return lower;
    float3 steel=ink.rgb/ink.a;
    // The first and third vault sprites have no indexed team colours.
    // Their bronze highlights must keep the same patina for every owner.
    float3 paint=equipmentSteel(steel,(index==4u || index==6u) ? float3(0.) : team,false);
    if (index<2u) {
        uint phase=k-(index==0u ? 16u : 27u);
        float lamp=indicator(p,float2(91.,index==0u ? 101. : 78.),1.72);
        if (!index) lamp+=indicator(p,float2(45.,1.2),1.46)+indicator(p,float2(33.,109.),1.60);
        constexpr float flash[]={1.,.89,.76,.57,.31,.10,.05,.05,.05,.05,.05};
        paint+=float3(.96,.23,.095)*lamp*flash[phase];
    } else if (index==4u || index==6u) {
        float blue=smoothstep(.045,.24,steel.b-steel.r);
        paint+=float3(.16,.22,.54)*blue*((k&1u) ? .23 : .09);
    } else if (index==5u) {
        float vial=smoothstep(.04,.19,steel.g-max(steel.r,steel.b));
        float lit=indicator(p,float2(51.,79.-4.7*float(k-42u)),5.4);
        paint+=float3(.16,.94,.56)*(.055*vial+.66*lit);
    } else if (index==7u) {
        float arc=length((p-float2(46.,53.))/float2(21.,32.));
        float shine=1.-smoothstep(.012,.09,abs(arc-1.));
        paint+=float3(.21,.48,.94)*shine*(.21+.13*float(k-51u));
    } else if (index==8u && p.y<15.) {
        float lift=1.-smoothstep(8.,15.,p.y);
        paint=mix(paint,live,lift*smoothstep(0.,2.,dims.y-53.));
    }
    return mix(lower,saturate(paint),ink.a);
}

// Same schedule as the CPU and the offline optical assemblies. Crops
// are absolute texels. Do not derive the heading from time or camera.
constant ushort4 turntableFrames[]={
ushort4(200,1970,54,77),
ushort4(1209,1890,56,78),
ushort4(546,1888,62,80),
ushort4(1463,1885,65,82),
ushort4(1318,1803,70,82),
ushort4(704,1852,70,82),
ushort4(1318,1889,70,78),
ushort4(678,1938,69,77),
ushort4(751,1971,65,74),
ushort4(1447,1971,70,70),
ushort4(880,2120,70,65),
ushort4(590,2164,72,62),
ushort4(270,2190,70,57),
ushort4(97,2253,67,54),
ushort4(1236,2254,62,51),
ushort4(844,2310,56,48),
ushort4(696,2312,54,44),
ushort4(1299,2311,56,48),
ushort4(989,2308,62,51),
ushort4(1306,2253,67,54),
ushort4(544,2230,70,56),
ushort4(666,2164,72,62),
ushort4(164,2051,72,67),
ushort4(258,1972,69,70),
ushort4(76,1971,65,75),
ushort4(1136,1890,69,78),
ushort4(396,1888,72,80),
ushort4(472,1888,70,80),
ushort4(240,1884,70,82),
ushort4(1392,1885,67,82),
ushort4(612,1888,62,80),
ushort4(860,1892,56,78),
ushort4(1183,2310,46,48),
ushort4(2,2312,51,48),
ushort4(1236,2309,59,49),
ushort4(1110,2310,69,48),
ushort4(559,2345,77,44),
ushort4(696,2362,82,41),
ushort4(1197,2362,82,38),
ushort4(1009,2363,82,33),
ushort4(1145,2404,75,30),
ushort4(540,2393,82,33),
ushort4(1359,2362,82,38),
ushort4(1450,2354,82,43),
ushort4(378,2310,77,48),
ushort4(242,2309,69,49),
ushort4(1475,2189,59,51),
ushort4(1474,2299,51,51),
ushort4(763,2254,46,49),
ushort4(1055,2308,51,51),
ushort4(1475,2244,59,51),
ushort4(1377,2310,69,48),
ushort4(763,2310,77,48),
ushort4(146,2362,82,43),
ushort4(1110,2362,83,38),
ushort4(1009,2400,80,33),
ushort4(361,2401,77,31),
ushort4(446,2394,82,33),
ushort4(57,2363,82,38),
ushort4(782,2362,82,41),
ushort4(459,2346,77,44),
ushort4(73,2311,69,48),
ushort4(315,2310,59,49),
ushort4(641,2312,51,48),
ushort4(2,1971,70,75),
ushort4(778,1887,78,80),
ushort4(1136,1803,87,83),
ushort4(1397,1798,93,83),
ushort4(704,1678,96,83),
ushort4(2,1887,95,80),
ushort4(1015,1892,90,77),
ushort4(1269,1971,85,72),
ushort4(2,2050,77,67),
ushort4(1232,2120,85,64),
ushort4(1306,2188,91,61),
ushort4(968,2190,95,56),
ushort4(344,2190,96,56),
ushort4(968,2250,93,54),
ushort4(171,2251,87,54),
ushort4(559,2290,78,51),
ushort4(168,2309,70,49),
ushort4(907,2308,78,51),
ushort4(816,2252,87,54),
ushort4(1065,2250,93,54),
ushort4(444,2190,96,56),
ushort4(171,2190,95,57),
ushort4(2,2189,91,61),
ushort4(1321,2120,85,64),
ushort4(83,2050,77,67),
ushort4(1358,1971,85,72),
ushort4(920,1892,91,77),
ushort4(101,1887,95,80),
ushort4(704,1765,95,83),
ushort4(803,1800,93,83),
ushort4(1227,1803,87,83),
ushort4(314,1888,78,80),
ushort4(868,2401,28,31),
ushort4(1283,2400,31,31),
ushort4(1318,2400,31,31),
ushort4(2,2401,31,31),
ushort4(626,2401,30,31),
ushort4(660,2401,30,31),
ushort4(930,2402,25,31),
ushort4(1093,2404,22,31),
ushort4(1119,2404,22,31),
ushort4(334,2402,23,31),
ushort4(959,2402,25,31),
ushort4(900,2402,26,31),
ushort4(1445,2401,30,31),
ushort4(1479,2401,30,31),
ushort4(232,2401,31,31),
ushort4(267,2401,31,31),
ushort4(302,2402,28,31),
ushort4(1283,2363,31,33),
ushort4(1318,2363,31,33),
ushort4(232,2362,31,35),
ushort4(378,2362,30,35),
ushort4(868,2362,28,35),
ushort4(332,2363,25,35),
ushort4(929,2363,23,35),
ushort4(983,2363,22,35),
ushort4(956,2363,23,35),
ushort4(900,2363,25,35),
ushort4(302,2363,26,35),
ushort4(412,2362,30,35),
ushort4(267,2362,31,35),
ushort4(2,2364,31,33),
ushort4(640,2364,30,33),
ushort4(1408,1544,116,127),
ushort4(928,1544,113,129),
ushort4(693,1544,108,130),
ushort4(120,1544,106,132),
ushort4(573,1544,116,130),
ushort4(805,1544,119,129),
ushort4(1162,1544,119,127),
ushort4(1280,1675,113,124),
ushort4(1397,1675,109,119),
ushort4(918,1677,114,114),
ushort4(450,1678,119,109),
ushort4(2,1680,117,104),
ushort4(244,1680,114,98),
ushort4(1028,1795,104,93),
ushort4(480,1791,108,93),
ushort4(362,1791,114,93),
ushort4(2,1788,116,95),
ushort4(122,1788,114,95),
ushort4(592,1791,108,93),
ushort4(918,1795,106,93),
ushort4(244,1782,114,98),
ushort4(123,1680,117,104),
ushort4(573,1678,119,109),
ushort4(1036,1677,114,114),
ushort4(805,1677,109,119),
ushort4(1162,1675,114,124),
ushort4(1285,1544,119,127),
ushort4(450,1544,119,130),
ushort4(2,1544,114,132),
ushort4(230,1544,106,132),
ushort4(340,1544,106,132),
ushort4(1045,1544,113,129),
ushort4(331,2046,67,69),
ushort4(402,2046,67,69),
ushort4(404,1972,67,70),
ushort4(258,2046,69,69),
ushort4(611,2093,72,67),
ushort4(240,2119,70,67),
ushort4(2,2121,72,64),
ushort4(742,2189,70,61),
ushort4(1401,2189,70,59),
ushort4(816,2189,72,59),
ushort4(618,2230,70,56),
ushort4(262,2251,72,54),
ushort4(1401,2252,69,54),
ushort4(417,2250,67,56),
ushort4(2,2254,67,54),
ushort4(488,2290,67,52),
ushort4(692,2254,67,54),
ushort4(344,2250,69,56),
ushort4(154,2122,70,64),
ushort4(1162,2254,70,52),
ushort4(1067,2190,72,56),
ushort4(1143,2190,72,56),
ushort4(892,2189,72,59),
ushort4(97,2190,70,59),
ushort4(1232,2188,70,62),
ushort4(78,2121,72,64),
ushort4(687,2093,72,67),
ushort4(1441,2118,72,67),
ushort4(1447,2045,70,69),
ushort4(331,1972,69,70),
ushort4(475,1972,67,70),
ushort4(473,2046,65,69),
ushort4(1109,1972,62,70),
ushort4(1175,1972,62,70),
ushort4(1255,2047,59,69),
ushort4(1381,2047,56,69),
ushort4(763,2049,52,67),
ushort4(954,2120,49,65),
ushort4(314,2119,52,67),
ushort4(820,2048,56,69),
ushort4(1318,2047,59,69),
ushort4(920,1973,62,70),
ushort4(986,1973,62,70),
ushort4(820,1974,62,70),
ushort4(370,2119,51,67),
ushort4(425,2119,51,67),
ushort4(763,2120,51,65),
ushort4(480,2119,51,67),
ushort4(535,2119,51,67),
ushort4(1017,2119,51,67),
ushort4(1180,2119,48,67),
ushort4(1127,2119,49,67),
ushort4(1072,2119,51,67),
ushort4(952,2047,61,69),
ushort4(615,2019,61,70),
ushort4(1189,2046,62,69),
ushort4(886,2047,62,69),
ushort4(542,2046,65,69),
ushort4(1052,2046,65,69),
ushort4(1121,2046,64,69),
ushort4(546,1972,65,70),
ushort4(680,2019,61,70),

};
constant uchar4 turntableSizes[]={
uchar4(33,47,4,64),
uchar4(34,48,4,64),
uchar4(38,49,3,64),
uchar4(40,50,3,64),
uchar4(43,50,3,64),
uchar4(43,50,3,64),
uchar4(43,48,4,64),
uchar4(42,47,4,64),
uchar4(40,45,4,64),
uchar4(43,43,4,64),
uchar4(43,40,4,64),
uchar4(44,38,4,64),
uchar4(43,35,4,64),
uchar4(41,33,4,64),
uchar4(38,31,4,64),
uchar4(34,29,4,64),
uchar4(33,27,4,64),
uchar4(34,29,4,64),
uchar4(38,31,4,64),
uchar4(41,33,4,64),
uchar4(43,34,4,64),
uchar4(44,38,4,64),
uchar4(44,41,4,64),
uchar4(42,43,4,64),
uchar4(40,46,4,64),
uchar4(42,48,4,64),
uchar4(44,49,3,64),
uchar4(43,49,3,64),
uchar4(43,50,3,64),
uchar4(41,50,3,64),
uchar4(38,49,3,64),
uchar4(34,48,4,64),
uchar4(28,29,4,62),
uchar4(31,29,4,62),
uchar4(36,30,4,62),
uchar4(42,29,4,62),
uchar4(47,27,4,62),
uchar4(50,25,3,62),
uchar4(50,23,3,62),
uchar4(50,20,3,62),
uchar4(46,18,4,62),
uchar4(50,20,3,62),
uchar4(50,23,3,62),
uchar4(50,26,3,62),
uchar4(47,29,4,62),
uchar4(42,30,4,62),
uchar4(36,31,4,62),
uchar4(31,31,4,62),
uchar4(28,30,4,62),
uchar4(31,31,4,62),
uchar4(36,31,4,62),
uchar4(42,29,4,62),
uchar4(47,29,4,62),
uchar4(50,26,3,62),
uchar4(51,23,3,62),
uchar4(49,20,3,62),
uchar4(47,19,4,62),
uchar4(50,20,3,62),
uchar4(50,23,3,62),
uchar4(50,25,3,62),
uchar4(47,27,4,62),
uchar4(42,29,4,62),
uchar4(36,30,4,62),
uchar4(31,29,4,62),
uchar4(43,46,4,71),
uchar4(48,49,3,71),
uchar4(53,51,3,71),
uchar4(57,51,3,71),
uchar4(59,51,3,71),
uchar4(58,49,3,71),
uchar4(55,47,3,71),
uchar4(52,44,3,71),
uchar4(47,41,4,71),
uchar4(52,39,3,71),
uchar4(56,37,3,71),
uchar4(58,34,3,71),
uchar4(59,34,3,71),
uchar4(57,33,3,71),
uchar4(53,33,3,71),
uchar4(48,31,4,71),
uchar4(43,30,4,71),
uchar4(48,31,4,71),
uchar4(53,33,3,71),
uchar4(57,33,3,71),
uchar4(59,34,3,71),
uchar4(58,35,3,71),
uchar4(56,37,3,71),
uchar4(52,39,3,71),
uchar4(47,41,4,71),
uchar4(52,44,3,71),
uchar4(56,47,3,71),
uchar4(58,49,3,71),
uchar4(58,51,3,71),
uchar4(57,51,3,71),
uchar4(53,51,3,71),
uchar4(48,49,3,71),
uchar4(17,19,4,66),
uchar4(19,19,4,66),
uchar4(19,19,4,66),
uchar4(19,19,4,66),
uchar4(18,19,4,66),
uchar4(18,19,4,66),
uchar4(15,19,4,66),
uchar4(13,19,4,66),
uchar4(13,19,4,66),
uchar4(14,19,4,66),
uchar4(15,19,4,66),
uchar4(16,19,4,66),
uchar4(18,19,4,66),
uchar4(18,19,4,66),
uchar4(19,19,4,66),
uchar4(19,19,4,66),
uchar4(17,19,4,66),
uchar4(19,20,4,66),
uchar4(19,20,4,66),
uchar4(19,21,4,66),
uchar4(18,21,4,66),
uchar4(17,21,4,66),
uchar4(15,21,4,66),
uchar4(14,21,4,66),
uchar4(13,21,4,66),
uchar4(14,21,4,66),
uchar4(15,21,4,66),
uchar4(16,21,4,66),
uchar4(18,21,4,66),
uchar4(19,21,4,66),
uchar4(19,20,4,66),
uchar4(18,20,4,66),
uchar4(71,78,3,97),
uchar4(69,79,3,97),
uchar4(66,80,3,97),
uchar4(65,81,3,97),
uchar4(71,80,3,97),
uchar4(73,79,3,97),
uchar4(73,78,3,97),
uchar4(69,76,3,97),
uchar4(67,73,3,97),
uchar4(70,70,3,97),
uchar4(73,67,3,97),
uchar4(72,64,3,97),
uchar4(70,60,3,97),
uchar4(64,57,3,97),
uchar4(66,57,3,97),
uchar4(70,57,3,97),
uchar4(71,58,3,97),
uchar4(70,58,3,97),
uchar4(66,57,3,97),
uchar4(65,57,3,97),
uchar4(70,60,3,97),
uchar4(72,64,3,97),
uchar4(73,67,3,97),
uchar4(70,70,3,97),
uchar4(67,73,3,97),
uchar4(70,76,3,97),
uchar4(73,78,3,97),
uchar4(73,80,3,97),
uchar4(70,81,3,97),
uchar4(65,81,3,97),
uchar4(65,81,3,97),
uchar4(69,79,3,97),
uchar4(41,42,4,115),
uchar4(41,42,4,115),
uchar4(41,43,4,115),
uchar4(42,42,4,115),
uchar4(44,41,4,115),
uchar4(43,41,4,115),
uchar4(44,39,4,115),
uchar4(43,37,4,115),
uchar4(43,36,4,115),
uchar4(44,36,4,115),
uchar4(43,34,4,115),
uchar4(44,33,4,115),
uchar4(42,33,4,115),
uchar4(41,34,4,115),
uchar4(41,33,4,115),
uchar4(41,32,4,115),
uchar4(41,33,4,115),
uchar4(42,34,4,115),
uchar4(43,39,4,115),
uchar4(43,32,4,115),
uchar4(44,34,4,115),
uchar4(44,34,4,115),
uchar4(44,36,4,115),
uchar4(43,36,4,115),
uchar4(43,38,4,115),
uchar4(44,39,4,115),
uchar4(44,41,4,115),
uchar4(44,41,4,115),
uchar4(43,42,4,115),
uchar4(42,43,4,115),
uchar4(41,43,4,115),
uchar4(40,42,4,115),
uchar4(38,43,4,37),
uchar4(38,43,4,37),
uchar4(36,42,4,37),
uchar4(34,42,4,37),
uchar4(32,41,4,37),
uchar4(30,40,4,37),
uchar4(32,41,4,37),
uchar4(34,42,4,37),
uchar4(36,42,4,37),
uchar4(38,43,4,37),
uchar4(38,43,4,37),
uchar4(38,43,4,37),
uchar4(31,41,4,36),
uchar4(31,41,4,36),
uchar4(31,40,4,36),
uchar4(31,41,4,36),
uchar4(31,41,4,36),
uchar4(31,41,4,36),
uchar4(29,41,4,36),
uchar4(30,41,4,36),
uchar4(31,41,4,36),
uchar4(37,42,4,36),
uchar4(37,43,4,36),
uchar4(38,42,4,36),
uchar4(38,42,4,36),
uchar4(40,42,4,36),
uchar4(40,42,4,36),
uchar4(39,42,4,36),
uchar4(40,43,4,36),
uchar4(37,43,4,36),

};
__attribute__((noinline)) float3 turntablePaint(texture2d<float> sheet,texture2d<float> map,
        sampler smp,float2 pix,float2 world,float2 footprint,uint key,float3 live) {
    if (key<2048u || key>=4096u || sheet.get_width()!=1536u || sheet.get_height()!=2560u ||
        (unpack16(bytesAt(map,uint2(pix))).y&4095u)!=key) return live;
    uint2 addr=uint2(4u*(key%128u),map.get_height()-32u+key/128u);
    uint4 info=bytesAt(map,addr+uint2(2u,0u));
    if (info.y!=144u || info.x!=248u || info.w>=222u) return live;
    uint4 shape=uint4(turntableSizes[info.w]);
    uint2 ext=unpack16(bytesAt(map,addr+uint2(1u,0u)));
    if (any((ext&2047u)!=shape.xy) || (info.z&7u)!=shape.z) return live;
    int2 origin=int2(unpack16(bytesAt(map,addr)));
    origin=select(origin,origin-65536,origin>=32768);
    float2 point=world-float2(origin);
    float2 native=float2(shape.xy);
    if (any(point<0.) || any(point>=native)) return live;
    float4 area=float4(turntableFrames[info.w]);
    float2 radius=min(footprint/native,.28)*area.zw;
    float2 pad=.5+.37*radius;
    float2 uv=area.xy+clamp(point/native*area.zw,pad,area.zw-pad);
    float2 dim=float2(1536.,2560.);
    float4 layer=miniature(sheet,smp,uv/dim,radius/dim);
    if (layer.a<.006) return live;
    // The gap generator has amber rails, not team paint. The other
    // projections carry enamel from the exact house that owns this draw.
    float3 team=shape.w==37u ? float3(0.) : float3(ext.x>>11,ext.y>>11,info.z>>3)/31.;
    float3 surface=equipmentSteel(layer.rgb/layer.a,team,false);
    // Blend into the live shape at the muzzle tips. Keep sight lines,
    // shroud and any higher priority foreground attachment untouched.
    return mix(live,saturate(surface),layer.a);
}

inline float3 materialColor(texture2d<float> tex, constant Params &p,
                           float2 pix,float2 lo,float2 hi,float2 footprint,
                           float4 centre,float4 diagonal,float3 color,texture2d<float> terrain,
                           texture2d<float> structures,texture2d<float> troops,texture2d<float> blasts,
                           texture2d<float> map,texture2d<float> bank,texture2d<float> frames,texture2d<float> damage,
                           texture2d<float> fixedHeads,texture2d<float> spindles,sampler linearSampler) {
    int tag=int(centre.a*255.0+.5);
    float2 coord=floor(pix)+.5;
    float2 v=pix-coord;
    float4 L=tex.read(uint2(max(coord-float2(1,0),lo)));
    float3 l=L.rgb;
    float4 R=tex.read(uint2(min(coord+float2(1,0),hi)));
    float3 r=R.rgb;
    float4 T=tex.read(uint2(max(coord-float2(0,1),lo)));
    float3 t=T.rgb;
    float4 B=tex.read(uint2(min(coord+float2(0,1),hi)));
    float3 b=B.rgb;
    float3 mid=centre.rgb;
    if (p.world.w==2.) {
        if (tag==32) return float3(0,.8,1.);
        if (tag==64) return float3(.1,.5,.12);
        if (tag==80) return float3(.97,.72,.1);
        if (tag==96) return float3(.25,1.,0);
        if (tag==112) return float3(.9,.12,.04);
        if (tag==120) return float3(.36,.76,1.);
        if (tag==128) return float3(.98,1.,.1);
        if (tag==160) return float3(1.,.2,.95);
        if (tag==192) return float3(1.,.3,0);
        if (tag==224 || tag==225) return float3(.15,.09,.34);
        return float3(luma(mid)*.52);
    }
    // Round stair steps only where a diagonal is supported by neighbours
    // on both axes. Preserve single-pixel ridges and fine infantry details.
    float3 h=v.x<0.?l:r, k=v.y<0.?t:b;
    float3 oppositeH=v.x<0.?r:l, oppositeK=v.y<0.?b:t;
    float difference=min(delta(h,mid),delta(k,mid));
    float contrast=min(delta(h,oppositeH),delta(k,oppositeK));
    float join=smoothstep(.025,.135,min(contrast,difference)-1.6*delta(h,k));
    float density=1.-smoothstep(.54,1.13,max(footprint.x,footprint.y));
    float cornerWeight=smoothstep(.32,.73,abs(v.x)+abs(v.y));
    float3 curve=mix(mid,(h+k)*.5,cornerWeight);
    color=mix(color,curve,join*density*.90);

    if (all(mid==0.)) {
        // Scene verified the static projection behind a live puff before
        // unlock. A material-only mark keeps the neighbouring RGB samples
        // intact. Never interpret it as a lit endpoint in another test.
        if (tag==33 && p.world.w==3. && structures.get_width()==3840u &&
            pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint2 saved=unpack16(bytesAt(map,uint2(pix)));
            uint id=saved.y&4095u;
            if (id && id<2048u && saved.x && (saved.y>>12)>0u && (saved.y>>12)<=9u) {
                uint2 a=uint2(4u*(id%128u),map.get_height()-32u+id/128u);
                if (all(bytesAt(map,a+uint2(2,0))==uint4(46,32,0,1)) &&
                    all(unpack16(bytesAt(map,a+uint2(1,0)))==uint2(90,148)) &&
                    damageKey(damage,46u,float2(90,148))==1u) {
                    float3 steel=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,
                        linearSampler,32,pix,pix+p.world.xy,footprint,float3(0.),false);
                    return directLight(p,pix,steel,0.,true);
                }
            }
            return float3(0.);
        }
        // A roof or uniform can have opaque black outlines in its original
        // palette. Only replace one when this exact draw survives the final
        // visibility test and is surrounded by illuminated object pixels.
        // A moving building can have the same opaque black seams. Require
        // a live housing, never a generic animation or fog record.
        bool moving=false, chamber=false, accessory=false, glacier=false, pennant=false, cage=false;
        if (p.world.w==3. && (tag==144 || tag==160) && structures.get_width()==3840u &&
            pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint instance=unpack16(bytesAt(map,uint2(pix))).y&4095u;
            if (instance) {
                uint4 part=bytesAt(map,uint2(4*(instance%128)+2,map.get_height()-32+instance/128));
                if (part.y!=uint(tag)) return float3(0.);
                if (tag==144 && instance>=2048u && (part.x==250u || part.x==251u ||
                    (part.x==255u && part.w>=250u && !(part.w&1u))) &&
                    craneSeam(tex,map,frames,linearSampler,coord,lo,hi,instance,part,p.world.xy)) {
                    float3 m=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,
                        linearSampler,tag,pix,pix+p.world.xy,footprint,float3(.067,.076,.096),false,true);
                    return directLight(p,pix,m,0.,true);
                }
                // A registered cage replaces a full sprite. The other
                // fittings are partial and retain their live frame map.
                chamber=part.x==255u && part.y==144u && part.w==94u;
                glacier=instance>=2048u && part.x==255u && part.y==144u && part.w==90u;
                accessory=instance>=2048u && part.y==144u && part.x==252u &&
                    part.w>=8u && part.w<=244u && !(part.w&1u);
                bool turret=instance>=2048u && part.x==255u && (part.w&1u) &&
                    (part.z&7u)>=2u && (part.z&7u)<=4u && (tag==144 || tag==160);
                if (instance>=2048u && tag==144 && part.x==255u && part.w==92u) {
                    // The scored ram has wider palette-black marks than
                    // the intact stroke. Only bridge an enclosed run of
                    // this same visible actor, using the checks below.
                    uint2 pos=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint2 raw=unpack16(bytesAt(map,pos+uint2(3,0)));
                    uint phase=(raw.x>>12)|((raw.y>>14)<<4);
                    uint2 size=unpack16(bytesAt(map,pos+uint2(1,0)))&2047u;
                    accessory=hitHammerPose(phase,float2(size));
                }
                if (instance>=2048u && tag==144 && part.x==255u && part.w==248u) {
                    uint2 size=unpack16(bytesAt(map,uint2(4*(instance%128)+1,map.get_height()-32+instance/128)))&2047u;
                    pennant=all(size>=uint2(14,25)) && all(size<=uint2(16,28)) && (part.z>>3)<16u;
                    accessory=true;
                }
                cage=instance>=2048u && part.y==144u && domeFitting(part);
                accessory=accessory || turret || cage;
                moving=turret || movingHouse(part) || domeFitting(part) ||
                    ((part.x==255u || part.x==253u || part.x==252u) && part.y==144u && (part.w>6u || (part.w&1u)));
            }
        }
        if (p.world.w==3. && (moving || tag==32 || tag==48 || tag==64 || tag==80 || tag==112 || tag==120 || tag==128 || tag==96)) {
            int neighbours=int(any(l>0.))+int(any(r>0.))+int(any(t>0.))+int(any(b>0.));
            bool interior=false,groundOnly=false,graphite=false,registeredRoof=false;
            if (tag==48 && structures.get_width()==3840u &&
                loadingJoint(tex,map,coord,lo,hi,p.world.xy))
                interior=graphite=true;
            if (!interior && (neighbours<2 || glacier) && (tag==32 || tag==48 || moving) &&
                pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
                // Some palette-black seams are wider than one source
                // pixel. Require a recorded visible floor and lit building
                // pixels around this interior before replacing the seam.
                uint2 saved=unpack16(bytesAt(map,uint2(pix)));
                uint floorID=saved.y>>12;
                uint instance=saved.y&4095u;
                // Vents, the moving shutter and the rail housing can
                // contain solid palette black without a saved floor.
                // Cross them only when the same visible drawing continues
                // all the way through to lit pixels on both sides.
                if (tag==32 && instance && instance<2048u && structures.get_width()==3840u) {
                    uint2 a=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint4 m=bytesAt(map,a+uint2(2,0));
                    uint2 bounds=unpack16(bytesAt(map,a+uint2(1,0)))&2047u;
                    // Damage, especially inside a broken furnace, can be
                    // several solid black pixels across. Accept only a
                    // registered visible draw, with illuminated ground
                    // underneath and the same instance on both sides.
                    registeredRoof=m.y==32u && m.x>=16u && m.x<144u && saved.x &&
                        floorID>0u && floorID<=9u && m.w<=1u &&
                        (m.w==0u || damageKey(damage,m.x,float2(bounds))!=0u);
                    accessory=m.y==32u && !(m.w&1u) && (
                        (m.x==105u && all(bounds==uint2(156u,124u))) ||
                        (m.x==77u && all(bounds==uint2(149u,121u))) ||
                        (m.x==125u && all(bounds==uint2(138u,78u))));
                }
                if (tag==48 && instance && instance<2048u && saved.x && floorID && floorID<=9u &&
                    structures.get_width()==3840u) {
                    uint2 a=uint2(4*(instance%128),map.get_height()-32+instance/128);
                    uint4 m=bytesAt(map,a+uint2(2,0));
                    uint2 dim=unpack16(bytesAt(map,a+uint2(1,0)))&2047u;
                    accessory=m.x==81u && m.y==48u && !m.z && m.w<=1u &&
                              dim.x==205u && dim.y==(m.w ? 152u : 77u);
                    // As with the Aerodome, only registered lit seams of the
                    // matching damaged ramp can receive pavement shading.
                    if (m.y==48u && !m.z && m.w==1u && (m.x==18u || m.x==20u || m.x==29u ||
                        m.x==48u || m.x==50u || m.x==77u || m.x==79u || m.x==105u || m.x==106u))
                        accessory=true;
                }
                if ((chamber || accessory || glacier || registeredRoof) && instance) {
                    // Small curved seams in the castings run diagonally.
                    // Follow that slope only when each intervening pixel
                    // belongs to this same visible surface on both sides.
                    const int axes=accessory || registeredRoof ? 4:2;
                    const int depth=registeredRoof ? 18 : cage ? 4 : accessory ? 9:6;
                    for (int axis=0;axis<axes && !interior;++axis) {
                        int sides=0;
                        for (int side=-1;side<=1;side+=2) {
                            int2 d=axis==0 ? int2(side,0) : axis==1 ? int2(0,side) :
                                   axis==2 ? int2(side,side) : int2(-side,side);
                            for(int step=1;step<=depth;++step) {
                                int2 tap=int2(coord)+d*step;
                                if (any(float2(tap)<lo) || any(float2(tap)>hi)) break;
                                float4 ink=tex.read(uint2(tap));
                                bool coat=tag==32 && int(ink.a*255.+.5)==33 && all(ink.rgb==0.);
                                if ((!coat && ink.a!=centre.a) ||
                                    (unpack16(bytesAt(map,uint2(tap))).y&4095u)!=instance) break;
                                if (any(ink.rgb>0.)) {++sides; break;}
                            }
                        }
                        // The torn pennant tapers to a black triangular end.
                        // The free edge has light on only one side. Demand
                        // visible terrain below and uninterrupted cloth all
                        // the way to the light on that same small animation.
                        interior=sides==2 || (pennant && sides==1 && saved.x && floorID>0u && floorID<=9u);
                        graphite=interior && glacier;
                    }
                }
                if (!interior && accessory && tag==144)
                    interior=mercuryContact(tex,map,coord,p.world.xy,lo,hi,instance);
                if (tag!=48 && !interior && instance && saved.x && floorID>0 && floorID<=9) {
                    constexpr float2 ring[]={float2(-3,0),float2(3,0),float2(0,-3),float2(0,3),
                                             float2(-3,-3),float2(3,3),float2(-3,3),float2(3,-3)};
                    // The small actuator passes through a perforated
                    // animation. Inside its measured steel hub the normal
                    // body can be bracketed by lamps of that same fitting.
                    if (tag==32 && instance<2048u && structures.get_width()==3840u) {
                        uint2 body=uint2(4*(instance%128),map.get_height()-32+instance/128);
                        uint4 base=bytesAt(map,body+uint2(2,0));
                        if (base.x==34u && base.y==32u && !(base.w&1u) &&
                            all((unpack16(bytesAt(map,body+uint2(1,0)))&2047u)==uint2(100u,84u))) {
                            int2 root=int2(unpack16(bytesAt(map,body)));
                            root=select(root,root-65536,root>=32768);
                            float2 q=coord+p.world.xy-float2(root)-float2(50.24,66.62);
                            if (dot(q,q)<54. && all(bytesAt(structures,uint2(0u,1278u))==uint4(161u,37u,2u,255u))) {
                                uint sides=0u;
                                for (int j=0;j<8;++j) {
                                    float2 pt=coord+ring[j];
                                    if (any(pt<lo) || any(pt>hi)) continue;
                                    uint2 tap=uint2(pt);
                                    float4 sample=tex.read(tap);
                                    if (!any(sample.rgb>0.)) continue;
                                    uint id=unpack16(bytesAt(map,tap)).y&4095u;
                                    if (id==instance && sample.a==centre.a) sides|=1u<<j;
                                    else if (id>=2048u && uint(round(sample.a*255.))==144u) {
                                        uint2 loc=uint2(4*(id%128),map.get_height()-32+id/128);
                                        uint4 part=bytesAt(map,loc+uint2(2,0));
                                        if (part.x==255u && part.y==144u && part.w==94u &&
                                            all((unpack16(bytesAt(map,loc+uint2(1,0)))&2047u)==uint2(69u,46u)) &&
                                            all(unpack16(bytesAt(map,loc))==(uint2(root+int2(39,29))&65535u)))
                                            sides|=1u<<j;
                                    }
                                }
                                interior=(sides&(sides>>1)&85u)!=0u;
                            }
                        }
                    }
                    float4 around=float4(L.a,R.a,T.a,B.a);
                    if (tag==32) around=select(around,float4(centre.a),uint4(around*255.+.5)==33u);
                    if (!interior && all(around==centre.a)) {
                        int lit=0;
                        for (int i=0;i<8;i++) {
                            uint2 sampleAt=uint2(clamp(coord+ring[i],lo,hi));
                            float4 tap=tex.read(sampleAt);
                            if (tap.a==centre.a && any(tap.rgb>0.))
                                lit+=int((unpack16(bytesAt(map,sampleAt)).y&4095u)==instance);
                        }
                        interior=lit>=3;
                    }
                    if (!interior && registeredRoof && tag==32)
                        interior=projectedSeam(tex,map,structures,damage,coord,p.world.xy,lo,hi,instance);
                    if (!interior && registeredRoof && tag==32)
                        interior=edgeFinish(tex,map,coord,lo,hi,instance);
                    if (!interior) groundOnly=litCutout(tex,map,coord,lo,hi,instance,tag);
                    if (!interior && !groundOnly && registeredRoof && tag==32) {
                        float3 heat=reflectedFlame(tex,map,coord,p.world.xy,lo,hi,instance);
                        if (any(heat>0.)) return directLight(p,pix,heat,0.,true);
                    }
                }
            }
            if (neighbours>=2 || interior || groundOnly) {
                float3 visible=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,linearSampler,
                                            tag,pix,pix+p.world.xy,footprint,float3(0.),groundOnly,graphite);
                if (tag==144 && moving && !groundOnly && any(visible>0.))
                    visible=movingCrown(spindles,map,linearSampler,pix,pix+p.world.xy,visible,visible,false);
                if ((moving || tag==32 || tag==48) && any(visible>0.))
                    return directLight(p,pix,visible,0.,true);
                return saturate(visible);
            }
        }
        return float3(0.);
    }
    float lum=luma(color);
    float exposure=smoothstep(.015,.165,lum);
    float3 mean=(l+r+t+b)*.25;
    float relief=clamp(luma(mid-mean),-.23,.23);
    float slope=clamp(dot(float2(luma(r-l),luma(b-t)),float2(.42,.58)),-.32,.32);
    float headroom=4.*lum*(1.-lum);
    float2 world=pix+p.world.xy;
    bool overlay=tag>=176 && tag<192;
    if (overlay) tag+=64;
    if (tag>=240) {
        if (p.world.w==3. && tag<=248)
            color=landscape(terrain,linearSampler,tag-240,world,color);
        // Two scales of map-locked surface detail. Rocks and snow catch a
        // cool light, moss and earth retain the warmer local theatre palette.
        float fleck=grain(floor(world*2.));
        float coarse=grain(floor(world*float2(.5,1.)));
        float grit=(.023*fleck+.012*coarse)*density;
        float cool=smoothstep(-.09,.09,color.b-color.r);
        float grass=smoothstep(.01,.12,color.g-max(color.r,color.b));
        float3 tint=mix(float3(1.12,.94,.71),float3(.83,.97,1.15),cool);
        tint=mix(tint,float3(.90,1.28,.58),grass);
        float4 nearShade=tex.read(uint2(clamp(coord-float2(2,3),lo,hi)));
        float4 farShade=tex.read(uint2(clamp(coord-float2(4,6),lo,hi)));
        float contact=clamp(lum-luma(nearShade.rgb)-.13,0.,.32);
        // Tight, graduated contact shadows at the base of structures and feet.
        float shadow=nearShade.a<.45 ? .125 : 0.;
        shadow+=farShade.a<.20 ? .045 : 0.;
        color*=1.-shadow*float3(1.,.88,.7);
        color+=headroom*((.125*relief+.10*slope+grit)*tint-contact*.135);
        color+=float3(.046,.052,.058)*smoothstep(.38,.50,fleck)*density*
               smoothstep(.43,.76,lum)*cool;
        if (p.world.w==3.) color=outdoor(color,world,tag-240);
    } else if (tag==32 || tag==144 || tag==80) {
        // Directional bevel and seam shading on opaque building pixels.
        float highlight=max(0.,slope+.35*relief);
        float shine=smoothstep(.26,.62,lum)*highlight;
        color+=headroom*(.33*relief+.22*slope)+shine*float3(.24,.23,.20);
        float lamp=smoothstep(.58,.95,max(mid.r,max(mid.g,mid.b)));
        color+=mid*lamp*.21*(1.-color);
    } else if (tag==96) {
        // Soft rim follows the sprite outline. Keep small team markings
        // distinct from the uniform even at fractional scaling.
        float rim=max(0.,luma(mid-(l+t)*.5));
        color=mix(float3(lum),color,1.16);
        color+=headroom*(.23*relief+.058)+float3(1.,.93,.74)*min(rim,.4)*.32;
    } else if (tag==224 || tag==225) {
        color*=float3(.83,.884,.974);
        color+=float3(.005,.012,.038)*exposure;
        // The old footprint can leave a one-pixel dark line beyond the
        // new base. Keep the ground texture and feather just the cast,
        // using the four visibility-tested neighbours already in hand.
        if (tag==225 && p.world.w==3. && pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint2 entry=unpack16(bytesAt(map,uint2(pix)));
            int tile=int(entry.y>>12)-1;
            if (entry.x && !(entry.y&4095u) && tile>=0 && tile<9) {
                float3 ground=float3(entry.x>>11,(entry.x>>5)&63u,entry.x&31u)/float3(31.,63.,31.);
                float4 casts=1.-step(.5,abs(float4(L.a,R.a,T.a,B.a)*255.-225.));
                float weight=dot(casts,float4(.25));
                float3 shade=float3(.065,.055,.035)+float3(.435,.4,.34)*weight*weight;
                color=outdoor(landscape(terrain,linearSampler,tile,world,ground),world,tile)*(1.-shade);
            }
        }
    } else if (tag==192 || tag==160) {
        float flame=smoothstep(.36,.91,color.r)*smoothstep(.03,.41,color.g)*
                    smoothstep(-.08,.16,color.r-color.b);
        float heat=tag==192 ? .96:.45;
        color+=flame*heat*float3(.74,.43,.19)*(1.-color);
        color+=headroom*(.13*relief+.14*slope);
    }

    bool actor=tag==96 || tag==112 || tag==120 || tag==128;
    uint head=0u,equipment=0u,turn=0u;
    bool painted=false;
    if (p.world.w==3. && (actor || tag==32 || tag==144 || tag==160)) {
        uint2 link=unpack16(bytesAt(map,uint2(pix)));
        uint id=link.y&4095u;
        if (tag==32) {
            if ((link.y>>12)==12u && (link.x>>12)==12u && id && id<2048u) equipment=link.x&4095u;
            // No atlas pose means the visible building keeps its exact
            // game art. Use the existing texel footprint to refine it.
            if (id) {
                uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                painted=info.y==32u && info.x<(structures.get_width()==3840u ? 144u : 16u);
            }
            if (!painted && density>0.)
                color=redrawStructure(centre,L,R,T,B,diagonal,v,density,color);
        } else if (id) {
            uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
            if (tag==144 && info.x==254u && info.y==144u && id>=2048u) head=id;
            if (tag==144 && info.x==249u && info.y==144u && id>=2048u) equipment=id;
            if (tag==144 && info.x==248u && info.y==144u && id>=2048u) turn=id;
            painted=turn!=0u || equipment!=0u || info.x==255u || (tag==144 && (info.x==253u || info.x==252u ||
                    ((info.x==251u || info.x==250u) && id>=2048u) || movingHouse(info) || domeFitting(info)));
        }
    }
    if (p.world.w==3. && !painted && (tag==144 || tag==160 || actor))
        color=redrawFrame(centre,L,R,T,B,tex.read(uint2(clamp(coord+sign(v),lo,hi))),v,footprint,tag,color);
    if (head) {
        color=steelHead(tex,map,coord,v,lo,hi,footprint,centre,L,R,T,B,head,color);
        if (fixedHeads.get_width()==1536u && (fixedHeads.get_height()==1536u || fixedHeads.get_height()==2560u))
            color=fixedHead(fixedHeads,map,linearSampler,pix,world,footprint,head,centre.rgb,color);
    }
    if (p.world.w==3. && (overlay || (tag==32 && painted) || tag==48 || tag==64 || tag==80 || actor || (tag==144 && painted) || tag==160 || tag==192))
        color=spriteColor(tex,terrain,structures,troops,blasts,map,bank,frames,damage,linearSampler,overlay ? 0 : tag,pix,world,footprint,color,false);
    if (turn)
        color=turntablePaint(fixedHeads,map,linearSampler,pix,world,footprint,turn,color);
    else if (equipment>=2048u)
        color=equipmentPaint(structures,damage,fixedHeads,map,linearSampler,pix,world,footprint,
                             equipment,centre.rgb,color);
    else if (p.world.w==3. && (overlay || (tag==144 && painted)))
        color=movingCrown(spindles,map,linearSampler,pix,world,centre.rgb,color,overlay);
    bool shaded=p.world.w==3. && (overlay || (tag==32 && painted) || tag==48 ||
                                    (tag==144 && painted) || (tag==160 && painted));
    return directLight(p,pix,color,exposure,shaded);
}

fragment float4 main0(Input i [[stage_in]], texture2d<float> tex [[texture(0)]],
                      texture2d<float> terrain [[texture(1)]], texture2d<float> structures [[texture(2)]],
                      texture2d<float> troops [[texture(3)]], texture2d<float> blasts [[texture(4)]],
                      texture2d<float> map [[texture(5)]], texture2d<float> bank [[texture(6)]], texture2d<float> frames [[texture(7)]], texture2d<float> weather [[texture(8)]], texture2d<float> damage [[texture(9)]],
                      texture2d<float> fixedHeads [[texture(10)]], texture2d<float> spindles [[texture(11)]],
                      sampler linearSampler [[sampler(1)]],
                      sampler smp [[sampler(0)]], constant Params &params [[buffer(0)]]) {
    float4 field=params.field;
    float2 size(tex.get_width(),tex.get_height());
    float2 pix = i.uv*size;
    float2 footprint = max(fwidth(pix),float2(.001));
    float2 corner = floor(pix-.5)+.5;
    float2 f = pix-corner;
    bool world = all(pix>=field.xy) && all(pix<field.zw);
    float2 lo = world ? field.xy+.5 : float2(.5);
    float2 hi = world ? field.zw-.5 : size-.5;
    float2 s = clamp(corner,lo,hi);
    float2 t = clamp(corner+1.0,lo,hi);
    float4 a4 = tex.read(uint2(s));
    float3 a = a4.rgb;
    float4 b4 = tex.read(uint2(t.x,s.y));
    float3 b = b4.rgb;
    float4 c4 = tex.read(uint2(s.x,t.y));
    float3 c = c4.rgb;
    float4 d4 = tex.read(uint2(t));
    float3 d = d4.rgb;
    // A narrower transition on the HUD keeps one-pixel type and symbols
    // readable. At 1:1 a sample lands exactly at the original pixel.
    float2 span = clamp(footprint,world ? .72 : .56,1.0);
    float2 u = saturate((f-.5)/span+.5);
    float3 color = reconstruct(a,b,c,d,u,world ? .92 : .50);
    if (!world) {
        if (field.z>0. && pix.x>=field.z && params.pressure.z>0.) {
            float2 q=pix-float2(field.z,0.);
            if (q.x>18. && q.x<149. && q.y>=227.) {
                // Locate a named portrait using the engine's two-column
                // layout. Ignore gaps, empty slots and the native name bar.
                float2 origin=q-params.grid.xy;
                float2 pitch=params.grid.zw;
                if (all(origin>=0.) && all(pitch>=float2(60.,48.))) {
                    float2 slot=floor(origin/pitch);
                    float2 uv=origin-slot*pitch;
                    if (slot.x<2. && slot.y<30. && uv.x<60. && uv.y<36. &&
                        pix.y-uv.y+36.<=size.y && pix.x-uv.x+60.<=size.x) {
                        uint status=params.cards[uint(slot.y)*2u+uint(slot.x)];
                        if ((status&32u)!=0u) {
                            color=portraitColor(tex,pix,uv,f,a,b,c,d);
                            if (status&1u) {
                                // The engine already shades unavailable art.
                                // Remove its colour and keep the silhouette.
                                color=float3(.032,.041,.055)+luma(color)*float3(.74,.78,.84);
                            } else {
                                float3 tint=(status&16u)?float3(1.,.55,.18):
                                    (status&8u)?float3(1.,.8,.22):
                                    (status&4u)?float3(1.,.49,.32):float3(.24,.86,1.);
                                // Retain the stock progress clock and top
                                // text. Concentrate the tint along the rim.
                                float edge=min(min(uv.x,60.-uv.x),36.-uv.y);
                                float rim=1.-smoothstep(.5,6.,edge);
                                float amount=.22*rim+.045;
                                color=mix(color,tint,amount*smoothstep(0.,10.,uv.y));
                            }
                        }
                    }
                }
            } else if (q.y>=47. && q.y<157. && q.x>=34. && q.x<134.) {
                color=radarColor(a,b,c,d,f);
            }
        }
        return float4(color,1.0);
    }

    float4 centre=f.y<.5 ? (f.x<.5 ? a4:b4):(f.x<.5 ? c4:d4);
    int tag=int(centre.a*255.+.5);
    // The material pass returns black for unlit terrain. Avoid the
    // neighbouring reads there, preserving all supported sprite outlines.
    if (params.world.w==3. && (tag==0 || tag>=176) && all(centre.rgb==0.))
        return float4(0.,0.,0.,1.);
    // A small exposure neighbourhood follows map coordinates while scrolling.
    // Exclude the interface and never light up fully unexplored terrain.
    float3 local = 0.0, glow = 0.0;
    constexpr float2 offsets[] = {float2(2,0),float2(0,2),float2(-2,0),float2(0,-2),
                                  float2(-4,-4),float2(4,-4),float2(-4,4),float2(4,4)};
    // Preserve the complete exposure kernel at every speed and unit count.
    for (int k=0;k<8;k++) {
        float3 p = tex.sample(smp,clamp(pix+offsets[k],lo,hi)/size,level(0)).rgb;
        local += p * .125;
        // Nearby bright lamps, fire and energy weapons get a restrained halo.
        float peak = max(p.r,max(p.g,p.b));
        glow += p * smoothstep(.76,1.0,peak) * smoothstep(.32,.75,luma(p)) * (k<4 ? .059 : .026);
    }
    float y = luma(color);
    float mid = 4.0*y*(1.0-y);
    float detail = clamp(y-luma(local),-.20,.20);
    color += mid * (.14*detail + .058*(y-.38));
    bool land=tag>=240 || (tag>=176 && tag<192);
    color = mix(float3(luma(color)),color,land ? 1.015 : 1.12);
    // Differentiate warm highlights and cool shadows without turning greys blue.
    color += mid * mix(float3(-.012,.004,.034),float3(.035,.021,-.013),smoothstep(.16,.75,y));
    color += glow * (1.0-saturate(color)) * smoothstep(.01,.10,y);
    if (params.world.w>0.) {
        float4 diagonal=f.y<.5 ? (f.x<.5 ? d4:c4):(f.x<.5 ? b4:a4);
        color=materialColor(tex,params,pix,lo,hi,footprint,centre,diagonal,saturate(color),terrain,structures,troops,blasts,map,bank,frames,damage,fixedHeads,spindles,linearSampler);
    }
    if (params.world.w==3. && any(color>.006)) {
        float4 cell=centre;
        if (tag==33) tag=32;
        bool ground=land;
        // An HD roof can extend onto a confirmed ground pixel. Light that
        // part as the same building, without projecting a crater or the
        // contact shadow of a nearby wall onto the roof.
        if (tag>=176 && tag<192 && pix.x<float(map.get_width()) && pix.y+32.<float(map.get_height())) {
            uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
            if (id && id<2048u) {
                uint4 info=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                if (info.y==32u && info.x>=16u && info.x<144u) {
                    ground=false;
                    tag=32;
                }
            }
        }
        float2 at=pix+params.world.xy;
        float clock=params.pressure.y;
        float4 air=weather.sample(linearSampler,pix/(3.*float2(weather.get_width(),weather.get_height())),level(0));
        // Occlusion and glints only on explored, still-visible map pixels.
        // materialColor returns black outside the proven visible footprint.
        // A recovered roof or mount within it still needs the same smoke
        // and firelight as its neighbours, even above an old black texel.
        bool restored=tag==32 || tag==48 || tag==144 || tag==160;
        if (tag!=0 && (any(cell.rgb>0.) || restored)) {
            float sun=smoothstep(.05,.38,luma(color));
            if (ground) {
                // Project contact shadows toward the lower right. The
                // three penumbra samples use only the visible material IDs.
                float shade=0.;
                constexpr float2 offset[]={float2(3,2),float2(6,3),float2(8,5)};
                for(int k=0;k<3;k++) {
                    float m=tex.sample(linearSampler,clamp(pix-offset[k],lo,hi)/size,level(0)).a;
                    shade+=(1.-smoothstep(.32,.76,m))*step(.036,m);
                }
                color*=1.-shade*float3(.082,.067,.043);
                if (tag==243 || tag==179) {
                    float wave=sin(at.y*.35+sin(at.x*.046+clock*.019)*2.2+clock*.048);
                    float ripple=sin(at.y*.53+at.x*.059-clock*.033);
                    float broken=sin(at.x*.097+at.y*.116+wave+clock*.022);
                    float mask=smoothstep(1.57,2.45,wave+ripple+.51*broken);
                    float4 reflected=tex.sample(linearSampler,clamp(pix-float2(wave*3.,9.+ripple*3.),lo,hi)/size,level(0));
                    color=mix(color,reflected.rgb*float3(.55,.82,1.12),.17*sun);
                    color+=float3(.40,.52,.56)*mask*sun*(1.-color);
                } else if (air.r>0.) {
                    float grit=grain(floor(at*.75));
                    float soot=saturate(air.r*(1.16+grit*.55));
                    color=mix(color,float3(.10,.078,.062)+.18*color,soot*.82);
                    color+=float3(.11,.082,.055)*max(grit,0.)*soot;
                    // Irregular scorched metal flecks only in deep craters.
                    if (air.r>.65) {
                        float2 uv=float2(at.x+.42*at.y,at.y-.21*at.x)/float2(7.,4.);
                        float2 chip=fract(uv);
                        float mask=step(.18,grain(floor(uv)))*step(chip.y,.67)*step(.2+chip.y*.47,chip.x);
                        float3 metal=mix(float3(.42,.4,.38),float3(.065,.066,.08),smoothstep(.08,.29,chip.y));
                        color=mix(color,metal,mask*smoothstep(.65,.92,air.r));
                    }
                }
            } else if (tag==32 || tag==144 || tag==160 || tag==192) {
                // Old specular dots on the original roof do not line up
                // with the lamps or seams of the new material.
                float3 emissive=tag==32 && structures.get_width()==3840u ? color:max(cell.rgb,color);
                // These animated finishes already carry the lamp, ore
                // and discharge intensities. A second pass of 1x glints
                // would stamp bright squares on the curved profiles.
                if (tag==144 && any(cell.rgb>.68) && pix.x<float(map.get_width()) &&
                    pix.y+32.<float(map.get_height()) && structures.get_width()==3840u) {
                    uint id=unpack16(bytesAt(map,uint2(pix))).y&4095u;
                    if (id>=2048u) {
                        uint4 part=bytesAt(map,uint2(4*(id%128)+2,map.get_height()-32+id/128));
                        if (part.y==144u && ((part.x==255u && part.w==94u) ||
                            (part.x==252u && part.w>=8u && part.w<=244u && !(part.w&1u))) &&
                            all(bytesAt(structures,uint2(0u,1278u))==uint4(161u,37u,2u,255u)))
                            emissive=color;
                    }
                }
                float light=smoothstep(.68,.97,max(emissive.r,max(emissive.g,emissive.b)));
                color+=light*emissive*(1.-color)*.52;
                if (tag==32) {
                    // Light the existing painted windows without treating a
                    // saturated red or blue team stripe as a light source.
                    float glass=smoothstep(.09,.29,color.g-color.r)*smoothstep(.65,.91,color.b);
                    color+=float3(.21,.36,.44)*glass*(1.-color);
                }
            } else if (tag==96 || tag==112 || tag==120 || tag==128) {
                // Recover team colours on overlapping troops and hard
                // edges along the sunlit side of the model.
                float north=tex.read(uint2(max(pix-float2(1,1),lo))).a;
                float rim=smoothstep(.21,.46,abs(north-cell.a));
                color=mix(float3(luma(color)),color,1.075)+float3(.106,.093,.066)*rim*sun;
            }
            color+=float3(.68,.81,1.)*air.a*(1.-color)*.78;
            if (air.b+air.g>.01) {
                // Advect the smoke detail with the plume instead of
                // stepping a grid of random pixels at every camera offset.
                float2 drift=(at+float2(-.17,.38)*clock)*.23;
                float2 curl=sin(drift+1.27*sin(drift.yx*.58+clock*.026));
                float eddy=dot(curl,float2(.53,.47));
                float ember=air.b*(.88+.19*eddy);
                color+=float3(1.,.41,.105)*ember*(1.-color);
                float ash=air.g*(.63+.17*eddy);
                float3 dust=mix(float3(.088,.094,.121),float3(.64,.655,.68),1.-air.g);
                // Backlight the windward edge, using the existing smoke
                // field. Preserve the burned core and the unit silhouette.
                float back=weather.sample(linearSampler,(pix+float2(3.,4.))/
                    (3.*float2(weather.get_width(),weather.get_height())),level(0)).g;
                float rim=max(0.,back-air.g);
                dust+=float3(.26,.28,.33)*rim+float3(.49,.205,.052)*ember;
                dust=mix(dust,float3(.81,.845,.90)+.07*eddy,
                         smoothstep(.016,.24,air.a)*(1.-saturate(air.b*3.)));
                color=mix(color,dust,ash*(ground?1.:.65));
            }
        }
    }
    return float4(saturate(color),1.0);
}
