// SPDX-License-Identifier: GPL-3.0-or-later
// All three-dimensional geometry is evaluated in the local art build.
// At presentation time only an observed, depth-tested phase can draw.
R"metal(
inline uint4 spinPlan(uint cell,bool hit,uint stage) {
    switch (2u*cell+uint(hit)) {
)metal"
#define MO_SPINDLE(id,hit,start,count,w,h,end,sample) "case " #id "u*2u+" #hit "u: if(stage<" #count "u) return uint4(" #start "u+stage," #w "," #end "," #sample "u+" #w "u*" #end "u*stage);break;\n"
#include "mo_spindles.inc"
#undef MO_SPINDLE
R"metal(
        default: break;
    }
    return uint4(0);
}
// One undercoat strip per consecutive band, in the exact packer order.
inline uint spinColumn(uint i) {
    uint column=0u;
)metal"
#define MO_SPINDLE(id,hit,start,count,w,h,end,sample) "if(i<" #start "u+" #count "u)return column; ++column;\n"
#include "mo_spindles.inc"
#undef MO_SPINDLE
R"metal(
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
)metal"
