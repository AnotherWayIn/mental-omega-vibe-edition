// SPDX-License-Identifier: GPL-3.0-or-later
// Inserted into the Metal program immediately after damageArt.
R"metal(
constant uchar2 siloCuts[]={
)metal"
#define MO_SILO_CUT(height,pose) "uchar2(" #height "," #pose "),\n"
#include "mo_silo_damage.inc"
#undef MO_SILO_CUT
R"metal(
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
)metal"
