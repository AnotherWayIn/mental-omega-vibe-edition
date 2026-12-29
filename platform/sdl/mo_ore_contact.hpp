// SPDX-License-Identifier: GPL-3.0-or-later
// Inside Scene. Use only damaged active ore displays. They do not include
// NAREFNOR/GAREFNOR, unloading, smoke, the idle drawing or a vehicle.
struct OreContact {
    int x=0,y=0,w=0,h=0;
    unsigned slot=0;
    explicit operator bool() const { return w!=0; }
};
static OreContact oreContact(unsigned cell,const char *clip,unsigned frame,int w,int h) {
    if (!clip) return {};
    if (cell==48 && frame>=3 && frame<6 && w==110 && h==101) {
        // Physical frames 3..5 include the chipped chimney and tank.
        // The undamaged 71x63 loop uses the same pitch, a different pivot.
        static constexpr const char *ids[]={"NAREFNL1D","NAREFNL2D","NAREFNL3D","NAREFNL4D"};
        for (unsigned j=0;j<4;++j)
            if (!std::strcmp(clip,ids[j]))
                return {16,26,127,128,33u+3u*j+(frame-3u)};
    }
    if (cell==105 && frame<8) {
        const auto k=mo_art::processingPose(cell,clip,frame,w,h);
        if (k>=45 && k<77)
            return {k<53 ? 12:95,k<53 ? 25:67,156,123,k};
    }
    if (cell==77 && frame>=12 && frame<24) {
        static constexpr const char *ids[]={"YARIREFN_AD","YARIREFN_A2D","YARIREFN_A3D","YARIREFN_A4D"};
        static constexpr int high[]={169,171,174,173,171,175,179,180,180,179,174,169};
        const auto n=frame-12;
        // In frame 18 one scrap swings a pixel to the left. The loaded
        // fourth belt also extends a row under the foot of the plinth.
        const int dx=n==6;
        for (unsigned j=0;j<4;++j) {
            const int width=(j==3 ? 151:j==2 ? 143:140)+dx;
            if (w==width && h==high[n]+int(j==3) && !std::strcmp(clip,ids[j]))
                return {4-dx,119-high[n],149,119,77u+12u*(j==3 ? 2u:j)+n};
        }
    }
    return {};
}

bool registerWornOre(const char *clip,unsigned frame) {
    const auto id=art.current>>16;
    if (!site || site.flat || (site.cell!=48 && site.cell!=77 && site.cell!=105) || cache ||
        material!=Machinery || id<mo_art::Sprites::split || id>=art.nextActor ||
        !owner[id].same(site)) return false;
    auto *r=art.record(id,width,height);
    const int w=r[1]&2047,h=(r[1]>>16)&2047;
    const auto pose=oreContact(site.cell,clip,frame,w,h);
    if (!pose || r[1]!=mo_art::Sprites::pair(w,h) || (r[2]&0xff01ffffu)!=(255u|(Machinery<<8)))
        return false;
    const unsigned zoom=(r[2]>>17)&127u;
    const auto &dye=remap(site);
    if (zoom<2 || zoom>4 || (r[3]&65535u)+zoom*w>4096u || (r[3]>>16)+zoom*h>12288u ||
        !site.same(dye.site) || !actuatorBase(r,pose.x,pose.y,pose.w,pose.h) ||
        !mo_art::registerFitting(r,8u+2u*pose.slot,dye.team)) return false;
    // Share the live processor ABI including the existing black-pixel
    // contact tests. A frame X coordinate is 12 bits in the 4096 bank.
    r[2]=(r[2]&~255u)|252u;
    r[3]|=0x1000u;
    panelMatte=true;
    return true;
}

// Called only within the existing verified same-site matte check. A
// retired healthy record and an unrelated damaged wall cannot qualify.
bool orePanel(const uint32_t *front) {
    const auto id=art.current>>16;
    if (!site || site.flat || (site.cell!=48 && site.cell!=77 && site.cell!=105) || cache ||
        material!=Machinery || id<mo_art::Sprites::split || id>=art.nextActor ||
        !owner[id].same(site)) return false;
    const auto *r=art.record(id,width,height);
    const unsigned flags=r[2]>>24;
    if ((r[2]&65535u)!=(252u|(Machinery<<8)) || (r[3]&0xf000u)!=0x1000u ||
        (flags&1u) || flags<74 || flags>232) return false;
    const unsigned k=(flags-8u)/2u;
    if ((k<45 ? 48 : k<77 ? 105 : 77)!=site.cell ||
        front[2]!=(0x01000000u|(Building<<8)|unsigned(site.cell))) return false;
    const int w=r[1]&2047,h=(r[1]>>16)&2047;
    if (k<45)
        return w==110 && h==101 && front[1]==mo_art::Sprites::pair(127,128) &&
               int16_t(front[0])+16==int16_t(r[0]) &&
               int16_t(front[0]>>16)+26==int16_t(r[0]>>16);
    const int dx=k<77 ? (k<53 ? 12:95) : 4-int((k-77)%12==6);
    const int dy=k<77 ? (k<53 ? 25:67) : 119-h+int(w>=151);
    return front[1]==(k<77 ? mo_art::Sprites::pair(156,123) : mo_art::Sprites::pair(149,119)) &&
           int16_t(front[0])+dx==int16_t(r[0]) &&
           int16_t(front[0]>>16)+dy==int16_t(r[0]>>16);
}
