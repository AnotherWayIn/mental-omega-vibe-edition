// SPDX-License-Identifier: GPL-3.0-or-later
// Relief for the engine's visible voxel mounts. The original blit already
// carries the house colours, aim, barrel elevation, damage and recoil.
R"metal(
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
)metal"
