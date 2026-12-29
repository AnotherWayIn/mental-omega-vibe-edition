// SPDX-License-Identifier: GPL-3.0-or-later
// Registered original idle and harvesting sequences. Fit the same metal as
// the fixed building at its exact native position. The game still decides
// which layer, animation, load, palette and depth test produced this pixel.
R"metal(
inline float millBand(float distance,float radius,float aa) {
    return 1.-smoothstep(radius-aa,radius+aa,abs(distance));
}
inline float3 millHead(float2 p,uint n,float3 ref,float3 live,float3 team,float aa) {
    float x=p.x-24.76;
    float3 gold=float3(.87,.583,.199),silver=float3(.883,.92,.998);
    float l=luma(ref);
    float3 body;
    bool remap=ref.r>.09 && ref.g+ref.b<.025;
    // The lower gold socket, its diamond-shaped flange and the double
    // bearing are stationary. The tall vanes turn above this joint.
    if (p.y>-.45) {
        float d=p.y-.41*min(21.,abs(x));
        float edge=p.y+.43*abs(x);
        float seam=millBand(edge-14.15,.47,aa);
        float shine=millBand(edge-11.64,.49,aa)+.43*millBand(d+1.47,.39,aa);
        float side=x<0. ? .98:.76;
        body=gold*(.29+.87*l+.37*side-.036*p.y);
        if (remap || (edge>8. && edge<13.7 && d<10.6))
            body=team*(side*.82+l*.22)+.035;
        body+=shine*silver*.44-seam*.13;
        if (abs(x)<5.15 && p.y<5.) {
            float rounding=sqrt(saturate(1.-x*x/25.));
            body=mix(body,gold*(.25+.56*rounding-.048*x)+.43*silver*millBand(x+2.52,.56,aa),
                     millBand(x,4.37,aa));
        }
    } else if (p.y>-9.25) {
        float collar=p.y-.38*sqrt(max(0.,42.-x*x));
        body=gold*(.46+.54*l-.04*x)+silver*.59*millBand(x+2.65,.65,aa);
        body*=1.-.6*millBand(collar+6.35,.57,aa);
        body+=silver*.40*millBand(collar+7.65,.46,aa);
    } else {
        float spin=float(n)*.523598776;
        float2 ball=float2(x,(p.y+14.29)*1.22)/5.66;
        float r=length(ball);
        float gloss=length(ball-float2(-.268,-.345));
        float3 globe=silver*(.088+.5*max(0.,1.-r)+.68*millBand(gloss,.285,.2)+.26*l);
        globe+=gold*.54*millBand(r,.885,.09)*smoothstep(.47,.79,r);
        globe-=silver*(.39*millBand(r-.81,.115,.115));
        float bevel=abs(x)-6.65-.163*(p.y+38.);
        float facet=.5+.49*cos(x*1.53+p.y*.273+spin);
        float rim=millBand(bevel,.54,aa)+.81*millBand(abs(x)-1.14,.42,aa);
        float3 blades=gold*((.17+.58*facet+.80*l)*(.89-.019*x));
        blades+=silver*(.29*rim+.77*smoothstep(.61,.99,l));
        blades*=1.-.46*millBand(bevel+1.42,.47,aa);
        body=mix(blades,globe,1.-smoothstep(.94,1.12,r));
    }
    if (remap) body=team*(.38+.61*ref.r)+.11*body;
    return saturate(mix(body,live,.235));
}

// Keep the team enamel, lighting and normal-map scale continuous across
// the original holes in a drawing. Never sample a neighbouring slot.
inline float4 millSkin(texture2d<float> sheet,sampler smp,uint cell,float2 p,
                       float2 dims,float2 px,float3 team) {
    if (any(p<0.) || any(p>=dims)) return float4(0.);
    uint4 rect=bytesAt(sheet,uint2(cell,1279u));
    if (rect.z!=1u || rect.w!=255u || any(rect.xy==0u))return float4(0.);
    float2 radius=float2(rect.xy),centre=structureOrigin(sheet,cell);
    float2 reach=2.*radius*min(px/dims,.28);
    float2 bound=radius-.5-reach*.37;
    float2 at=centre+clamp((2.*p/dims-1.)*(radius-.5),-bound,bound);
    float4 ink=miniature(sheet,smp,at/3840.,reach/3840.);
    float3 c=ink.rgb/max(.004,ink.a);
    float v=c.r-min(c.g,c.b);
    float m=smoothstep(.12,.43,(c.r-max(c.g,c.b))/max(.035,c.r))*smoothstep(.03,.13,v);
    m*=smoothstep(.52,.81,(c.r-c.g)/max(.01,v));
    if (any(team>0.)) {
        float3 dye=team/max(.68,max(team.r,max(team.g,team.b)));
        c=mix(c,min(c.g,c.b)+dye*v*(1.24-.23*c.r),m);
    }
    c*=1.02*float3(.963,1.,1.057);
    c+=float3(.04,.038,.015)*smoothstep(.43,.76,luma(c));
    return float4(c,ink.a);
}
constant uchar millHeights[]={172,171,171,172,171,172,176,176,177,176,171,170};

// Return the placement in native coordinates. The four resource stock
// levels are separate tracks even when their original bounds match.
inline uint millRegistration(uint k,float2 dim,thread uint &n,thread uint &load,
                             thread float2 &origin,thread float2 &span) {
    if (k<16u) return 0u;
    if (k<24u) {
        n=k-16u;
        if (any(dim!=float2(100.,n ? 92.:130.))) return 0u;
        origin=float2(0.,141.-dim.y); span=float2(177.,154.);
        return 79u;
    }
    if (k<33u) {
        n=(k-24u)%3u; load=(k-24u)/3u;
        float2 d=load==0u ? float2(19.,23.) : load==1u ? float2(29.,27.) : float2(41.,30.);
        if (any(dim!=d)) return 0u;
        origin=load==0u ? float2(104.,79.) : load==1u ? float2(100.,78.) : float2(94.,78.);
        span=float2(141.,116.); return 18u;
    }
    if (k<45u) {
        n=(k-33u)%3u; load=(k-33u)/3u;
        if (any(dim!=float2(71.,63.)))return 0u;
        origin=float2(57.,64.); span=float2(128.,127.);return 48u;
    }
    if (k<77u) {
        n=(k-45u)&7u; load=(k-45u)>>3;
        if (any(dim!=(load ? float2(45.) : float2(128.,87.)))) return 0u;
        origin=load ? float2(95.,68.) : float2(12.,26.);
        span=float2(156.,124.); return 105u;
    }
    if (k<113u) {
        n=(k-77u)%12u; load=(k-77u)/12u;
        if (load==2u && dim.x==151.)load=3u;
        if (dim.x!=(load==3u ? 151.:load==2u ? 143.:140.) ||
            dim.y!=float(millHeights[n])+(load==3u ? 1.:0.)) return 0u;
        origin=float2(4.,120.-float(millHeights[n]));
        span=float2(149.,121.); return 77u;
    }
    return 0u;
}
)metal"
R"metal(
// Space the raised facets in two interleaved rows. One complete native
// cycle advances the ore a whole pitch, including at a paused game tick.
inline float3 millOre(float3 coat,float2 p,float width,float flow,float load,
                      float3 ref,float aa,bool belt) {
    float w=millBand(p.x,width,aa);
    if (w<=0.)return coat;
    float2 t=p/float2(3.35,3.78);
    t.y-=flow+.47*floor(t.x);
    float2 u=fract(t)-.5;
    float bevel=length(u*float2(.92,1.22));
    float glint=length((u+float2(.108,.136))*float2(.94,1.33));
    float ridge=millBand(bevel,.391,aa*.274);
    float gleam=millBand(glint,.120,aa*.223);
    float light=1.03-.77*u.x-1.12*u.y+.23*grain(floor(t));
    float3 grainColor=float3(.90,.55,.105)*light+.52*float3(1.,.945,.72)*gleam;
    float3 rail=float3(.143,.128,.126)*(.79+.52*millBand(u.y,.265,.11));
    float strength=load*.137+.49;
    if (belt) {
        float plate=millBand(fract(p.y/4.72-flow)-.5,.39,aa*.17);
        float3 iron=float3(.39,.405,.436)*(.63+.56*plate);
        rail=mix(iron,float3(.141,.102,.058),.35);
        strength=load*.17+.37;
    }
    float silver=smoothstep(.62,.99,min(ref.g,ref.b));
    float3 bits=mix(rail,grainColor,ridge);
    return mix(coat,bits+float3(.215,.169,.083)*silver,w*strength);
}

__attribute__((noinline)) float3 processingPaint(texture2d<float> sheet,sampler smp,uint flags,
        float2 xy,float2 size,float2 px,float3 live,float3 team,float3 ref) {
    if (flags<8u || flags>244u || (flags&1u) || any(xy<0.) || any(xy>=size) ||
        any(bytesAt(sheet,uint2(0u,1278u))!=uint4(161u,37u,2u,255u)))return live;
    uint k=(flags-8u)>>1;
    if (k<16u) return mercuryPaint(xy,k,size,px,live,team,ref);
    if (k>=113u) return mercuryTubes(xy,k-113u,size,px,live);
    float2 origin=0.,span=0.;
    uint load=0u,n=0u;
    uint cell=millRegistration(k,size,n,load,origin,span);
    if (!cell) return live;
    float2 p=xy+origin;
    float aa=clamp(max(px.x,px.y)*.52,.17,.64);
    if (cell==77u && p.y<19. && p.x<48.)
        return millHead(p,n,ref,live,team,aa);

    float4 steel=millSkin(sheet,smp,cell,p,span,px,team);
    if (steel.a<.016)return live;
    float3 paint=steel.rgb;
    float3 hot=float3(1.,.806,.38);
    float luminance=luma(ref);
    float glint=smoothstep(.51,.94,luminance);
    float loadLevel=float(load);
    if (cell==79u) {
        // Preserve the original two blinking rooftop lamps and three
        // alternating chase lights along the Epsilon factory wall.
        if (n==0u && (p.y<13. || (p.y>=39. && p.y<41.))) {
            float2 at=p.y<13. ? float2(87.32,12.13) : float2(29.74,40.13);
            float glow=millBand(length(p-at),1.08,aa);
            return saturate(mix(paint,float3(1.,.66,.054)+.26*glow,.64+.36*glow));
        }
        if (n>=2u) {
            float2 at=n<4u ? float2(13.,89.5) : n<6u ? float2(41.,111.5) : float2(73.,121.5);
            float radiance=millBand(length((p-at)*float2(.76,1.)),1.34,aa);
            // Five white pixels and five lilac pixels travel together.
            // The upper corners are steel. Use the actual ten-sample
            // silhouette because linear filtering darkens the outer rim.
            float2 d=floor(p)-floor(at);
            if (abs(d.y)<=1. && d.x>=-2. && d.x<=1. &&
                (d.y>=0. || (d.x>=-1. && d.x<=0.))) {
                bool rim=d.y==1. || d.x==1.;
                float3 bulb=rim ? float3(.709,.747,.988) : float3(.927,.945,.998);
                return saturate(bulb+radiance*(rim ? .109:.069));
            }

        }
        // Metallic flecks follow the eight source frames. Do not shift
        // the solid drum, the ramp or its fixed bolts when a lamp changes.
        float warm=smoothstep(.07,.37,paint.r-paint.b)*smoothstep(.09,.34,paint.g);
        float turn=fract((p.x-1.8*p.y)/21.+float(n)*.125);
        float shine=millBand(turn-.5,.078,.08);
        paint*=1.+warm*(.31*(luminance-.33)+.12*shine);
        paint+=warm*hot*(.084*shine+glint*.138);
    } else if (cell==18u) {
        // Vertical chute over a short brass receiver.
        float dist=p.x-110.16-.096*(p.y-82.);
        float flow=float(n)/3.;
        if (p.y>=81. && p.y<93.9 && abs(dist)<2.23) {
            float k=fract(p.y/4.55-flow);
            float bead=length(float2(dist,4.55*(k-.5)));
            paint=mix(paint,hot*(1.32-.45*bead)+.12*glint,millBand(bead,1.27,aa));
        }
        float2 heap=p-float2(110.43,92.46);
        float basin=length(heap*float2(.66,1.43));
        float3 ore=millOre(paint,heap,10.58,flow,loadLevel,ref,aa,false);
        paint=mix(paint,ore,1.-smoothstep(5.24,8.+loadLevel*.7,basin));
    } else if (cell==48u || cell==77u) {
        // Sloping ore feed with the stationary brass pan below it.
        bool east=cell==48u;
        float2 run=p-(east ? float2(72.12,71.13):float2(111.75,88.37));
        float2 dir=east ? float2(.534,.845):float2(.724,.690);
        float2 uv=float2(dot(run,float2(dir.y,-dir.x)),dot(run,dir));
        float flow=float(n)/(east ? 3.:6.);
        if (uv.y>=.5 && uv.y<=(east ? 46.6:33.37)) {
            paint=millOre(paint,uv,east ? 3.22:4.63,flow,loadLevel,ref,aa,false);
        }
        if (east) {
            float2 pile=(p-float2(104.4,111.6))*float2(.87,1.76);
            float rim=length(pile);
            float flash=millBand(rim,8.37+1.61*loadLevel,aa);
            float loose=millBand(fract((1.2*pile.x+pile.y)*.143-flow)-.5,.094,.065);
            paint+=hot*flash*(.073*loose+.134*glint);
            paint*=1.+flash*.093*(loadLevel-1.);
        }
    } else {
        // Foehn's double rolls sit behind two separately lit rails.
        float2 uv=p-float2(103.48,82.90);
        float2 path=float2(dot(uv,float2(.607,-.795)),dot(uv,float2(.795,.607)));
        if (path.y>0. && path.y<33.2) {
            float flow=float(n)*.125;
            paint=millOre(paint,path,4.12,flow,loadLevel,ref,aa,true);
            float rail=millBand(abs(path.x)-7.55,.71,aa);
            float shine=millBand(fract(path.y/8.37-flow)-.5,.156,.083);
            paint+=hot*(rail*(.077+.16*shine));
        } else {
            float brass=smoothstep(.12,.46,paint.r-paint.b);
            float shine=.5+.5*cos(.31*p.x-.046*p.y+float(n)*.785398163);
            paint*=1.+brass*(.175*(shine-.43)+.14*(luminance-.4));
        }
    }
    return saturate(mix(live,paint,.995*smoothstep(.06,.905,steel.a)));
}
)metal"
