// SPDX-License-Identifier: GPL-3.0-or-later
// Registered normal GACSPH chamber and two active side housings.
R"metal(
inline float chamberBand(float q,float r,float aa) {
    return 1.-smoothstep(max(0.,r-aa),r+aa,abs(q));
}
inline float chamberGroove(float x,float pitch) {
    return abs(x-pitch*round(x/pitch));
}
// The cover pivots as it opens. At each step, fit its projected lip
// to the centre of the original continuous team stripe in each column.
// Outside its measured span, leave the fixed shell and platform alone.
inline float chamberLip(float2 p,uint phase) {
    float4 c;
    float2 span;
    switch (phase) {
    case 2:  c=float4(61.88,-2.76,-4.50,-2.00); span=float2(44,112); break;
    case 3:  c=float4(52.13,-11.34,-2.94,-.31); span=float2(41,109); break;
    case 4:  c=float4(38.77,-19.65,1.90,2.64); span=float2(37,101); break;
    case 5:  c=float4(23.66,-21.60,11.75,3.79); span=float2(34,95); break;
    case 6:  c=float4(11.82,-14.88,19.38,.39); span=float2(31,86); break;
    case 26: c=float4(11.03,-14.00,20.33,.34); span=float2(31,86); break;
    case 27: c=float4(21.15,-21.11,13.59,3.00); span=float2(34,93); break;
    case 28: c=float4(32.65,-22.22,5.98,3.41); span=float2(37,99); break;
    case 29: c=float4(43.21,-18.41,.70,1.97); span=float2(40,105); break;
    case 30: c=float4(52.04,-12.61,-2.75,.41); span=float2(42,109); break;
    case 31: c=float4(58.88,-6.63,-3.71,-1.03); span=float2(45,112); break;
    case 32: c=float4(64.26,-.91,-4.44,-2.22); span=float2(46,114); break;
    default: c=float4(68.49,3.69,-4.25,-3.61); span=float2(47,115); break;
    }
    if (p.x<span.x-3. || p.x>span.y+4.) return 999.;
    float t=(p.x-68.)/32.;
    float y=c.x+t*(c.y+t*(c.z+t*c.w));
    float slope=(c.y+t*(2.*c.z+3.*c.w*t))/32.;
    return (p.y-y)*rsqrt(1.+slope*slope);
}
// The two A caps are small exposed cylinders and their original
// bright flashes. The larger cap is nearest the left-hand condenser.
inline float3 chamberCap(float2 point,float aa,float3 live) {
    bool rear=point.x>53.;
    if (rear ? point.y>14. : point.x>23. || point.y<28.) return live;
    float2 q=point-(rear ? float2(60.53,6.22) : float2(11.24,37.62));
    float2 local=float2(q.x*.8944+q.y*.4472,q.y*.8944-q.x*.4472);
    float2 span=rear ? float2(8.45,6.21) : float2(12.32,7.68);
    float2 v=local/span;
    float highlight=exp2(-32.*(v.y+.48)*(v.y+.48));
    float collar=chamberBand(abs(local.x)-span.x*.67,.53,aa);
    float gasket=chamberBand(abs(local.x)-span.x*.53,.62,aa);
    float3 metal=float3(.45,.49,.57)*(.62-.31*v.y+.13*v.y*v.y-.36*gasket);
    float3 nickel=float3(.87,.93,1.)*(.58*highlight+.22*collar);
    float tone=max(live.r,max(live.g,live.b));
    float mixin=.57*smoothstep(.023,.17,tone)*(1.-smoothstep(.57,.89,tone));
    return mix(live,saturate(metal+nickel+.15*live),mixin);
}
inline float3 chamberPaint(float2 point,uint phase,float2 px,float3 live,float3 team,float3 palette) {
    if (phase>=46u || any(point<0.)) return live;
    float aa=clamp(.59*max(px.x,px.y),.17,.66);
    float level=max(live.r,max(live.g,live.b));
    if (level<.021) return live;
    bool enamel=palette.r>.086 && max(palette.g,palette.b)<.12*palette.r;
    // All violet, cyan and white discharges retain their real colour
    // and intensity. A blue house is still allowed a lit enamel rim.
    if (!enamel && (max(palette.g,palette.b)>.83 || max(live.g,live.b)>.83 ||
                    palette.b-max(palette.r,palette.g)>.16 ||
                    live.b-max(live.r,live.g)>.16 ||
                    (palette.g-palette.r>.19 && palette.b>.43) ||
                    (live.g-live.r>.19 && live.b>.43))) return live;
    if (phase>=34u) {
        if (any(point>=float2(69.,46.)) || enamel) return live;
        return chamberCap(point,aa,live);
    }
    if (any(point>=float2(128.,82.))) return live;

    // Invert the projected arch at (39.3,35.8). Each rib is an
    // ellipse of radii 26.3 and 33.33 on the same isometric plane.
    // Centre displacement along the guide is (depth, .5*depth).
    float2 q=point-float2(39.3,35.8);
    float2 p=float2(q.x,q.y+.5*q.x);
    constexpr float2 invR=float2(1./26.3,1./33.33);
    constexpr float2 metric=invR*invR;
    float mid=dot(p,metric)/(metric.x+metric.y);
    float2 b=(p-mid)*invR;
    float d=mid+sqrt(max(0.,(1.-dot(b,b))/(metric.x+metric.y)));
    float2 normal=(p-d)*invR;
    float tangent=normal.x*.55-normal.y*.83;
    bool pivot=phase<7u || phase>25u;
    float travel=pivot ? chamberLip(point,phase) : d-(phase==7u ? 17.7 : 16.35);
    bool lip=pivot && abs(travel)<5.4;
    float nearRail=point.y-.5*point.x;
    float farRail=point.y+.5*point.x;
    bool nearFoot=point.x<46. && nearRail>44.;
    bool farFoot=point.x>94. && farRail>99.;
    bool floorPlate=point.y>68. && point.x>=45.;
    float3 metal=float3(.352,.392,.46);
    float3 glint=float3(.924,.959,1.);
    float bright=0.,shadow=0.,light=1.,mixAmount=.67;
    if (!lip && (nearFoot || farFoot || floorPlate)) {
        // Rail flanges, a recessed runner and bevelled plate edges.
        // Keep the animated discharge spreading across the apron.
        if (phase>=7u && phase<=25u && !enamel && !nearFoot && level>.35) return live;
        float strip=nearFoot ? nearRail-49.55 : farFoot ? farRail-113.7 : point.y-74.1;
        float along=floorPlate ? point.x : point.x+(nearFoot?.5:-.5)*point.y;
        float pair=abs(strip);
        float seam=chamberGroove(along-3.,12.);
        shadow=.56*chamberBand(strip,2.5,aa)+.32*chamberBand(pair-5.63,.49,aa);
        bright=.39*chamberBand(pair-3.08,.63,aa)+.22*chamberBand(pair-6.37,.45,aa);
        bright+=.43*chamberBand(length(float2(seam,pair-3.31)),.74,aa);
        light=.89+.26*chamberBand(strip+2.,2.6,aa)-.36*smoothstep(3.8,6.7,strip);
        mixAmount=nearFoot ? .73 : .54;
    } else if (lip) {
        float band=abs(travel);
        shadow=.44*chamberBand(band-3.93,.55,aa)+.18*chamberBand(travel-1.89,.68,aa);
        bright=.43*chamberBand(travel+2.6,.64,aa)+.24*chamberBand(travel-3.03,.53,aa);
        light=.78+.34*smoothstep(-2.,2.7,-travel);
        float reflection=point.x-.34*point.y-49.;
        bright+=.28*exp2(-.006*reflection*reflection);
    } else if (d<23. || abs(travel)<5.4) {
        // The polished back hoop stays fixed. Its inner shutter and
        // trim can slide right up to the throat of the active chamber.
        float rim=d<11. ? d-4.18 : pivot ? d-16.35 : travel;
        float band=abs(rim);
        float tooth=chamberGroove(26.3*normal.x-33.33*normal.y,5.85);
        float rimEdge=chamberBand(band-3.61,.67,aa);
        shadow=.49*chamberBand(band-4.65,.59,aa)+.21*chamberBand(rim-2.63,.50,aa);
        bright=.45*rimEdge+.24*chamberBand(rim+2.16,.50,aa);
        bright+=.34*chamberBand(length(float2(tooth,rim+2.8)),.59,aa);
        light=.76+.45*saturate(-normal.y)+.13*saturate(-normal.x);
        float reflection=tangent-.27+.041*rim;
        bright+=.41*exp2(-49.*reflection*reflection);
        if (enamel) {
            shadow+=.30*chamberBand(tooth,.44,aa);
            bright+=.18*chamberBand(tooth-.82,.36,aa);
        }
    } else {
        // Exposed inner energy field is the original effect. Only
        // shade the closed or partially retracted metal cover.
        if (travel>4.9 || (phase>=7u && phase<=25u)) return live;
        float seam=chamberGroove(d-4.18,10.68);
        light=.75+.46*saturate(-normal.y);
        shadow=.34*chamberBand(seam,.61,aa);
        bright=.17*chamberBand(seam-1.03,.53,aa);
        float edge=tangent-.19+.014*travel;
        bright+=.25*exp2(-41.*edge*edge);
        mixAmount=.54;
    }
    float3 finish;
    if (enamel) {
        float peak=max(team.r,max(team.g,team.b));
        if (peak<.05) return live;
        float sheen=saturate(.43*level+.43*palette.r+.14);
        float coat=sheen*light*(1.-.62*shadow);
        finish=team*(coat/peak)+glint*min(.34*bright,.17*coat);
    } else {
        float shade=.52+.86*level;
        finish=metal*shade*light*(1.-shadow)+glint*bright;
        mixAmount*=smoothstep(.021,.115,level);
    }
    return mix(live,saturate(finish),mixAmount);
}
// The darkest blue in the live discharge (index 199) can lose most of
// its saturation at the packed frame's centre tap. Confirm it on the
// live surface too, so that cool grey steel keeps its relief.
inline bool chamberIndigo(float3 mid,float3 palette) {
    float blue=palette.b-max(palette.r,palette.g);
    bool fringe=blue>.102 || (blue>.047 && palette.r-palette.g>.028);
    return mid.b>.205 && mid.b<.46 && mid.b>2.*max(mid.r,mid.g) &&
           abs(mid.r-mid.g)<.024 && fringe;
}
inline bool chamberLight(float3 c) {
    bool arc=c.b>.16 && c.b-max(c.r,c.g)>.116 && abs(c.r-c.g)<.056;
    bool cyan=min(c.g,c.b)>.44 && abs(c.g-c.b)<.10 && min(c.g,c.b)-c.r>.19;
    bool pale=min(c.g,c.r)>.61 && c.b+.015>=max(c.g,c.r);
    return arc || cyan || pale;
}
inline float3 chamberTap(texture2d<float> surface,texture2d<float> map,uint instance,
                         int2 pos,float3 fallback) {
    if (any(pos<0) || pos.x>=int(surface.get_width()) || pos.y>=int(surface.get_height()) ||
        pos.x>=int(map.get_width()) || pos.y+32>=int(map.get_height())) return fallback;
    float4 hit=surface.read(uint2(pos));
    if (uint(round(hit.a*255.))!=144u || !chamberLight(hit.rgb)) return fallback;
    uint2 stamp=uint2(round(map.read(uint2(pos)).zw*255.));
    return stamp.x+((stamp.y&15u)<<8)==instance ? hit.rgb : fallback;
}
// Interpolate chroma only at discharge edges inside the same actor.
// Project the change onto the constant-luma plane and limit it to the
// RGB cube. This leaves white peaks, dark cut-outs and coverage intact.
inline float3 chamberDisplay(texture2d<float> surface,texture2d<float> map,uint instance,
                            float2 pix,float2 point,uint phase,float2 px,
                            float3 live,float3 team,float3 palette) {
    float3 finish=chamberPaint(point,phase,px,live,team,palette);
    if (!instance || phase>=34u || any(point<0.) || any(point>=float2(128.,82.)) ||
        any(pix<0.) || pix.x>=float(surface.get_width()) || pix.y>=float(surface.get_height()) ||
        (palette.r>.086 && max(palette.g,palette.b)<.12*palette.r)) return finish;
    int2 pos=int2(pix);
    float4 mid=surface.read(uint2(pos));
    if (uint(round(mid.a*255.))!=144u) return finish;
    if (chamberIndigo(mid.rgb,palette)) return live;
    if (phase<4u || phase>29u || !chamberLight(mid.rgb) || any(finish!=live)) return finish;
    float2 f=fract(pix)-.5;
    float2 w=abs(f);
    if (max(w.x,w.y)<.04 || any(live<0.) || any(live>1.)) return finish;
    float3 h=chamberTap(surface,map,instance,pos+int2(f.x<0.?-1:1,0),mid.rgb);
    float3 v=chamberTap(surface,map,instance,pos+int2(0,f.y<0.?-1:1),mid.rgb);
    float3 shift=(h-mid.rgb)*w.x+(v-mid.rgb)*w.y;
    if (dot(shift,shift)<.000025) return finish;
    // The HD tap has already interpolated part of the edge. Correct the
    // residual chroma toward the measured transition only once. Avoid
    // converting a change in brightness to a stripe of a different hue.
    shift+=.70*(mid.rgb-live);
    shift-=dot(shift,float3(.24,.67,.09));
    // The final lighting pass drives its halo from the strongest channel.
    // Hold that channel as well as luma, and keep the others below it.
    float peak=max(live.r,max(live.g,live.b));
    float3 direction=peak==live.b ? float3(.67,-.24,0.) :
                     peak==live.g ? float3(.09,0.,-.24) : float3(0.,.09,-.67);
    shift=direction*(dot(shift,direction)/dot(direction,direction));
    float3 extent=select(live,peak-live,shift>0.);
    float3 bounds=extent/max(abs(shift),float3(.00001));
    float amount=min(.72,min(bounds.r,min(bounds.g,bounds.b)));
    float3 change=amount*shift;
    float3 next=live+change;
    float3 gain=max(mid.rgb,next)*(1.-next)-max(mid.rgb,live)*(1.-live);
    float error=abs(dot(gain,float3(.24,.67,.09)));
    return saturate(live+change*min(1.,.007/max(error,.0001)));
}
)metal"
