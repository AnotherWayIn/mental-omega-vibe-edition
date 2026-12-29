// SPDX-License-Identifier: GPL-3.0-or-later
// These two castings share the original sprite's exact silhouette, timing,
// depth and lamp exclusions. No new draw, pose counter or texture upload.
R"metal(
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
)metal"
