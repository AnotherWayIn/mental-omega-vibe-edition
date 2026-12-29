// SPDX-License-Identifier: GPL-3.0-or-later
// Geometry in the live, clipped body coordinates. YGBRCK_A alternates
// the forecourt and throat lights every two frames. The injured eyes
// ignite later and flicker twice before extinguishing.
R"metal(
constant float barracksRed[]={
    0.,0.,.976,.987,1.,.659,0.,0.,
    0.,0.,.421,.986,1.,.489,.486,0.
};
inline float3 barracksLight(float3 paint,float3 src,float2 p,float2 size,uint step,bool hit) {
    if (step>=8u || any(size!=(hit ? float2(136.,133.) : float2(120.,147.))) ||
        p.y<(hit ? 50.:59.) || p.x<49. || p.x>107.) return paint;
    float blue=smoothstep(.045,.24,src.b-src.r)*smoothstep(.055,.35,src.b);
    if (p.y<(hit ? 62.:73.)) {
        // Only the actual blue glass lights up. The small far socket
        // remains foreshortened and the metal brow masks its upper rim.
        float2 nearEye=hit ? float2(73.5,58.) : float2(69.,68.9);
        float2 farEye=hit ? float2(90.,53.) : float2(84.8,62.5);
        float2 d=abs(p-nearEye),f=abs(p-farEye);
        if ((d.x>5. || d.y>2.7) && (f.x>2.1 || f.y>2.7)) return paint;
        float red=barracksRed[step+(hit ? 8u:0u)];
        float cool=step==1u || step==6u ? .94 : .46;
        float3 ruby=float3(min(1.,src.b*1.18+.09),.21*src.g+.048*src.r,.092*src.b);
        return mix(paint,mix(paint*cool,ruby,red),blue);
    }
    // The paired signal is part of the blue lamp glass, separate
    // from the player's coloured railings and the white specular core.
    bool throat=all(abs(p-(hit ? float2(64.,86.):float2(65.,107.)))<float2(8.,8.));
    bool pad=all(abs(p-(hit ? float2(100.,85.):float2(97.,101.)))<float2(7.,9.));
    bool foot=!hit && all(abs(p-float2(57.,128.))<float2(8.,7.));
    if (throat || pad || foot) {
        bool active=((step&2u)!=0u)!=pad;
        return paint*(1.+blue*(active ? .16 : -.39));
    }
    return paint;
}
)metal"
