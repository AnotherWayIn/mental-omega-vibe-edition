// SPDX-License-Identifier: GPL-3.0-or-later
// The lip and glass move with the registered shell, never the screen
// clock. The game's own light passes above the metal in open positions.
R"metal(
// Two cylindrical actuators straddle the fixed and animated cuts.
// The same coordinate on either draw gives the same position on the rod.
inline float3 chamberJoint(float2 point,float2 px,float3 live,uint phase) {
    bool rear=point.x>42.;
    float2 q=point-(rear ? float2(60.53,6.22) : float2(11.24,37.62));
    float2 local=float2(q.x*.8944+q.y*.4472,q.y*.8944-q.x*.4472);
    float2 extent=rear ? float2(8.45,6.21) : float2(12.32,7.68);
    float2 dist=abs(local)-float2(extent.x-extent.y*.67,0.);
    float sdf=length(float2(max(0.,dist.x)*1.46,dist.y))-extent.y;
    if (sdf>1.) return live;
    float a=clamp(.51*max(px.x,px.y),.24,.71);
    float v=local.y/extent.y;
    float rim=local.x+1.1*v*v;
    float bevel=chamberBand(abs(rim)-extent.x*.56,.71,a);
    float seal=chamberBand(abs(rim)-extent.x*.72,.8,a);
    float clip=chamberBand(abs(rim)-extent.x*.39,.79,a);
    float ring=chamberBand(abs(rim)-extent.x*.47,.38,a);
    float3 metal=float3(.29,.32,.39)*(.79-.54*v+.17*clip-.6*seal);
    float sheen=.34*exp2(-21.*(v+.43)*(v+.43))+.09*exp2(-80.*(v-.72)*(v-.72));
    float collar=bevel*(.56-.34*v)+.35*ring+.16*clip;
    float3 coat=metal+float3(.83,.89,.98)*(sheen*(1.-.41*seal)+collar);
    float3 centre=float3(.068,.095,.13)+float3(.52,.74,.95)*sheen;
    float band=1.-smoothstep(.32,.32+a/extent.x,abs(rim)/extent.x);
    coat=mix(coat,centre,band);
    coat+=float3(.65,.82,1.)*(.6+.4*cos(.5236*float(phase)))*band
          *chamberBand(v+.02,.115,a/extent.y);
    coat*=1.-.62*smoothstep(-1.16,.63,sdf);
    return mix(live,saturate(coat),.97*(1.-smoothstep(-.46,.85,sdf)));
}
// Four flasher strips move through six measured states. The housing
// between the live strips is part of the fixed body on the layer below.
inline float3 chamberRails(float2 p,float2 px,float3 live,uint phase) {
    float u=dot(p,float2(.894427,-.447214));
    float v=dot(p,float2(.447214,.894427));
    if(v<4. || v>23.25 || u< -2.8 || u>17.) return live;
    uint k=v<8.72 ? 0u : v<14.09 ? 1u : v<19.01 ? 2u : 3u;
    constexpr float4 centre=float4(5.815,11.627,16.546,21.467);
    constexpr float4 start=float4(-1.12,-.67,4.7,7.83);
    constexpr float4 end=float4(8.72,11.4,12.3,15.43);
    float height=abs(v-centre[k]);
    float span=max(start[k]-u,u-end[k]);
    float a=clamp(.53*max(px.x,px.y),.23,.62);
    float edge=length(float2(max(span,0.),height));
    float rim=1.-smoothstep(1.38-a,1.52+a,edge);
    float3 back=float3(.12,.14,.18)*(.82+.54*chamberBand(height-1.85,.49,a));
    float3 bevel=float3(.50,.54,.59)*chamberBand(edge-1.01,.36,a);
    float3 hardware=back+bevel*.57;
    if (phase<6u) {
        constexpr float cycle[]={1.,1.,.78,.51,.38,1.};
        float power=cycle[(phase+6u-k)%6u];
        float filament=1.-smoothstep(.46-a,.55+a,edge);
        hardware+=float3(.82,.91,.99)*power*(filament*.73+.16*rim);
    }
    return mix(live,hardware,rim);
}
// Relative counts of field pixels on the sphere, apron and coils in
// each original pose. A stopped or reversed animation freezes/reverses
// the field too. No separate wall clock or extra simulation state.
inline float3 chamberEnergy(uint phase) {
    constexpr float3 pixels[]={
        float3(11,0,257),float3(19,0,237),float3(76,0,269),float3(40,8,425),
        float3(95,15,408),float3(152,13,282),float3(211,41,309),float3(200,73,413),
        float3(278,178,542),float3(250,227,599),float3(253,254,602),float3(625,296,640),
        float3(735,314,692),float3(760,341,684),float3(607,271,649),float3(579,143,537),
        float3(609,106,459),float3(604,140,504),float3(653,264,613),float3(1121,896,911),
        float3(1117,892,896),float3(1104,887,900),float3(1042,871,862),float3(954,858,788),
        float3(770,855,719),float3(738,766,661),float3(657,427,577),float3(373,99,550),
        float3(211,17,395),float3(55,12,398),float3(47,7,379),float3(76,0,318),
        float3(102,0,232),float3(19,0,237)};
    return saturate((pixels[phase]-float3(43.,12.,236.))/float3(1078.,884.,675.));
}
// The projected enamel rim occludes the field on the way up and down.
inline float chamberExposure(float2 pos,uint phase) {
    if (phase<7u || phase>=26u) return smoothstep(1.35,5.45,chamberLip(pos,phase));
    float2 q=pos-float2(39.3,35.8);
    float2 p=float2(q.x,q.y+.5*q.x);
    constexpr float2 invR=float2(1./26.3,1./33.33);
    constexpr float2 metric=invR*invR;
    float mid=dot(p,metric)/(metric.x+metric.y);
    float2 b=(p-mid)*invR;
    float d=mid+sqrt(max(0.,(1.-dot(b,b))/(metric.x+metric.y)));
    return smoothstep(16.75,22.15,d);
}
inline float3 chamberPulse(float2 pos,uint phase,float3 shell,float3 live,float3 palette) {
    float show=chamberExposure(pos,phase);
    if (show<.002) return shell;
    float3 energy=chamberEnergy(phase);
    float t=float(phase);
    float2 p=pos-float2(80.29,51.62);
    float radius=length(p*float2(1.,p.y>0.?1.96:1.));
    float ellipse=length(p*float2(1.,1.96));
    float glass=1.-smoothstep(18.6,20.2,radius);
    float bed=(1.-glass)*smoothstep(-7.6,1.5,p.y);
    float2 q=p*.051;
    float ripple=sin(radius*.73-t*1.91+sin(q.x*4.+t));
    float crest=chamberBand(ellipse-26.7-2.6*sin(1.3*t),.93,.85);
    float blue=energy.x*(.55+.2*ripple+.12*sin(.47*p.x+1.6*t-.18*p.y));
    float glow=exp2(-.011*dot(p+float2(2.,7.),p+float2(2.,7.)));
    float3 light=float3(.27,.38,1.)*(blue+energy.x*.41*glow)*glass;
    light+=float3(.36,.92,1.)*(.35+.58*glow+.12*ripple)*energy.x*energy.x*glass;
    light+=float3(.16,.62,1.)*sqrt(energy.y)*(.49+.64*crest+.23*ripple)*bed;
    light+=float3(.36,.58,1.)*(.27*energy.x+.42*energy.y)*exp2(-.004*(radius-20.)*(radius-20.));
    constexpr float2 tips[]={float2(45.5,48.7),float2(52.6,31.2),float2(69.8,20.7),float2(85.7,20.8)};
    constexpr float2 ends[]={float2(63.7,50.5),float2(67.4,40.),float2(75.,34.),float2(86.6,34.4)};
    // Form each discharge along a short local axis. Pins orbit only
    // within the original opening and the cover can hide them again.
    if (pos.x>32. && pos.x<105. && pos.y>9. && pos.y<61.) {
        float emission=sqrt(energy.z);
        float edge=0.,spark=0.;
        for(uint i=0u;i<4u;i++) {
            float2 u=pos-tips[i];
            float2 axis=ends[i]-tips[i];
            float span=rsqrt(dot(axis,axis));
            float along=saturate(dot(axis,u)*span*span);
            float2 off=u-along*axis;
            float wobble=(1.48*sin(.93*t+float(i)*3.74+11.1*along)+
                          .57*sin(2.19*t+25.*along))*along*(1.-along)*4.;
            float2 arc=off+wobble*float2(axis.y,-axis.x)*span;
            float d=dot(arc,arc);
            float core=dot(u,u);
            edge+=exp2(-.033*core)+.47*exp2(-.049*d);
            spark+=exp2(-.21*core)+emission*exp2(-1.55*d);
        }
        light+=float3(.53,.5,1.)*emission*edge+float3(.98,.99,1.)*spark*emission;
    }
    float3 field=shell+(1.-shell)*(1.-exp2(-light*float3(.94,1.20,2.11)));
    float violet=smoothstep(.064,.21,palette.b-max(palette.r,palette.g));
    float aqua=smoothstep(.14,.32,min(palette.b,palette.g)-palette.r);
    float peak=smoothstep(.62,.95,min(live.b,min(live.r,live.g)));
    float signal=max(peak,max(violet,aqua));
    field=mix(field,max(field,live),(.087+.04*peak)*signal);
    return mix(shell,field,show);
}
inline float3 chamberCover(texture2d<float> sheet,sampler smp,float2 pos,uint phase,
                           float2 px,float3 live,float3 team,float3 palette) {
    if (phase>=52u || any(pos<0.) || any(pos>=float2(128.,82.)) ||
        any(bytesAt(sheet,uint2(0u,1278u))!=uint4(161u,37u,2u,255u))) return live;
    if (phase>=46u) {
        if (any(pos>=float2(25.,17.))) return live;
        return chamberRails(pos,px,live,phase-46u);
    }
    if (phase>=34u) {
        if(any(pos>=float2(69.,46.)) || (palette.r>.086 && max(palette.g,palette.b)<.12*palette.r)) return live;
        return chamberJoint(pos,px,live,phase-34u);
    }
    uint step=phase==0u || phase==33u ? 0u : phase<=7u ? phase-1u :
              phase<26u ? 7u : phase-18u;
    float4 coat=assemblyTile(sheet,smp,955u+20u*step,5u,pos,px);
    bool pocket=pos.x>24. && pos.x<104. && pos.y>5. && pos.y<69.;
    bool skirt=phase>=8u && phase<=27u && pos.x>26. && pos.x<113. && pos.y>=66.;
    if (coat.a<.005 && !pocket && !skirt) return live;
    // Where the registered original owns a pixel beneath the raised
    // rim, a recessed casing fills the gap between the two components.
    float3 backing=live;
    if (coat.a<.99 && pocket) {
        float flute=chamberBand(chamberGroove(pos.x-.33*pos.y,4.),.62,.56);
        backing=float3(.077,.098,.147)*(.88+.48*flute+.18*sin(.43*pos.y));
    }
    if (skirt && coat.a<.99) {
        // The advancing field briefly clears the front plate. Keep
        // its native outer cut and carry light past the fixed rails.
        float2 off=(pos-float2(66.,48.1))*float2(1.,1.92);
        float dist=length(off);
        float wave=exp2(-.05*(dist-57.)*(dist-57.));
        float pulse=chamberEnergy(phase).y;
        float3 rail=float3(.085,.104,.15)+float3(.18,.21,.23)*chamberBand(dist-53.8,.76,.66);
        backing=mix(rail,live,.21)+float3(.095,.41,.52)*wave*pulse;
    }
    float3 shell=assemblyCoat(coat,team,backing);
    if (phase<=3u || phase>=30u) return shell;
    return chamberPulse(pos,phase,shell,live,palette);
}
)metal"
