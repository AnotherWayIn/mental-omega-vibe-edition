// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <cstring>
#include <initializer_list>

namespace mo_art {
// Only the stationary plinth of each rotating defence has a painted
// material. All dimensions here are relative to the engine's draw pivot.
struct Mount { unsigned cell; const char *clip; int x,y,w,h; };
inline constexpr Mount mounts[]={
    {27, "GAGUNTUR",  -24,   0, 48, 27},
    {45, "GAHYPETUR", -48,   0, 94, 53},
    {119,"FARAILTUR", -21, -42, 41, 67},
    {123,"FACOMPTUR", -53,  -3,105, 58}
};
// The original animation keeps its packed atlas location and dynamic
// screen rectangle. Opaque machinery normally uses an even flags byte.
// Odd values identify a registered mount and its current heading. Use
// the spare extent and zoom bits for RGB555 without adding another map.
inline bool packFitting(uint32_t *r,unsigned flags,unsigned rgb) {
    const unsigned zoom=(r[2]>>17)&127u;
    if (zoom<2 || zoom>4 || (r[1]&0xf800f800u)) return false;
    const unsigned red=(rgb>>19)&31,green=(rgb>>11)&31,blue=(rgb>>3)&31;
    r[1]|=(red<<11)|(green<<27);
    r[2]=(r[2]&65535u)|((zoom|(blue<<3))<<16)|(flags<<24);
    return true;
}
inline bool registerFitting(uint32_t *r,unsigned flags,unsigned rgb) {
    return flags<=255 && (r[2]&0xff00ffffu)==(255u|(144u<<8)) && packFitting(r,flags,rgb);
}
// In the 4096 x 12288 animation bank, four high X bits and two
// high Y bits are available. Only the two explicitly registered draws
// use them. Keep the original 255 tag for coverage validation.
inline bool registerStep(uint32_t *r,unsigned mode,unsigned phase,unsigned team) {
    if ((mode!=90 && mode!=92 && mode!=94) || phase>=64 || (r[3]&0xc000f000u) ||
        (r[3]>>16)>=12288u || !registerFitting(r,mode,team)) return false;
    r[3]|=((phase&15u)<<12)|((phase>>4)<<30);
    return true;
}
// The cargo tackle has a variable width and the Epsilon aerial also
// changes height. The production and rubble drawings have other poses.
inline unsigned dockFit(unsigned cell,const char *name,unsigned n,int w,int h) {
    if (!name) return 0;
    constexpr uint8_t west[]={126,127,129,130,130,130,128,127,124,123,121,121,121,122,124};
    constexpr uint8_t east[]={169,167,166,166,166,166,166,168,169,171,172,173,172,172,170};
    constexpr uint8_t radio[]={142,145,144,144,144,142,144,145,144,145,142,144,145,142,144,145};
    if(cell==21 && n<15 && w==west[n] && h==136 && !std::strcmp(name,"GAYARD_A"))return 250;
    if(cell==51 && n<15 && w==east[n] && h==171 && !std::strcmp(name,"NAYARD_A"))return 252;
    if(cell==80 && n<16 && w==(n>=10 && n<=12 ? 129 : 130) && h==radio[n] &&
            !std::strcmp(name,"YAYARD_A"))return 254;
    return 0;
}
// Old base plates are part of the idle animation too. Keep only the
// actual crane, its attachment to the bearing and the suspended hook.
inline bool cargo(unsigned dock,int x,int y) {
    // The two stationary support columns are registered on the
    // matching base. Keep suspended cables and the jib above the roof.
    if (dock==250) return x>=101 || y<56;
    if (dock==252) return y<42 || (y<64 && (x>=85 || x<26)) || (x>=151 && y<119);

    return dock==254;
}
// A and AD are crane passes. C and CD carry only the moving waterline.
// The latter is never a second crane, even at an identical physical pivot.
inline constexpr unsigned dockWater=256;
struct CraneLayer {
    unsigned mode=0;
    int dx=0,dy=0,bw=0,bh=0;
    bool damaged=false;
    explicit operator bool() const {return mode!=0;}
    bool water() const {return mode>=104 && mode<232;}
    unsigned record() const {return mode>=232 ? 0x000690ffu : 0x000490ffu;}
};
inline CraneLayer craneLayer(unsigned cell,const char *clip,unsigned frame,int w,int h) {
    if (!clip) return {};
    if (cell==67 && frame<20) {
        // NGDEPT_B keeps the same x=-25, y=-56 pivot through the
        // entire stroke. Its broken foundation loses one row at top.
        constexpr int span[]={88,87,87,87,88,89,90,90,90,89};
        bool hit=frame>=10;
        if (std::strcmp(clip,hit ? "NADEPT_BD" : "NADEPT_B") ||
            w!=span[frame%10] || h!=((frame%10)<6 ? 60 : 59)) return {};
        return {232u+frame,14,hit ? -19 : -18,82,hit ? 87 : 88,hit};
    }
    if (cell!=21 && cell!=51 && cell!=80) return {};
    const unsigned yard=cell==21 ? 0 : cell==51 ? 1 : 2;
    const unsigned count=yard==2 ? 16u : 15u;
    if (frame>=count*2) return {};
    const bool hit=frame>=count;
    constexpr const char *gear[]={"GAYARD_AD","NAYARD_AD","YAYARD_AD"};
    constexpr const char *water[]={"GAYARD_C","NAYARD_C","YAYARD_C"};
    constexpr const char *broken[]={"GAYARD_CD","NAYARD_CD","YAYARD_CD"};
    unsigned group=yard;
    if (!std::strcmp(clip,hit ? broken[yard] : water[yard]))
        group=yard ? 4+yard : 3+unsigned(hit);
    else if (!hit || std::strcmp(clip,gear[yard])) return {};
    const unsigned slot=16u*group+(hit ? frame-count : frame);
    struct Position { int8_t x,y; uint8_t w,h; };
    static constexpr Position bounds[]={
#define MO_CRANE_POSE(x,y,w,h) {x,y,w,h},
#include "mo_crane_poses.inc"
#undef MO_CRANE_POSE
    };
    static_assert(sizeof bounds/sizeof *bounds==7*16);
    auto p=bounds[slot];
    if (w!=p.w || h!=p.h) return {};
    constexpr int x[]={61,87,62},y[]={39,68,20},width[]={120,173,98},height[]={113,151,108};
    // YAYARD_CD shares its bounds with C but crosses the damaged
    // companion doorway. Carry this one distinction in the phase.
    unsigned mode=8u+slot*2u+unsigned(group==6 && hit);
    return {mode,p.x+x[yard],p.y+y[yard],width[yard]+int(hit && !yard),height[yard],hit};
}
// A shipyard can be visible over open water where old top-left records
// still exist. Prove that this site has a current body under the live clip.
template<class Scene> inline bool craneSupport(Scene &s,const uint32_t *r,const CraneLayer &p) {
    if (!p || !r || r[2]!=p.record()) return false;
    if (p.damaged) return s.actuatorBase(r,p.dx,p.dy,p.bw,p.bh);
    const int x=int16_t(r[0])-p.dx,y=int16_t(r[0]>>16)-p.dy;
    for (int j:{2,1,3}) for (int i:{2,1,3}) {
        int u=x-s.worldX+p.bw*i/4,v=y-s.worldY+p.bh*j/4;
        if (unsigned(u)>=unsigned(s.width) || unsigned(v)>=unsigned(s.height)) continue;
        std::size_t k=std::size_t(v)*s.width+u;
        if ((s.tiles[k]>>16)!=32u || k>=s.initialPixels.size() || uint16_t(s.tiles[k])!=s.initialPixels[k]) continue;
        unsigned id=(s.art.tiles[k]>>16)&4095;
        if (!id || id>=s.art.nextBase || !s.site.same(s.owner[id])) continue;
        const auto *base=s.art.record(id,s.width,s.height);
        if (base[2]==((32u<<8)|unsigned(s.site.cell)) && base[1]==(unsigned(p.bw)|(unsigned(p.bh)<<16)) &&
            int16_t(base[0])==x && int16_t(base[0]>>16)==y) return true;
    }
    return false;
}
inline bool registerCraneLayer(uint32_t *r,CraneLayer p,unsigned rgb) {
    if (!p || !r || r[2]!=p.record() || !registerFitting(r,p.mode,p.water() ? 0u : rgb)) return false;
    r[2]=(r[2]&~255u)|250u;
    return true;
}
inline bool registerMount(uint32_t *r,unsigned cell,const char *clip,unsigned stage,unsigned rgb) {
    if (!clip || stage>=32) return false;
    for (unsigned i=0;i<4;++i) if (cell==mounts[i].cell && !std::strcmp(clip,mounts[i].clip))
        return registerFitting(r,1u|(i<<1)|(stage<<3),rgb);
    return false;
}
// Damaged mounts are Animation in the shipped bank. Keep tag 160 so
// ownership, lighting and the depth test stay on their actual draw path.
// Only 255/160 uses the live frame bank. Its raw fade flags are all even.
inline int damagedMountSlot(const char *clip) {
    if (!clip || (*clip!='G' && *clip!='F')) return -1;
    constexpr const char *names[]={"GAGUNTURD","GAHYPETURD","FARAILTURD","FACOMPTURD"};
    for (int i=0;i<4;++i) if (!std::strcmp(clip,names[i])) return i;
    return -1;
}
inline bool registerDamagedMount(uint32_t *r,unsigned cell,const char *clip,unsigned stage,unsigned rgb) {
    // Measured independently from the damaged 0..31 rows. Never accept
    // a shadow, a different tight crop, a mirrored draw, or an effect.
    struct Size { uint8_t w,h; };
    static constexpr Size bounds[]={
        {48,52},{48,52},{48,53},{48,54},{51,55},{55,56},{58,57},{60,58},
        {60,60},{60,61},{58,61},{55,62},{51,62},{48,63},{48,63},{48,62},
        {48,62},{48,61},{48,61},{48,60},{52,59},{56,58},{59,56},{60,55},
        {60,54},{60,53},{59,52},{56,52},{52,51},{48,51},{48,51},{48,52},
        {94,94},{94,94},{94,93},{94,92},{94,90},{94,88},{94,87},{94,87},
        {94,85},{94,84},{94,82},{94,80},{94,79},{94,78},{94,78},{94,77},
        {94,78},{94,78},{94,77},{94,78},{94,78},{94,79},{94,80},{94,81},
        {94,83},{94,84},{94,85},{94,87},{94,89},{94,91},{94,93},{94,94},
        {41,103},{41,102},{41,102},{46,100},{51,98},{54,97},{56,95},{57,95},
        {58,95},{57,96},{58,96},{58,97},{55,97},{51,97},{44,98},{41,98},
        {41,98},{41,98},{41,98},{41,98},{48,97},{53,97},{57,97},{57,97},
        {58,96},{58,95},{58,95},{56,95},{52,98},{46,100},{41,102},{41,102},
        {101,79},{101,81},{101,83},{101,85},{101,86},{101,88},{101,89},{101,90},
        {101,90},{101,90},{101,91},{101,92},{101,92},{101,92},{101,91},{101,90},
        {101,89},{101,87},{101,88},{101,90},{101,92},{101,92},{101,92},{101,92},
        {101,91},{101,90},{101,90},{101,89},{101,87},{101,85},{101,83},{101,80},
    };
    const int slot=damagedMountSlot(clip);
    if (!r || slot<0 || mounts[slot].cell!=cell || stage>=32 ||
        (r[2]&0xff01ffffu)!=(255u|(160u<<8))) return false;
    const auto box=bounds[32*slot+stage];
    const unsigned zoom=(r[2]>>17)&127u;
    if (r[1]!=(unsigned(box.w)|(unsigned(box.h)<<16)) || (r[3]&65535u)+zoom*box.w>4096u ||
        (r[3]>>16)+zoom*box.h>12288u) return false;
    return packFitting(r,1u|(unsigned(slot)<<1)|(stage<<3),rgb);
}
}
