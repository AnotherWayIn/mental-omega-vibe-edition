// SPDX-License-Identifier: GPL-3.0-or-later
// A change of finish on the Hyperion's front turning ring. The saddle,
// rearmost flange and all moving shadow votes keep their original route.
R"metal(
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
)metal"
