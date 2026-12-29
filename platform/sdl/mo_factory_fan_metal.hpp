// SPDX-License-Identifier: GPL-3.0-or-later
// The painted motor already has a hub, stem and rolled steel rim. Keep
// that geometry and modulate only the light in its recessed blade ring.
R"metal(
inline float3 factoryFan(float3 surface,float2 pos,float2 footprint,uint phase,bool hit) {
    if (!phase || phase>6u) return surface;
    float2 p=pos-(hit ? float2(39.58,78.26) : float2(37.63,75.42));
    float2 d=p/(hit ? float2(7.02,3.20) : float2(7.48,3.18));
    float r=dot(d,d);
    if (r>=1. || r<.034) return surface;
    // Sixfold luminance coefficients of the observed source poses.
    // Preserve their small differences even on the near-repeat at +3.
    constexpr float2 wave[]={
        float2(-.780123,-.376069),float2(.991237,-.574514),float2(-.182109,.995491),
        float2(-.717942,-.432935),float2(.841871,-.555781),float2(-.152935,.943808)};
    d*=rsqrt(r);
    float2 d3=d*(4.*d*d-3.)*float2(1.,-1.);
    float2 d6=float2(d3.x*d3.x-d3.y*d3.y,2.*d3.x*d3.y);
    float blade=dot(d6,wave[phase-1u]);
    float aa=min(1.,max(footprint.x,footprint.y));
    float mask=smoothstep(.034,.10+.12*aa,r)*(1.-smoothstep(.86-.25*aa,1.,r));
    // Leave the post in front of the rear segment and the shaft above
    // the centre bearing. Fade fine reflections with distance.
    if (p.y<0.) mask*=smoothstep(.54,1.44,abs(p.x-(hit ? 1.23:.80)));
    float glint=mask*blade*(.98-.30*aa)*(hit?.87:1.);
    return saturate(surface*(1.+min(glint,0.)*.56)+max(glint,0.)*float3(.27,.30,.34)*(1.-.50*surface));
}
)metal"
