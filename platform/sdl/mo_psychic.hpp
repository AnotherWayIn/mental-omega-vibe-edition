// SPDX-License-Identifier: GPL-3.0-or-later
// Concatenate after "using namespace metal" in the MSL program.
R"metal(
// Signed registered offset, then exact crop size. Neither the damaged
// loop nor its shadow bank can select these normal poses.
constant short4 psychicBounds[]={
    short4(-25,-120,49,118),short4(-24,-120,47,117),short4(-22,-119,44,115),
    short4(-24,-118,44,113),short4(-25,-118,46,114),short4(-24,-118,46,115),
    short4(-23,-118,47,115),short4(-24,-118,48,115),short4(-25,-118,47,115),
    short4(-25,-118,45,114),short4(-24,-118,44,113),short4(-23,-118,45,114),
    short4(-24,-118,47,115),short4(-25,-118,48,116),short4(-25,-118,47,115),
    short4(-23,-117,44,113),short4(-21,-117,43,112),short4(-22,-117,45,113),
    short4(-24,-119,47,116),short4(-25,-120,47,118),short4(-25,-120,48,118),
    short4(-24,-121,48,118),short4(-22,-121,46,117),short4(-21,-121,43,116),
    short4(-23,-121,44,118),short4(-24,-121,47,119)
};
constant float2 psychicHeading[]={
    float2(1.0000000,0.0000000),float2(0.9709418,0.2393157),float2(0.8854560,0.4647232),
    float2(0.7485107,0.6631227),float2(0.5680647,0.8229839),float2(0.3546049,0.9350162),
    float2(0.1205367,0.9927089),float2(-0.1205367,0.9927089),float2(-0.3546049,0.9350162),
    float2(-0.5680647,0.8229839),float2(-0.7485107,0.6631227),float2(-0.8854560,0.4647232),
    float2(-0.9709418,0.2393157),float2(-1.0000000,-0.0000000),float2(-0.9709418,-0.2393157),
    float2(-0.8854560,-0.4647232),float2(-0.7485107,-0.6631227),float2(-0.5680647,-0.8229839),
    float2(-0.3546049,-0.9350162),float2(-0.1205367,-0.9927089),float2(0.1205367,-0.9927089),
    float2(0.3546049,-0.9350162),float2(0.5680647,-0.8229839),float2(0.7485107,-0.6631227),
    float2(0.8854560,-0.4647232),float2(0.9709418,-0.2393157)
};
inline bool psychicSize(uint stage,float2 size) {
    if (stage>=26u) return false;
    return all(size==float2(psychicBounds[stage].zw));
}

// Test a single upright's cap and sleeve in the rotating assembly. Keep
// the nearest one where two project to the same point. The uprights are
// asymmetric, hence the measured rest positions instead of a pentagon.
inline void psychicPost(thread float2 &best,float2 p,float2 h,float2 rest) {
    float2 local=p-float2(dot(h,rest),.5*dot(float2(-h.y,h.x),rest));
    if (abs(local.x)>3.86 || local.y< -1.85 || local.y>23.5) return;
    if (local.y<14. && abs(local.x)>3.20) return;
    if (local.y<0. && dot(local*float2(1.,2.),local*float2(1.,2.))>11.9) return;
    if (local.y<best.y) best=local;
}

inline float psychicGleam(float u,float aa) {
    return 1.-smoothstep(.03,.37+aa*.52,abs(u));
}

inline float3 psychicPaint(float2 point,uint stage,float2 px,float3 live,float3 team) {
    if (stage>=26u || any(point<0.) || any(point>=float2(psychicBounds[stage].zw))) return live;
    float3 color=saturate(live);
    float high=max(color.r,max(color.g,color.b));
    if (high<.012) return live;
    // Each arm, hoop, finial and team pennant keeps its engine silhouette.
    float2 p=point+float2(psychicBounds[stage].xy)+float2(.62,0.);
    float2 h=psychicHeading[stage];
    float aa=clamp(max(abs(px.x),abs(px.y)),.2,1.8);
    float warm=smoothstep(.02,.135,color.r-color.b)*smoothstep(.01,.075,color.g-color.b);
    float light=dot(color,float3(.213,.715,.072));

    // Tapered split finial. Register both passing curves in the projected
    // turn, keeping the original visible half at their crossing.
    if (p.y< -82.) {
        float s=clamp(p.y+117.,0.,35.);
        float turn=h.x+h.y;
        float spine=mix(-1.90,-.04,saturate(s/15.));
        spine+=2.81*smoothstep(14.,27.,s)-2.09*smoothstep(27.,35.,s);
        float hook=-4.72+1.34*smoothstep(17.,35.,s);
        float a=p.x-spine*turn,b=p.x-hook*turn;
        bool second=s>14. && abs(b)<abs(a);
        float width=second ? (.42+1.44*smoothstep(14.,32.,s)) :
                             (.68+1.54*smoothstep(0.,23.,s));
        float u=clamp((second?b:a)/width,-1.,1.);
        float roundness=sqrt(max(0.,1.-u*u));
        float flash=psychicGleam((u+.42)*width,aa);
        float3 silver=float3(.49,.522,.571)*(.31+.46*roundness-.17*u);
        silver+=float3(.27,.25,.215)*flash;
        silver+=float3(.20,.132,.035)*warm;
        return mix(live,saturate(silver*(.63+.68*light)),.73);
    }

    // The red enamel in the indexed original is a house remap, not an
    // extra gold fitting. Use the already lit colour and its own hue.
    float teamHigh=max(team.r,max(team.g,team.b));
    if (p.y> -51.) {
        float3 hue=color/high;
        float3 owner=teamHigh>.01 ? team/teamHigh : hue;
        float reach=length(hue-owner);
        float sat=1.-min(hue.r,min(hue.g,hue.b));
        if (teamHigh>.01 && min(owner.r,min(owner.g,owner.b))>.79 && sat<.22) return live;
        float match=1.-smoothstep(.20,.52,reach);
        if (sat>.56 && (match>.10 || sat>.89)) {
            float facing=saturate(.5-.022*p.x);
            float raised=.075+.12*facing;
            float3 enamel=mix(hue,owner,.32*match)*min(1.,high*1.15+raised);
            enamel+=float3(.106,.108,.118)*smoothstep(.65,1.,high);
            return mix(live,saturate(enamel),smoothstep(.56,.82,sat)*.84);
        }
    }

    // The suspended bowl has a bright rolled rim over a dark faceted
    // skirt. Stay off the moving coloured vanes which pass in front of it.
    if (p.y> -34.) {
        float r=p.x/21.3;
        float z=sqrt(max(0.,1.-r*r));
        float rim=p.y+31.55-10.85*z;
        float reflect=psychicGleam(7.*(r+.46),aa);
        float3 steel=float3(.29,.30,.34)*(.44+.46*z-.24*r+.28*reflect);
        steel*=.72+.68*smoothstep(.05,.34,light);
        steel+=float3(.14,.088,.005)*warm;
        float glint=psychicGleam(.78*rim,aa);
        float3 lip=mix(float3(.81,.83,.86),float3(1.,.79,.42),.34+.56*warm);
        steel=mix(steel,lip,glint*(.54+.46*light));
        float body=(1.-smoothstep(.88,1.,abs(r)))*smoothstep(-3.,-.68,rim);
        body*=smoothstep(7.,10.,-p.y)*smoothstep(.025,.16,light);
        if (body>.0) return mix(live,saturate(steel),body*.72);
    }

    // Gold filigree and moving hoops follow the live colour mask. The
    // inner face, far half of the hoops and collar retain their shadows.
    float3 gold=color*float3(1.23,1.175,1.075)+float3(.07,.037,.006);
    gold+=float3(.11,.13,.13)*smoothstep(.55,.91,high);
    float3 material=mix(color,saturate(gold),.85*warm);
    if (p.y>= -43. || abs(p.x)>17.) return material;

    float2 best=float2(0.,100.);
    float2 pp=p+float2(0.,73.91);
    psychicPost(best,pp,h,float2(.085,13.028));
    psychicPost(best,pp,h,float2(13.112,.704));
    psychicPost(best,pp,h,float2(5.536,-11.857));
    psychicPost(best,pp,h,float2(-7.897,-9.853));
    psychicPost(best,pp,h,float2(-12.490,1.988));
    if (best.y>24.) return material;
    // Orthographic cylinder. The end is an ellipse, and the foot and
    // collar wrap around the sleeve with that same projected curvature.
    float radius=best.y>14. ? 3.72 : 3.17;
    float u=clamp(best.x/radius,-1.,1.);
    float z=sqrt(max(0.,1.-u*u));
    float drop=best.y-.5*radius*z;
    float stripe=psychicGleam((u+.60)*radius,aa);
    float edge=psychicGleam((u-.84)*radius,aa);
    float3 gunmetal=float3(.259,.279,.32)*(.33+.48*z-.25*u);
    gunmetal+=float3(.27,.283,.307)*stripe+float3(.135,.12,.092)*edge;
    float collar=psychicGleam(drop-14.45,aa);
    gunmetal*=1.-.36*psychicGleam(drop-13.62,aa);
    gunmetal+=float3(.48,.449,.392)*collar;
    float cap=length(float2(best.x,2.*best.y));
    float3 nickel=float3(.65,.684,.73)*(.92-.19*u);
    nickel+=float3(.224,.19,.132)*psychicGleam(cap-2.46,aa);
    nickel*=.74+.26*smoothstep(.15,1.24,cap);
    float cone=1.-smoothstep(3.05-aa*.66,3.05+aa*.66,cap);
    float3 steel=mix(gunmetal,nickel,cone);
    float fade=smoothstep(0.,aa,radius-abs(best.x));
    fade*=1.-smoothstep(16.,22.,drop);
    fade*=1.-smoothstep(.32,.86,warm);
    // At the rear, leave the turning finial and central ornament in front.
    float back=smoothstep(1.,5.,best.y-pp.y);
    fade*=1.-back*(1.-smoothstep(4.4,8.6,abs(p.x)));
    return mix(material,saturate(steel*(.84+.29*smoothstep(.05,.65,light))),.87*fade);
}
)metal"
