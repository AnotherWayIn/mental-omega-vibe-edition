// SPDX-License-Identifier: GPL-3.0-or-later
R"metal(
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
)metal"
