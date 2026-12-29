// SPDX-License-Identifier: GPL-3.0-or-later
// The engine still supplies facing, depth, team paint and coverage.
// Dimensions are the observed source pixel coordinates, not window pixels.
R"metal(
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
)metal"
