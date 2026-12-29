// SPDX-License-Identifier: GPL-3.0-or-later
// Concatenate between two Metal string literals after using namespace metal.
R"metal(
inline void receiverLayer(thread float4 &dst, thread float &depth, float z, float3 paint, float a) {
    if (a<=0.) return;
    float4 src=float4(saturate(paint)*a,a);
    if (z>=depth) {
        dst=src+dst*(1.-a);
        if (a>.35) depth=z;
    } else dst+=src*(1.-dst.a);
}

// Cylindrical joints on a rotating 3D bracket. Larger z is nearer.
inline void receiverArm(thread float4 &dst, thread float &depth, float2 p, float3 a, float3 b,
                        float radius, float aa, float3 tint) {
    float3 d=b-a;
    float u=saturate(dot(p-a.xy,d.xy)/max(.00001,dot(d.xy,d.xy)));
    float3 pt=a+u*d;
    float2 v=p-pt.xy;
    float d2=dot(v,v);
    if (d2>(radius+aa)*(radius+aa)) return;
    float z=sqrt(max(0.,radius*radius-d2));
    float3 n=float3(v,z)/max(radius,sqrt(d2));
    float diffuse=saturate(dot(n,float3(-.46,-.68,.57)));
    float shine=saturate(dot(n,float3(-.26,-.38,.887)));
    shine*=shine; shine*=shine; shine*=shine;
    float3 c=tint*(.31+.79*diffuse)+float3(.48,.52,.57)*shine*shine;
    receiverLayer(dst,depth,pt.z+z,c,saturate(.5+(radius-sqrt(d2))/aa));
}

constant float2 receiverHeading[]={
        float2(-.70710678,.70710678),float2(-.42261826,.90630779),float2(-.08715574,.99619470),
        float2(.25881905,.96592583),float2(.57357644,.81915204),float2(.81915204,.57357644),
        float2(.96592583,.25881905),float2(.99619470,-.08715574),float2(.90630779,-.42261826),
        float2(.70710678,-.70710678),float2(.42261826,-.90630779),float2(.08715574,-.99619470),
        float2(-.25881905,-.96592583),float2(-.57357644,-.81915204),float2(-.81915204,-.57357644),
        float2(-.96592583,-.25881905),float2(-.99619470,.08715574),float2(-.90630779,.42261826)};

// p = native screen pixels from the roof socket, pixel = native pixel footprint.
// Projection is orthographic at 30 degrees. U,V,A are expressed in screen
// right, screen down and camera depth. Stage two is 5 degrees left of front.
inline float4 receiver(float2 p,uint stage,float2 pixel) {
    if (stage>=18u || abs(p.x)>=33. || p.y<=-52. || p.y>=2.) return float4(0.);
    float s=receiverHeading[stage].x,c=receiverHeading[stage].y;
    float3 U=float3(c,-.5*s,-.8660254*s);
    float3 V=float3(-.34202014*s,-.17101007*c-.81379768,.46984631-.29619813*c);
    float3 A=float3(.93969262*s,.46984631*c-.29619813,.81379768*c+.17101007);
    float2 px=clamp(abs(pixel),float2(.18),float2(2.));
    float aa=max(px.x,px.y);
    float2 r=p+float2(0.,22.7);
    float depth=-100.;
    float4 color=float4(0.);
    constexpr float3 iron=float3(.32,.395,.49);
    constexpr float3 nickel=float3(.69,.76,.83);
    constexpr float3 brass=float3(.87,.565,.215);

    // The lower bearing is fixed. Its bottom lip overlaps the roof socket.
    if (abs(p.x)<8.) {
        receiverArm(color,depth,r,float3(0.,19.5,-11.2583),float3(0.),2.28,aa,iron);
        if (p.y>-10.) {
            float x=p.x/4.4;
            float z=sqrt(max(0.,1.-x*x));
            float top=p.y+5.1+2.2*z, bottom=1.5+ p.y-2.2*z;
            float edge=min(4.4-abs(p.x),min(top,-bottom));
            float side=saturate((top-4.4*z)/aa+.5);
            float band=1.-smoothstep(.28,.28+aa,abs(bottom+1.12));
            float3 paint=mix(iron,brass,band*.88)*(.42+.64*z-.33*x);
            paint=mix(nickel*.77,paint,side);
            receiverLayer(color,depth,-9.2+4.9*z,paint,saturate(.5+edge/aa));
        }
        receiverArm(color,depth,r,-4.15*U,4.15*U,2.35,aa,nickel);
        receiverArm(color,depth,r,-2.55*A,.8*A,3.3,aa,iron);
    }

    // Intersect the view ray with the *finite* elliptic paraboloid
    // P(u,v)=27.6u U + 13.65v V + 7.4(u²+v²) A. The larger root can
    // hide the front face near a grazing angle, but only within the rim.
    constexpr float2 inv=float2(1./27.6,1./13.65);
    constexpr float d=7.4;
    float2 uv0=float2(dot(r,U.xy),dot(r,V.xy))*inv;
    float2 ray=float2(U.z,V.z)*inv;
    float qa=max(.000001,d*dot(ray,ray));
    float qb=d*dot(ray,uv0)-.5*A.z;
    float qc=d*dot(uv0,uv0)-dot(r,A.xy);
    float disc=qb*qb-qa*qc;
    float2 gradB=d*(ray.x*inv.x*U.xy+ray.y*inv.y*V.xy);
    float2 gradC=2.*d*(uv0.x*inv.x*U.xy+uv0.y*inv.y*V.xy)-A.xy;
    float spread=max(.000001,length((2.*qb*gradB-qa*gradC)*px));
    if (disc>-.5*spread) {
        float root=sqrt(max(0.,disc));
        // Paint the two possible surfaces from back to front.
        for (int k=0;k<2;k++) {
            float t=((k==0 ? -root:root)-qb)/qa;
            float2 uv=uv0+ray*t;
            float rho2=dot(uv,uv);
            if (rho2>1.+.055*aa) continue;
            float3 N=A-2.*d*(uv.x*inv.x*U+uv.y*inv.y*V);
            float2 grad=(A.xy*N.z-N.xy*A.z)/(d*max(.001,abs(N.z)));
            float edge=(1.-rho2)/max(.006,length(grad));
            // At a grazing tangent the implicit derivative is unbounded.
            // Keep its fade local to the physical edge of the aperture.
            float coverage=saturate(.5+(1.-rho2)/clamp(length(grad*px),.001,.11*aa));
            coverage*=saturate(.5+disc/spread);
            if (coverage<=0.) continue;
            bool face=N.z>0.;
            float3 n=normalize(face ? N : -N);
            float diffuse=saturate(dot(n,float3(-.47,-.69,.55)));
            float spec=saturate(dot(n,float3(-.26,-.39,.883)));
            spec*=spec; spec*=spec; spec*=spec; spec*=spec;
            float radius=sqrt(rho2);
            float2 axis=uv/max(.001,radius);
            float wave=2.*axis.x*axis.y;
            wave=2.*wave*(axis.x*axis.x-axis.y*axis.y);
            wave=abs(2.*wave*(1.-2.*wave*wave));
            float seam=1.-smoothstep(.025,.025+.42*aa,wave*radius*2.26);
            float outer=1.-smoothstep(.76,.76+aa,edge);
            float rim=1.-smoothstep(.10,.10+.65*aa,abs(edge-.59));
            float grazing=(1.-n.z)*(1.-n.z);
            float3 base=face ? float3(.62,.714,.805) : float3(.215,.285,.382);
            float3 paint=base*(.43+.65*diffuse+.13*radius+.13*grazing);
            paint+=float3(1.,.96,.89)*(.29*spec+.21*spec*spec);
            if (face) {
                paint*=1.-.27*seam;
                paint*=.74+.26*smoothstep(.08,.55,radius);
            } else {
                float ring=1.-smoothstep(.012,.012+.049*aa,abs(radius-.61));
                paint=mix(paint,nickel*(.36+.53*diffuse),max(ring,seam)*.84);
            }
            paint=mix(paint,iron*.66,outer);
            paint=mix(paint,nickel*(.74+.43*diffuse),rim);
            receiverLayer(color,depth,t,paint,coverage);
        }
    }
    // Three feed struts, collar and focal horn. Rear parts are depth tested.
    float3 horn=15.1*A;
    receiverArm(color,depth,r,6.25*A+19.1*U-8.1*V,horn,.51,aa,iron);
    receiverArm(color,depth,r,6.25*A-19.1*U-8.1*V,horn,.51,aa,iron);
    receiverArm(color,depth,r,5.8*A+12.08*V,horn,.47,aa,iron);
    receiverArm(color,depth,r,13.6*A,15.9*A,1.88,aa,iron);
    receiverArm(color,depth,r,15.8*A,16.6*A,1.51,aa,brass);
    receiverArm(color,depth,r,16.8*A,17.2*A,1.03,aa,nickel);
    return color;
}
)metal"
