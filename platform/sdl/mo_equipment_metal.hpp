// SPDX-License-Identifier: GPL-3.0-or-later
R"metal(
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
)metal"
