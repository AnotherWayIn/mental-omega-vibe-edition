// SPDX-License-Identifier: GPL-3.0-or-later
// The cable and claw keep the supplied live trajectory. Everything is
// painted against the current idle actor, never by extending its stamp.
R"metal(
inline float3 dockGear(texture2d<float> sheet,sampler smp,uint fit,float2 size,
                       float2 point,float2 px,float3 live,float3 team) {
    bool west=fit==250u, east=fit==252u, radio=fit==254u;
    if (!(west || east || radio)) return live;
    if (west && (size.y!=136. || size.x<121. || size.x>130.)) return live;
    if (east && (size.y!=171. || size.x<166. || size.x>173.)) return live;
    if (radio && ((size.y!=142. && size.y!=144. && size.y!=145.) || size.x<129. || size.x>130.)) return live;
    if (radio) point.y+=145.-size.y;
    bool hook=west ? point.x>=101. && point.y>51. :
              east ? point.x>=151. && point.y>60. && point.y<119. :
                     point.x>=110. && point.y>83.;
    if (hook) {
        // Only the highlights change. The sway, cable length, hook and
        // relative position against the water are the live pose.
        float lum=luma(live);
        float edge=smoothstep(.09,.58,lum);
        float3 steel=float3(.078,.087,.112)+float3(.47,.52,.57)*edge;
        float3 brass=float3(.29,.145,.035)+float3(.87,.695,.225)*edge;
        float3 metal=(west && point.y>=96.) ? brass : steel;
        if (east && point.y>=89. && point.y<104. && any(team>0.))
            metal=mix(metal,team*(.61+edge*.66),smoothstep(.07,.28,max(live.b,live.r)-min(live.g,live.b)));
        return mix(live,metal,.63);
    }
    uint k=west ? 0u : east ? 1u : point.y<50. ? 2u : 3u;
    if (k==3u) point-=float2(52.,60.);
    uint2 key=uint2(192u+3u*k,1279u);
    uint4 a=bytesAt(sheet,key), b=bytesAt(sheet,key+uint2(1u,0u)), c=bytesAt(sheet,key+uint2(2u,0u));
    uint2 corner=uint2(a.x+256u*a.y,a.z+256u*b.x);
    if (any(c.xyz!=uint3(21u,81u,131u)+k) || any(corner<2u) || any(corner+2u*b.zy>3838u) ||
        any(point<0.) || any(point>=float2(b.yz))) return live;
    float4 coat=miniature(sheet,smp,(float2(corner)+point.yx*2.)/3840.,2.*min(px.yx,1.)/3840.);
    float3 paint=coat.rgb/max(coat.a,.005);
    float excess=paint.r-max(paint.g,paint.b);
    float mask=smoothstep(.046,.178,excess)*smoothstep(.52,.886,excess/max(.02,paint.r-paint.b));
    if (any(team>0.)) paint=mix(paint,team*(paint.r*1.075)+min(paint.g,paint.b)*.71,mask);
    paint*=float3(.982,1.,1.043)*(.958+.129*smoothstep(.08,.62,luma(live)));
    float3 glint=live*1.14+float3(.041,.047,.06);
    return mix(glint,paint,.98*smoothstep(.028,.96,coat.a));
}
)metal"
