// SPDX-License-Identifier: GPL-3.0-or-later
// Include after damageArt and mo_processing.hpp. Only live processor
// tokens with a verified damaged base have bit 12 of the bank X address.
R"metal(
constant uchar oreBrokenHeights[]={169,171,174,173,171,175,179,180,180,179,174,169};
inline uint orePose(uint flags,float2 dim,thread uint &n,thread uint &load,
                    thread float2 &origin,thread float2 &span) {
    if (flags<74u || flags>232u || (flags&1u)) return 0u;
    uint k=(flags-8u)>>1;
    if (k<45u) {
        if (any(dim!=float2(110.,101.))) return 0u;
        n=(k-33u)%3u; load=(k-33u)/3u;
        origin=float2(16.,26.);
        span=float2(127.,128.);
        return 48u;
    }
    if(k<77u) {
        n=(k-45u)%8u; load=(k-45u)/8u;
        if (any(dim!=(load ? float2(45.) : float2(128.,87.)))) return 0u;
        span=float2(156.,123.);
        origin=load ? float2(95.,67.):float2(12.,25.);
        return 105u;
    }
    n=(k-77u)%12u; load=(k-77u)/12u;
    float row=float(oreBrokenHeights[n]);
    float extra=n==6u ? 1. : 0.;
    if (load==2u && dim.x==151.+extra) load=3u;
    if (dim.x!=extra+(load==3u ? 151.:load==2u ? 143.:140.) ||
        dim.y!=row+float(load==3u)) return 0u;
    origin=float2(4.-extra,119.-row);
    span=float2(149.,119.);
    return 77u;
}

__attribute__((noinline)) float3 wornOrePaint(texture2d<float> damage,sampler smp,
        uint flags,float2 xy,float2 size,float2 px,float3 live,float3 team,float3 ref) {
    uint n=0u,load=0u;
    float2 origin=0.,span=0.;
    uint cell=orePose(flags,size,n,load,origin,span);
    if (!cell || any(xy<0.) || any(xy>=size) || damageKey(damage,cell,span)!=1u)
        return live;
    float2 p=xy+origin;
    float aa=clamp(max(px.x,px.y)*.52,.17,.64);
    // Both kinds of rotor have the same socket. The damaged blades
    // have their own asymmetric sweep. Keep that silhouette and preserve
    // the live expression of the bent tips and house-painted bearing.
    if (cell==77u && p.y<19. && p.x<48.) {
        float3 cap=millHead(p+float2(0.,1.),n,ref,live,team,aa);
        return mix(cap,live,.155*smoothstep(9.,34.,-p.y));
    }
    if (any(p<0.) || any(p>=span)) return live;
    float4 ink=damageArt(damage,smp,cell,p/span,px/span);
    if (ink.a<=.06) return live;
    // The same enamel threshold and silver shoulder as plate type 1.
    float3 coat=ink.rgb/ink.a;
    float v=coat.r-min(coat.g,coat.b);
    float enamel=smoothstep(.12,.43,(coat.r-max(coat.g,coat.b))/max(.035,coat.r))*
        smoothstep(.03,.13,v)*smoothstep(.52,.81,(coat.r-coat.g)/max(.01,v));
    if (any(team>0.)) {
        float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
        coat=mix(coat,min(coat.g,coat.b)+dye*v*(1.24-.23*coat.r),enamel);
    }
    coat*=1.02*float3(.963,1.,1.057);
    coat+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(coat));
    float3 hot=float3(1.,.728,.277);
    float3 finish=coat;
    if (cell==48u) {
        // The damaged loop repeats a dithered drawing of the tank,
        // stack rim and chute. Only the stock and the belt move. The
        // original ore travels up the incline by about (-1,-2) per step.
        if (p.x>=68. && p.y>=67.) {
            float2 d=p-float2(73.,70.8);
            float2 uv=float2(dot(d,float2(.838,-.546)),dot(d,float2(.546,.838)));
            float step=float(n)/3.;
            if (abs(uv.x)<3.5 && uv.y>0. && uv.y<47.) {
                float k=smoothstep(0.,3.2,uv.y)*(1.-smoothstep(42.,47.,uv.y));
                // Three phases per ~6.5 px course. Stay inside the two
                // stationary guide rails and use the native silver flecks.
                float3 feed=millOre(coat,float2(uv.x,uv.y*.58),2.34,-step,float(load),ref,aa,false);
                finish=mix(coat,feed,k);
            }
            if (p.y>98.) {
                float2 pile=(p-float2(103.,112.))*float2(.88,1.72);
                float rim=length(pile);
                float glint=millBand(rim,7.2+1.62*float(load),aa);
                float fleck=millBand(fract((pile.x+pile.y)*.14+step)-.5,.102,.075);
                finish+=hot*glint*(.094*fleck+.126*smoothstep(.54,.94,luma(ref)));
                finish*=1.+glint*.079*(float(load)-1.);
            }
        }
    } else if (cell==77u) {
        // The mouth of the worn hopper is two pixels further east.
        float2 d=p-float2(113.72,85.60);
        float2 uv=float2(dot(d,float2(.670,-.742)),dot(d,float2(.742,.670)));
        if (uv.y>=0. && uv.y<31.) {
            float spanWeight=smoothstep(0.,3.,uv.y)*(1.-smoothstep(27.8,31.,uv.y));
            float3 feed=millOre(coat,uv,4.4,float(n)/6.,float(load),ref,aa,false);
            finish=mix(coat,feed,spanWeight);
        }
    } else if (p.x>=95. && p.y>=67.) {
        // Two polished rollers between the brass rails. Preserve their
        // steel when nearly empty. Higher ore levels cover both tracks.
        float2 d=p-float2(108.6,79.5);
        float2 uv=float2(dot(d,float2(.582,-.813)),dot(d,float2(.813,.582)));
        if (uv.y>=0. && uv.y<33.2) {
            float flow=float(n)*.125;
            float k=smoothstep(0.,2.5,uv.y)*(1.-smoothstep(30.,33.2,uv.y));
            float seam=millBand(uv.x,.47,aa);
            float shine=millBand(fract(uv.y/7.62-flow)-.5,.139,.082);
            float rail=millBand(abs(uv.x)-9.36,.66,aa);
            float3 feed=millOre(coat,uv,5.28,flow,float(load),ref,aa,true);
            finish=mix(coat,feed,k*(1.-seam*.54));
            finish+=hot*k*(rail*(.072+.154*shine)+.027*shine*millBand(uv.x,5.1,aa));
        }
    } else {
        // Only L1 carries the amber furnace openings and indicator
        // reflections. Keep the actual frame's light on the metal.
        float pulse=saturate(.17+1.24*luma(ref));
        float window=smoothstep(.045,.23,coat.r-coat.b)*smoothstep(.08,.3,coat.g);
        float glass=smoothstep(.055,.24,coat.b-coat.r)*smoothstep(.16,.42,coat.g);
        float wave=.5+.5*cos(.285*p.x-.084*p.y+float(n)*.785398163);
        float chute=p.y>=86. && p.x<=32. ? 1. : 0.;
        finish+=hot*window*(.057*wave+.147*pulse+chute*.058);
        finish+=float3(.025,.31,.38)*glass*(.18+.37*pulse);
    }
    return saturate(mix(live,mix(finish,coat,enamel),smoothstep(.06,.905,ink.a)));
}
)metal"
