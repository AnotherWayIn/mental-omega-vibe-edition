// SPDX-License-Identifier: GPL-3.0-or-later
// Include inside the Metal source after luma(). The site's actual bib owns
// coverage, clipping, traffic and occlusion. All lengths are native pixels.
R"metal(
inline float rampBand(float d,float halfWidth,float aa) {
    // Difference of two filtered edges keeps narrow lips quiet at 1:1.
    return smoothstep(-aa,aa,d+halfWidth)-smoothstep(-aa,aa,d-halfWidth);
}
inline float rampPhase(float d,float pitch) {
    return d-pitch*floor(d/pitch+.5);
}
inline float rampSeam(float d,float aa) {
    return .092*rampBand(d-.56,.31,aa)-.144*rampBand(d+.21,.41,aa);
}
inline float3 rampRail(float3 bed,float d,float w,float aa,float3 paint) {
    // Recess, painted shoulder and narrow skylight along the sunward edge.
    float profile=saturate(.52+.48*d/w);
    float3 finish=paint*(.55+.52*profile);
    finish+=float3(.37,.386,.41)*rampBand(d-.43*w,min(.44,.29*w),aa);
    float3 channel=mix(bed,float3(.056,.064,.08),rampBand(d,w+.85,aa));
    return mix(channel,finish,rampBand(d,w,aa));
}
inline float3 rampApron(float a,float b,float aa,float3 albedo,float lum) {
    float u=rampPhase(a+4.,17.6);
    float v=rampPhase(b-3.,18.);
    float seam=rampSeam(u,aa)+rampSeam(v,aa);
    float nail=rampBand(abs(u)-6.7,.45,aa)*rampBand(abs(v)-7.,.48,aa);
    return albedo*(.82+.39*saturate(lum*1.6)+.003*(u-v))+.61*seam+.16*nail;
}
inline float3 rampRunway(float a,float b,float aa,float3 team,float lum) {
    // GG AIRF BB. Four interrupted centre bars, recessed shoulders and six
    // short red/house-colour clamps on the near edge of the airstrip.
    float side=abs(a-104.25);
    float joint=rampPhase(b+.25,25.);
    float wear=rampBand(side-7.35,2.6,3.1)+.45*rampBand(side-14.3,1.2,2.);
    float shade=.305+.136*(lum-.30)-.044*wear+.024*rampBand(side,18.,7.);
    shade+=.28*rampSeam(joint,aa)+.27*rampSeam(side-14.8,aa);
    float3 asphalt=shade*float3(.955,.994,1.063);
    float3 shoulder=rampApron(a,b,aa,float3(.236,.251,.26),lum);
    asphalt=mix(asphalt,shoulder,smoothstep(21.9-aa,21.9+aa,side));
    asphalt+=rampSeam(side-22.,aa)+.12*rampBand(side-20.88,.38,aa);
    float dash=rampBand(a-104.18,1.02,aa)*rampBand(rampPhase(b+57.87,41.2),8.02,aa);
    asphalt=mix(asphalt,float3(.747,.763,.769)*(.85+.28*lum),dash);
    float edge=max(abs(b-1.)-73.6,side-27.7);
    asphalt=mix(asphalt,float3(.083,.093,.111),smoothstep(-aa,aa,edge));
    asphalt+=.145*rampBand(edge+.81,.36,aa);
    float stop=rampBand(rampPhase(b-16.25,30.),1.16,aa);
    float d=a-134.27+stop*.83;
    asphalt=rampRail(asphalt,d,1.05+.82*stop,aa,team*.89);
    asphalt+=float3(.69,.58,.34)*stop*rampBand(a-132.3,.49,aa);
    return asphalt;
}
inline float3 rampConcrete(bool factory,float a,float b,float aa,float3 team,float lum) {
    // Soviet aprons are the same pale pre-cast concrete. The refinery's
    // short paired curbs end well before the far lip of its loading pad.
    float end=factory ? 83.1 : 49.4;
    float c=factory ? b-.18+.178*(a-72.) : b+2.22+.36*(a-28.);
    float side=abs(c);
    float3 bed=rampApron(a,b,aa,float3(.484,.469,.428),lum);
    float rubber=rampBand(side-8.8,2.2,1.95);
    float3 deck=float3(.618,.61,.578)*(.87+.21*lum-.17*rubber);
    deck+=.58*rampSeam(a-end+12.,aa)+.41*rampSeam(c,aa);
    deck-=.105*rampBand(side-12.25,.84,aa);
    bed=mix(bed,deck,rampBand(c,14.2,aa));
    float arm=factory ? rampBand(a-72.48,9.84,aa) :
                        rampBand(a-(c<0. ? 29.94 : 26.2),5.92,aa);
    float rail=side-(factory ? 15.76 : 17.5);
    float3 enamel=rampRail(bed,-rail,c<0. ? 1.69 : 1.29,aa,team);
    bed=mix(bed,enamel,arm);
    bed=mix(bed,rampRail(bed,end-a,.93,aa,float3(.67,.606,.435)),
            rampBand(c,18.5,aa));
    return bed;
}
inline float3 rampBrassCap(float3 bed,float2 p,float aa,bool crushed) {
    // The original eight-pixel drum has a convex lid and two brass
    // hoops. Project each band around its front face. The rear one is
    // bent to the right in the second drawing of YZWEAPBB.
    if (p.x< -6. || p.x>9. || p.y< -4. || p.y>14.) return bed;
    float bend=crushed ? 1.-smoothstep(.5,10.,p.y) : 0.;
    p-=float2(2.93,2.21)*bend;
    float across=clamp(p.x*.247,-1.,1.);
    float arc=sqrt(max(0.,1.-across*across));
    float y=p.y-arc*1.69;
    float sky=.23+.54*arc-.24*across;
    float spec=rampBand(p.x+1.43,.68,aa);
    float face=rampBand(p.x,3.97,aa);
    float profile=rampBand(y-4.27,4.90,aa);
    float3 steel=float3(.113,.096,.089)+sky*float3(.21,.182,.149)
                 +spec*float3(.24,.206,.156);
    float3 gold=float3(.85,.534,.102)*sky+spec*float3(.43,.418,.261);
    float hoop=max(rampBand(y-1.16,1.15,aa),rampBand(y-6.72,.93,aa));
    float3 drum=mix(steel,gold,hoop);
    drum+=float3(.273,.229,.141)*(rampBand(y-.5,.35,aa)+rampBand(y-6.19,.43,aa))*arc;
    drum*=1.-.44*rampBand(y-3.22,.57,aa);
    bed*=1.-.38*rampBand(y-9.02,1.,aa)*rampBand(p.x,4.45,aa);
    bed=mix(bed,drum,face*profile);
    float r=length(float2(p.x,p.y*2.23));
    float3 cap=mix(float3(.982,.687,.204),float3(1.,.967,.771),
                   saturate(.86-.032*dot(p+1.,p+1.)));
    cap+=float3(.18,.16,.134)*rampBand(r-3.55,.42,aa);
    cap*=1.-.24*bend;
    bed=mix(bed,float3(.22,.128,.056),rampBand(r,4.53,aa));
    return mix(bed,cap,rampBand(r,3.92,aa));
}

inline float3 rampEpsilon(bool factory,float2 point,float a,float b,float aa,float lum,bool hit) {
    float3 bed=rampApron(a,b,aa,float3(.275,.212,.139),lum);
    constexpr float3 brass=float3(.72,.46,.152);
    if (factory) {
        // Carved steel kerb around the surviving dock. Keep the
        // centreline and guide rails in the original landing plane.
        float bevel=a-83.32;
        float edge=b-29.76;
        float3 paving=rampApron(a,b,aa,float3(.336,.283,.219),lum);
        float3 kerb=float3(.114,.087,.062)+
                    float3(.322,.266,.186)*rampBand(bevel+.42,.65,aa);
        bed=mix(paving,kerb,smoothstep(-1.5-aa,-.97+aa,bevel));
        bed+=.65*rampSeam(edge,aa);
        float c=b+16.93+.093*(a-74.);
        float side=abs(c);
        float3 centre=float3(.564,.542,.498)*(.88+.24*lum);
        centre+=.043*rampBand(a-75.,1.9,1.2);
        centre+=.48*rampSeam(a-77.,aa)-.066*rampBand(side-8.,1.76,1.34);
        float3 lane=mix(bed,centre,rampBand(c,14.82,aa));
        lane=rampRail(lane,side-15.2,.92,aa,brass*.81);
        lane=rampRail(lane,81.54-a,1.05,aa,brass*.87);
        bed=mix(bed,lane,rampBand(c,17.3,aa));
        bed+=.55*rampSeam(b-28.,aa);
        bed=rampBrassCap(bed,point-float2(66.,1.65),aa,hit);
        bed=rampBrassCap(bed,point-float2(78.98,27.02),aa,false);
    } else {
        float c=b+2.92+.163*(a-57.);
        float side=abs(c);
        float cleat=rampPhase(a-49.3,6.24);
        float3 track=float3(.243,.225,.205)+rampSeam(cleat,aa);
        track+=float3(.284,.231,.176)*rampBand(cleat-1.39,.75,aa);
        bed=mix(.78*bed,track,rampBand(c,6.6,aa));
        bed=rampRail(bed,side-7.54,1.27,aa,brass);
        bed+=.14*rampBand(side-10.48,.51,aa);
        bed=mix(bed,bed*.52,smoothstep(63.4,65.2,a));
    }
    return bed;
}
inline float3 rampBays(bool twin,float a,float b,float aa,float lum) {
    // Allied single lane and the pair of Foehn roll-out tracks. The middle
    // spine on the latter lines up with the divider between the doors.
    float c=twin ? b-1.54+.12*(a-58.) : b-3.4+.14*(a-62.);
    float end=twin ? 62.6 : 68.18;
    float side=abs(c);
    float lane=twin ? side-6.97 : c;
    float3 bed=rampApron(a,b,aa,twin ? float3(.14,.151,.18) : float3(.226,.238,.247),lum);
    float3 panel=float3(.383,.398,.436)*(.77+.45*lum);
    float teeth=rampPhase(a,3.64);
    panel+=.78*rampSeam(teeth,aa)-.079*rampBand(abs(lane)-(twin ? 3.73 : 8.36),1.16,aa);
    bed=mix(bed,panel,rampBand(c,14.68,aa));
    float track=twin ? min(side,abs(side-14.04)) : abs(side-14.75);
    bed=mix(bed,float3(.129,.143,.16),rampBand(track,2.06,aa));
    bed=mix(bed,float3(.63,.675,.73),rampBand(track,1.03,aa));
    bed=mix(bed,rampRail(bed,end-a,.87,aa,float3(.57,.58,.55)),rampBand(c,16.16,aa));
    return bed;
}
inline float3 rampOre(bool allied,float a,float b,float aa,float3 team,float lum) {
    // Both conveyors run downhill between enamel buffers. Their elevated
    // rails project at a different slope from the flat supporting slab.
    float c=allied ? b-6.1+.34*(a-75.) : b-3.29+.399*(a-60.);
    float side=abs(c), end=allied ? 96.03 : 66.91;
    float3 bed=rampApron(a,b,aa,allied ? float3(.235,.233,.219) : float3(.161,.172,.19),lum);
    float3 slat=float3(.493,.542,.61)*(.70+.32*lum);
    slat+=rampSeam(rampPhase(a-1.,4.47),aa);
    slat+=.23*rampBand(c,allied ? 4.65 : 1.38,aa);
    float width=allied ? 11.48 : 8.1;
    bed=mix(bed,slat,rampBand(c,width,aa));
    bed=rampRail(bed,side-width+.96,.9,aa,float3(.51,.534,.56));
    float stop=allied ? rampBand(a-75.33,6.6,aa) : rampBand(a-58.67,9.33,aa);
    float bumper=side-(allied ? 18.52 : 10.95);
    bed=mix(bed,rampRail(bed,-bumper,allied ? 2.92 : 1.44,aa,team),stop);
    if (allied) {
        float warning=rampBand(a-84.85,1.01,aa)+rampBand(a-89.41,1.01,aa);
        bed=mix(bed,float3(.922,.683,.186),warning*rampBand(side-19.,4.82,aa));
    }
    return mix(bed,rampRail(bed,end-a,.77,aa,float3(.409,.448,.49)),rampBand(c,width+1.29,aa));
}
// A worn recess with a chipped outer edge and an exposed metal lip. All
// coordinates are on the floor plane. The ash, split, and glint stay fixed
// to the original contact while scrolling, and fade at coarse footprints.
inline float3 rampStrike(float3 bed,float2 offset,float2 radii,float aa,float lum,float amount) {
    float2 p=offset/radii;
    float edge=dot(p,p);
    if (edge>=1.6) return bed;
    float grit=abs(rampPhase(offset.x+.78*offset.y,5.8))*.063
              -abs(rampPhase(offset.y-.32*offset.x,7.2))*.052;
    float detail=1.-smoothstep(.72,1.94,aa);
    float d=edge+grit*detail;
    float ash=1.-smoothstep(.20,1.34,d);
    float pit=1.-smoothstep(.01,.74,d);
    float split=offset.x+.39*offset.y+abs(rampPhase(offset.y+.93,6.2))*.72-1.1;
    float cut=rampBand(split,.52,aa)*ash;
    float light=rampBand(split-.95,.39,aa)*ash;
    float rim=rampBand(d-.49,.092,max(.086,aa*.16))*saturate(.39-p.x);
    float3 soot=mix(bed,bed*float3(.51,.376,.286),ash);
    float3 charred=float3(.092,.076,.063)+float3(.48,.349,.196)*lum*.36;
    soot=mix(soot,charred,pit*.78);
    soot*=1.-.59*cut;
    soot+=float3(.21,.156,.095)*(light+.72*rim)*detail;
    return mix(bed,soot,amount);
}
inline float3 rampDamage(uint cell,float3 bed,float a,float b,float aa,float lum) {
    // The two patches on GGAIRFBB frame 1 straddle the two inner dashes.
    // Preserve the centreline at both ends and the house-coloured curb.
    float2 ab=float2(a,b);
    if (cell==29u) {
        bed=rampStrike(bed,ab-float2(103.,-30.),float2(20.,28.),aa,lum,.92);
        return rampStrike(bed,ab-float2(104.,25.),float2(17.,21.),aa,lum,.84);
    }
    // The steel slats and buffer paint survive the broken side slabs.
    if (cell==18u) return rampStrike(bed,ab-float2(65.,-29.),float2(21.,21.),aa,lum,.92);
    if (cell==105u) return rampStrike(bed,ab-float2(42.,-26.),float2(16.,17.),aa,lum,.79);
    if (cell==20u) return rampStrike(bed,ab-float2(63.,9.),float2(7.,13.),aa,lum,.65);
    if (cell==106u) return rampStrike(bed,ab-float2(55.,15.),float2(10.,14.),aa,lum,.75);
    // Pre-cast concrete. A broad oil burn covers the Soviet loading pad,
    // while the factory's discharge lane has a fractured left shoulder.
    if (cell==48u) return rampStrike(bed,ab-float2(39.,-1.),float2(17.,15.),aa,lum,1.);
    if (cell==50u) return rampStrike(bed,ab-float2(55.,-33.),float2(19.,18.),aa,lum,.93);
    if (cell==79u) return rampStrike(bed,ab-float2(78.,-16.),float2(14.,22.),aa,lum,.98);
    // YGRIREFNBB has exactly the same indexed picture in both states.
    return bed;
}
inline float3 rampSurface(uint cell,float2 point,float2 px,float3 original,float3 team,bool hit) {
    float2 xy=point;
    float a=.5*xy.x+xy.y,b=.5*xy.x-xy.y;
    float aa=clamp(.63*(.5*px.x+px.y),.32,1.95);
    float lum=luma(original);
    float3 dye=any(team>0.) ? saturate(team) : original;
    float3 paint;
    if (cell==29u) paint=rampRunway(a,b,aa,dye,lum);
    else if (cell==48u || cell==50u) paint=rampConcrete(cell==50u,a,b,aa,dye,lum);
    else if (cell==77u || cell==79u) paint=rampEpsilon(cell==79u,xy,a,b,aa,lum,hit);
    else if (cell==20u || cell==106u) paint=rampBays(cell==106u,a,b,aa,lum);
    else if (cell==18u || cell==105u) paint=rampOre(cell==18u,a,b,aa,dye,lum);
    else return original;
    if (hit) paint=rampDamage(cell,paint,a,b,aa,lum);
    // Preserve the live shadows and contact shading at the very darkest
    // edges. Geometry, registration and elapsed time never enter the tint.
    float visibility=smoothstep(.004,.107,lum);
    if (cell==79u) visibility=max(visibility,.86*smoothstep(.004,.032,lum));
    return mix(original,saturate(paint),.92*visibility);
}
// The original factory base covers a few rows of the separate pavement
// at the threshold. The bevel on the polished door stops a little earlier.
// Continue the lane beneath the bevel in the pavement's own coordinates.
// The caller supplies only exposed samples owned by this exact base.
inline float3 factoryThreshold(uint cell,float2 size,float2 point,float2 px,bool hit,
                               float3 team,float3 original,float3 ground) {
    float2 pivot,extent;
    float end,centre,span;
    switch (cell) {
        case 20u:
            extent=float2(199.,hit ? 133. : 128.);
            pivot=float2(113.,hit ? 89. : 84.);
            end=67.; centre=3.4; span=28.; break;
        case 50u:
            extent=hit ? float2(182.,171.) : float2(178.,174.);
            pivot=float2(90.,hit ? 125. : 127.);
            end=63.; centre=0.; span=41.; break;
        case 79u:
            extent=hit ? float2(194.,165.) : float2(177.,155.);
            // The visible crop can omit the last row and the damaged
            // frame's low detached fragments. Its pivot stays fixed.
            if (size.y==154.) extent.y=154.;
            pivot=float2(hit ? 125. : 108.,92.);
            end=73.; centre=-23.; span=37.; break;
        case 106u:
            extent=hit ? float2(200.,151.) : float2(199.,150.);
            pivot=hit ? float2(120.,111.) : float2(119.,110.);
            end=56.; centre=1.54; span=33.; break;
        default: return ground;
    }
    if (any(size!=extent)) return ground;
    float2 lane=point-pivot;
    float a=.5*lane.x+lane.y;
    float side=abs(.5*lane.x-lane.y-centre);
    // Follow the sloping shoulders. Never extend into the terrain at the
    // outer corners or fill cutouts higher on the side walls.
    float depth=end-a;
    if (side>span || depth< -3. || depth>10.+.5*max(0.,side-18.)) return ground;
    float3 bed=rampSurface(cell,lane,px,max(original,float3(.117)),team,hit);
    return bed*(.61+.36*smoothstep(-6.,.8,-depth));
}
// The host must already have a live matching pavement fragment. Test the
// exact drawing before translating it back to the healthy pivot axes.
// Never stretch a cropped frame across the original lane or exit.
inline float3 registeredRamp(uint cell,float2 size,float2 point,float2 px,float3 original,float3 team,bool hit,bool joint=false) {
    if (any(point<0.) || any(point>=size) || (all(original==0.) && !joint)) return original;
    float2 expected;
    switch(cell) {
        case 18u: expected=hit ? float2(117.,61.) : float2(123.,63.); if(hit)point.x+=6.; break;
        case 20u: expected=float2(94.,48.); break;
        case 29u: expected=float2(210.,105.); break;
        case 48u: expected=float2(63.,36.); break;
        case 50u: expected=hit ? float2(105.,54.) : float2(104.,56.); if(hit)point+=float2(-1.,2.); break;
        case 77u: expected=float2(80.,39.); break;
        case 79u: expected=hit ? float2(92.,69.) : float2(91.,64.); if(hit)point.y+=1.; break;
        case 105u: expected=hit ? float2(86.,42.) : float2(87.,44.); break;
        case 106u: expected=float2(84.,43.); break;
        default: return original;
    }
    if (any(size!=expected)) return original;
    // Use a muted base only after both the world draw and the final
    // display prove an interior black palette joint of this exact ramp.
    float3 base=joint && all(original==0.) ? float3(.132,.119,.101) : original;
    return rampSurface(cell,point,px,base,team,hit);
}
inline float3 loadingRamp(uint cell,float2 size,float2 point,float2 px,float3 original,float3 team) {
    return registeredRamp(cell,size,point,px,original,team,false);
}
inline float3 damagedLoadingRamp(uint cell,float2 size,float2 point,float2 px,float3 original,float3 team) {
    return registeredRamp(cell,size,point,px,original,team,true);
}
// These two sites own a finished ground drawing rather than a separate
// loading lane. Take the lit, team-coloured atlas result after remapping.
// CAAIRP shares image 31 with the Allied Runway at a different size.
inline bool damagedGroundPose(uint4 info,float2 size) {
    return info.y==48u && info.z==0u && info.w==1u &&
        ((info.x==31u && all(size==float2(209.,109.))) ||
         (info.x==92u && all(size==float2(114.,61.))));
}
inline float3 damagedGroundPaint(float3 paint,uint cell,float2 point,float2 px,float3 original) {
    float2 ab=float2(.5*point.x+point.y,.5*point.x-point.y);
    float aa=clamp(.63*(.5*px.x+px.y),.32,1.95);
    float lum=luma(original);
    if (cell==31u) {
        // GGHPADBB frame 1 has two blast beds across the centreline.
        // The bright thresholds and long enamelled edges survive the hit.
        if (abs(ab.x-106.)>24. || abs(ab.y)>64.) return paint;
        float3 bed=rampStrike(paint,ab-float2(106.,-31.),float2(21.,29.),aa,lum,.98);
        bed=rampStrike(bed,ab-float2(105.,22.),float2(18.,25.),aa,lum,.88);
        float fade=rampBand(ab.x-106.,21.,3.)*rampBand(ab.y,59.,5.);
        return mix(paint,bed,fade);
    }
    if (cell==92u) {
        // NZTBNKBB frame 1. Two scored opposing tracks flank the centre
        // joint. Leave the house border and the separate lid actor alone.
        float inside=max(abs(ab.x-58.)-23.,abs(ab.y+1.)-20.);
        if (inside>=1.) return paint;
        float3 bed=rampStrike(paint,ab-float2(44.,8.),float2(11.,18.),aa,lum,.98);
        bed=rampStrike(bed,ab-float2(72.,-9.),float2(12.,14.),aa,lum,1.);
        float split=ab.x+.52*ab.y-59.+.72*abs(rampPhase(ab.y,6.8));
        float chip=rampBand(split,.58,aa);
        float light=rampBand(split+1.09,.46,aa);
        bed=bed*(1.-.62*chip)+light*float3(.115,.089,.052);
        return mix(paint,bed,1.-smoothstep(-2.,1.,inside));
    }
    return paint;
}
)metal"
