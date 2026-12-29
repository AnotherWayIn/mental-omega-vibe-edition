// SPDX-License-Identifier: GPL-3.0-or-later
// Include between Metal literals before fixedPart(). Normal YAPSIS_A only.
R"metal(
// Fits of the three moving upright centres and their top edges in the
// 40 original poses. The opposing arms have independent projected radii.
constant float4 relayX[]={
    float4(-10.682,-9.219, .228,-.272),float4(15.628,-17.171, .001,.421),
    float4( 28.765,25.079,-1.089,.100)
};
constant float4 relayY[]={
    float4(-4.505,5.214,-.102,.014),float4(8.004,7.161,-.248,-.011),
    float4(12.378,-14.174,.073,.359)
};
// Mean x and top y, upright height and half-width.
constant float4 relayArm[]={
    float4(41.850,11.452,17.25,1.73),float4(42.313,23.203,26.25,2.59),
    float4(41.918,20.187,43.80,2.82)
};
inline float relayLine(float d,float width,float aa) {
    return 1.-smoothstep(max(.0,width-aa),width+aa,abs(d));
}
inline float3 relayPaint(float2 point,uint phase,float2 px,float3 live,float3 team) {
    bool slide=phase==24u || phase==25u;
    float width=phase==3u ? 83. : (phase>=4u && phase<=6u ? 84. : (phase==7u || slide ? 82. : 81.));
    if (phase>=40u || any(point<0.) || point.x>=width || point.y>=84.) return live;
    float d=point.x-(slide ? 42. : 41.);
    // Slot 151 and the YAPSIS_B beacon have independent ownership.
    // Keep the fixed red warning lamps below the cap (rows 21–26)
    // outside the team-paint logic even as a boom crosses that area.
    float limit=point.y<27. || point.y>76. ? 10.5 : 4.75;
    if (abs(d)<=limit) return live;
    float peak=max(live.r,max(live.g,live.b));
    if (peak<.028 || min(live.r,min(live.g,live.b))>.81) return live;
    float angle=float(phase)*.15707963268;
    float c=cos(angle), s=sin(angle);
    float4 basis=float4(c,s,c*c-s*s,2.*c*s);
    float aa=clamp(.52*max(abs(px.x),abs(px.y)),.10,.84);
    float best=0., lateral=0., radius=1., cap=0., joint=0., lengthToFoot=0.;
    bool boom=false;
    // Select a single surface where two arms cross. A closer bearing
    // wins equal coverage. Never add a pixel to the live silhouette.
    for (uint k=0u;k<3u;++k) {
        float4 spec=relayArm[k];
        float2 tip=spec.xy+float2(dot(relayX[k],basis)+(slide ? 1. : 0.),dot(relayY[k],basis));
        float2 foot=tip+float2(0.,spec.z);
        float2 origin=float2(41.8+(slide ? 1. : 0.),spec.y+spec.z);
        float2 p=point-tip, v=foot-origin;
        float len=max(1.,length(v));
        float2 tangent=v/len;
        float2 normal=float2(-tangent.y,tangent.x)*(v.x<0. ? -1. : 1.);
        float run=dot(point-origin,tangent), crossbar=dot(point-origin,normal);
        float bar=spec.w*.83;
        float shaft=spec.w*(.73+.27*smoothstep(.5,4.,p.y)+.12*smoothstep(.59,.92,p.y/spec.z));
        float upright=relayLine(p.x,shaft+.15,aa)*smoothstep(-.35-aa,.2+aa,p.y)*
                      (1.-smoothstep(spec.z,spec.z+1.+aa,p.y));
        float arm=relayLine(crossbar,bar+.31,aa)*smoothstep(.2,1.5,run)*
                  (1.-smoothstep(len-.5,len+1.,run));
        float hinge=length((point-foot)*float2(.95,1.04));
        float pivot=relayLine(hinge,spec.w*1.31,aa);
        float score=max(pivot,max(upright,arm))*(.96+.04*saturate(.5+v.y/40.));
        if (score>best) {
            best=score;
            boom=arm>upright;
            lateral=boom ? crossbar : p.x;
            radius=boom ? bar : shaft;
            cap=p.y;
            lengthToFoot=spec.z-p.y;
            joint=hinge/(spec.w*1.31);
        }
    }
    if (best<.02) return live;
    float lum=dot(live,float3(.2126,.7152,.0722));
    float u=clamp(lateral/radius,-1.,1.);
    float z=sqrt(max(0.,1.-u*u));
    float light=saturate(.72*z-.58*u);
    float edge=relayLine(lateral+.37*radius,.35,aa);
    float brass=light*(.77+.23*smoothstep(.07,.48,lum));
    float3 metal=float3(.127,.089,.060)+float3(.75,.565,.224)*brass;
    metal+=float3(.42,.39,.27)*edge;
    metal+=float3(.20,.20,.18)*relayLine(lateral-.78*radius,.23,aa);
    if (!boom) {
        // Brass pole tips and the recessed steel sleeve above each pivot.
        float sleeve=relayLine(lengthToFoot-4.55,1.13,aa);
        metal=mix(metal,float3(.185,.213,.263)*(.64+light)+.23*edge,sleeve*.82);
        metal+=float3(.33,.27,.14)*relayLine(lengthToFoot-5.62,.21,aa);
        metal*=1.-.47*relayLine(cap-2.14,.32,aa);
        metal+=float3(.32,.31,.22)*relayLine(cap-.92,.42,aa);
    }
    float rim=relayLine(joint-.77,.086,.38*aa);
    float hub=1.-smoothstep(.72-.22*aa,1.+.22*aa,joint);
    float3 bearing=float3(.151,.172,.216)*(.63+light)+float3(.57,.49,.34)*rim;
    bearing+=float3(.56,.61,.67)*relayLine(joint,.28,.24*aa);
    metal=mix(metal,bearing,.81*hub);
    // The live pixels may contain either a dark red palette reference or
    // the already remapped house paint. Keep all other metallic areas warm.
    float3 hue=live/peak;
    float dye=max(team.r,max(team.g,team.b));
    float reference=smoothstep(.62,.795,hue.r-max(hue.g,hue.b));
    bool amber=team.r>=team.g*.98 && team.g>team.b*1.25 && team.g>team.r*.50;
    float error=length(hue-team/max(.02,dye));
    float match=1.-(amber ? smoothstep(.019,.063,error) : smoothstep(.17,.48,error));
    float colored=smoothstep(.20,.53,1.-min(hue.r,min(hue.g,hue.b)));
    float mask=dye>.03 ? max(reference,match*colored) : 0.;
    float3 enamel=team*(.43+.43*light+.20*edge)+float3(.25,.28,.32)*rim+.08*edge;
    float3 paint=mix(metal,enamel,mask);
    float weight=best*smoothstep(limit,limit+.85,abs(d));
    weight*=mix(.79,.94,mask)*smoothstep(.027,.11,peak);
    return mix(live,saturate(paint),weight);
}
)metal"
