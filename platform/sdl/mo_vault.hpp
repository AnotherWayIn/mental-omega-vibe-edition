// SPDX-License-Identifier: GPL-3.0-or-later
// Included between Metal literals. Only the undamaged FAWEAP plate.
R"metal(
// A and B have independent clocks. Values are the two actual actor
// frames plus one. An absent actor leaves the corresponding plate alone.
inline float3 vaultLights(float3 paint,float2 point,uint arch,uint doors,float2 px) {
    if (arch>0u && arch<=6u && point.x>24. && point.x<67. && point.y>18. && point.y<82.) {
        // Centres and axes of the glass teeth in the registered painting.
        // The two lower housings hide the wheel between y=58 and y=75.
        // Pick one socket only. There is no per-pixel loop over the rim.
        float4 lens;
        float2 span;
        float sign=1.;
        if (point.y>58.) {
            if (point.y<74.5 || point.x>27.55) return paint;
            float row=clamp(round((point.y-78.16)*.5),-1.,1.);
            lens=float4(26.37,78.16+2.*row,0.,1.);
            span=float2(.72,.39);
            sign=row<0. ? -1. : 1.;
        } else if (point.y>52.68) {
            lens=float4(28.88,55.94,1.,0.); span=float2(.91,.81);
        } else if (point.y>46.14) {
            lens=float4(29.41,49.43,1.,-.06); span=float2(1.84,.88); sign=-1.;
        } else if (point.y>40.10) {
            lens=float4(30.13,42.96,.98,.21); span=float2(2.32,1.10);
        } else if (point.y>35.) {
            lens=float4(33.31,37.57,.99,.11); span=float2(2.28,.96); sign=-1.;
        } else if (point.y>30.12) {
            lens=float4(37.04,32.52,1.,.10); span=float2(2.25,.94);
        } else if (point.x<43.25) {
            lens=float4(41.01,28.06,.96,.28); span=float2(1.89,1.08); sign=-1.;
        } else if (point.x<48.45) {
            lens=float4(46.14,25.14,.78,.62); span=float2(1.72,1.05);
        } else if (point.x<52.55) {
            lens=float4(50.38,22.95,.28,.96); span=float2(1.41,.87); sign=-1.;
        } else if (point.x<57.51) {
            lens=float4(55.14,21.84,.47,-.88); span=float2(2.04,1.02);
        } else if (point.x<62.24) {
            lens=float4(60.08,21.78,.23,-.97); span=float2(2.00,1.27); sign=-1.;
        } else {
            lens=float4(64.38,25.39,.23,.97); span=float2(1.89,1.18);
        }
        float2 q=point-lens.xy;
        if (dot(q,q)>9.) return paint;
        float2 local=float2(dot(q,lens.zw),dot(q,float2(-lens.w,lens.z)));
        float2 r=abs(local)-span+.55;
        float d=length(max(r,0.))+min(max(r.x,r.y),0.)-.55;
        float aa=clamp(.57*max(px.x,px.y),.17,.62);
        if (d>=aa+.61) return paint;
        // Neighbouring emitters are half a tooth pitch apart. Advance
        // by a sixth pitch from the crown towards the bottom on each
        // pose, keeping the moving highlight inside the fitted glass.
        float turn=(arch==1u ? 1. : arch==4u ? -1. : arch==2u || arch==6u ? .5 : -.5);
        float advance=arch==2u || arch==3u ? .8660254 : arch>=5u ? -.8660254 : 0.;
        float2 tangent=point.y>40. ? float2(.08,-.99) :
                       point.y>26.7 ? float2(.69,-.72) : float2(.97,-.21);
        float a=clamp(dot(q,tangent)*.52,-.82,.82);
        float pulse=saturate(.5+.5*sign*(turn*(1.-.48*a*a)-advance*a));
        // Fit the green excess of the six source poses. The final two
        // lose light at the foot of the original wheel as it turns out
        // of sight. Here those diodes remain painted, so fade them too.
        float power=arch==1u ? .9154 : arch==2u ? 1. : arch==3u ? .9301 :
                    arch==4u ? .8607 : arch==5u ? .638 : .575;
        float lamp=(.12+.88*pulse)*power;
        float core=1.-smoothstep(-.69-aa*.68,-.08+aa*.26,d);
        float cover=1.-smoothstep(-aa,aa,d);
        float halo=1.-smoothstep(-.12,aa+.61,d);
        float3 tint=mix(float3(.069,.53,.41),float3(.36,1.10,.99),core);
        float3 glass=float3(.025,.089,.081)+tint*lamp;
        float3 gleam=float3(.21,.25,.23)*core*(.73+.27*turn)*lamp*lamp;
        float3 base=paint+float3(.011,.061,.054)*halo*lamp*(1.-saturate(paint));
        return mix(base,saturate(glass+gleam),cover*.91);
    }
    if (doors>0u && doors<=4u && point.x>134. && point.x<175. && point.y>79. && point.y<107.) {
        // B is two grey moving insets, not the green door-frame strips.
        // Unskew their face planes and sweep a narrow reflection across
        // each of the paired bevels. The factory emblem is between them.
        bool left=point.x<155.;
        float2 q=point-(left ? float2(138.70,100.75) : float2(170.85,85.40));
        q.y+=q.x*.465;
        float2 halfSize=left ? float2(2.91,3.44) : float2(2.75,3.31);
        float aa=clamp(.58*max(px.x,px.y),.17,.62);
        float edge=max(abs(q.x)-halfSize.x,abs(q.y)-halfSize.y);
        if (edge>=aa) return paint;
        float2 t=q/halfSize;
        // Opposing phase of the two original castings. The fourth
        // coefficient preserves the small independent brightness drift.
        float4 k;
        if (left) {
            k=doors==1u ? float4(-.376,.474,.545,.73) : doors==2u ? float4(.32,-.351,.344,.622) :
              doors==3u ? float4(.266,-.314,-.259,-.494) : float4(-.096,.06,-.607,-.958);
        } else {
            k=doors==1u ? float4(.755,-.294,-.42,-.27) : doors==2u ? float4(-.384,-.268,-.34,-.90) :
              doors==3u ? float4(.593,.235,-.265,-.262) : float4(-.331,.032,.534,1.245);
        }
        float ridge=abs(t.x)-.44;
        float facet=(1.-smoothstep(.04,.34+aa*.16,abs(t.y+ridge)))*1.7-.42;
        float slope=dot(k.xy,t)+k.z*(2.4*t.x*t.y+facet);
        float light=(k.w+10.5*slope)/255.;
        float mask=1.-smoothstep(-aa,aa,edge);
        return saturate(paint+float3(.91,.985,1.06)*clamp(light,-.124,.124)*mask);
    }
    return paint;
}
)metal"
