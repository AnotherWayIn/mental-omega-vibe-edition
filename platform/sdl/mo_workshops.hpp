// SPDX-License-Identifier: GPL-3.0-or-later
// Included between Metal literals in mo_metal.hpp. All motion follows
// the observed frame of the attached mechanism. No independent clock.
R"metal(
inline float2 hubUV(float2 q,float2 center,float2 scale,float angle) {
    float2 d=(q-center)/scale;
    float r=dot(d,d);
    if (r>=1.) return q;
    float a=angle*(1.-smoothstep(.79,1.,r));
    return center+scale*(d*cos(a)+float2(-d.y,d.x)*sin(a));
}
inline float2 machineryUV(float2 q,uint cell,uint frame) {
    switch (cell) {
        case 56u: {
            // Two pistons run half a stroke apart. Keep their housings fixed.
            float2 d=q-float2(.538,.728);
            if (q.x>.605) d=q-float2(.658,.664);
            d/=float2(.062,.115);
            float stroke=sin(.523599*float(frame))*(q.x>.605?-1.:1.);
            q.y+=.016*stroke*(1.-smoothstep(.19,1.,dot(d,d)));
            return q;
        }
        case 109u: {
            // The small scanner rocks on its existing roof pivot.
            float2 d=(q-float2(.47,.102))/float2(.152,.226);
            q.x+=.016*sin(float(frame)*.19635)*(1.-smoothstep(.24,1.,dot(d,d)));
            return q;
        }
        case 126u: {
            // The two roof fans turn in opposite directions.
            float a=.206*float(frame%3u);
            q=hubUV(q,float2(.473,.298),float2(.046,.032),a);
            return hubUV(q,float2(.602,.198),float2(.053,.034),-a);
        }
        case 131u: {
            // The airfield top sweeps through eight shallow tilts. Only
            // move the reflector, leaving its post and tower in place.
            float tilt=-.052*cos(.78539816*float(frame));
            return hubUV(q,float2(.077,.146),float2(.042,.092),tilt);
        }
        case 129u: return hubUV(q,float2(.513,.107),float2(.113,.071),.115*float(frame%5u));
        case 104u: return hubUV(q,float2(.485,.652),float2(.087,.063),.112*float(frame%5u));
        default: return q;
    }
}
inline float3 machineryLight(float3 body,float3 source,float2 q,uint cell,uint frame) {
    float t=float(frame);
    float3 glow=0;
    if (cell==17u) {
        // Heat from the centre coil stays amber for every house.
        float2 d=(q-float2(.496,.418))/float2(.12,.065);
        float hot=saturate(1.-dot(d,d));
        glow=hot*(.13+.12*sin(t*.785398))*float3(1.,.52,.12);
    } else if (cell==144u) {
        // Light only the inset runway lamps, independent of house trim.
        float white=smoothstep(.39,.76,min(source.r,min(source.g,source.b)));
        float scan=fract(.8+q.x-(t/15.))-.5;
        glow=white*exp2(-94.*scan*scan)*float3(.31,.27,.20);
    } else if (cell>=160u && cell<=163u) {
        // Each native charge level is held for two ticks. The second
        // intensifies only the live ionized gas, leaving the arms dark.
        float spark=smoothstep(.10,.33,source.b-source.g)*smoothstep(.33,.8,source.b);
        glow=spark*float3(.13,.17,.30)*(.35+.65*float(frame&1u));
    } else if (cell==149u) {
        float2 p=(q-float2(.49,.505))/float2(.33,.316);
        float light=saturate(1.-dot(p,p));
        glow=light*float3(.22,.25,.48)*(.48+.37*cos(t*.897598 + 3.*p.x));
    } else if (cell==35u) {
        float band=smoothstep(.055,.35,source.g-max(source.r,source.b));
        float flash=smoothstep(.05,.30,source.b-source.r)*smoothstep(.45,.80,source.b);
        float energy=.5+.5*sin(t*1.57+q.y*20.);
        glow+=float3(.12,.54,.13)*band*energy;
        glow+=float3(.32,.52,1.)*flash*(1.-energy)*.43;
    } else if (cell==43u) {
        // Specular sweep on the three scanning reflectors follows their
        // 20-stage rotation, including a frozen pose under low power.
        float turn=t*.3141593;
        float2 arc=q-float2(.22,.224);
        if (q.y>=.32 && q.x<.66) arc=q-float2(.335,.424);
        else if (q.x>.575) arc=q-float2(.727,.246);
        float sweep=arc.x-.152*sin(turn);
        float hit=saturate(1.-dot(arc*float2(4.,9.),arc*float2(4.,9.)));
        glow=hit*exp2(-174.*sweep*sweep)*float3(.30,.35,.39)*smoothstep(.09,.42,source.b);
    } else if (cell==47u) {
        // The coloured glass and two electrodes are part of the housing.
        // The discharge between them is animated, with the original gaps.
        float2 d=(q-float2(.536,.354))/float2(.186,.207);
        float pulse=.14+.105*sin(t*.992);
        glow+=float3(.4,.60,1.)*pulse*saturate(1.-dot(d,d));
        if (q.y>.44 && q.y<.758 && q.x>.23 && q.x<.72) {
            float u=(q.y-.44)/.318;
            float fall=smoothstep(0.,.33,u)*(1.-smoothstep(.8,1.,u));
            float dx=(q.x-.522)+.123*u;
            float kink=.048*sin(u*14.+t*2.31)+.021*sin(u*37.+t);
            float e=min(abs(dx-kink),abs(dx+.067+.6*kink));
            glow+=float3(.45,.54,1.)*fall*(.3*exp2(-58.*dx*dx)+
                  1.45*exp2(-140.*e))*(.82+.18*sin(t*2.31));
        }
    } else if (cell==49u || cell==42u || cell==40u || cell==52u) {
        float lamp=smoothstep(.64,.88,source.r)*smoothstep(.08,.35,source.g-source.b);
        glow=lamp*float3(.6,.32,.1)*(.5+.5*sin(t*1.57));
    } else if (cell==54u || cell==72u || cell==143u) {
        // The visible interior of each cooling tower carries hot metal.
        float molten=smoothstep(.34,.65,source.r-source.b)*smoothstep(.2,.51,source.g);
        float high=1.-smoothstep(.24,.65,q.y);
        glow=molten*high*float3(1.,.45,.11)*(.43+.28*cos(t*1.7+q.x*13.));
    } else if (cell==56u) {
        float white=smoothstep(.25,.56,min(source.r,source.b));
        float strip=smoothstep(.47,.54,q.x)*(1.-smoothstep(.69,.74,q.x));
        float y=q.y+.52*q.x-1.+.018*cos(.523599*t);
        glow=white*strip*exp2(-1200.*y*y)*float3(.21,.2,.16);
    } else if (cell==57u) {
        float2 d=(q-float2(.501,.215))/float2(.174,.216);
        float r2=dot(d,d);
        if (r2>=1.21) return body;
        // Same enclosure and pipe geometry in the cool, warming and
        // ready states. Keep the real, reflected highlights on the glass.
        float strength=smoothstep(.065,.946,t/63.);
        float lift=sqrt(saturate(1.-r2));
        float high=smoothstep(.45,.89,min(source.g,source.b));
        float rim=1.-smoothstep(.20,1.,lift);
        float lamp=smoothstep(.13,.57,source.r-max(source.g,source.b));
        // A smoked-glass enclosure, reflecting sky, ground and the
        // original light. The gas at the bottom still catches the brass
        // rim from underneath after the emitter stops firing.
        float sky=smoothstep(.04,.26,-d.y+.13*d.x+.17*lift);
        float3 bronze=mix(float3(.057,.044,.032),float3(.143,.142,.126),sky);
        float2 gl=d+float2(.31,.435);
        float gleam=exp2(-5.5*dot(gl,gl));
        bronze+=gleam*float3(.124,.139,.142)+high*float3(.44,.49,.52);
        float line=lift+d.y*.45-d.x*.17;
        bronze+=float3(.087,.093,.105)*exp2(-198.*(line-.367)*(line-.367))*sky;
        float under=smoothstep(.03,.89,d.y-d.x*.13);
        bronze+=rim*mix(float3(.089,.086,.073),float3(.386,.162,.026),under);
        bronze+=exp2(-64.*(r2-.86)*(r2-.86))*under*float3(.21,.071,.009);
        bronze+=float3(.083,.054,.028)*lamp*(.34+.66*under);
        float core=(1.-smoothstep(.96,1.18,r2))*smoothstep(.009,.173,source.r-source.g+high*.6);
        body=mix(body,bronze,core*(1.-strength));
        glow=float3(.28,.091,.025)*lamp*strength*saturate(1.-r2);
    } else if (cell==69u) {
        float2 d=(q-float2(.5,.154))/float2(.148,.176);
        float energy=.31+.22*sin(.19635*t);
        glow=energy*float3(1.,.24,.11)*saturate(1.-dot(d,d))*.48;
    } else if (cell==73u) {
        float2 d=(q-float2(.483,.249))/float2(.23,.22);
        float charge=saturate(1.-dot(d,d))*(.47+.46*cos(t*2.356));
        glow=charge*float3(.36,.50,1.)*smoothstep(.12,.79,source.b);
    } else if (cell==38u) {
        float2 d=(q-float2(.50,.087))/float2(.12,.11);
        glow=.5*float3(.3,.75,1.)*saturate(1.-dot(d,d))*(.45+.45*sin(t*.785));
    } else if (cell==76u) {
        float band=smoothstep(.27,.45,q.y)*(1.-smoothstep(.57,.70,q.y));
        float warm=smoothstep(.23,.58,source.g)*smoothstep(.07,.42,source.r-source.b);
        glow=band*warm*float3(.42,.30,.09)*(.52+.48*cos(t*.785398-11.*q.y));
    } else if (cell==78u || cell==85u) {
        // The blue lenses and glass chamber have their own pigment.
        float glass=smoothstep(.06,.38,source.b-source.r);
        float y=q.y+(cell==78u?.42*q.x:0.);
        float scan=.5+.5*cos((cell==78u?.897598:.628319)*t-17.*y);
        glow=glass*float3(.23,.55,1.)*(.06+.33*scan);
    } else if (cell==83u || cell==100u || cell==109u || cell==112u) {
        float2 p=(cell==83u || cell==100u) ? float2(.386,.12) :
                 (cell==109u ? float2(.48,.11) : float2(.286,.083));
        float2 d=(q-p)/float2(.076,.09);
        glow=saturate(1.-dot(d,d))*float3(.23,.64,1.)*(.28+.26*cos(.392699*t));
    } else if (cell==104u || cell==129u) {
        float band=smoothstep(.025,.35,source.g-source.r);
        float energy=.5+.5*cos(t*.785398+q.x*11.+q.y*6.);
        body*=1.-.36*band*(1.-energy);
        glow=band*float3(.08,.52,.59)*energy;
    } else if (cell==127u || cell==128u || cell==99u) {
        // A glint passes across the copper beacon or aerial finial.
        float2 d=(q-(cell==127u?float2(.508,.117):float2(.77,.058)))/float2(.04,.08);
        glow=float3(.54,.34,.13)*saturate(1.-dot(d,d))*(.56+.44*cos(t*2.09));
    }
    return body+glow*(1.-.67*body);
}
)metal"
