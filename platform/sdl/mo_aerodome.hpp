// SPDX-License-Identifier: GPL-3.0-or-later
// Both the cropped body and the ground pass contain a piece of the same
// tarmac. Work in the complete 211 x 176 source drawing's coordinates.
// Do not expand either layer, paint the four aprons twice, or alter depth.
R"metal(
inline float aeroLine(float2 q,float2 end,float radius,float aa) {
    float2 d=q-end*saturate(dot(q,end)/dot(end,end));
    return 1.-smoothstep(radius-aa,radius+aa,length(d));
}
__attribute__((noinline)) float3 aerodomeField(float2 p,float2 px,float3 team,bool hit=false) {
    float aa=clamp(.61*(.5*px.x+px.y),.32,1.85);
    float a=.5*p.x+p.y, b=.5*p.x-p.y;
    float u=a-188.25;
    float crosswind=rampPhase(b+4.25,14.75);
    float groove=rampPhase(a-1.5,14.75);
    // Restrained variation in metal and concrete reads at 1x without
    // the moving checkerboard caused by high-frequency surface noise.
    float dirt=fract(dot(floor(p),float2(.35273,.61079)))-.5;
    float patina=.09*sin(.39*crosswind+.57*groove)+dirt*.15;
    float3 gold=float3(.836,.599,.244);
    float3 steel=float3(.74,.761,.802);
    float3 tar=float3(.146,.14,.15)+.024*dirt+.2*rampSeam(crosswind,aa);
    float3 apron=float3(.34,.268,.186)*(1.+patina)+.62*rampSeam(groove,aa)+.57*rampSeam(crosswind,aa);
    float nails=rampBand(abs(groove)-5.97,.35,aa)*rampBand(abs(crosswind)-5.95,.33,aa);
    apron+=steel*.30*nails;
    // Reflect the two buttresses in the side shoulders. Their contact
    // shadows and footplates end before any of the four blue discs.
    float foot=p.x<88. ? max(a-134.5,b+112.) : max(a-205.5,-b-21.);
    foot=max(foot,abs(p.x-105.)<61. ? 6. : -20.);
    float lit=smoothstep(-.3,5.,foot);
    apron*=.69+.31*lit;
    apron+=rampSeam(foot,aa)*.38+gold*.08*rampBand(foot+1.96,.41,aa);
    float bevel=max(-b-140.7,-a+131.85);
    apron*=.63+.37*smoothstep(-.32,2.93,-bevel);
    apron+=gold*.37*rampBand(bevel+1.7,.53,aa);
    // A short continuation of the white gangway leading to the hangar.
    float2 door=float2(p.x-130.,a-154.);
    float walk=max(abs(door.x)-9.32,door.y-8.8);
    float step=rampPhase(p.y+1.,4.);
    apron=mix(apron,steel*(.85+.09*patina+.83*rampSeam(step,aa)),
             1.-smoothstep(-aa,aa,walk));
    apron+=rampSeam(walk,aa);
    // Recessed graphite strip, two pale side rails, gold centre stripe.
    float shoulder=abs(u)-13.3;
    float along=max(-b-135.,b+27.);
    float field=max(shoulder,along);
    float3 pavement=mix(tar,apron,smoothstep(-aa,aa,field));
    pavement+=rampSeam(field,aa)*.8;
    float endcap=abs(b+81.)-54.1;
    pavement+=rampBand(endcap+.5,.51,aa)*rampBand(u,17.,aa)*gold*.73;
    float inside=abs(u)-17.1;
    float guide=max(abs(inside)-3.05,endcap);
    float3 rail=steel*(.82+.06*dirt+.035*inside+.5*rampSeam(crosswind,aa));
    pavement=mix(pavement,rail,1.-smoothstep(-aa,aa,guide));
    pavement+=1.1*rampSeam(guide,aa);
    pavement=mix(pavement,gold*.83,rampBand(u,.51,aa)*(1.-smoothstep(-aa,aa,along+.35)));
    float rim=max(u-30.2,max(-b-140.5,b+3.));
    pavement=mix(pavement,float3(.10,.074,.064),smoothstep(-.72-aa,-.72+aa,rim));
    pavement+=gold*rampBand(rim+1.85,.57,aa)*.67;
    if (hit) {
        // Both source rectangles cross these same streaks. Hold the
        // scorches to the decking and do not darken the touchdown discs.
        float2 near=(p-float2(89.,102.))/float2(34.,21.);
        float2 far=(p-float2(130.,105.))/float2(24.,18.);
        float zone=min(dot(near,near),dot(far,far));
        float stripe=rampPhase(.18*p.x+.48*p.y+.58*sin(p.y*.19),3.6);
        float drag=1.-smoothstep(.65,1.7,abs(stripe));
        float scorch=1.-smoothstep(.12,1.68,zone+.23*dirt);
        float abrasion=.115+.042*dirt+.051*drag+.32*scorch;
        pavement=pavement*(1.-abrasion)+float3(.059,.036,.022)*abrasion;
        pavement+=float3(.065,.045,.026)*smoothstep(.2,.4,dirt)*scorch;
    }
    // The four ring lights are supplied separately by YAAIRF_A. Centres
    // follow their measured 59 x 29 px spacing and the landing positions.
    float2 centre=float2(107.5,120.);
    if (u>0.) centre.x+=59.;
    if (b< -81.+(u>0. ? 14.75 : -14.75)) centre+=float2(-59.,29.);
    float2 v=p-centre;
    float2 pad=float2(v.x*.5+v.y,v.x*.5-v.y);
    float edge=max(abs(pad.x),abs(pad.y))-10.9;
    if (edge>5.) return saturate(pavement);
    float shadow=max(abs(pad.x-1.38),abs(pad.y+1.38))-11.8;
    pavement*=.57+.43*smoothstep(-.75,2.,shadow);
    float3 plate=steel*(.285+.055*patina-.005*pad.x+.002*pad.y);
    plate+=.06*rampSeam(abs(pad.y)-7.65,aa);
    plate=mix(plate,float3(.079,.066,.063),smoothstep(-1.06-aa,-1.06+aa,edge));
    plate+=gold*(.81-.014*pad.x)*rampBand(edge+1.,.60,aa);
    float2 disk=float2(.5*v.x,v.y);
    float r=length(disk);
    float3 dye=any(team>0.) ? team/max(.65,max(team.r,max(team.g,team.b))) : gold;
    plate=mix(plate,dye*(1.01-.029*disk.y)+.071+.08*patina,1.-smoothstep(6.05-aa,6.05+aa,r));
    plate=mix(plate,float3(.07,.06,.073),rampBand(r-6.42,.62,aa));
    plate+=steel*.47*rampBand(r-7.25,.32,aa);
    // Dark, forked navigation emblem foreshortened to the same projection.
    float fork=max(aeroLine(disk,float2(-5.3,3.35),.63,aa),
               max(aeroLine(disk,float2( .4,-4.46),.68,aa),
                   aeroLine(disk,float2( 4.25,-1.8),.66,aa)));
    plate=mix(plate,float3(.043,.041,.067),fork);
    float clamps=rampBand(abs(pad.x)-8.,.47,aa)*rampBand(abs(pad.y)-8.,.54,aa);
    plate+=steel*clamps;
    return saturate(mix(plate,pavement,smoothstep(-aa,aa,edge)));
}
)metal"
R"metal(
inline float3 aerodomeTower(float3 paint,float2 p,float2 px,uint mast,uint globe,uint row) {
    // Keep the facets and ribs of the illustrated glass. The filtered
    // violet pulse follows the original six rising / falling exposures.
    if (globe>0u && globe<=6u && p.y<40. && abs(p.x-131.)<32.) {
        float2 q=(p-float2(131.,19.2))/float2(30.15,19.45);
        float d=dot(q,q);
        float phase=float(min(globe-1u,7u-globe))*.333333;
        float glass=(1.-smoothstep(.88,1.05,d))*(1.-smoothstep(.068,.186,paint.r-paint.b));
        float panel=smoothstep(.046,.119,luma(paint));
        float3 shine=float3(.136,.128,.364)+float3(.127,.127,.161)*phase;
        float2 flare=q-float2(-.21-.13*phase,-.24);
        float lens=1.-smoothstep(.0,.5,dot(flare,flare));
        shine+=float3(.377,.362,.326)*lens*(.53+.47*phase);
        paint+=glass*(.038+.73*panel)*shine;
    }
    if (mast>0u && mast<=8u && p.y>26. && p.y<60. && abs(p.x-185.5)<9.) {
        // The eight blade phases run at a different rate to the globe.
        float x=p.x-185.5;
        float profile=sin(.78539816*float(mast-1u));
        float spec=rampBand(x-3.6*profile,.74,max(.38,px.x*.66));
        float cap=rampBand(p.y-44.5,11.,3.)*rampBand(x,6.,1.2);
        paint+=cap*spec*float3(.31,.34,.393)*smoothstep(.06,.28,luma(paint));
    }
    // Seven recessed lamps pulse outwards from above the door. Dark
    // stages 6..8 remain dark while other attachments keep moving.
    if (row>0u && row<=6u && abs(p.y-61.)<3. && abs(p.x-130.5)<26.) {
        float n=round((p.x-130.5)/7.75);
        float stage=float(row-1u)-abs(n);
        float bright=stage==0. ? .65 : stage==1. ? 1. : (stage<4.) ? .105 : 0.;
        float bulb=rampBand(p.x-130.5-7.75*n,1.06,max(.4,.65*px.x))*
                   rampBand(p.y-61.,.51,max(.4,.65*px.y));
        paint+=float3(.75,.82,1.)*bright*bulb;
    }
    return saturate(paint);
}
inline float3 aerodomePaving(float2 p,float2 px,float3 team,float3 original,bool damaged) {
    if (p.y<98.) return original;
    return aerodomeField(p,px,team,damaged);
}
inline float3 aerodomeBody(float3 paint,float2 p,float2 px,float3 team,bool hit=false) {
    // Blend at the bases of the parapet vents and the stair, before
    // reaching the two old inlaid diamonds on the painted upper runway.
    float approach=min(.5*p.x+p.y-141.,p.y-86.5-.34*max(0.,p.x-153.));
    // Ease the stair and tower plinths into the matching runway apron.
    float apron=min(p.y-123.-p.x*.118,43.-p.x);
    float east=min(p.y-94.5-.24*(p.x-182.),p.x-173.);
    approach=max(approach,max(apron,east));
    if (approach<=0.) return paint;
    return mix(paint,aerodomeField(p,px,team,hit),smoothstep(0.,3.,approach));
}
)metal"
