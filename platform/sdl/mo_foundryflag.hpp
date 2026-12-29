// SPDX-License-Identifier: GPL-3.0-or-later
// GAWEAP_A only. The renderer owns the visible samples and animation step.
R"metal(
// Each of the 15 healthy poses has 19 cloth columns after the two-pixel
// mast. Each ten-bit pair holds first and exclusive end rows of the hem,
// blue-violet embroidery, and silver embroidery respectively. Missing
// spans collapse to a point during interpolation. No RGB sprite is stored.
constant uint foundrySpans[]={
    0x000001c2u,0x000311e2u,0x000391e2u,0x000411e2u,0x107391e2u,0x106315e2u,0x128415e3u,0x127399e3u,0x18b59a03u,0x20e6a665u,0x1ca52666u,0x1885a667u,0x18b5a667u,0x0005a667u,0x18b5a668u,0x0005a668u,0x00000269u,0x00000000u,0x00000000u,
    0x000001c2u,0x000311e2u,0x000391e2u,0x10739602u,0x104395e2u,0x000415e3u,0x127395e3u,0x125399e2u,0x149419c3u,0x149619c4u,0x18a52285u,0x18b5a687u,0x00062a88u,0x18b5aa88u,0x00062688u,0x18b5a668u,0x0005aa68u,0x0000028au,0x00000000u,
    0x000001c1u,0x00028dc2u,0x000391e2u,0x107391e2u,0x00041202u,0x12739603u,0x12739603u,0x125399e2u,0x145399c2u,0x124515c3u,0x1c6495e4u,0x18b5a286u,0x14962ac8u,0x1ac62aa8u,0x00062aa8u,0x00062688u,0x0005a688u,0x00000288u,0x0000026bu,
    0x000001c1u,0x00028dc1u,0x083311c2u,0x000391e2u,0x10739202u,0x12739a23u,0x12739a03u,0x12841a03u,0x16a419e3u,0x187515c3u,0x1a7515c3u,0x18b519c4u,0x168002a6u,0x0006aac8u,0x00062ac9u,0x00062ac8u,0x000002a8u,0x00000288u,0x0000026bu,
    0x000001c1u,0x00028dc1u,0x00030dc2u,0x000391c2u,0x083391e2u,0x12739602u,0x12739a23u,0x18449e23u,0x1ac49a03u,0x1a8595e3u,0x168519c3u,0x189419c3u,0x107399c4u,0x16a51e26u,0x000626e8u,0x0006aac8u,0x000002c8u,0x000002aau,0x0000022cu,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x0e6311c1u,0x0e6311c2u,0x107391e2u,0x12841602u,0x12841a23u,0x1cd59a23u,0x1e961a03u,0x1c859de3u,0x18b419e3u,0x127399c4u,0x000419c5u,0x00051e06u,0x000626c8u,0x000002e8u,0x000002abu,0x00000000u,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x0e6311c1u,0x0e5291c2u,0x0e5291c1u,0x0e6311c2u,0x12739602u,0x1cd59a23u,0x1e561a23u,0x1eb59e24u,0x18841e04u,0x127399e4u,0x000419e4u,0x128419e5u,0x00051e26u,0x00052287u,0x000002aau,0x00000000u,
    0x000001c1u,0x00028dc1u,0x0e630de2u,0x000391e2u,0x0e6311c2u,0x0e6311c1u,0x0e5291a1u,0x0e6315c2u,0x147395e2u,0x14961a23u,0x0006a244u,0x14800244u,0x14841e25u,0x12641e05u,0x12841de5u,0x00049e05u,0x00049e26u,0x00000288u,0x00000000u,
    0x000001c1u,0x00028dc1u,0x000391e2u,0x000391e2u,0x083391e2u,0x0e6311c2u,0x000391c2u,0x105291a1u,0x126311a2u,0x16a515e2u,0x1e961e43u,0x1494a265u,0x1694a265u,0x14949e46u,0x1474a226u,0x00049e26u,0x00049e06u,0x00000246u,0x0000022bu,
    0x000001c1u,0x00028dc1u,0x083311e2u,0x000391e2u,0x000411e2u,0x107395e2u,0x106315e2u,0x0a4315c2u,0x128311a1u,0x083491a2u,0x165519e3u,0x18949e44u,0x16a52286u,0x16a52686u,0x16a52267u,0x00052246u,0x00049e46u,0x00000226u,0x00000229u,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x000391e2u,0x000391e2u,0x12739602u,0x12631602u,0x103495e2u,0x000395c2u,0x000491a2u,0x187391a2u,0x18b499c3u,0x16841e65u,0x18b5a6a7u,0x000626a7u,0x0005a687u,0x00052287u,0x00000267u,0x00000249u,
    0x000001c1u,0x00028dc1u,0x00030dc1u,0x000391c2u,0x103391e2u,0x12841602u,0x12739a02u,0x16739a03u,0x18b41de3u,0x187511e2u,0x1a7515c2u,0x18b519a3u,0x12641de4u,0x188526a6u,0x000626c8u,0x00062ac8u,0x000002a8u,0x00000288u,0x0000024au,
    0x000001c1u,0x00028dc2u,0x00030dc2u,0x000391c2u,0x083391c2u,0x0e641602u,0x14739a23u,0x18949e23u,0x1cd59a23u,0x1c961603u,0x128599e3u,0x1ab419c3u,0x147399c4u,0x14949de6u,0x000626e8u,0x1ac62ae9u,0x000002c9u,0x000002abu,0x00000000u,
    0x000001c2u,0x0c528de2u,0x0e6311c2u,0x000391c2u,0x083391c2u,0x107395c2u,0x107395e3u,0x1cd51e43u,0x1ea69e44u,0x20a6a224u,0x1e95a224u,0x1a841e04u,0x14841e05u,0x12841de5u,0x16a52207u,0x00062ae8u,0x000002aau,0x00000230u,0x00000000u,
    0x000001c2u,0x000311e2u,0x000391e2u,0x000391e2u,0x083391e2u,0x107391c2u,0x000395c2u,0x10749a23u,0x22b69e64u,0x20f6a665u,0x1c94a245u,0x18a52246u,0x1494a226u,0x1474a226u,0x00052227u,0x0005a628u,0x0000026cu,0x00000000u,0x00000000u,
};
inline float2 foundryRows(uint a,uint b,float t) {
    float2 left=float2(a&31u,(a>>5)&31u);
    float2 right=float2(b&31u,(b>>5)&31u);
    if (left.y==0.) left=float2(.5*(right.x+right.y));
    if (right.y==0.) right=float2(.5*(left.x+left.y));
    return mix(left,right,t);
}
inline float foundryBand(float y,float2 span,float aa) {
    float halfWidth=.5*(span.y-span.x);
    float d=abs(y-.5*(span.x+span.y));
    return saturate(halfWidth/aa)*(1.-smoothstep(max(0.,halfWidth-aa),halfWidth+aa,d));
}
inline float3 foundryFlag(float2 point,uint phase,float2 size,float2 px,float3 live) {
    if (phase>=15u || any(size!=float2(22.,29.)) || any(point<0.) ||
        point.x>=21. || point.y>=24.) return live;
    float aa=clamp(.53*max(abs(px.x),abs(px.y)),.105,.84);
    if (point.x<2.) {
        // Upright steel hoist and small finial. The lower continuation
        // is on the painted building and must never borrow the cloth.
        float u=point.x-.97;
        float rim=sqrt(saturate(1.-u*u));
        float glint=1.-smoothstep(.04,.29+aa,abs(u+.28));
        float3 pole=float3(.46,.51,.62)*(.14+.22*rim-.085*u+.52*glint);
        float cap=1.-smoothstep(.63-aa,.90+aa,length(float2(u,point.y-.56)));
        return mix(pole,float3(.59,.61,.73)+.18*glint,cap);
    }
    uint col=uint(point.x)-2u, row=uint(point.y);
    uint start=19u*phase;
    uint here=foundrySpans[start+col];
    // The only through-hole between the measured upper and lower edges.
    if (row<(here&31u) || row>=((here>>5)&31u) ||
        (phase==11u && col==8u && row==6u)) return live;
    // Interpolate the measured fabric and stitch profiles. Preserve
    // the original bright roof sliver if its base could not be verified.
    float x=clamp(point.x-2.5,0.,18.);
    uint index=uint(x);
    uint a=foundrySpans[start+index],b=foundrySpans[start+min(18u,index+1u)];
    float t=fract(x);
    float2 hem=foundryRows(a,b,t);
    float2 wing=foundryRows(a>>10,b>>10,t);
    float2 silver=foundryRows(a>>20,b>>20,t);
    float y=point.y;
    float v=saturate((y-hem.x)/max(1.,hem.y-hem.x));
    float slope=4.*t*(1.-t)*(float(b&31u)-float(a&31u));
    float fold=saturate(.69-.16*hem.x+.05*x-.10*clamp(slope,-1.5,1.5));
    float edge=min(y-hem.x,hem.y-y);
    float seam=1.-smoothstep(.09,.42+aa,abs(edge-.50));
    float3 cloth=mix(float3(.009,.012,.021),float3(.054,.061,.105),fold);
    cloth*=1.12-.38*v;
    cloth+=float3(.048,.055,.082)*seam*(.53+.45*fold);
    float w=foundryBand(y,wing,aa);
    float s=foundryBand(y,silver,aa);
    float l=dot(live,float3(.23,.68,.09));
    // Retain the two different threads and the dark feather gaps in
    // their shared columns. Edge highlights follow the actual folds.
    float brightness=smoothstep(.02,.48,l);
    float stroke=1.-smoothstep(.07,.49+aa,abs(y-wing.x-.39));
    float3 violet=mix(float3(.235,.27,.53),float3(.58,.61,.97),fold);
    violet+=float3(.20,.20,.13)*stroke;
    float3 nickel=mix(float3(.28,.31,.42),float3(.71,.75,.85),fold);
    float3 dye=mix(cloth,nickel,s*(.085+.915*brightness));
    float blue=smoothstep(.055,.22,live.b-live.g);
    dye=mix(dye,violet,w*saturate(.09+.73*brightness+.30*blue));
    float detail=saturate(.11+.86*l);
    return saturate(mix(dye,live,detail*.48));
}
// The physical poses are 15 through 29. Grade only the dense, opaque
// folds. The original silver stitching and ragged outline stay live.
inline float3 tornFoundryFold(float2 pt,uint frame) {
    float wave=float(frame-15u)*.41887902;
    float ripple=pt.x*.78-pt.y*.21+1.14*sin(pt.y*.18-wave);
    float ridge=.5+.5*cos(ripple);
    float edge=smoothstep(.64,1.,ridge);
    float slope=saturate(1.04-pt.y*.017);
    float3 blue=mix(float3(.047,.083,.15),float3(.115,.248,.44),ridge);
    return slope*(blue+edge*float3(.028,.048,.062));
}
)metal"
