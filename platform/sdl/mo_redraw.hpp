// SPDX-License-Identifier: GPL-3.0-or-later
// Included between adjacent MSL literals in mo_metal.hpp.
R"metal(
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
)metal"
