// SPDX-License-Identifier: GPL-3.0-or-later
// Only registered ACTUAL light draws reach this finish. The scene retains
// the native start, stop, power loss, fade and pixel visibility decisions.
R"metal(
constant short4 pulseCrops[]={
)metal"
#define MO_PULSE(name,n,w,h,cx,cy,fx,fy) "short4(" #w "," #h "," #n ",0),short4(" #cx "," #cy "," #fx "," #fy "),\n"
#include "mo_pulse_marks.inc"
#undef MO_PULSE
R"metal(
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
)metal"
