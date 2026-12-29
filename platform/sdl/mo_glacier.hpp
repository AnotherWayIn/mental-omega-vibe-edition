// SPDX-License-Identifier: GPL-3.0-or-later
// Include between Metal literals. FAAVALTUR only, after the engine's
// alpha, depth and owner decisions on the original animated drawing.
R"metal(
// Each aiming direction has its own tight crop. The coordinates are
// relative to the original draw pivot on the 460 by 340 source canvas.
constant short4 glacierBounds[]={
    short4(-46,-42,94,91),short4(-47,-42,99,92),short4(-59,-40,114,90),short4(-76,-37,132,86),
    short4(-89,-33,144,81),short4(-99,-37,151,86),short4(-106,-41,156,90),short4(-111,-46,161,94),
    short4(-110,-50,158,97),short4(-110,-53,160,100),short4(-106,-57,156,105),short4(-98,-60,149,116),
    short4(-88,-62,142,125),short4(-75,-64,130,132),short4(-58,-65,112,137),short4(-50,-65,101,139),
    short4(-48,-64,94,138),short4(-52,-65,98,139),short4(-56,-65,115,137),short4(-57,-64,132,132),
    short4(-56,-63,144,126),short4(-53,-61,151,117),short4(-50,-58,156,106),short4(-51,-54,161,101),
    short4(-49,-50,159,98),short4(-51,-46,160,96),short4(-51,-42,156,92),short4(-52,-38,149,88),
    short4(-55,-34,142,82),short4(-56,-37,130,85),short4(-55,-41,112,90),short4(-51,-42,100,92)
};
struct GlacierHit {
    float3 middle,extent;
    float depth;
    uint part;
};
// Resolve just the nearest face of the fitted solids at this existing
// actor sample. All pieces share one basis. No depth or mask is written.
inline void glacierSlab(thread GlacierHit &h,float3 o,float3 inverse,float3 center,float3 radii,uint part) {
    float3 t=(center-o)*inverse, d=radii*abs(inverse);
    float3 lo=t-d,hi=t+d;
    float end=min(hi.x,min(hi.y,hi.z));
    if (end>h.depth && max(lo.x,max(lo.y,lo.z))<=end) {
        h.middle=center; h.extent=radii; h.depth=end; h.part=part;
    }
}
inline GlacierHit glacierFaces(float3 o,float3 eye) {
    GlacierHit h={float3(0.),float3(0.),-999.,0u};
    float3 inv=copysign(1./max(abs(eye),float3(.00001)),eye);
    // Coiled drum, top insulation and the forward baffle.
    glacierSlab(h,o,inv,float3(-7.9,0.,.9),float3(12.5,25.54,13.65),1u);
    glacierSlab(h,o,inv,float3(-8.,0.,14.55),float3(12.96,6.85,2.42),2u);
    glacierSlab(h,o,inv,float3(18.8,0.,1.31),float3(16.76,21.78,12.06),3u);
    glacierSlab(h,o,inv,float3(39.5,0.,2.96),float3(6.44,25.4,7.44),3u);
    // Low saddle and the heel blocks behind the drum.
    glacierSlab(h,o,inv,float3(-7.9,0.,-10.8),float3(23.2,36.86,8.8),4u);
    glacierSlab(h,o,inv,float3(-28.,0.,.1),float3(9.8,19.35,7.86),5u);
    for (int k=-1;k<=1;k+=2) {
        float s=float(k);
        // Split muzzle, paired armatures and side trunnions. The four
        // rails on the white outer cheeks rotate with the assembly.
        glacierSlab(h,o,inv,float3(70.5,s*12.45,1.86),float3(38.65,8.46,6.28),6u);
        glacierSlab(h,o,inv,float3(17.5,s*9.6,14.76),float3(18.7,4.18,3.7),7u);
        glacierSlab(h,o,inv,float3(-8.6,s*41.51,.45),float3(23.32,5.27,9.06),8u);
        glacierSlab(h,o,inv,float3(-35.59,s*12.98,3.44),float3(11.64,6.16,13.85),9u);
        glacierSlab(h,o,inv,float3(-40.64,s*12.52,38.5),float3(1.47,1.47,31.85),10u);
    }
    return h;
}
inline float glacierStrip(float offset,float radius,float aa) {
    return 1.-smoothstep(max(0.,radius-aa),radius+aa,abs(offset));
}
// Screen coordinates here refer to the engine-selected tight crop.
// The warm team paint and violet lamps are gated by the sampled
// reference palette, independently of the player's live house colour.
__attribute__((noinline)) float3 glacierPaint(float2 point,uint stage,float2 px,
                                             float3 live,float3 team,float3 palette,bool enclosed=false) {
    if (stage>=32u || any(point<0.) || any(point>=float2(glacierBounds[stage].zw))) return live;
    float high=max(live.r,max(live.g,live.b));
    // External outlines and shroud stay black. The two graphite box
    // sections can recover a surface only after opposite lit samples
    // have been proven on this exact draw by the live compositor.
    if (high<.021 && !enclosed) return live;

    float aa=clamp(.57*max(px.x,px.y),.18,.65);
    float2 uv=point+float2(glacierBounds[stage].xy)-float2(-.58,16.8);
    float angle=float(stage)*.19634954085;
    float c=cos(angle),s=sin(angle);
    float3 right=float3(-s,c,0.),down=float3(-.5*c,-.5*s,-.8660254);
    float3 eye=float3(-.8660254*c,-.8660254*s,.5);
    float3 o=uv.x*right+uv.y*down;
    GlacierHit h=glacierFaces(o,eye);
    bool mark=palette.r>.081 && max(palette.g,palette.b)<.38*palette.r;
    bool violet=palette.b>.77 && palette.b-max(palette.r,palette.g)>.19 &&
                min(palette.r,palette.g)>.39 && abs(palette.r-palette.g)<.11;
    if (!h.part) return live;
    float3 p=o+h.depth*eye, v=p-h.middle, gap=h.extent-abs(v);
    float bevel=h.part==1u ? 5.2 : h.part==6u ? 1.68 : 2.36;
    float3 weight=saturate(1.-gap/bevel);
    float3 n=normalize(copysign(max(weight*weight,float3(.0001)),v));
    float3 view=float3(dot(n,right),dot(n,down),dot(n,eye));
    float face=saturate(view.z);
    float rim=1.-face;
    float3 key=normalize(float3(-.51,-.72,.57));
    float diffuse=.58+.44*saturate(dot(view,key))+.19*saturate(-view.y);
    float3 ray=2.*face*view-float3(0.,0.,1.);
    float sheen=.39*pow(saturate(dot(key,ray)),19.)+
                .19*pow(saturate(dot(ray,float3(.79,-.34,.50))),15.)+
                .19*exp2(-84.*(ray.y+.28)*(ray.y+.28))+.17*rim*rim;
    float3 metal=float3(.305,.343,.395);
    float tone=.70+high*.48;
    float inset=0.,lip=0.,winding=0.;
    if (h.part==1u) {
        // Four coils. White nickel edges wrap the dielectric rings.
        float roll=p.x-2.05;
        float line=roll-6.31*round(roll/6.31);
        winding=glacierStrip(line,1.81,aa);
        lip=glacierStrip(abs(line)-2.37,.33,aa);
        inset=glacierStrip(abs(line)-3.08,.35,aa);
        tone*=.66+.46*winding;
    } else if (h.part==6u) {
        // Three individual fittings on each long rail. A polished land
        // separates each sleeve from the dark recessed channel.
        float shoe=min(abs(p.x-57.4),min(abs(p.x-78.),abs(p.x-94.87)));
        float cuff=glacierStrip(shoe,4.1,aa);
        float end=glacierStrip(p.x-106.45,2.55,aa);
        float rail=mix(v.z,v.y,abs(n.z));
        float slot=glacierStrip(rail,2.24,aa);
        lip=glacierStrip(shoe-3.72,.46,aa)+.77*glacierStrip(p.x-104.22,.58,aa);
        lip+=.72*glacierStrip(abs(rail)-3.7,.55,aa)*(1.-cuff);
        inset=(1.-cuff)*(1.-end)*slot;
        tone*=.75+.35*cuff+.23*end;
        winding=max(cuff,end);
    } else if (h.part==8u) {
        // Two recessed hub faces at either end of the roller bearing.
        float x=min(abs(p.x+.18),abs(p.x+17.17));
        float r=length(float2(x,p.z-3.25));
        float disc=glacierStrip(r,6.78,aa)*abs(n.y);
        float inner=glacierStrip(r,4.58,aa);
        inset=disc*(1.-inner);
        lip=abs(n.y)*(glacierStrip(r-6.23,.52,aa)+.53*glacierStrip(r-4.1,.37,aa));
        tone*=.74+.52*disc*inner;
    } else if (h.part==7u || h.part==9u) {
        float y=mix(v.z,v.y,abs(n.z));
        inset=.49*glacierStrip(abs(y)-2.65,.43,aa);
        lip=.67*glacierStrip(abs(y)-3.36,.37,aa);
        tone*=.89;
    } else if (h.part==10u) {
        lip=glacierStrip(p.z-67.4,.73,aa)+.57*glacierStrip(v.x*right.x+v.y*right.y+.53,.33,aa);
        tone*=.88;
    } else if (h.part==3u) {
        float y=abs(n.z)>.55 ? p.y : p.z;
        float band=abs(y-6.*round(y/6.));
        inset=glacierStrip(band-.77,.68,aa);
        lip=glacierStrip(band-2.45,.48,aa);
        tone*=.89;
    } else {
        tone*=h.part==4u ? .62 : .78;
        lip=.42*glacierStrip(abs(v.x)-h.extent.x+2.,.56,aa);
    }
    float relief=max(0.,1.-.53*inset+.36*lip);
    float3 nickel=float3(.88,.95,1.);
    float3 finish=metal*diffuse*tone*relief+nickel*(.9*sheen+.19*lip);
    float amount=.76;
    if (violet) {
        // The source alone places the four violet coils, terminal
        // openings and small induction windows on both gun barrels.
        float charge=.73+.22*winding+.13*diffuse;
        finish=mix(float3(.38,.32,.92),float3(.83,.81,1.),.29+.58*winding)*charge;
        finish+=nickel*(sheen*.58+.10*lip);
        amount=.82;
    } else if (mark) {
        float peak=max(team.r,max(team.g,team.b));
        if (peak<.045) return live;
        float3 enamel=team/peak;
        finish=enamel*max(.21,.50*high+.40*palette.r+.09)*diffuse*relief;
        float shine=min(.43*sheen+.085*lip,.21*max(finish.r,max(finish.g,finish.b)));
        finish+=nickel*shine;
        amount=.69;
    } else {
        // Preserve dark recesses and the white orientation marks.
        float white=smoothstep(.40,.81,high);
        finish=mix(finish,nickel*(.56+.36*diffuse)+.21*sheen,.78*white);
        // Recesses in the stationary end plate and the twin keel
        // stay dark. Let a narrow reflection trace the junction of
        // the two surfaces instead of leaving a flat, black square.
        if (high<.172) {
            float3 graphite=metal*diffuse*(.264+.61*high)*relief;
            graphite+=nickel*(.124*lip+.194*sheen+.051*rim*rim);
            finish=mix(graphite,finish,smoothstep(.024,.172,high));
        }
        if (h.part==10u && high<.025) return live;
    }
    return mix(live,saturate(finish),amount);
}
)metal"
