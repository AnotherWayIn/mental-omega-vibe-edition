// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Renderer-only metadata. A stamp must match the final visible 565 pixel,
// including the result of depth tests, lighting, shroud and overlapping units.
// The game, its saves and its network stream never read the presentation data.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <unordered_map>
#include <vector>
#include <cmath>
#include "mo_sprites.hpp"
#include "mo_silhouettes.hpp"
#include "mo_sites.hpp"
#include "mo_mounts.hpp"
#include "mo_equipment.hpp"
#include "mo_turntable.hpp"
#include "mo_research.hpp"
#include "mo_dishposes.hpp"
#include "mo_aerial_registry.hpp"
#include "mo_siloposes.hpp"
#include "mo_flagposes.hpp"
#include "mo_hammerposes.hpp"
#include "mo_dome_damage.hpp"
#include "mo_damage_part.hpp"
#include "mo_glacierposes.hpp"
#include "mo_chamberposes.hpp"
#include "mo_pulse_marks.hpp"
#include "mo_processingposes.hpp"
#include "mo_atmosphere.hpp"
#if defined(__aarch64__)
#include <arm_neon.h>
#endif
#if defined(__APPLE__) && defined(__aarch64__)
#include <dispatch/dispatch.h>
#endif

namespace mo_world {
enum { Building=32, MonumentSeam=33, Pavement=48, Tree=64, Wall=80, Infantry=96, Vehicle=112, UnitShape=120, Aircraft=128, Machinery=144, Animation=160, Blast=192, Shadow=224, StructureShadow=225, Ground=255 };
struct Light { float x,y,radius,energy; };
struct Lighting {
    float worldX,worldY,count,enabled;
    Light lights[8];
    struct Debris { float x,y,age,size; } sources[8];
};
struct Spark {
    int x,y,frame;
    float radius,strength,cx,cy;
    uint32_t stamp;
};
struct Scene {
    // Low 16 bits are the final color, bits 16-23 hold a material identifier.
    std::vector<uint32_t> tiles, composite;
    std::vector<uint16_t> saved;
    std::vector<uint16_t> initialPixels;
    std::vector<size_t> roofClaims;
    // A few buildings already contain the machinery in their painted
    // silhouette. Keep their original depth checks and discard only the
    // duplicate, displaced fittings in the presentation copy.
    struct Fitting { uint16_t x,y,before,after,token; uint8_t tag; unsigned next; };
    std::vector<Fitting> fittings,cachedPaint;
    std::array<unsigned,4096> fittingHeads{};
    static unsigned fittingBucket(int x,int y) {
        return (unsigned(x)*997+unsigned(y)*1877)&4095;
    }
    bool pendingFitting(int x,int y,uint32_t mark,uint32_t ref) const {
        // A rejected part can leave palette black or a temporary Ground
        // mark. Neither is evidence of a visible front pixel on its own.
        auto &entries=cache?cachedPaint:fittings;
        for (unsigned i=fittingHeads[fittingBucket(x,y)];i;i=entries[i-1].next) {
            auto &f=entries[i-1];
            if (f.x==x && f.y==y) return f.after==uint16_t(mark) && f.tag==(mark>>16) &&
                f.token==((ref>>16)&4095);
        }
        return false;
    }
    void preserve(int x,int y,uint16_t before,uint16_t after,unsigned tag) {
        // Several rear animations can cover the same point. Retain the
        // original front colour for the entire chain, but only while the
        // exact owner is still present. Bound storage by touched pixels.
        auto &entries=cache?cachedPaint:fittings;
        const auto &refs=cache?art.tiles:art.frame;
        uint16_t token=uint16_t((refs[size_t(y)*width+x]>>16)&4095);
        auto &head=fittingHeads[fittingBucket(x,y)];
        for (unsigned i=head;i;i=entries[i-1].next) {
            auto &f=entries[i-1];
            if (f.x!=x || f.y!=y) continue;
            const bool fromEdge=f.tag>=176 && f.tag<=184 && tag==Building;
            if (f.token!=token || (f.tag!=tag && !fromEdge) || f.after!=before) f.before=before;
            f.after=after;
            f.token=token;
            f.tag=uint8_t(tag);
            return;
        }
        entries.push_back({uint16_t(x),uint16_t(y),before,after,token,uint8_t(tag),head});
        head=unsigned(entries.size());
    }
    // A damaged panel and a remapped mechanism use the original colour in
    // their Metal shading. A correct owner alone cannot protect that tint.
    static bool samplesPaint(unsigned tag,const uint32_t *r) {
        if (tag>=176 && tag<=184) return ((r[2]>>8)&255)==Building;
        if (((r[2]>>8)&255)!=tag) return false;
        const unsigned flags=r[2]>>24;
        return tag==Machinery || tag==Animation || tag==Wall ||
            (tag==Building && (flags&1));
    }
    void carryPaint(int dx,int dy,int tx,int ty) {
        unsigned count=0;
        for (auto f:cachedPaint) {
            const int x=f.x+dx,y=f.y+dy;
            if (unsigned(x)>=unsigned(width) || unsigned(y)>=unsigned(height)) continue;
            const size_t p=size_t(y)*width+x;
            if (!f.token || f.token>=art.nextBase || ((art.tiles[p]>>16)&4095)!=f.token ||
                tiles[p]!=(uint32_t(f.tag)<<16|f.after)) continue;
            auto *r=art.record(f.token,width,height);
            // A second body can turn an edge into a direct building
            // sample, retaining its saved terrain colour in the reference.
            const bool edgeBody=f.tag==Building && ((r[2]>>8)&255)==Building && (art.tiles[p]>>28);
            if ((!edgeBody && !samplesPaint(f.tag,r)) || !contains(r,x+tx,y+ty)) continue;
            f.x=uint16_t(x); f.y=uint16_t(y);
            if (cache) {
                auto &head=fittingHeads[fittingBucket(x,y)];
                f.next=head;
                head=count+1;
            } else if (initialPixels[p]==f.after) {
                // Further rejected live frames can extend this repair. Keep
                // the cached original independent of that short-lived chain.
                // Cached points were already unique before translation.
                auto &head=fittingHeads[fittingBucket(x,y)];
                f.next=head;
                fittings.push_back(f);
                head=unsigned(fittings.size());
            }
            cachedPaint[count++]=f;
        }
        cachedPaint.resize(count);
    }
    int fittingCell=-1;
    unsigned driveFrame=0;
    int keepUpper=0;
    bool registeredPart=false;
    bool movingBody=false;
    bool panelMatte=false;
    struct DamageFit {
        int w=0,h=0,x=0,y=0;
        unsigned health=1;
        bool repeatsRoofOverFire=false;
        explicit operator bool() const {return w>0;}
    };
    DamageFit damagedPart{};
    struct HousePaint { Site site; unsigned team=0; };
    // Animation-only structures still select an empty pose. Remember only
    // the colour of the actual visible site. Never keep engine pointers.
    // A bucket number is not a building identity. In a single base a
    // power plant, Tesla reactor and derrick can have the same low byte.
    // Keep a key for each site and validate the live draw separately.
    struct SiteHash {
        size_t operator()(const Site &p) const {
            if (!p) return 0;
            return unsigned(p.x)*661u+unsigned(p.y)*29u+p.cell*7u;
        }
    };
    struct SameSite {
        bool operator()(const Site &a,const Site &b) const {
            return a.same(b) || (!a && !b);
        }
    };
    std::unordered_map<Site,HousePaint,SiteHash,SameSite> remaps;
    HousePaint &remap(Site p) { return remaps[p]; }

    bool exhaustClip=false;
    unsigned exhaustStage=0;
    unsigned beaconStage=0;
    unsigned openingCage=0, duplicateCage=0;
    bool rising=false;
    bool flagClip=false;
    bool yardMast=false;
    // Clock two independent additions against their own drawing, not
    // presentation time. Offsets refer to the original healthy base.
    struct Inset { int x,y,w,h; unsigned shift,phase; };
    Inset inset{};
    unsigned cargoFit=0, clothStage=0;
    bool liveFitting=false;
    bool foundationAfterBody=false;
    mo_art::Pose pavement{};
    // A bib is drawn by the game after the upper structure, with the
    // ground gradient. Match only the measured poses of these sites.
    struct Deck { int paint=0, width=0, height=0; };
    // The separate ground drawing uses its own measured frame, unrelated
    // to the height of the visible roof (which may be clipped by the map).
    static Deck deckFor(unsigned cell,bool damaged=false) {
        if(damaged) switch(cell) {
            case 18:  return {18,117,61};
            case 50:  return {50,105,54};
            case 79:  return {79,92,69};
            case 81:  return {81,205,152};
            case 105: return {105,86,42};
            default:break;
        }
        switch (cell) {
            case 18:  return {18,123,63};
            case 20:  return {20,94,48};
            case 29:  return {29,210,105};
            case 31:  return {31,209,109};
            case 48:  return {48,63,36};
            case 50:  return {50,104,56};
            case 52:  return {144,201,103};
            case 77:  return {77,80,39};
            case 79:  return {79,91,64};
            case 81:  return {81,205,77};
            case 92:  return {92,114,61};
            case 105: return {105,87,44};
            case 106: return {106,84,43};
            case 131: return {31,210,104};
            default: return {};
        }
    }
    static unsigned deckCell(unsigned cell,int w,int h,bool damaged=false) {
        // The damaged Aerodome bib has one remote fleck 75 rows above
        // the actual runway. Never derive the strip origin from its height.
        const auto deck=deckFor(cell,damaged);
        return w==deck.width && h==deck.height ? unsigned(deck.paint) : 0;
    }

    const void *surface=nullptr;
    const unsigned char *bits=nullptr;
    int stride=0,width=0,height=0,worldX=0,worldY=0;
    int x0=0,y0=0,x1=0,y1=0;
    int kind=0,material=0;
    bool cache=false,enabled=false;
    bool debug=getenv("MO_WORLD_STATS")!=nullptr;
    bool map=getenv("MO_WORLD_MASK")!=nullptr;
    int draws=0, mobiles=0;
    // Coarse 128 x 64 screen bins. Exclude vehicles away from any
    // loading ramp without walking their pixels again. Scene::begin
    // already caps the viewport at 6144 x 3072.
    std::array<uint64_t,48> deckRows{};
    static uint64_t deckColumns(int left,int right) {
        return (~uint64_t(0)<<(left/128)) & ((uint64_t(1)<<((right+127)/128))-1);
    }
    void markDeck(const uint32_t *r,int tx,int ty) {
        const int x=int16_t(r[0])-tx,y=int16_t(r[0]>>16)-ty;
        const int left=std::max(0,x),top=std::max(0,y);
        const int right=std::min(width,x+int(r[1]&2047)),bottom=std::min(height,y+int((r[1]>>16)&2047));
        if (left>=right || top>=bottom) return;
        const auto bits=deckColumns(left,right);
        for (int i=top/64;i<=(bottom-1)/64;++i) deckRows[i]|=bits;
    }
    int sparkCount=0;
    Spark sparks[32]{};
    Lighting lights{};
    mo_art::Sprites art;
    mo_art::Silhouettes silhouettes;
    bool equipmentReady=false,turnsReady=false;
    Site site;
    Site owner[mo_art::Sprites::limit]{};
    Atmosphere weather;
    int tick=0;
    // A deferred mouse repaint can present the same completed tactical
    // pass more than once. Distinguish different passes at a paused tick.
    uint64_t artRevision=0;

    void begin(void *target,void *data,int pitch,int bpp,int sw,int sh,int w,int h,
               int tx,int ty,bool background,bool reset) {
        ++artRevision;
        surface=nullptr;
        bits=nullptr;
        kind=0;
        site={};
        foundationAfterBody=false;
        // A fitting belongs to one foreground pass in one viewport. Drop
        // its screen coordinates before a resize, pan or invalid surface.
        if (!fittings.empty() || !cachedPaint.empty()) {
            fittingHeads.fill(0);
            fittings.clear();
        }
        if (!enabled || !data || bpp!=2 || sw<w || sh<h || w<1 || h<1 || w>6144 || h>3072 || pitch<2*w) {
            cachedPaint.clear();
            remaps.clear();
            width=height=sparkCount=mobiles=0;
            art.live=false;
            lights={};
            return;
        }
        const size_t n=size_t(w)*h;
        if (width!=w || height!=h) {
            cachedPaint.clear();
            remaps.clear();
            art.live=false;
            sparkCount=mobiles=0;
            width=w;
            height=h;
            tiles.assign(n,0);
            composite.resize(n);
            worldX=tx;
            worldY=ty;
        }
        // The original tile surface moves by whole map pixels. Carry the
        // matching static building coverage along on a pan, repaint the strips.
        const int dx=worldX-tx,dy=worldY-ty;
        bool clear=(background && reset) || dx<=-w || dx>=w || dy<=-h || dy>=h;
        art.cameraX=tx; art.cameraY=ty;
        art.begin(background,clear,w,h,dx,dy);
        if (clear || !art.live) remaps.clear();
        // Actor phases are valid for one foreground pass only. Power cut,
        // pause, sell, fog and a blank animation frame must not latch a light.
        openingCage=0;
        if (!background) deckRows.fill(0);
        if (art.live) for (unsigned k=1;k<art.nextBase;++k) {
            auto *r=art.record(k,w,h);
            if (((r[2]>>8)&255)==Building) {
                if (!background) r[2]&=0xff00ffffu;
                unsigned body=r[2]&255;
                if (body==54 || body==81 || body==106 || body==107 || body==131) r[1]&=0x07ff07ffu;
            } else if ((r[2]&65535u)==(31u|(Pavement<<8))) {
                // Flight strip flashes must not survive a missed or unpowered draw.
                r[1]&=0x07ff07ffu;
            } else if (!background && loadingRecord(r)) {
                markDeck(r,tx,ty);
            }
        }
        if (clear || !art.live) cachedPaint.clear();
        if (clear) {
            std::fill(tiles.begin(),tiles.end(),0);
        } else if (dx || dy) {
            const int left=std::max(dx,0),top=std::max(dy,0);
            const int right=w+std::min(dx,0),bottom=h+std::min(dy,0);
            // During a small pan the copied area covers almost every pixel.
            // Clear just the four newly exposed strips.
            std::fill_n(composite.data(),size_t(top)*w,0);
            for (int y=top;y<bottom;++y) {
                auto *dest=composite.data()+size_t(y)*w;
                if (left) std::fill_n(dest,left,0);
                memcpy(dest+left,tiles.data()+size_t(y-dy)*w+(left-dx),size_t(right-left)*sizeof(uint32_t));
                if (right<w) std::fill_n(dest+right,w-right,0);
            }
            std::fill_n(composite.data()+size_t(bottom)*w,size_t(h-bottom)*w,0);
            tiles.swap(composite);
        }
        cache=background;
        if (!cache) {
            memcpy(composite.data(),tiles.data(),n*sizeof(uint32_t));
            // A native voxel, infantryman or a light can be drawn on a
            // nearer roof before a rear fitting arrives. Keep evidence of
            // which static stamps actually matched at the start of the pass.
            // Never restore the old colour over those foreground objects.
            if (art.live && art.nextBase>1) {
                initialPixels.resize(n);
                const auto *src=static_cast<const unsigned char *>(data);
                for (int y=0;y<h;++y)
                    memcpy(initialPixels.data()+size_t(y)*w,src+size_t(y)*pitch,size_t(w)*2);
            } else initialPixels.clear();
            sparkCount=0;
            weather.bodyCount=0; weather.key=0;
            weather.exhaustCount=0;
        }
        if (!cachedPaint.empty()) carryPaint(dx,dy,tx,ty);
        worldX=tx;
        worldY=ty;
        surface=target;
        bits=static_cast<const unsigned char *>(data);
        stride=pitch;
    }
    const uint16_t *line(int y) const {
        return reinterpret_cast<const uint16_t *>(bits+size_t(y)*stride);
    }
    void selectPose(int type,const char *name,int facing,int action,int phase,unsigned team) {
        // Some structures draw pavement or a loading ramp separately, after
        // ending the main pose but before leaving the building's draw scope.
        // An unrecognised body, construction frame or unloading door must
        // keep its ordinary depth-tested drawing.
        foundationAfterBody=!type && cache && kind==Building && art.pose.material==Building &&
                            art.pose.cell>=16 && art.pose.cell<144;
        pavement={};
        if (foundationAfterBody && site && site.cell==art.pose.cell && silhouettes.paint(site.cell)) {
            const auto deck=deckFor(site.cell,art.pose.flags&1u);
            if (deck.paint && art.pose.flags<=1u) {
                pavement=art.pose;
                pavement.material=Pavement;
                pavement.cell=deck.paint;
            }
        }
        art.pose.select(type,name,facing,action,phase,team);
        if (type==6 && name && !phase) {
            // A wall lives in the map overlay list. Its pose carries the
            // original connection and damage bits, independent of tint.
            const int post=mo_art::structure(name);
            if (silhouettes.paint(post))
                art.pose.motion=post==23 ? 1 : post==59 ? 2 : post==88 ? 3 : post==114 ? 4 : 0;
        }
        // The five field spawners are replaced immediately by individual
        // charges. They share the measured image and bounds, but retain
        // their own flat, depth-tested sites and never extend over a roof.
        if (type==1 && site.flat && !art.pose.material && name) {
            char key[9];
            auto id=mo_art::rosterId(name,key);
            static constexpr struct Field { std::string_view id; int cell; } fields[]={
                {"GACRYO",44},{"NATRAP",74},{"YAVNMM",102},{"FAFILD",117},{"FACONF",118}};
            for (auto &f:fields) if (id==f.id && silhouettes.paint(f.cell)) {
                art.pose.material=Building;
                art.pose.cell=f.cell;
                art.pose.flags=action?1:0;
                art.pose.team=team;
                break;
            }
        }
        if (type==1 && site && site.cell==art.pose.cell && silhouettes.paint(site.cell)) {
            remap(site)={site,team};
        }
    }
    bool before(void *target,int bx,int by,int bw,int bh,int x,int y,int w,int h,bool darken) {
        if (!kind || target!=surface || !surface || w<=0 || h<=0) return false;
        // In Draw_Shape the destination rectangle is relative to the window.
        x0=std::max(bx,bx+x); y0=std::max(by,by+y);
        x1=std::min(width,bx+std::min(bw,x+w)); y1=std::min(height,by+std::min(bh,y+h));
        if (x0>=x1 || y0>=y1 || x0<0 || y0<0) return false;
        const int span=x1-x0;
        const size_t needed=size_t(span)*(y1-y0);
        if (saved.size()<needed) saved.resize(needed);
        for (int row=y0;row<y1;++row)
            memcpy(saved.data()+size_t(row-y0)*span,line(row)+x0,span*sizeof(uint16_t));
        material=darken ? Shadow : (kind&255);
        fittingCell=-1;
        registeredPart=movingBody=panelMatte=false;
        damagedPart={};
        driveFrame=0;
        keepUpper=0;
        exhaustClip=false;
        duplicateCage=exhaustStage=beaconStage=approach=0;
        inset={};
        cargoFit=clothStage=0;
        rising=false;
        flagClip=false;
        yardMast=false;
        liveFitting=false;
        if (cache && material==Building && foundationAfterBody && pavement.material==Pavement &&
            site && int(deckCell(site.cell,w,h,pavement.flags&1u))==pavement.cell) {
            material=Pavement;
            art.pose=pavement;
            art.before(material,cache,width,height,bx+x+worldX,by+y+worldY,w,h);
            art.pose={};
            if (!art.current) material=Building;
        } else art.before(material,cache,width,height,bx+x+worldX,by+y+worldY,w,h);
        // Sprites reuses actor slots every pass and hidden base slots during
        // long scrolls. Set the owner even for a new, unowned sprite.
        if (art.current) {
            unsigned id=art.current>>16;
            if (cache && material==Building && site && !owner[id].same(site)) art.sample[id]=0;
            owner[id]=site;
        }
        return true;
    }
    // Attach the current *observed* machinery stage to its own painted
    // base. This is opt-in per logical clip. A live upgrade, a production
    // door, a damaged assembly or a missing owner stays in the engine.
    #include "mo_shield_contact.hpp"
    void driveDamagedMount(const char *clip,unsigned frame) {
        if (!art.live || !art.current || cache || !site || !clip || material!=Animation ||
                frame>=32 || !silhouettes.paint(site.cell)) return;
        const auto &dye=remap(site);
        if (site.same(dye.site)) mo_art::registerDamagedMount(
            art.record(art.current>>16,width,height),site.cell,clip,frame,dye.team);
    }
    // The damaged hammer, derrick and factory each have their own
    // foundation and pivot. A former drawing at the same site can
    // still have a slot, so require an actual cached fragment as well.
    bool actuatorBase(const uint32_t *part,int dx,int dy,int w,int h,bool factoryFan=false) {
        const int x=int16_t(part[0])-dx,y=int16_t(part[0]>>16)-dy;
        if (!silhouettes.hasDamage(site.cell,w,h)) return false;
        for(int sy:{2,1,3})for(int sx:{2,1,3}) {
            int u=x-worldX+w*sx/4,v=y-worldY+h*sy/4;
            if (unsigned(u)>=unsigned(width) || unsigned(v)>=unsigned(height)) continue;
            size_t p=size_t(v)*width+u;
            if ((tiles[p]>>16)!=Building || p>=initialPixels.size() ||
                uint16_t(tiles[p])!=initialPixels[p]) continue;
            unsigned id=(art.tiles[p]>>16)&4095;
            if (!id || id>=art.nextBase || !site.same(owner[id])) continue;
            auto *base=art.record(id,width,height);
            // The six factory fan poses can already be attached when
            // the flag is drawn. No other body or phase can use this.
            unsigned stamp=base[2];
            if (factoryFan && site.cell==20 && ((stamp>>17)&127u)<=6u)
                stamp&=~(7u<<17);
            if (stamp==(0x01000000u|(Building<<8)|unsigned(site.cell)) &&
                base[1]==mo_art::Sprites::pair(w,h) &&
                int16_t(base[0])==x && int16_t(base[0]>>16)==y) return true;
        }
        return false;
    }
    #include "mo_ore_contact.hpp"
    #include "mo_barracks.hpp"
    #include "mo_approach.hpp"
    #include "mo_factory_fan.hpp"
    #include "mo_damaged_dish.hpp"
    #include "mo_furnace_contact.hpp"
    void driveWorkshop(const char *clip,unsigned frame) {
        if (!art.live || !art.current || cache || !site || !clip || material!=Machinery ||
            !silhouettes.paint(site.cell) || frame>=127) return;
        auto is=[clip](const char *name) { return !strcmp(clip,name); };
        const unsigned cell=site.cell;
        if (cell==75) { driveBarracks(clip,frame); return; }
        if (cell==31 || (cell==131 && is("CAAIRF_A"))) { driveApproach(clip,frame); return; }
        if ((cell==48 || cell==77 || cell==105) && registerWornOre(clip,frame)) return;
        if ((cell==109 || cell==112) && registerDamagedFurnace(clip,frame)) return;
        if (cell==41 && site.same(remap(site).site) && !site.flat) {
            // The camouflaged pillbox has three independent leaf layers.
            // A and B are shared. C and CD have the same art but distinct
            // health states. Protect only the tiny centre of the actual
            // bunker, leaving the outer foliage in its original theatre.
            auto *part=art.record(art.current>>16,width,height);
            const unsigned blend=part[2]>>24;
            if ((part[2]&65535u)!=(255u|(Machinery<<8))) return;
            if (is("GACPIL_A") && frame<2 && part[1]==(29u|(24u<<16)) && blend==6u)
                damagedPart={28,24,0,0,2};
            else if (is("GACPIL_B") && frame<3 && part[1]==(28u|(13u<<16)) && !blend)
                damagedPart={28,24,1,6,2};
            else if (frame<2 && part[1]==(51u|(24u<<16)) &&
                     ((is("GACPIL_C") && blend==6u) || (is("GACPIL_CD") && blend==4u)))
                damagedPart={28,24,-12,0,unsigned(is("GACPIL_CD"))};
            if (damagedPart) {
                fittingCell=41;
                registeredPart=true;
            }
            return;
        }
        // A damaged mechanism can draw a second copy of its own housing.
        // Only replace its exact phase, at the registered pivot of the
        // same visibly damaged body. Leave independent effects untouched.
        if (const auto *d=mo_art::damagePart(cell,clip,frame)) {
            auto *part=art.record(art.current>>16,width,height);
            if ((part[2]&0xff00ffffu)==(255u|(Machinery<<8)) && part[1]==d->size &&
                silhouettes.hasDamage(cell,d->bw,d->bh) && site.same(remap(site).site)) {
                // These drawings include the roof behind the moving part.
                // The B layers of the reactor and yard remain independent.
                const bool repeat=(cell==43 && is("GAROBO_AD")) || (cell==76 && is("YAPOWR_AD")) ||
                                  (cell==78 && is("YAVULT_AD")) || (cell==129 && is("FACNST_AD"));
                damagedPart={d->bw,d->bh,d->x,d->y,1,repeat};
                fittingCell=int(cell);
                registeredPart=true;
                driveFrame=d->zero==255 ? 0u:1u+frame-d->zero;
            }
            return;
        }

        if (turnsReady && mo_art::turntable::first(cell)<mo_art::turntable::count && !site.flat &&
            (art.current>>16)>=mo_art::Sprites::split && owner[art.current>>16].same(site)) {
            const auto &dye=remap(site);
            if (site.same(dye.site) && mo_art::turntable::bind(
                    art.record(art.current>>16,width,height),cell,clip,frame,dye.team)) return;
        }
        if (cell==27 || cell==45 || cell==119 || cell==123) {
            const auto &dye=remap(site);
            if (site.same(dye.site))
                mo_art::registerMount(art.record(art.current>>16,width,height),cell,clip,frame,dye.team);
            return;
        }
        if (cell==138 && is("PROTEFX")) { rememberShield(frame); return; }
        if (cell==53 || cell==82 || cell==96 || cell==108) {
            const auto &dye=remap(site);
            if (site.same(dye.site) && !site.flat && (art.current>>16)>=mo_art::Sprites::split &&
                owner[art.current>>16].same(site)) {
                auto *r=art.record(art.current>>16,width,height);
                if (const auto *p=mo_art::registerAerial(r,cell,clip,frame,dye.team)) {
                    // The damaged spire repeats its lower building on every
                    // turn. Its lowest moving edge is at native Y = -10.
                    // Only a stamped, same-pivot damaged base can replace
                    // the lower rows. Other aerials are separate mechanisms.
                    if (cell==82 && silhouettes.hasDamage(82,81,75)) {
                        damagedPart={81,75,p->x+42,p->y+25};
                        fittingCell=82;
                        registeredPart=true;
                        keepUpper=-9-p->y;
                    }
                    return;
                }
            }
        }
        if (cell==103 && !site.flat && (art.current>>16)>=mo_art::Sprites::split &&
            site.same(owner[art.current>>16]) && site.same(remap(site).site) &&
            mo_art::registerTraining(art.record(art.current>>16,width,height),clip,frame)) return;
        if (equipmentReady && (cell==17 || cell==29 || cell==54 || cell==83 || cell==103) &&
            !site.flat && (art.current>>16)>=mo_art::Sprites::split && owner[art.current>>16].same(site)) {
            const auto &dye=remap(site);
            if (site.same(dye.site) && mo_art::registerEquipment(
                    art.record(art.current>>16,width,height),cell,clip,frame,dye.team)) return;
        }
        if (cell>=108u && cell<=110u && !site.flat && (art.current>>16)>=mo_art::Sprites::split &&
            owner[art.current>>16].same(site) && site.same(remap(site).site) &&
            mo_art::registerResearch(art.record(art.current>>16,width,height),cell,clip,frame)) return;
        if ((cell==38 || cell==69 || cell==121 || cell==94) && !site.flat && (art.current>>16)>=mo_art::Sprites::split &&
            owner[art.current>>16].same(site) && site.same(remap(site).site) &&
            mo_art::registerPulse(art.record(art.current>>16,width,height),cell,clip,frame)) return;
        const auto housing=mo_art::housing(cell);
        if (housing.name) {
            // An empty base must still have selected a matching house.
            // Never borrow the remap of a neighbouring or hidden object.
            auto *r=art.record(art.current>>16,width,height);
            const auto &dye=remap(site);
            const int w=r[1]&2047, h=(r[1]>>16)&2047;
            const auto worn=mo_art::wornHousing(cell);
            if (worn.clip && is(worn.clip) && cell!=113 && cell!=58) {
                // Capture the actual stage. Damage on a disabled building
                // can freeze the original pre-loop pose (notably NAIRDM).
                // CASHLD is a neutral Tech building and can have no paint
                // record. In that case do not borrow a previous team.
                const auto step=frame-worn.first;
                const bool painted=site.same(dye.site);
                if ((!painted && cell!=138) || !worn.pose(step,w,h) || !silhouettes.hasMotion() ||
                    !silhouettes.hasDamage(cell,worn.width,worn.height) ||
                    (r[3]&0xc000f000u) || (r[3]>>16)>=12288u ||
                    !mo_art::registerFitting(r,0x81u|(step<<1),painted ? dye.team : 0u)) return;
                // Keep the exact bank coordinates and zoom for the moving
                // part. The display layer reads stage bits 1:6 of flags.
                r[2]=(r[2]&~255u)|cell;
                movingBody=true;
                return;
            }
            if (cell==52 && is("NAAIR_C") && frame<3 && w==85 && h==72 &&
                !(r[2]>>24) && site.same(dye.site)) {
                beaconStage=frame+1;
                return;
            }
            // The airbase also animates its entire strip. Keep that
            // lower pass on the ground and pass on the real lamp stage.
            if (cell==52 && is("NAAIR_D") && frame<16 && site.same(dye.site) &&
                    deckCell(cell,w,h)==144 && !(r[2]>>24)) {
                material=Pavement;
                r[2]=144u|(Pavement<<8)|((frame+1)<<17);
                r[3]=dye.team|0x38000000u;
                return;
            }
            if (cell==58) {
                const int step=mo_art::damagedSiloStep(clip,frame,w,h);
                if (step>=0) {
                    // H retains its original 16 motion masks. The next
                    // 16 steps have no static mask, so even a fully
                    // raised missile uses only actual visible pixels.
                    const unsigned id=art.current>>16;
                    if (id<mo_art::Sprites::split || id>=art.nextActor || site.flat ||
                        !site.same(owner[id]) || !site.same(dye.site) ||
                        r[2]!=(255u|(Machinery<<8)|(2u<<17)) ||
                        (r[3]&65535u)+2u*w>4096u || (r[3]>>16)+2u*h>12288u ||
                        (step<16 && !worn.pose(step,w,h)) || !silhouettes.hasMotion() ||
                        !silhouettes.hasDamage(cell,worn.width,worn.height) ||
                        !mo_art::registerFitting(r,0x81u|(unsigned(step)<<1),dye.team)) return;
                    r[2]=(r[2]&~255u)|cell;
                    movingBody=true; // keep the full bank address through upload
                    return;
                }
                // Nothing on the base layer. Only the original visible
                // actor may own these moving pixels. Never enlarge a
                // closed door by borrowing the static open-silo mask.
                const int pose=mo_art::siloPose(clip,frame,w,h);
                if (pose<0 || !site.same(dye.site) || (r[2]>>24)) return;
                r[2]=cell|(Machinery<<8)|(unsigned(pose+1)<<17)|0x80000000u;
                r[3]=dye.team|0x38000000u;
                // The closed position has a matching fixed footprint.
                // The other shapes use live depth only, including raised
                // and empty positions of exactly the same rectangle.
                movingBody=pose==0;
                return;
            }
            const int left=mo_art::leftMargin(cell,frame,w,h);
            if (!is(housing.name) || !site.same(dye.site) || left<0 || (r[2]>>24)) return;

            // The flags byte records that this is an actual housing and
            // how many extra rows precede its fixed foundation. Keep the
            // native actor rectangle, animation stage and depth result.
            unsigned flags=0x80u | unsigned(h-housing.height)*2u | (unsigned(left)<<4);
            r[2]=cell|(Machinery<<8)|((frame+1)<<17)|(flags<<24);
            r[3]=dye.team|0x38000000u;
            movingBody=true;
            return;
        }
        // The animated head, the four conveyor families and the gold
        // finish reuse the source frame's coordinates and depth. Bind a
        // finish only after this draw and its colour owner have matched.
        auto process=[&]() {
            const auto &dye=remap(site);
            if (site.same(dye.site))
                mo_art::registerProcessing(art.record(art.current>>16,width,height),cell,clip,frame,dye.team);
        };
        bool main=false, detail=false;
        switch (cell) {
        case 16:
            // The damaged flag pivots on a second, bent section of mast.
            // Only its own small, measured frames use this cloth profile.
            if (is("GAPILE_AD") && frame>=16 && frame<32 && site.same(remap(site).site) &&
                silhouettes.hasDamage(16,130,119)) {
                static constexpr unsigned sizes[16][2]={
                    {14,28},{15,26},{15,27},{15,27},{15,27},{15,26},{15,27},{15,28},
                    {16,26},{16,25},{16,26},{16,27},{15,27},{15,27},{15,28},{14,28}};
                auto *r=art.record(art.current>>16,width,height);
                const auto &size=sizes[frame-16];
                if (r[1]==(size[0]|(size[1]<<16)))
                    mo_art::registerFitting(r,248u,(frame-16u)<<3);
                return;
            }
            // The pennant is blue cloth on every house. Store its native
            // flutter phase in the otherwise unused blue-remap field.
            if (flagClip && is("GAPILE_A") && frame<16 && site.same(remap(site).site)) {
                static constexpr int cloth[][2]={{20,20},{21,21},{22,22},{22,23},
                    {22,24},{21,23},{21,22},{21,21},{22,19},{22,20},{22,22},
                    {22,23},{21,24},{20,24},{20,18},{20,20}};
                auto *r=art.record(art.current>>16,width,height);
                if (int(r[1]&2047)==cloth[frame][0] && int((r[1]>>16)&2047)==cloth[frame][1])
                    mo_art::registerFitting(r,248u,frame<<3);
            }
            return;
        case 17:
            main=is("GAPOWR_A");
            if (exhaustClip && is("GAPOWR_C") && frame<17) exhaustStage=frame+1;
            break;
        case 18: case 48: case 105:
            panelMatte=liveFitting && uint32_t(fittingCell)==cell;
            if (panelMatte) process();
            return;
        case 22: case 79:
            process();
            return;
        case 20: {
            if (is("GAWEAP_B")) { driveFactoryFan(clip,frame); return; }
            if (is("GAWEAP_AD")) {
                // This is a separate, bent mast. Register its live phase
                // without ever invoking the intact roof or fan selector.
                const unsigned id=art.current>>16;
                if (frame<15 || frame>=30 || id<mo_art::Sprites::split || id>=art.nextActor ||
                    !site.same(owner[id]) || !site.same(remap(site).site)) return;
                auto *r=art.record(id,width,height);
                const unsigned zoom=(r[2]>>17)&127u;
                if (r[1]==mo_art::Sprites::pair(38,30) && zoom>=2 && zoom<=4 &&
                    (r[2]&0xff01ffffu)==(255u|(Machinery<<8)) &&
                    (r[3]&65535u)+38*zoom<=4096 && (r[3]>>16)+30*zoom<=12288 &&
                    actuatorBase(r,54,-15,199,133,true))
                    mo_art::registerFitting(r,88u,frame<<3);
                return;
            }
            if (!is("GAWEAP_A") || !site.same(remap(site).site)) return;
            auto *r=art.record(art.current>>16,width,height);
            if (mo_art::foundrySize(frame,r[1]&2047,(r[1]>>16)&2047) &&
                mo_art::registerFitting(r,88u,frame<<3)) {
                fittingCell=20; clothStage=frame+1; registeredPart=true;
            }
            return;
        }
        case 21: case 51: case 67: case 80: {
            auto *r=art.record(art.current>>16,width,height);
            const auto &dye=remap(site);
            // Crane and waterline registration. The separate moving
            // reflection has no house paint or structure of its own.
            const auto dock=mo_art::craneLayer(cell,clip,frame,r[1]&2047,(r[1]>>16)&2047);
            if (dock) {
                if (!site.same(dye.site) || !mo_art::craneSupport(*this,r,dock) ||
                    !mo_art::registerCraneLayer(r,dock,dye.team)) return;
                // The drone depot crane has no redundant housing.
                if (cell==67) return;
                if (dock.water() || cell!=80) {
                    cargoFit=dock.water() ? mo_art::dockWater : cell==21 ? 250u : 252u;
                    fittingCell=int(cell);
                    registeredPart=true;
                    damagedPart={dock.bw,dock.bh,dock.dx,dock.dy,unsigned(dock.damaged)};
                }
                return;
            }
            unsigned fit=mo_art::dockFit(cell,clip,frame,r[1]&2047,(r[1]>>16)&2047);
            if (fit && site.same(dye.site) && mo_art::registerFitting(r,fit,dye.team)) {
                // The Epsilon mast and east building face have their
                // own complementary crop. Neither covers a base texel.
                if (cell!=80) {
                    cargoFit=fit; fittingCell=int(cell); registeredPart=true;
                }
            }
            return;
        }
        case 29: case 53: {
            if (cell==29 && is("GAAIRF_CD")) {
                registerDamagedDish(clip,frame);
                return;
            }
            // Aerials are separate upper drawings. Avoid borrowing the
            // team or coverage from below the revolving plate.
            const auto &dye=remap(site);
            if (site.same(dye.site))
                mo_art::registerDish(art.record(art.current>>16,width,height),cell,clip,frame,dye.team);
            if (cell==29 && (is("GAAIRF_C") || is("GAAIRF_B"))) fittingCell=-1;
            return;
        }
        case 34: {
            const auto &dye=remap(site);
            if (!site.same(dye.site)) return;
            auto *r=art.record(art.current>>16,width,height);
            auto phase=mo_art::chamberPhase(clip,frame,r[1]&2047,(r[1]>>16)&2047);
            if (phase==64) phase=mo_art::chamberSignal(clip,frame,r[1]&2047,(r[1]>>16)&2047);
            if (phase==64 && r[2]==0x000490ffu && r[1]==mo_art::Sprites::pair(128,82)) {
                const unsigned candidate=mo_art::damagedChamberPhase(clip,frame,128,82);
                if (candidate<64 && actuatorBase(r,46,26,100,85)) phase=candidate;
            }
            if (phase<64) mo_art::registerStep(r,94,phase,dye.team);
            return;
        }
        case 35: main=is("GAWETH_H") && frame<12; break;
        case 43: main=is("GAROBO_A") && frame<20; break;
        case 47: main=is("NAPOWR_A"); break;
        case 49: main=is("NAPRIS_A"); detail=is("NAPRIS_C"); break;
        case 54:
            if (is("NANRCT_B") && frame==4 && site.same(remap(site).site)) {
                beaconStage=5;
                return;
            }
            main=is("NANRCT_A") && frame<11;
            break;
        case 56:
            if (is("NAINDP_D") && frame<15) {
                exhaustClip=true; exhaustStage=frame+1; fittingCell=56;
                return;
            }
            main=is("NAINDP_A") && frame<12;
            detail=(is("NAINDP_C") && frame<6) || (is("NAINDP_B") && frame<12);
            break;
        case 57:
            // The four superweapon drawings carry the same healthy
            // body. The same frame ordinal can have very different heat.
            main=(is("NAIRON_A") && frame<11) || (is("NAIRON_H") && frame<12) ||
                 (is("NAIRON_F") && frame<11) || (is("NAIRON_G") && frame>=11 && frame<21);
            if (art.record(art.current>>16,width,height)[1]!=(127u|(99u<<16))) return;
            break;
        case 68: case 125: {
            const auto &dye=remap(site);
            if (!site.same(dye.site)) return;
            auto *r=art.record(art.current>>16,width,height);
            int w=r[1]&2047, h=(r[1]>>16)&2047;
            if (cell==125 && mo_art::glacierPose(cell,clip,frame,w,h))
                mo_art::registerStep(r,90,frame,dye.team);
            if (cell==68) {
                unsigned phase=is("NAHAMM_B") && frame<2 ? frame :
                               is("NAHAMM_A") && frame<24 ? 2+frame : 26;
                if (mo_art::hammerSize(phase,w,h))
                    mo_art::registerStep(r,92,phase,dye.team);
                else {
                    unsigned damaged=is("NAHAMM_BD") && frame<2 ? frame :
                                     is("NAHAMM_AD") && frame<24 ? 2+frame : 26;
                    if (mo_art::damagedHammerSize(damaged,w,h) && actuatorBase(r,42,32-h,126,67))
                        mo_art::registerStep(r,92,26+damaged,dye.team);
                }
            }
            return;
        }
        case 72: main=is("NATEK_A"); break;
        case 73: main=is("NAEMPS_A"); break;
        case 76: main=is("YAPOWR_A"); break;
        case 77:
            panelMatte=is("YARIREFN_A") || is("YARIREFN_A2") ||
                       is("YARIREFN_A3") || is("YARIREFN_A4");
            if (panelMatte) process();
            return;
        case 78:
            main=is("YAVULT_A") && frame<7;
            detail=is("YAVULT_B") && frame<12;
            break;
        case 82:
        case 87: case 101:
        case 108: {
            const auto &house=remap(site);
            auto *r=art.record(art.current>>16,width,height);
            if (!site.same(house.site) || (r[2]>>24)) return;
            int w=r[1]&2047, h=(r[1]>>16)&2047;
            if (cell==82 && is("YAPSIS_A") && w>=81 && w<=84 && h==150 && frame<40) {
                // Keep the live rotating arms. The pivot and the plinth
                // meet 84 pixels below the top of this motor.
                keepUpper=84;
                if (!mo_art::registerFitting(r,8+frame*2,house.team)) return;
            } else if (cell==108 && is("FACLDP_A") && w==94 && h==164 && frame<18) {
                // The lower turbine follows the same stage as the rotor.
                keepUpper=h;
                if (!mo_art::registerFitting(r,96+frame*2,house.team)) return;
            } else if (auto d=mo_art::wornDome(cell,clip,frame,w,h)) {
                // Each broken panel has a different native lift height.
                // Reuse the same physical hinge 25 rows into its own
                // damaged skirt. A closing copy can arrive just after the
                // rising one, when that plate already carries a phase.
                if (r[1]!=mo_art::Sprites::pair(w,h) || r[2]!=0x000490ffu) return;
                if (d.closing && openingCage && openingCage+1==(art.current>>16) &&
                    site.same(owner[openingCage])) {
                    const auto *prev=art.record(openingCage,width,height);
                    if ((prev[2]&0xff00ffffu)==(149u|(Machinery<<8)|(2u<<24)) &&
                        int16_t(prev[0])==int16_t(r[0]) &&
                        int16_t(prev[0]>>16)+int((prev[1]>>16)&2047)==int16_t(r[0]>>16)+h)
                        duplicateCage=openingCage;
                }
                if (!duplicateCage) {
                    if (!actuatorBase(r,0,103-h,125,103)) return;
                    rising=d.rising;
                    keepUpper=h-78;
                    mo_art::registerWornDome(r,d,house.team);
                }
                damagedPart={125,103,0,103-h};
            } else if ((cell==87 || cell==101) && w==125) {
                // The rising and folding clips use the same drawings in
                // reverse. All healthy poses have 78 stationary lower rows.
                // Their coarse metal must not stamp over the painted skirt.
                static constexpr int lift[]={144,146,148,150,151,152,153,156,159,165,
                                             168,169,169,170,171,170,169,169,168};
                static constexpr int hold[]={168,167,167,167,166,167,167,168};
                int pose=-1;
                const unsigned id=art.current>>16;
                if (frame<19 && (is("YAPPET_F") || is("YAPPET_H"))) {
                    pose=is("YAPPET_F") ? int(frame) : 18-int(frame);
                    if (h!=lift[pose]) return;
                    if (is("YAPPET_F")) rising=true;
                    // On the charging handoff a trailing copy of the
                    // parked cage can be drawn beside a live rising cage.
                    // Scope suppression to the same actor at the same pivot.
                    else if (openingCage && openingCage+1==id && site.same(owner[openingCage])) {
                        auto *prev=art.record(openingCage,width,height);
                        if (!(prev[2]>>24) && int16_t(prev[0])==int16_t(r[0]) &&
                            int16_t(prev[0]>>16)+int((prev[1]>>16)&2047)==int16_t(r[0]>>16)+h)
                            duplicateCage=openingCage;
                    }
                } else if (is("YAPPET_G") && frame<8 && h==hold[frame]) pose=18+int(frame);
                else if (is("YAPPET_E") && frame==0 && h==142) pose=0;
                else return;
                keepUpper=duplicateCage ? 0 : h-78;
                if (!duplicateCage) {
                    r[2]=149u|(Machinery<<8)|((unsigned(pose)+1)<<17);
                    r[3]=house.team|0x38000000u;
                }
            } else return;
            main=true;
            break;
        }
        case 81: {
            // Four independent clips. Keep the original touchdown lights
            // live on the ground. The other three sit on the painted tower.
            const auto *r=art.record(art.current>>16,width,height);
            if (!site.same(remap(site).site) || (r[2]&0xff00ffffu)!=(255u|(Machinery<<8))) return;
            if (is("YAAIRF_DD") && frame<9 && silhouettes.hasDamage(81,211,141)) {
                static constexpr int widths[]={51,11,51,51,43,51,51,51,51};
                if (int(r[1])!=(widths[frame]|(1<<16))) return;
                // This single row repeats the lamps and the roof below them.
                damagedPart={211,141,113,60,1,true};
                inset={113,60,211,141,27,frame+1};
            } else if (is("YAAIRF_C") && frame<6 && r[1]==(40u|(37u<<16)))
                inset={117,2,211,144,11,frame+1};
            else if (is("YAAIRF_D") && frame<9 && r[1]==(51u|(1u<<16)))
                inset={113,63,211,144,27,frame+1};
            else if (is("YAAIRF_B") && frame<8) {
                static constexpr int widthB[]={22,23,23,23,21,20,20,20};
                static constexpr int heightB[]={45,44,43,44,45,45,45,45};
                if (r[1]!=(unsigned(widthB[frame])|(unsigned(heightB[frame])<<16))) return;
                if (silhouettes.hasDamage(81,211,141))
                    damagedPart={211,141,181+22-widthB[frame],72-heightB[frame],2};
                main=true;
                break;
            } else return;
            registeredPart=true;
            fittingCell=int(cell);
            return;
        }
        case 83: case 100: {
            // A decoy uses the same antenna and the same running lights.
            // The crop ends at y=32 on every healthy source drawing.
            if (!is("YATECH_A") || frame>=32) return;
            const auto *r=art.record(art.current>>16,width,height);
            const int height=(frame%16>=2 && frame%16<=6) ? 174 : frame==28 ? 176 : 175;
            if (r[1]!=(78u|(unsigned(height)<<16)) || (r[2]>>24)) return;
            main=true;
            break;
        }
        case 84:
            // Only the resting grinder. The cargo cycle opens the jaws.
            main=is("YAGRND_D") && frame==0;
            break;
        case 85:
            main=is("YACLON_A") && frame<10;
            detail=is("YACLON_B") && frame<7;
            break;
        case 96: {
            const auto &dye=remap(site);
            if (is("YAPSYT_A") && frame<26 && site.same(dye.site))
                mo_art::registerFitting(art.record(art.current>>16,width,height),196+frame*2,dye.team);
            return;
        }
        case 106: case 107: {
            panelMatte=cell==106 && (is("FAWEAP_A") || is("FAWEAP_B") || is("FAWEAP_C"));
            if (!site.same(remap(site).site)) return;
            const auto *r=art.record(art.current>>16,width,height);
            if ((r[2]&0xff00ffffu)!=(255u|(Machinery<<8))) return;
            if (cell==106 && is("FAWEAP_A") && frame<6 && r[1]==(53u|(66u<<16)))
                inset={22,19,199,150,11,frame+1};
            if (cell==106 && is("FAWEAP_B") && frame<4 && r[1]==(43u|(32u<<16)))
                inset={143,79,199,150,27,frame+1};
            if (cell==106 && is("FAWEAP_AD") && frame<6 && r[1]==(52u|(65u<<16)) &&
                silhouettes.hasDamage(106,200,151)) {
                damagedPart={200,151,24,20};
                inset={24,20,200,151,11,frame+1};
            }
            if (cell==106 && is("FAWEAP_BD") && frame<4 && r[1]==(43u|(32u<<16)) &&
                silhouettes.hasDamage(106,200,151)) {
                damagedPart={200,151,144,80};
                inset={144,80,200,151,27,frame+1};
            }
            if (cell==107 && is("FAYARD_A") && frame<4 && r[1]==(37u|(18u<<16)))
                inset={70,16,212,164,11,frame+1};
            if (cell==107 && is("FAYARD_B") && frame<8 && r[1]==(48u|(18u<<16)))
                inset={133,80,212,164,27,frame+1};
            if (inset.phase) {
                // The damaged dock is 4 pixels taller. Preserve both
                // independent clocks on the same local roof sockets.
                if (cell==107 && silhouettes.hasDamage(107,213,168))
                    damagedPart={213,168,inset.x,inset.y+4,2};
                fittingCell=int(cell);
                registeredPart=true;
            }
            return;
        }
        case 109: main=is("FACYBR_C") && frame<32; break;
        case 112: main=is("FABLST_A") && frame<32; break;
        case 130: {
            const auto &dye=remap(site);
            auto *r=art.record(art.current>>16,width,height);
            if (is("CAOILD_A") && frame<32 && (r[1]&2047)==61 &&
                ((r[1]>>16)&2047)==69 && site.same(dye.site))
                mo_art::registerFitting(r,132+2*frame,dye.team);
            else if (is("CAOILD_AD") && frame>=32 && frame<64 &&
                r[1]==(61u|(69u<<16)) && site.same(dye.site) && actuatorBase(r,46,11,76,92))
                mo_art::registerStep(r,92,frame,dye.team);
            return;
        }
        case 131: {
            // The airfield sends a second, low-resolution aerial as
            // well as the running lights in the same sparse rectangle.
            const auto *p=art.record(art.current>>16,width,height);
            main=is("CAAIRF_B") && frame<8 && (p[1]&2047)==79 &&
                 ((p[1]>>16)&2047)==98 && !(p[2]>>24);
            if (main && silhouettes.hasDamage(131,217,94)) damagedPart={217,94,2,-23,2};
            break;
        }
        case 133:
            if (is("CAPLANT_BD") && frame>=25 && frame<49) {
                // This half of the same sheet has the broken housing
                // under the identical 24 puffs. Both cuts end at y=+56.
                const auto *part=art.record(art.current>>16,width,height);
                if (part[2]!=(255u|(Machinery<<8)|(2u<<17)) || site.flat ||
                    !site.same(remap(site).site) || !silhouettes.hasDamage(133,126,106)) return;
                damagedPart={126,106,0,106-int(part[1]>>16)};
                exhaustClip=true; exhaustStage=driveFrame=frame-25+1; fittingCell=133;
                return;
            }
            if (is("CAPLANT_B") && frame<24) {
                // This clip contains both the plume and the original
                // upper housing. They are a single depth-tested draw.
                exhaustClip=true; exhaustStage=driveFrame=frame+1; fittingCell=133;
                return;
            }
            detail=is("CAPLANT_C") && frame<6;
            break;
        case 142: main=is("CACOMN_B") && frame<18; break;
        case 143: main=is("CANRCT_A") && frame<11; break;
        case 126: main=is("GACNST_A"); break;
        case 127: main=is("NACNST_A"); detail=is("NACNST_C"); break;
        case 99: case 128:
            main=is("YACNST_A"); detail=is("YACNST_C");
            break;
        case 129:
            main=is("FACNST_A"); detail=is("FACNST_C") || is("FACNST_B");
            break;
        default: return;
        }
        if (!main && !detail) return;
        registeredPart=true;
        driveFrame=main && !duplicateCage ? frame+1 : 0;
        fittingCell=int(cell);
        yardMast=false;
        liveFitting=false;
    }
    void fitting(const char *clip) {
        // Match individual idle drawings, never by prefix. Flags, lamps,
        // upgrades, damage, production cycles and fog remain separate.
        if (cache || material!=Machinery || !art.current || !clip) return;
        if (!strcmp(clip,"YACNST_A")) {
            yardMast=site && site.cell==mo_art::structure("YACNST");
            return;
        }
        if (!strcmp(clip,"GAPILE_A")) {
            // The animated cloth is live. The black matte around it belongs
            // to the original roof and must not cut a hole in the new one.
            flagClip=true;
            fittingCell=mo_art::structure("GAPILE");
            return;
        }
        // These attachments animate on their own building. Their legacy
        // bounds can reach a nearer HD wall or antenna. Occlude only there.
        static constexpr const char *attachments[][5]={
            {"GACNST","GACNST_E","GACNST_F",nullptr,nullptr},
            {"GAPILE","GAPILE_B",nullptr,nullptr,nullptr},
            {"GAREFN","GAREFNL1","GAREFNL2","GAREFNL3",nullptr},
            {"NAREFN","NAREFNL1","NAREFNL2","NAREFNL3","NAREFNL4"},
            {"FAREFN","FAREFNL1","FAREFNL2","FAREFNL3","FAREFNL4"}
        };
        for (auto &parts:attachments) if (clip[0]==parts[0][0]) {
            for (unsigned i=1;i<5 && parts[i];++i) if (!strcmp(clip,parts[i])) {
                liveFitting=true;
                fittingCell=mo_art::structure(parts[0]);
                return;
            }
        }
        // The simulation owns the plume timing. The selected plant art
        // determines the number and position of its outlets.
        if (!strcmp(clip,"GAPOWR_C")) {
            exhaustClip=true;
            fittingCell=mo_art::structure("GAPOWR");
            return;
        }
        static constexpr struct { const char *part, *body; } pairs[]={
            {"GAPOWR_A","GAPOWR"}, {"GACNST_A","GACNST"},
            {"GATECH_A","GATECH"}, {"GAAIRF_B","GAAIRC"}, {"GAAIRF_C","GAAIRC"}
        };
        for (const auto &p:pairs) if (!strcmp(clip,p.part)) {
            fittingCell=mo_art::structure(p.body);
            break;
        }
    }
    // The front edge of a footprint falls one pixel for every two across.
    // Compare it over the shared columns, not over the whole map. A yard
    // and a barracks can be side by side while the door is in front of the
    // yard's apron throughout the small area where their drawings meet.
    static int buildingOrder(const uint32_t *a,const uint32_t *b) {
        auto mid=[](const uint32_t *p){return 2*int16_t(p[0])+int(p[1]&2047);};
        auto foot=[](const uint32_t *p){return int16_t(p[0]>>16)+int((p[1]>>16)&2047);};
        const int dx=std::abs(mid(a)-mid(b)),dy=4*(foot(a)-foot(b));
        if (dy>dx || dy < -dx) return dy>0 ? 1 : -1;
        if (!dy) return 0;
        // A non-square foundation's front tip lies 15 pixels off centre
        // per cell of width minus height. Use doubled X throughout, so
        // odd crop widths and negative world coordinates stay symmetric.
        struct Footprint { int8_t w,h; };
        static constexpr auto footprints=[] {
            std::array<Footprint,256> table{};
#define MO_STRUCTURE(name, id, family, w, h) table[id]={w,h};
#include "mo_structure_list.inc"
#undef MO_STRUCTURE
            // These two foundations have unoccupied corners.
            table[42]={}; // GASTAS
            table[54]={}; // NANRCT
            return table;
        }();
        const auto A=footprints[a[2]&255],B=footprints[b[2]&255];
        if (!A.w || !B.w) return 0;
        const int ax=mid(a)+30*(A.w-A.h),bx=mid(b)+30*(B.w-B.h);
        const int left=std::max(int16_t(a[0]),int16_t(b[0]));
        const int right=std::min(int16_t(a[0])+int(a[1]&2047),int16_t(b[0])+int(b[1]&2047));
        if (left>=right) return 0;
        // The difference of the two V-shaped edges is monotone in X.
        // If the two ends disagree or tie, keep native depth everywhere
        // in this overlap. Never split a wall along an arbitrary column.
        auto depth=[=](int x){return dy-std::abs(x-ax)+std::abs(x-bx);};
        const int first=depth(2*left+1),last=depth(2*right-1);
        return int(first>0 && last>0)-int(first<0 && last<0);
    }
    static bool contains(const uint32_t *rec,int x,int y) {
        return unsigned(x-int16_t(rec[0]))<(rec[1]&2047u) &&
               unsigned(y-int16_t(rec[0]>>16))<((rec[1]>>16)&2047u);
    }
    // The Epsilon mast's idle frames include scattered fragments of the
    // lower original dome. Keep the moving assembly and all connected
    // supports. Only reject isolated scraps on its own intact, lit roof.
    void cleanMast() {
        auto *r=art.record(art.current>>16,width,height);
        const int w=x1-x0,h=y1-y0,n=w*h;
        if (w>64 || h>64 || (r[1]&2047)!=unsigned(w) ||
            ((r[1]>>16)&2047)!=unsigned(h)) return;
        uint8_t mark[64*64];
        uint16_t queue[64*64];
        int active=0,top=0;
        for (int y=0;y<h;++y) {
            const auto *source=line(y+y0)+x0;
            for (int x=0;x<w;++x) {
                int i=y*w+x;
                mark[i]=source[x]!=saved[i];
                if (!mark[i]) continue;
                ++active;
                if (y<h/3) {mark[i]=2;queue[top++]=uint16_t(i);}
            }
        }
        if (!top || active<n/6) return;
        for (int j=0;j<top;++j) {
            int x=queue[j]%w,y=queue[j]/w;
            for (int b=std::max(0,y-1);b<=std::min(y+1,h-1);++b)
                for (int a=std::max(0,x-1);a<=std::min(x+1,w-1);++a) {
                    const int k=b*w+a;
                    if (mark[k]==1) {mark[k]=2;queue[top++]=uint16_t(k);}
                }
        }
        // A partially hidden mast isn't enough to identify the old paint.
        if (top*4<active*3 || top==active) return;
        for (int i=0;i<n;++i) if (mark[i]==1 && saved[i]) {
            const int x=x0+i%w,y=y0+i/w;
            const size_t p=size_t(y)*width+x;
            unsigned id=(art.frame[p]>>16)&4095;
            if (!id || id>=art.nextBase || !owner[id].same(site) ||
                composite[p]!=(uint32_t(Building)<<16|saved[i])) continue;
            auto *base=art.record(id,width,height);
            if ((base[2]&0x0100ffffu)!=(uint32_t(Building)<<8|site.cell) ||
                !contains(base,x+worldX,y+worldY) || !silhouettes.available(site.cell) ||
                silhouettes.clearAt(site.cell,base[1]&2047,(base[1]>>16)&2047,
                    x+worldX-int16_t(base[0]),y+worldY-int16_t(base[0]>>16),(base[2]>>24)&1u)) continue;
            const auto now=line(y)[x];
            preserve(x,y,saved[i],now,Building);
            composite[p]=(uint32_t(Building)<<16)|now;
            saved[i]=now;
        }
    }
    bool changedPixels() const {
        for (int y=y0;y<y1;++y) {
            const uint16_t *start=saved.data()+size_t(y-y0)*(x1-x0);
            if (memcmp(start,line(y)+x0,size_t(x1-x0)*sizeof(uint16_t))) return true;
        }
        return false;
    }
    uint16_t priorAt(int x,int y) const {
        return x>=x0 && x<x1 && y>=y0 && y<y1 ?
            saved[size_t(y-y0)*(x1-x0)+x-x0] : line(y)[x];
    }
    // The final five puffs no longer intersect the source plant. A
    // coincident roof is not a substitute for its owner. Recover the
    // actual pivot from the engine's tight crop, then verify a lit part
    // of that same generator below the entire plume.
    unsigned exhaustBase() {
        if (!site || !exhaustStage || !art.current || cache || fittingCell!=int(site.cell)) return 0;
        const bool hit=site.cell==133 && bool(damagedPart);
        struct Puff { int x,y,w,h; };
        static constexpr Puff smoke[]={
            {22,53,37,26},{22,58,37,31},{23,63,39,36},{23,68,39,41},{23,73,40,46},
            {24,79,41,52},{24,80,42,53},{25,81,43,53},{25,83,44,54},{26,85,45,55},
            {25,87,45,50},{26,90,45,49},{27,87,47,42},{27,90,47,40},{26,89,45,34},
            {27,91,44,33},{25,94,43,32}
        };
        static constexpr Puff industrial[]={
            {-48,104,10,58},{-47,107,12,62},{-48,109,12,64},{-47,110,13,65},{-47,110,13,65},
            {-47,107,13,62},{-48,111,12,66},{-48,112,12,66},{-47,112,13,67},{-47,109,14,64},
            {-47,111,14,66},{-47,112,15,66},{-48,109,13,64},{-48,107,13,62},{-49,104,10,58}
        };
        static constexpr int turbine[]={106,122,151,154,155,153,155,155,155,154,154,154,
                                        155,155,155,155,153,156,155,155,154,155,154,154};
        Puff pose{},body{};
        if (site.cell==17 && exhaustStage<=17) {
            pose=smoke[exhaustStage-1];
            body={43,41,84,92};
        } else if (site.cell==56 && exhaustStage<=15) {
            pose=industrial[exhaustStage-1];
            body={72,105,161,182};
        } else if (site.cell==133 && exhaustStage<=24) {
            int h=turbine[exhaustStage-1];
            pose={63,h-56,126,h};
            body={63,50,126,106};
        } else return 0;
        const auto *clip=art.record(art.current>>16,width,height);
        if (hit && (!site.same(owner[art.current>>16]) ||
                    clip[1]!=mo_art::Sprites::pair(pose.w,pose.h))) return 0;
        if (int(clip[1]&2047)!=pose.w || int((clip[1]>>16)&2047)!=pose.h || !changedPixels()) return 0;
        const int cx=int16_t(clip[0])+pose.x,cy=int16_t(clip[0]>>16)+pose.y;
        for (int v=0;v<=27;v+=9) for (int u=-20;u<=20;u+=10) {
            int x=cx+u-worldX,y=cy+v-worldY;
            if (unsigned(x)>=unsigned(width) || unsigned(y)>=unsigned(height)) continue;
            size_t i=size_t(y)*width+x;
            unsigned tag=composite[i]>>16,id=(art.frame[i]>>16)&4095;
            if ((tag!=Building && (tag<176 || tag>184)) || !id || id>=art.nextBase ||
                !site.same(owner[id]) || !priorAt(x,y) || uint16_t(composite[i])!=priorAt(x,y)) continue;
            const auto *r=art.record(id,width,height);
            // Both plant states use the same 17 puffs. Match the damaged
            // crop from the surviving housing itself, including the pivot.
            if (site.cell==17 && (r[2]>>24)==1u && (r[2]&65535u)==(Building<<8|17u) &&
                site.same(owner[art.current>>16]) && clip[1]==mo_art::Sprites::pair(pose.w,pose.h) &&
                r[1]==mo_art::Sprites::pair(84,90) && silhouettes.hasDamage(17,84,90) &&
                int16_t(r[0])+43==cx && int16_t(r[0]>>16)+41==cy) return id;
            if (site.cell==133 && ((r[2]>>24)!=unsigned(hit) ||
                r[1]!=mo_art::Sprites::pair(body.w,body.h))) continue;
            if ((r[2]&0x0100ffffu)==(Building<<8|unsigned(site.cell)|(unsigned(hit)<<24)) && int16_t(r[0])+body.x==cx &&
                int16_t(r[0]>>16)+body.y==cy && int(r[1]&2047)==body.w &&
                int((r[1]>>16)&2047)==body.h) return id;
        }
        return 0;
    }
    // The satellite reflector is often wholly above the roof. Bind its
    // changing crop to the actual roof socket, never to an arbitrary plate
    // that happens to be under that crop. Fields are width, height and
    // the native socket offset from the top-left of each of the 18 poses.
    unsigned receiverBase() {
        if (!site || !registeredPart || !driveFrame || driveFrame>18 || !art.current || cache) return 0;
        struct Head { int w,h,dx,dy; };
        static constexpr Head views[]={
            {42,37,29,41},{52,31,32,37},{56,25,31,33},{55,27,28,35},{48,35,22,39},{37,40,14,43},
            {26,43,9,46},{21,43,6,47},{30,38,10,46},{43,36,18,44},{52,33,24,41},{56,31,29,39},
            {55,30,31,38},{49,34,31,42},{37,37,27,45},{25,41,21,47},{22,42,20,46},{30,42,24,45}
        };
        const auto view=views[driveFrame-1];
        const auto *top=art.record(art.current>>16,width,height);
        if (int(top[1]&2047)!=view.w || int((top[1]>>16)&2047)!=view.h || (top[2]>>24)) return 0;
        const int cx=int16_t(top[0])+view.dx-worldX,cy=int16_t(top[0]>>16)+view.dy-worldY;
        if (cx<0 || cx>=width || cy<0 || cy>=height) return 0;
        const size_t socket=size_t(cy)*width+cx;
        const unsigned id=(art.frame[socket]>>16)&4095;
        if (!id || id>=art.nextBase || !site.same(owner[id])) return 0;
        const auto *base=art.record(id,width,height);
        // Both body frames share the bearing at (-44,-7) relative to
        // the same pivot. The damaged roof starts two rows lower.
        const unsigned health=base[2]>>24;
        const int socketY=health ? 63 : 65;
        if (health>1 || (base[2]&65535u)!=(Building<<8|142u) ||
            base[1]!=mo_art::Sprites::pair(161,health ? 154 : 156) ||
            int16_t(base[0])+37-worldX!=cx || int16_t(base[0]>>16)+socketY-worldY!=cy) return 0;
        if (health && (site.flat || !site.same(remap(site).site) ||
                       !site.same(owner[art.current>>16]) || !silhouettes.hasDamage(142,161,154) ||
                       top[1]!=mo_art::Sprites::pair(view.w,view.h) ||
                       (top[2]&65535u)!=(255u|(Machinery<<8)) ||
                       (top[2]>>16!=6u && top[2]>>16!=8u))) return 0;
        const unsigned m=composite[socket]>>16;
        if (m!=Building && (m<176 || m>184)) return 0;
        if (!priorAt(cx,cy) || uint16_t(composite[socket])!=priorAt(cx,cy)) return 0;
        // The engine can reject the whole draw at the depth test. A
        // matching socket alone is never permission to restore the dish.
        if (!changedPixels()) return 0;
        if (health) damagedPart={161,154,37-view.dx,socketY-view.dy};
        // Only the foreground copy receives this projection. No persistent
        // coverage after capture, loss of power, scrolling or selling. Leave
        // anything other than observed, unchanged illuminated terrain alone.
        for (int y=std::max(0,cy-52);y<std::min(height,cy+2);++y) {
            for (int x=std::max(0,cx-33);x<std::min(width,cx+33);++x) {
                auto i=size_t(y)*width+x;
                uint32_t stamp=composite[i];
                unsigned ground=stamp>>16;
                if (ground<240 || ground>248 || !uint16_t(stamp) || uint16_t(stamp)!=priorAt(x,y)) continue;
                if (health && art.frame[i]) continue;
                composite[i]=stamp-(64u<<16);
                art.frame[i]=(id<<16)|uint16_t(stamp);
            }
        }
        return id;
    }
    // Consume only genuinely changed lamp pixels on this housing or its
    // visible ground. The reference to the original is checked again at
    // upload, so an intervening mobile unit or the shroud still wins.
    bool moveLampPixel(int x,int y,unsigned k) {
        if (x<x0 || x>=x1 || y<y0 || y>=y1) return false;
        auto &prior=saved[size_t(y-y0)*(x1-x0)+x-x0];
        const size_t i=size_t(y)*width+x;
        auto &stamp=composite[i];
        const unsigned tag=stamp>>16;
        const uint16_t now=line(y)[x];
        if (uint16_t(stamp)!=prior || !tag || !now || prior==now) return false;
        const unsigned ref=art.frame[i], base=(ref>>16)&4095;
        const unsigned floor=ref>>28;
        const bool shadow=tag==StructureShadow && floor>=1 && floor<=9 && uint16_t(ref);
        if (base!=k && !(!base && prior && (shadow || (tag>=240 && tag<=248)))) return false;
        preserve(x,y,prior,now,tag);
        prior=now;
        stamp=(tag<<16)|prior;
        return true;
    }
    void rimBeacons() {
        if (!art.live || !art.current || cache || !site || site.cell!=54 ||
            beaconStage!=5 || material!=Machinery) return;
        const auto *clip=art.record(art.current>>16,width,height);
        if (clip[1]!=(131u|(68u<<16)) || (clip[2]&0xff00ffffu)!=(255u|(Machinery<<8))) return;
        int bx=int16_t(clip[0]),by=int16_t(clip[0]>>16);
        for (unsigned k=1;k<art.nextBase;++k) {
            if (!site.same(owner[k])) continue;
            auto *roof=art.record(k,width,height);
            if (roof[1]!=(166u|(129u<<16)) || (roof[2]&0x0100ffffu)!=(54u|(Building<<8)) ||
                int16_t(roof[0])+20!=bx || int16_t(roof[0]>>16)!=by) continue;
            // NANRCT_B stage 4 only. Top-left corners of 2x2 groups in the unclipped
            // 131x68 source. Its origin is +20,+0 from the live 166x129 building.
            struct ReactorPair { unsigned char x,y,bit; };
            static constexpr ReactorPair reactorPairs[]={
                {0,66,1}, {28,57,2}, {34,0,4}, {43,18,8}, {97,48,16}, {129,47,32}
            };
            unsigned visible=0;
            for (const auto &p:reactorPairs) {
                for (int y=0;y<2;++y) for (int x=0;x<2;++x)
                    if (moveLampPixel(bx-worldX+p.x+x,by-worldY+p.y+y,k)) visible|=p.bit;
            }
            // Six transient visibility bits. Cleared at the start of
            // *each* foreground pass, including the nine blank stages.
            roof[1]|=((visible&31u)<<11)|((visible>>5)<<27);
            return;
        }
    }
    // Move only the five upper marker lights. The travelling lights on
    // the strip, airborne traffic and every other building stay independent.
    void mastBeacons() {
        if (!art.live || !art.current || cache || !site || site.cell!=52 ||
            beaconStage<1 || beaconStage>3 || material!=Machinery) return;
        const auto *clip=art.record(art.current>>16,width,height);
        const int bx=int16_t(clip[0]), by=int16_t(clip[0]>>16);
        if (clip[1]!=(85u|(72u<<16)) || (clip[2]&0xff00ffffu)!=(255u|(Machinery<<8))) return;
        unsigned lamp=art.current>>16;
        for (unsigned k=lamp;k>mo_art::Sprites::split;) {
            --k;
            if (!site.same(owner[k])) continue;
            auto *roof=art.record(k,width,height);
            if (roof[1]!=(157u|(152u<<16)) ||
                (roof[2]&0xff01ffffu)!=(52u|(Machinery<<8)|0x80000000u) ||
                !(roof[2]&0xfe0000u) || ((roof[2]>>17)&127u)>16 ||
                int16_t(roof[0])+27!=bx || int16_t(roof[0]>>16)+1!=by) continue;
            // NAAIR_C only. Relative to the unclipped 85 x 72 actor. X end exclusive.
            // Each bit is shared with airbaseLamps. The three live stages agree exactly.
            struct AirbaseSpan { unsigned char y,x0,x1,bit; };
            static constexpr AirbaseSpan airbaseSpans[]={
                {0,44,46,1}, {1,44,46,1},
                {28,76,78,2}, {29,75,79,2}, {30,75,78,2},
                {31,82,84,4}, {32,82,85,4}, {33,82,85,4}, {34,83,84,4},
                {65,1,3,8}, {66,0,4,8}, {67,0,4,8}, {68,1,3,8},
                {68,8,9,16}, {69,7,10,16}, {70,7,10,16}, {71,7,10,16}
            };
            unsigned visible=0;
            for (const auto &row:airbaseSpans) {
                const int y=by-worldY+row.y;
                if (y<y0 || y>=y1) continue;
                for (int dx=row.x0;dx<row.x1;++dx) {
                    if (moveLampPixel(bx-worldX+dx,y,k)) visible|=row.bit;
                }
            }
            // Sprite dimensions are 11 bits each. Only a matching roof
            // receives the pulses, under its existing depth and fog mask.
            if (visible) roof[1]|=(beaconStage<<11)|(visible<<27);
            return;
        }
    }
    void keepPaintedBody() {
        if (fittingCell==20 && registeredPart && !clothStage) { keepFactoryFan(); return; }
        const int span=x1-x0;
        auto body=[&](size_t i,bool adjacent=false) {
            unsigned tag=composite[i]>>16;
            if (tag!=Building && !(tag>=176 && tag<192)) return false;
            unsigned id=(art.frame[i]>>16)&4095;
            if (!id || id>=art.nextBase) return false;
            auto *rec=art.record(id,width,height);
            if (!contains(rec,int(i%width)+worldX,int(i/width)+worldY)) return false;
            auto info=rec[2];
            if (adjacent && ((info>>8)&255)==Building && (info&255)>=16 && (info&255)<144 &&
                (info&255)!=unsigned(fittingCell)) return true;
            if (site && owner[id] && !site.same(owner[id])) return false;
            if (exhaustClip && fittingCell==17 && site.same(owner[id]) &&
                (info&0xff00ffffu)==(0x01000000u|(Building<<8)|17u) &&
                rec[1]==mo_art::Sprites::pair(84,90) && silhouettes.hasDamage(17,84,90)) return true;
            if (damagedPart) {
                const auto health=info>>24;
                // The same mast clip spans both native crops. The healthy
                // anchor is checked from its own full height below.
                if ((fittingCell==81 || fittingCell==107 || fittingCell==131) &&
                    damagedPart.health==2 && !health)
                    return (info&65535u)==(uint32_t(Building)<<8|unsigned(fittingCell)) && site.same(owner[id]);
                if (!site.same(owner[id]) || (info&65535u)!=((Building<<8)|unsigned(fittingCell)) ||
                    health>1 || (damagedPart.health!=2 && health!=damagedPart.health) ||
                    (health && !silhouettes.hasDamage(fittingCell,damagedPart.w,damagedPart.h)) ||
                    (rec[1]&0x07ff07ffu)!=(unsigned(damagedPart.w)|(unsigned(damagedPart.h)<<16))) return false;
                const auto *clip=art.record(art.current>>16,width,height);
                return int16_t(clip[0])==int16_t(rec[0])+damagedPart.x &&
                       int16_t(clip[0]>>16)==int16_t(rec[0]>>16)+damagedPart.y;
            }
            return (info&0x0100ffffu)==(uint32_t(Building)<<8|uint32_t(fittingCell));
        };
        // Require a live base with the matching damage state in this same clipped rectangle.
        // A standalone animation or a base without HD art takes the old path.
        const bool dish=fittingCell==142 && registeredPart;
        const bool plume=exhaustClip && site && silhouettes.paint(site.cell)!=0;
        unsigned matched=dish ? receiverBase() : plume ? exhaustBase() : 0;
        if ((dish || plume) && !matched) return;
        // A flag may have just a one-pixel pole in its own body. Require
        // that contact even when its cloth flies over another building.
        const int step=flagClip || registeredPart ? 1 : 3;
        for (int y=y0;y<y1 && !matched;y+=step) {
            for (int x=x0;x<x1;x+=step) {
                size_t i=size_t(y)*width+x;
                if (body(i) && uint16_t(composite[i])==saved[(y-y0)*span+x-x0]) {
                    matched=(art.frame[i]>>16)&4095;
                    break;
                }
            }
        }
        // A southward pan may leave only the two registered upper
        // drawings on screen. The surviving rise is its own evidence,
        // but cannot promote a ground claim or assign a stage to slot 0.
        const bool visibleRise=duplicateCage && openingCage==duplicateCage &&
            duplicateCage+1==(art.current>>16) && site.same(owner[duplicateCage]);
        if (!matched && !visibleRise) return;
        const unsigned airstrip=fittingCell==131 ? approachApron(matched) : 0;
        int secondaryX=0,secondaryY=0;
        if ((cargoFit && cargoFit!=mo_art::dockWater) || clothStage) {
            if (!matched || !site.same(owner[matched])) return;
            auto *base=art.record(matched,width,height);
            const auto *clip=art.record(art.current>>16,width,height);
            int dx=damagedPart ? damagedPart.x : clothStage ? 50 : cargoFit==250 ? 22 : 12;
            int dy=damagedPart ? damagedPart.y : clothStage ? -22 : cargoFit==250 ? -56 : -42;
            int bw=damagedPart ? damagedPart.w : clothStage ? 199 : cargoFit==250 ? 120 : 173;
            int bh=damagedPart ? damagedPart.h : clothStage ? 128 : cargoFit==250 ? 113 : 151;
            if (int(base[1]&2047)!=bw || int((base[1]>>16)&2047)!=bh ||
                int16_t(clip[0])!=int16_t(base[0])+dx ||
                int16_t(clip[0]>>16)!=int16_t(base[0]>>16)+dy) return;
            // The damaged Soviet crop starts one pixel west of its jib.
            secondaryX=int16_t(clip[0])-worldX+int(cargoFit==252 && damagedPart);
            secondaryY=int16_t(clip[0]>>16)-worldY;
        }
        if (inset.phase) {
            if (!matched || !site.same(owner[matched])) return;
            auto *base=art.record(matched,width,height);
            const auto *clip=art.record(art.current>>16,width,height);
            if (fittingCell==107 && (base[2]>>24)==1 && damagedPart) {
                inset.w=damagedPart.w;inset.h=damagedPart.h;inset.y=damagedPart.y;
            }
            if (int(base[1]&2047)!=inset.w || int((base[1]>>16)&2047)!=inset.h ||
                int16_t(clip[0])!=int16_t(base[0])+inset.x ||
                int16_t(clip[0]>>16)!=int16_t(base[0]>>16)+inset.y) return;
            base[1]=(base[1]&~(31u<<inset.shift))|(inset.phase<<inset.shift);
        }
        if (driveFrame && matched) {
            auto *rec=art.record(matched,width,height);
            unsigned phase=driveFrame;
            if (fittingCell==81) {
                const auto *clip=art.record(art.current>>16,width,height);
                static constexpr int left[]={181,180,180,180,182,183,183,183};
                const unsigned drop=(rec[2]>>24)==1u ? 3u : 0u;
                if (phase>8 || !site.same(owner[matched]) || (rec[1]&0x07ff07ffu)!=(211u|((144u-drop)<<16)) ||
                    int16_t(clip[0])!=int16_t(rec[0])+left[phase-1] ||
                    int16_t(clip[0]>>16)+int((clip[1]>>16)&2047)!=int16_t(rec[0]>>16)+75-int(drop)) return;
            }
            if (!damagedPart && (fittingCell==83 || fittingCell==100)) {
                const auto *clip=art.record(art.current>>16,width,height);
                if (!site.same(owner[matched]) || (rec[1]&0x07ff07ffu)!=(121u|(221u<<16)) ||
                    int16_t(clip[0])!=int16_t(rec[0])+28 ||
                    int16_t(clip[0]>>16)+int((clip[1]>>16)&2047)!=int16_t(rec[0]>>16)+185) return;
            }
            if (fittingCell==57) {
                // Read the visible metal in the original draw. While
                // paused or unpowered H/0 can be the dark housing even
                // though the nominal frame in the table is bright red.
                const auto *clip=art.record(art.current>>16,width,height);
                if (rec[0]!=clip[0] || rec[1]!=(127u|((damagedPart?95u:99u)<<16)) ||
                        !site.same(owner[matched])) return;
                int bx=int16_t(rec[0])-worldX,by=int16_t(rec[0]>>16)-worldY;
                unsigned red=0,green=0,count=0;
                for(int y=by+8;y<=by+27;y+=2) {
                    if(y<y0 || y>=y1)continue;
                    auto *row=line(y);
                    for (int x=bx+52;x<=bx+74;x+=2) {
                        if (x<x0 || x>=x1 || !row[x])continue;
                        size_t i=size_t(y)*width+x;
                        if (((art.frame[i]>>16)&4095)!=matched || !body(i))continue;
                        red+=row[x]>>11; green+=(row[x]>>6)&31;
                        ++count;
                    }
                }
                // Inactive bronze is low contrast. The hot centre is
                // nearly saturated and has far less green than red.
                unsigned heat=0;
                if (count>=4 && red>green)
                    heat=std::min(63u,((red-green)*63+12*count)/(24*count));
                phase=1+heat;
            }
            if (fittingCell==87 || fittingCell==101) {
                // Preserve the *same* upper stage on unchanged pixels of
                // this plinth. Native art shares colours across the joint.
                const auto *cap=art.record(art.current>>16,width,height);
                phase=0;
                if (registeredPart && keepUpper && (cap[2]&65535u)==(149u|(Machinery<<8)) &&
                    site.same(owner[matched]) && rec[1]==(125u|(103u<<16)) &&
                    int16_t(cap[0])==int16_t(rec[0]) &&
                    int16_t(cap[0]>>16)+keepUpper==int16_t(rec[0]>>16)+25) {
                    const int end=std::min(y1,int16_t(rec[0]>>16)-worldY+25);
                    for (int y=y0;y<end;++y) {
                        if (memcmp(saved.data()+size_t(y-y0)*span,line(y)+x0,span*sizeof(uint16_t))) {
                            phase=!damagedPart && keepUpper==64 ? 27u : (cap[2]>>17)&127u;
                            break;
                        }
                    }
                }
            }
            rec[2]=(rec[2]&0xff00ffffu)|(phase<<17);
        }
        if (exhaustClip) {
            auto *plant=art.record(matched,width,height);
            weather.exhaust(int16_t(plant[0]),int16_t(plant[0]>>16),
                            int(plant[1]&2047),int((plant[1]>>16)&2047),
                            silhouettes.paint(plant[2]&255)==2,plant[2]&255,exhaustStage,
                            (plant[2]>>24)==1u);
        }
        for (int y=y0;y<y1;++y) {
            auto *old=saved.data()+(y-y0)*span;
            const auto *now=line(y);
            for (int x=x0;x<x1;++x) {
                uint16_t &prior=old[x-x0];
                if (prior==now[x]) continue;
                if (!prior && !registeredPart) {
                    // A stack can project over the palette-black outline
                    // of a lit neighbour. Keep a verified housing only,
                    // never infer illuminated land from an empty sample.
                    if (!exhaustClip || !body(size_t(y)*width+x,true)) continue;
                }
                if (flagClip && now[x]) continue;
                if (fittingCell==35 && damagedPart && now[x]) {
                    // The weather burst shares a clip with the duplicated
                    // green generators. Keep the changing violet filaments.
                    const int r=now[x]>>11,g=now[x]>>6&31,b=now[x]&31;
                    if (b>=24 && b>g+3 && r>9 && b>=r-1) continue;
                }
                if (cargoFit==mo_art::dockWater) {
                    // Leave the wave animation over the water and through
                    // open gaps. Protect only this visibly painted hull.
                    const auto k=size_t(y)*width+x;
                    if (!matched || ((art.frame[k]>>16)&4095)!=matched) continue;
                    const auto *dock=art.record(matched,width,height);
                    if (silhouettes.clearAt(fittingCell,damagedPart.w,damagedPart.h,
                            x+worldX-int16_t(dock[0]),y+worldY-int16_t(dock[0]>>16),
                            damagedPart.health==1)) continue;
                } else if (cargoFit && mo_art::cargo(cargoFit,x-secondaryX,y-secondaryY)) continue;
                if (clothStage && !mo_art::foundryRoof(clothStage-1,x-secondaryX,y-secondaryY)) continue;
                if (registeredPart && fittingCell==131 &&
                    y+worldY>=int16_t(art.record(art.current>>16,width,height)[0]>>16)+36) {
                    keepDoorGlint(x,y,matched,airstrip,prior,now[x]);
                    continue;
                }
                if (keepUpper && y+worldY<int16_t(art.record(art.current>>16,width,height)[0]>>16)+keepUpper)
                    continue;
                size_t i=size_t(y)*width+x;
                unsigned tag=composite[i]>>16;
                // Old smoke columns can cross a neighbouring structure.
                // Keep the exact visible object under this specific clip.
                // Later shroud and foreground changes are checked at upload.
                if (!tag) continue;
                if (uint16_t(composite[i])!=prior) {
                    // Ore and gems can replace terrain between the tile
                    // pass and the stack animation. Keep their actual lit
                    // colour, exactly as a normal untagged upload would.
                    if (!exhaustClip || !prior || tag<240 || tag>248 || art.frame[i]) continue;
                    tag=Ground;
                    // The two halves of the civic plant sheet share a
                    // plume above the crop. Fog gradients and ore can
                    // change a visible terrain sample after the tile pass.
                    // The plume covers the *live* colour behind it. Keep
                    // that colour, never the old tile or the actor's black
                    // matte. Require the exact draw, above its own housing,
                    // with no tagged obstruction in the intervening pass.
                    // Final visibility is still checked on texture upload.
                    if (fittingCell==133 && damagedPart && matched && !art.tiles[i] &&
                        tiles[i]==composite[i] && i<initialPixels.size() &&
                        initialPixels[i]==prior &&
                        y+worldY<int16_t(art.record(matched,width,height)[0]>>16)) {
                        preserve(x,y,prior,now[x],Ground);
                        composite[i]=(Ground<<16)|now[x];
                        prior=now[x];
                        continue;
                    }
                }
                // A registered roof can cover an earlier flame. Keep only
                // the actual fire sample over the same damaged building,
                // never its transparent margin, another unit or the shroud.
                if (tag==Animation && prior && damagedPart && matched &&
                    ((damagedPart.repeatsRoofOverFire && registeredPart && site.same(owner[art.current>>16])) ||
                     fittingCell==54 || fittingCell==56 || fittingCell==35 || fittingCell==57 || fittingCell==75 ||
                     fittingCell==83 || fittingCell==100 || fittingCell==107 || fittingCell==106 ||
                     fittingCell==143 || fittingCell==84 ||
                     (cargoFit==250u && fittingCell==21) || (cargoFit==252u && fittingCell==51)) &&
                    (tiles[i]>>16)==Building &&
                    ((art.tiles[i]>>16)&4095)==matched) {
                    unsigned actor=(art.frame[i]>>16)&4095;
                    if (actor<mo_art::Sprites::split || actor>=(art.current>>16) ||
                        (owner[actor] && !site.same(owner[actor]))) continue;
                    const auto *fire=art.record(actor,width,height);
                    if ((fire[2]&~3u)!=(4u|(Animation<<8)) ||
                        !contains(fire,x+worldX,y+worldY)) continue;
                    preserve(x,y,prior,now[x],tag);
                    composite[i]=(tag<<16)|now[x];
                    prior=now[x];
                    continue;
                }
                if ((fittingCell==81 || damagedPart) && tag>=240 && tag<=248) {
                    // The old rotating blade sometimes protrudes east of
                    // the polished mast. Only restore an actual lit tile
                    // under a matched rotor, never a sprite or shroud.
                    if (fittingCell==41 || fittingCell==82 || (!driveFrame && !damagedPart) || !prior) continue;
                    if (art.frame[i] && !furnaceFloor(i,matched,tag)) {
                        // The Epsilon crane's two damaged layers extend a
                        // few pixels onto lit tiles that still name this
                        // same yard. Do not leave the old beam on top of
                        // the new one. A different tile, sprite, owner or
                        // health state must keep its own normal draw.
                        if ((fittingCell!=99 && fittingCell!=128) || !registeredPart || !damagedPart ||
                            !matched || ((art.frame[i]>>16)&4095)!=matched ||
                            art.frame[i]!=art.tiles[i] || tiles[i]!=composite[i] ||
                            !site.same(owner[matched])) continue;
                    }
                } else if ((inset.phase || fittingCell==81 || damagedPart) &&
                           ((art.frame[i]>>16)&4095)!=matched &&
                           !(visibleRise && ((art.frame[i]>>16)&4095)==duplicateCage)) continue;
                if (liveFitting) {
                    unsigned id=(art.frame[i]>>16)&4095;
                    if (!id || id==matched || id>=art.nextBase ||
                        (tag!=Building && !(tag>=176 && tag<192))) continue;
                    auto *front=art.record(id,width,height);
                    if (((front[2]>>8)&255)!=Building || (front[2]&255)<16 || (front[2]&255)>=144 ||
                        !contains(front,x+worldX,y+worldY) ||
                        buildingOrder(front,art.record(matched,width,height))<=0 ||
                        silhouettes.clearAt(front[2]&255,front[1]&2047,(front[1]>>16)&2047,
                            x+worldX-int16_t(front[0]),y+worldY-int16_t(front[0]>>16),(front[2]>>24)&1u)) continue;
                } else if (!exhaustClip && !(tag>=240 && tag<=248) &&
                           !(visibleRise && ((art.frame[i]>>16)&4095)==duplicateCage) &&
                           !(matched && body(i,flagClip))) continue;
                preserve(x,y,prior,now[x],tag);
                // Preserve this exact pixel's base/terrain record through
                // the normal changed-pixel loop. Never write to line(y).
                composite[i]=(tag<<16)|now[x];
                prior=now[x];
            }
        }
    }
    bool behindCachedBody(int x,int y) {
        const size_t i=size_t(y)*width+x;
        if (i>=initialPixels.size()) return false;
        const unsigned m=tiles[i]>>16;
        if ((m!=Building && !(m>=176 && m<=184)) || uint16_t(tiles[i])!=initialPixels[i]) return false;
        unsigned ref=art.tiles[i], id=(ref>>16)&4095;
        if (!id || id>=art.nextBase || (!initialPixels[i] && !uint16_t(ref)) ||
            Site::compare(owner[id],site)<=0) return false;
        auto *r=art.record(id,width,height);
        return ((r[2]>>8)&255)==Building && contains(r,x+worldX,y+worldY) &&
            silhouettes.available(r[2]&255) &&
            !silhouettes.clearAt(r[2]&255,r[1]&2047,(r[1]>>16)&2047,
                                 x+worldX-int16_t(r[0]),y+worldY-int16_t(r[0]>>16),(r[2]>>24)&1u);
    }
    // A live fitting can be the entire building, a turret, a moving door or
    // an upgrade. Only suppress changes over a proven, visible nearer owner.
    // The underlying game surface, fog, units and map depths are untouched.
    void respectSite() {
        const int span=x1-x0;
        auto *marks=cache?tiles.data():composite.data();
        auto *refs=cache?art.tiles.data():art.frame.data();
        unsigned last=0;
        bool nearer=false;
        for (int y=y0;y<y1;++y) {
            auto *old=saved.data()+size_t(y-y0)*span;
            auto *now=line(y)+x0;
            auto *row=marks+size_t(y)*width+x0;
            auto *lookup=refs+size_t(y)*width+x0;
            for (int x=0;x<span;) {
#if defined(__aarch64__)
                if (x+8<=span && vminvq_u16(vceqq_u16(vld1q_u16(old+x),vld1q_u16(now+x)))) {
                    x+=8;
                    continue;
                }
#endif
                int end=std::min(x+8,span);
                for (;x<end;++x) {
                    if (now[x]==old[x]) continue;
                    unsigned m=row[x]>>16;
                    const bool stale=uint16_t(row[x])!=old[x];
                    const bool moving=m==Machinery || m==Animation || m==Infantry || m==Vehicle ||
                        m==UnitShape || m==Aircraft;
                    const bool chain=!(cache?cachedPaint:fittings).empty() &&
                        (old[x] ? (m==Ground && !lookup[x]) : !stale) &&
                        pendingFitting(x+x0,y,row[x],lookup[x]);
                    if (!cache && (old[x] || chain) && (moving || (m==Ground && chain) || (stale && (m==Building ||
                            (m>=176 && m<=184)) && (lookup[x]&0x0fff0000u))) &&
                        behindCachedBody(x+x0,y)) {
                        // With a changed stamp the only valid foreground is
                        // the *current* untagged RGB. Keeping its stale token
                        // would replace a unit with a piece of roof.
                        if (stale) {m=Ground;lookup[x]=0;}
                        preserve(x+x0,y,old[x],now[x],m);
                        row[x]=(m<<16)|now[x];
                        old[x]=now[x];
                        continue;
                    }
                    if (stale) continue;
                    // A palette-black seam may belong to a visible building.
                    // Require its stamped body and a lit underlying sample,
                    // then check the precise front silhouette below.
                    if (!old[x] && !chain && (m!=Building || !uint16_t(lookup[x]))) continue;
                    bool overlay=m>=176 && m<192;
                    if (!overlay && m!=Building && m!=Wall && m!=Machinery && m!=Animation) continue;
                    unsigned id=(lookup[x]>>16)&4095;
                    if (!id || (id>=art.nextBase && (id<mo_art::Sprites::split || id>=art.nextActor))) continue;
                    if (last!=id) {
                        last=id;
                        nearer=Site::compare(owner[id],site)>0;
                    }
                    // Black matte belongs to the original panel. Keep
                    // moving ore, lamps, flags and live colour exactly.
                    // Damaged machines need a registered mating surface.
                    // Fog, another owner and holes in the roof never qualify.
                    if (!nearer && !(panelMatte && !now[x] && old[x] &&
                        m==Building && id<art.nextBase && site.same(owner[id]) &&
                        ((art.record(id,width,height)[2]&0x0100ffffu)==
                            (uint32_t(Building)<<8|uint32_t(site.cell)) ||
                         orePanel(art.record(id,width,height))))) continue;
                    auto *front=art.record(id,width,height);
                    if (!contains(front,x0+x+worldX,y+worldY)) continue;
                    unsigned kindAt=(front[2]>>8)&255;
                    if (kindAt==Building) {
                        if ((!overlay && m!=Building) || !silhouettes.available(front[2]&255) ||
                            silhouettes.clearAt(front[2]&255,front[1]&2047,(front[1]>>16)&2047,
                                x0+x+worldX-int16_t(front[0]),y+worldY-int16_t(front[0]>>16),(front[2]>>24)&1u)) continue;
                    } else if (kindAt==Machinery && (m==Machinery || (overlay && m<=184))) {
                        // A front housing can be either a direct draw or a
                        // projection over terrain. In either case only its
                        // actual anchored outline occludes the rear actor.
                        // Unknown direct sprites retain ordinary depth and
                        // never inherit an unrelated housing's cutouts.
                        const unsigned cell=front[2]&255u;
                        const unsigned phase=(front[2]>>17)&127u;
                        const int w=front[1]&2047,h=(front[1]>>16)&2047;
                        const auto housing=mo_art::housing(cell);
                        const int left=(!cache && phase && housing.name && owner[id].cell==cell &&
                            silhouettes.paint(cell) && id>=mo_art::Sprites::split) ?
                            mo_art::leftMargin(cell,phase-1,w,h) : -1;
                        if ((front[2]&0x81000000u)==0x81000000u && !cache && owner[id].cell==cell &&
                            id>=mo_art::Sprites::split && housing.name && silhouettes.paint(cell)) {
                            const unsigned step=(front[2]>>25)&63u;
                            const auto *ink=silhouettes.wornMask(cell,step,w,h);
                            const int sx=x0+x+worldX-int16_t(front[0]),sy=y+worldY-int16_t(front[0]>>16);
                            // Live edges can occlude through direct paint
                            // only. An empty cutout must allow a real rear
                            // pixel through, regardless of the draw order.
                            if (!ink || (!ink[sy*w+sx] && (overlay ||
                                !silhouettes.movingAt(cell,step,w,h,sx,sy)))) continue;
                        } else if (left>=0 && (front[2]>>24)==(0x80u|(unsigned(left)<<4)|
                            (unsigned(h-housing.height)<<1))) {
                            const auto *ink=silhouettes.actorMask(cell,phase-1,w,h);
                            const int sx=x0+x+worldX-int16_t(front[0]);
                            const int sy=y+worldY-int16_t(front[0]>>16);
                            if (!ink || !ink[sy*w+sx]) continue;
                        } else if (overlay) continue;
                    } else if (overlay || kindAt!=m) continue;
                    if (!cache || samplesPaint(m,front)) preserve(x0+x,y,old[x],now[x],m);
                    row[x]=(m<<16)|now[x];
                    old[x]=now[x];
                }
            }
        }
    }
    // A shadow or a separate foundation may cross the ground between two
    // legacy footprints. Keep the result on exposed ground, but don't cut
    // into a visible HD roof. A tree, wall or unit never supplies floor proof.
    // A palette-black joint can cover lit terrain. Require opposite
    // changed, lit ends in this same pass. Stop at any stale or unlit
    // sample before the far side of the joint. The upload and Metal
    // presentation still have to prove visibility independently.
    static bool loadingDeck(unsigned cell) {
        return cell==18 || cell==20 || cell==29 || cell==48 || cell==50 ||
               cell==77 || cell==79 || cell==105 || cell==106;
    }
    static bool loadingRecord(const uint32_t *r) {
        return loadingDeck(r[2]&255u) && (r[2]&0xfeffff00u)==(Pavement<<8) &&
            !(r[1]&~0x07ff07ffu);
    }
    bool apronSeam(int x,int y,int span) const {
        const auto cell=pavement.cell;
        const bool loading=pavement.flags<=1 && loadingDeck(cell);
        if (!cache || (cell!=81 && !loading) || x<1 || x+1>=span || y<=y0 || y+1>=y1) return false;
        auto lip=[&](int dx,int dy) {
            for (int i=1; i<=4; ++i) {
                const int u=x+i*dx, v=y+i*dy;
                if (u<0 || u>=span || v<y0 || v>=y1) return false;
                uint16_t old=saved[size_t(v-y0)*span+u], now=line(v)[x0+u];
                if (!old || old==now) return false;
                if (now) return true;
            }
            return false;
        };
        return (lip(-1,0) && lip(1,0)) || (lip(0,-1) && lip(0,1));
    }

    void groundPass(bool foundation) {
        const int span=x1-x0;
        const bool buildingCast=cache && material==Shadow && kind==Building &&
            art.pose.material==Building && silhouettes.available(art.pose.cell);
        auto *marks=cache ? tiles.data() : composite.data();
        auto *refs=cache ? art.tiles.data() : art.frame.data();
        for (int y=y0;y<y1;++y) {
            auto *from=saved.data()+size_t(y-y0)*span;
            auto *to=line(y)+x0;
            auto *dst=marks+size_t(y)*width+x0;
            auto *ref=refs+size_t(y)*width+x0;
            for (int x=0;x<span;) {
#if defined(__aarch64__)
                if (x+8<=span && vminvq_u16(vceqq_u16(vld1q_u16(from+x),vld1q_u16(to+x)))) {
                    x+=8;
                    continue;
                }
#endif
                int end=std::min(x+8,span);
                for (;x<end;++x) {
                    if (to[x]==from[x]) continue;
                    const unsigned m=dst[x]>>16;
                    uint32_t floor=0;
                    if ((foundation || (to[x] && from[x])) && uint16_t(dst[x])==from[x]) {
                        const unsigned id=(ref[x]>>16)&4095;
                        if (m>=240 && m<=248 && from[x]) {
                            floor=(m-239)<<28;
                            // Only a single half-intensity cast on verified
                            // terrain can be shaded from the original ground.
                            // Preserve the native RGB for the final depth test.
                            if (buildingCast && to[x]==((from[x]>>1)&0x7bef)) {
                                ref[x]=floor|from[x];
                                dst[x]=(StructureShadow<<16)|to[x];
                                continue;
                            }
                        } else if (m==Pavement && id && id<art.nextBase && owner[id].same(site) &&
                                   material==Pavement && (art.current==(id<<16) || (!cache &&
                                    (art.record(id,width,height)[2]&0xffffu)==((Pavement<<8)|144u) &&
                                    contains(art.record(id,width,height),x0+x+worldX,y+worldY)))) {
                            floor=ref[x]&0xf0000000u;
                        } else if (m==Shadow || m==StructureShadow || (m==Building && !id)) {
                            if (material!=Pavement || (!id && uint16_t(ref[x]) && ((ref[x]>>28)-1u)<9u))
                                floor=ref[x]&0xf0000000u;
                        }
                        else if (m==Building || (m>=176 && m<192)) {
                            if (id && id<art.nextBase && ((art.record(id,width,height)[2]>>8)&255)==Building &&
                                contains(art.record(id,width,height),x0+x+worldX,y+worldY)) {
                                auto *body=art.record(id,width,height);
                                if (foundation && m==Building &&
                                    silhouettes.clearAt(body[2]&255,body[1]&2047,(body[1]>>16)&2047,
                                        x0+x+worldX-int16_t(body[0]),y+worldY-int16_t(body[0]>>16),(body[2]>>24)&1u)) {
                                    // The loading dock really is visible in
                                    // transparent parts of the old footprint.
                                    floor=ref[x]&0xf0000000u;
                                } else {
                                    const bool apron=cache && material==Pavement && site &&
                                        owner[id] && owner[id].z==site.z && from[x] &&
                                        loadingDeck(pavement.cell) &&
                                        (owner[id].same(site) || Site::compare(owner[id],site)>0);
                                    if (m!=Building) {
                                        // The loading surface can follow its own roof
                                        // or a nearer extension. Preserve the real floor
                                        // for this draw and for the next roof above it.
                                        const bool shield=apron && m<=184 && uint16_t(ref[x])==from[x];
                                        ref[x]=((m-175)<<28)|(id<<16)|(shield || !to[x] ? from[x] : to[x]);
                                        if (shield) preserve(x0+x,y,from[x],to[x],Building);
                                    } else if (samplesPaint(m,body) ||
                                               (apron && pendingFitting(x0+x,y,dst[x],ref[x])))
                                        preserve(x0+x,y,from[x],to[x],m);
                                    dst[x]=(Building<<16)|to[x];
                                    continue;
                                }
                            }
                        }
                    }
                    if (material==Pavement && floor && ((floor>>28)>9u ||
                        ((m==Pavement || m==Building) && !uint16_t(ref[x])))) floor=0;
                    if (material==Pavement && floor && from[x] && art.current &&
                        (to[x] || apronSeam(x,y,span))) {
                        // Attach only where the actual ground pass landed.
                        // No widening or roof claims. The original RGB still
                        // controls dirty-region validation and fog.
                        dst[x]=(Pavement<<16)|to[x];
                        ref[x]=art.current|floor|from[x];
                        continue;
                    }
                    dst[x]=(unsigned(material==Pavement ? Building : material)<<16)|to[x];
                    // A palette-black line on a ramp can still have a
                    // verified, lit ground pixel beneath it. Never infer one
                    // from an unlit map sample or a stale colour stamp.
                    uint16_t under=to[x] ? to[x] : from[x];
                    ref[x]=floor && under ? floor|under : 0;
                }
            }
        }
    }
    // A legacy body and its HD replacement occupy different pixels. Resolve
    // both static contacts and cutouts in a verified moving housing. Keep
    // the engine footprint, depth and colour buffer intact.
    void meetBuildings(const uint16_t *shape,int step,uint32_t sprite) {
        roofClaims.clear();
        const int span=x1-x0;
        auto *self=art.record(sprite>>16,width,height);
        const Site here=owner[sprite>>16];
        int order=0;
        unsigned last=0;
        bool measured=false;
        for (int y=y0;y<y1;++y) {
            auto *from=saved.data()+size_t(y-y0)*span;
            auto *to=line(y)+x0;
            auto *dst=(cache ? tiles : composite).data()+size_t(y)*width+x0;
            auto *ref=(cache ? art.tiles : art.frame).data()+size_t(y)*width+x0;
            auto *ink=shape+size_t(y-y0)*step;
            for (int x=0;x<span;) {
#if defined(__aarch64__)
                if (x+8<=span) {
                    auto a=vld1q_u32(dst+x),b=vld1q_u32(dst+x+4);
                    const auto kinds=vshrn_high_n_u32(vshrn_n_u32(a,16),b,16);
                    if (cache ? (vminvq_u16(kinds)>=240 &&
                        vminvq_u16(vceqq_u16(vmovn_high_u32(vmovn_u32(a),b),vld1q_u16(from+x)))) :
                            !vmaxvq_u16(vorrq_u16(vceqq_u16(kinds,vdupq_n_u16(Pavement)),
                              vbicq_u16(vcltq_u16(kinds,vdupq_n_u16(240)),
                                  vorrq_u16(vld1q_u16(ink+x),vceqq_u16(vld1q_u16(to+x),vld1q_u16(from+x))))))) {
                        x+=8;
                        continue;
                    }
                }
#endif
                int end=std::min(x+8,span);
                for (;x<end;++x) {
                    unsigned m=dst[x]>>16;
                    uint16_t base=uint16_t(dst[x]);
                    // A transparent slice of the new housing cannot claim
                    // the roof or its shadow visible through that slice.
                    // Keep the prior token, including an original opaque
                    // black outline with verified lit terrain beneath it.
                    // A fog or UI change still invalidates this correction
                    // during upload. Never reapply the older cached tile.
                    if (!cache && m!=Pavement) {
                        if (m && m<240 && !ink[x] && base==from[x] && base!=to[x]) {
                            const unsigned key=(ref[x]>>16)&4095;
                            // Zero in a moving mask has two meanings. A
                            // true hole restores the prior draw. A live
                            // edge can only claim pixels where the engine
                            // really drew this phase over that older one.
                            if ((self[2]&0x81000000u)==0x81000000u && movingBody &&
                                silhouettes.movingAt(self[2]&255u,(self[2]>>25)&63u,step,(self[1]>>16)&2047,
                                    x0+x+worldX-int16_t(self[0]),y+worldY-int16_t(self[0]>>16))) continue;
                            const unsigned bed=ref[x]>>28;
                            const bool floor=bed && bed<=9 && uint16_t(ref[x]);
                            const bool shadow=(m==Shadow || m==StructureShadow) && !key && base && floor;
                            const bool body=(m==Building || (m>=176 && m<=184)) &&
                                key && key<art.nextBase && owner[key] && (base || floor) &&
                                contains(art.record(key,width,height),x0+x+worldX,y+worldY) &&
                                ((art.record(key,width,height)[2]>>8)&255)==Building;
                            // A previous foreground housing can be the
                            // visible draw through a hole too. Verify its
                            // site, lifetime, native extent and material.
                            // Accept a painted margin only from an actual
                            // housing, never a loose effect or stale ID.
                            bool live=false;
                            if (key>=mo_art::Sprites::split && key<art.nextActor && key!=(sprite>>16) &&
                                owner[key] && here && !here.same(owner[key]) && (base || floor)) {
                                const auto *prior=art.record(key,width,height);
                                const unsigned cell=prior[2]&255u, kind=(prior[2]>>8)&255u;
                                const bool edge=m>=176 && m<=184;
                                const bool tower=kind==Building && (m==Building || edge) &&
                                    cell==113u && owner[key].cell==cell && silhouettes.paint(cell);
                                const bool part=kind==Machinery && (m==Machinery || edge) &&
                                    ((cell==255u && !edge) ||
                                     (owner[key].cell==cell && mo_art::housing(cell).name &&
                                      (prior[2]&0x80000000u) && silhouettes.paint(cell)));
                                live=(tower || part) && contains(prior,x0+x+worldX,y+worldY);
                            }
                            if (shadow || body || live) {
                                preserve(x0+x,y,base,to[x],m);
                                dst[x]=(m<<16)|to[x];
                                from[x]=to[x];
                            }
                        }
                        continue;
                    }
                    // Native tile shadows run between the terrain / wall and
                    // building passes. Accept only the exact nonblack RGB565
                    // half shade of this ground sample under unchanged ink.
                    if (base!=from[x]) {
                        if (!here || !ink[x] || !from[x] || from[x]!=to[x] ||
                            from[x]!=((base>>1)&0x7bef)) continue;
                        if (m>=240 && m<=248) {
                            roofClaims.push_back(size_t(y)*width+x0+x);
                            continue;
                        }
                        if (m<176 || m>184 || uint16_t(ref[x])!=base) continue;
                    }
                    if (m>=240) continue;
                    const unsigned id=(ref[x]>>16)&4095;
                    const unsigned terrain=ref[x]>>28;
                    if (m==Shadow || m==StructureShadow || (m==Building && !id)) {
                        if (ink[x] && !id && terrain && terrain<=9 && uint16_t(ref[x]) &&
                            (to[x] || m==Building) && to[x]==from[x])
                            roofClaims.push_back(size_t(y)*width+x0+x);
                        continue;
                    }
                    const bool liveStrip=!cache && m==Pavement && id>=mo_art::Sprites::split &&
                                         id<art.nextActor && owner[id].cell==52;
                    if (!id || (id>=art.nextBase && !liveStrip) || (id<<16)==sprite) continue;
                    const bool changed=to[x]!=from[x];
                    if (!ink[x] && !changed) continue;
                    auto *other=art.record(id,width,height);
                    if (!contains(other,x0+x+worldX,y+worldY)) continue;
                    const unsigned otherKind=(other[2]>>8)&255;
                    if (m==Pavement && otherKind==Pavement) {
                        // A visible runway is ground, never a vertical
                        // occluder. Permit a proven front silhouette to fill
                        // transparent points in the legacy roof over it.
                        // Keep the real stamp and coverage threshold.
                        // A cache stamp with zero ink on registered paving
                        // survives only a bracketed, lit apronSeam. The
                        // closer static roof may cover that seam too. Live
                        // actors, stale stamps and different elevations
                        // still require their original visibility proof.
                        if (!changed && here && owner[id] && ink[x] &&
                            (from[x] || (cache && m==Pavement && material==Building &&
                             loadingRecord(other) &&
                             Site::compare(here,owner[id])>0)) &&
                            terrain && terrain<=9 && uint16_t(ref[x]) &&
                            base==from[x] && here.z==owner[id].z && (other[2]&255) &&
                            (other[2]&255)==deckCell(owner[id].cell,other[1]&2047,(other[1]>>16)&2047,(other[2]>>24)&1u))
                            roofClaims.push_back(size_t(y)*width+x0+x);
                        continue;
                    }
                    if (otherKind==Wall || otherKind==Machinery || otherKind==Animation) {
                        // Connected walls can leave a real wall pixel or a
                        // projected margin on a ground sample. Both need the
                        // same depth decision when a new roof extends over
                        // an unchanged part of that older drawing.
                        bool edge=m>=176 && m<=184;
                        if (m!=otherKind && !edge) continue;
                        int facing=Site::compare(here,owner[id]);
                        if (!changed && facing>0 && ink[x] && (from[x] || uint16_t(ref[x]))) {
                            roofClaims.push_back(size_t(y)*width+x0+x);
                        } else if (changed && !edge && facing<0 &&
                                   (from[x] || pendingFitting(x0+x,y,dst[x],ref[x]))) {
                            if (samplesPaint(m,other)) preserve(x0+x,y,from[x],to[x],m);
                            dst[x]=(m<<16)|to[x];
                            from[x]=to[x];
                        }
                        continue;
                    }
                    if (m!=Building && !(m>=176 && m<192)) continue;
                    if (((other[2]>>8)&255)!=Building) continue;
                    const int ow=other[1]&2047,oh=(other[1]>>16)&2047;
                    const int ox=int16_t(other[0]),oy=int16_t(other[0]>>16);
                    if (id!=last) {
                        last=id;
                        measured=here && owner[id];
                        order=measured ? Site::compare(here,owner[id]) : buildingOrder(self,other);
                    }
                    const bool floor=uint16_t(ref[x]) &&
                        ((m==Building && terrain && terrain<=9) || (m>=176 && m<=184));
                    const bool known=(floor || (measured && order && (from[x] ||
                        (m==Building && uint16_t(ref[x]))))) &&
                        silhouettes.available(other[2]&255);
                    auto vacant=[&] {
                        return silhouettes.clearAt(other[2]&255,ow,oh,x0+x+worldX-ox,y+worldY-oy,(other[2]>>24)&1u);
                    };
                    if (changed && (!ink[x] || (known && order<0 && !vacant()))) {
                        // This draw's old opaque edge lies outside its HD
                        // paint. Preserve the other building beneath it.
                        if (m!=Building) {
                            ref[x]|=(m-175)<<28;
                            if (m<=184) preserve(x0+x,y,from[x],to[x],Building);
                        }
                        else if (samplesPaint(m,other) || (!cachedPaint.empty() &&
                                 pendingFitting(x0+x,y,dst[x],ref[x])))
                            preserve(x0+x,y,from[x],to[x],m);
                        dst[x]=(Building<<16)|to[x];
                        from[x]=to[x];
                    } else if (changed && measured && known && order>0 && floor) {
                        // Preserve the verified terrain sample through a stack
                        // of three or more buildings. A legacy roof colour
                        // cannot serve as the terrain behind the next sprite.
                        // Feed the original floor into the usual colour and
                        // coverage accumulator rather than dropping the draw.
                        const unsigned tile=m==Building ? terrain : m-175;
                        from[x]=uint16_t(ref[x]);
                        if (from[x]!=to[x]) dst[x]=((239+tile)<<16)|from[x];
                        else {
                            ref[x]=(tile<<28)|sprite|to[x];
                            dst[x]=(Building<<16)|to[x];
                        }
                    } else if (!changed && known && (order>0 || (m==Building && vacant()))) {
                        // The reverse draw order. Use the first body's known
                        // ground, not the colour of an obsolete roof edge.
                        roofClaims.push_back(size_t(y)*width+x0+x);
                    }
                }
            }
        }
    }
    // A voxel can write the same palette entry as a loading ramp. The
    // changed-pixel pass then leaves a pinhole in the vehicle, and the
    // bright deck finish shows through it. Only shield a matched native
    // sample surrounded on all four sides by this draw. Keep its original
    // foundation shading without inventing a voxel, changing the cached
    // apron or drawing over a transparent edge of the unit.
    void shieldVehicleDeck(uint32_t sprite) {
        const int span=x1-x0;
        if (cache || material!=Vehicle || !art.live || span<3 || y1-y0<3 || art.nextBase<2 ||
            (sprite>>16)<mo_art::Sprites::split ||
            (sprite>>16)>=art.nextActor) return;
        const uint64_t columns=deckColumns(x0+1,x1-1);
        for (int y=y0+1;y<y1-1;++y) {
            if (!(deckRows[y/64]&columns)) {
                y=(y|63);
                continue;
            }
            auto *row=composite.data()+size_t(y)*width+x0;
            const auto *prior=saved.data()+size_t(y-y0)*span;
            for (int x=1;x<span-1;) {
#if defined(__aarch64__)
                if (x+8<span) {
                    auto kinds=vshrn_high_n_u32(vshrn_n_u32(vld1q_u32(row+x),16),vld1q_u32(row+x+4),16);
                    if (!vmaxvq_u16(vceqq_u16(kinds,vdupq_n_u16(Pavement)))) {
                        x+=8;
                        continue;
                    }
                }
#endif
                const int end=std::min(x+8,span-1);
                for (;x<end;++x) {
                    if ((row[x]>>16)!=Pavement || !prior[x] || uint16_t(row[x])!=prior[x]) continue;
                    const size_t p=size_t(y)*width+x0+x;
                    auto &ref=art.frame[p];
                    const unsigned deck=(ref>>16)&4095;
                    if (!deck || deck>=art.nextBase || !owner[deck] || (ref>>28)-1u>=9u || !uint16_t(ref) ||
                        ref!=art.tiles[p] || tiles[p]!=row[x] || line(y)[x0+x]!=prior[x]) continue;
                    auto painted=[&](int dx,int dy) {
                        const size_t q=p+dy*width+dx;
                        const uint16_t color=line(y+dy)[x0+x+dx];
                        return color && color!=prior[x+dy*span+dx] &&
                            composite[q]==(uint32_t(Vehicle)<<16|color) &&
                            (art.frame[q]&0x0fff0000u)==sprite;
                    };
                    if (!painted(-1,0) || !painted(1,0) || !painted(0,-1) || !painted(0,1)) continue;
                    const auto *r=art.record(deck,width,height);
                    const unsigned cell=r[2]&255u;
                    if (!loadingRecord(r) ||
                        !contains(r,x0+x+worldX,y+worldY) ||
                        deckCell(owner[deck].cell,r[1]&2047,(r[1]>>16)&2047,r[2]>>24)!=cell) continue;
                    ref=(ref&0xf0000000u)|prior[x];
                    row[x]=(Building<<16)|prior[x];
                }
            }
        }
    }
    void after() {
        if (material==Pavement && art.live) {
            groundPass(true);
            if (site.cell==31) stripBevel();
            return;
        }
        // Test connectivity before a nearer fitting masks the support.
        if (yardMast && art.live) cleanMast();
        if (site && art.live && (material==Machinery || material==Animation || material==Wall ||
                (material==Building && !cache && site.cell==113)))
            respectSite();
        if (approach) approachLights();
        if (beaconStage==5) rimBeacons();
        else if (beaconStage) mastBeacons();
        if (fittingCell>=0 && (!site || !liveFitting)) keepPaintedBody();
        // Deployed mine grids are flat. Their legacy ground mark can sit
        // under a roof just like a separate ramp. Moving effects and
        // upright deployed defences keep their own depth tests.
        const bool foundation=cache && (foundationAfterBody || site.flat) && material==Building && !art.current;
        if (art.live && (foundation ||
            (material==Shadow && (cache || kind==Machinery || kind==Animation || kind==Building)))) {
            groundPass(foundation);
            return;
        }
        auto *mask=cache ? tiles.data():composite.data();
        const uint32_t tag=uint32_t(material)<<16;
        int peak=0,px=0,py=0,hot=0,covered=0;
        auto *layer=art.live ? (cache ? art.tiles.data() : art.frame.data()) : nullptr;
        const uint32_t sprite=art.current;
        if (!cache && sprite && (material==Vehicle || material==Aircraft || material==Infantry || material==UnitShape)) {
            auto *rec=art.record(sprite>>16,width,height);
            weather.remember(sprite,int16_t(rec[0])-worldX,int16_t(rec[0]>>16)-worldY,
                             rec[1]&2047,(rec[1]>>16)&2047,material);
        }
        const uint32_t draw=sprite ? art.record(sprite>>16,width,height)[2] : 0;
        const unsigned actorType=draw&255u;
        // The dormant Tempest is drawn as a live Building, even though
        // its ground frame is empty. Honour the same cutouts in this pass.
        const bool liveBody=!cache && material==Building && site && site.cell==113 &&
                            actorType==113 && (sprite>>16)>=mo_art::Sprites::split &&
                            (sprite>>16)<art.nextActor && silhouettes.paint(113) &&
                            (art.record(sprite>>16,width,height)[1]&0x07ff07ffu)==(164u|(128u<<16));
        const bool wornActor=movingBody && material==Machinery && (draw&0x81000000u)==0x81000000u;
        const bool emitter=material==Machinery && actorType==255 && (draw>>24)==6u &&
            (site.cell==94 || site.cell==121) && (sprite>>16)>=mo_art::Sprites::split &&
            (art.record(sprite>>16,width,height)[1]>>27)==(site.cell==94 ? 28u:27u);
        const bool orb=material==Machinery && actorType==255 && (draw>>24)==0 &&
            site.cell==38 && (sprite>>16)>=mo_art::Sprites::split &&
            (art.record(sprite>>16,width,height)[1]>>27)==29;
        const auto *torn=material==Machinery && actorType==255 && (draw>>24)==88u &&
            site.cell==20 && !cache && (sprite>>16)>=mo_art::Sprites::split &&
            ((draw>>19)&31u)>=15u && ((draw>>19)&31u)<30u ?
            art.record(sprite>>16,width,height) : nullptr;
        const bool pennant=material==Machinery && actorType==255 && (draw>>24)==248u &&
                           site.cell==16 && ((art.record(sprite>>16,width,height)[1]>>16)&2047)>=25;
        const bool turn=material==Machinery && actorType==248u && !cache &&
                        (sprite>>16)>=mo_art::Sprites::split;
        const uint32_t *module=(material==Machinery && actorType==249u && !cache && site &&
            (sprite>>16)>=mo_art::Sprites::split && changedPixels()) ?
            art.record(sprite>>16,width,height) : nullptr;
        unsigned moduleBase=0;
        // Crane and waterline actors (250) keep a full bank address too.
        const bool painted=turn || actorType==255u || (material==Machinery &&
            (actorType==253u || actorType==252u || actorType==251u || actorType==250u || actorType==249u));
        const uint16_t *shape=nullptr;
        int shapeW=0;
        if ((material==Building || movingBody) && sprite && layer) {
            auto *d=art.record(sprite>>16,width,height);
            shapeW=d[1]&2047;
            const int shapeH=(d[1]>>16)&2047;
            const int sx=x0+worldX-int16_t(d[0]),sy=y0+worldY-int16_t(d[0]>>16);
            if (sx>=0 && sy>=0 && sx+x1-x0<=shapeW && sy+y1-y0<=shapeH) {
                const unsigned id=d[2]&255u,flags=d[2]>>24;
                if (movingBody && (flags&0x81u)==0x81u)
                    shape=silhouettes.wornMask(id,(flags>>1)&63u,shapeW,shapeH);
                else if (movingBody)
                    shape=silhouettes.actorMask(id,((d[2]>>17)&127)-1,shapeW,shapeH);
                else shape=silhouettes.mask(id,shapeW,shapeH,flags&1u);
                if (shape) {
                    shape+=sy*shapeW+sx;
                    if (cache || movingBody || liveBody) meetBuildings(shape,shapeW,sprite);
                }
            }
        }
        unsigned long brightness=0;
        // The high nibble is the material under the original sprite. Keep
        // it for pixels where the redrawn silhouette is narrower.
        auto under=[sprite](uint32_t mark,uint16_t pixel) {
            unsigned ground=mark>>16;
            uint32_t tile=ground>=240 && ground<=248 && uint16_t(mark)==pixel ? ground-239 : 0;
            return sprite|pixel|(tile<<28);
        };
        for (int y=y0;y<y1;++y) {
            const uint16_t *now=line(y)+x0,*old=saved.data()+size_t(y-y0)*(x1-x0);
            uint32_t *out=mask+size_t(y)*width+x0;
            uint32_t *refs=layer ? layer+size_t(y)*width+x0 : nullptr;
            if (turn && refs) {
                // Keep aimed barrels and swept vanes on the game's original
                // depth mask. A matte pixel may be recovered only after the
                // same two-sided visibility check as a damaged mechanism.
                for (int x=0;x<x1-x0;++x) if (now[x]!=old[x]) {
                    const uint32_t previous=out[x];
                    const unsigned underTag=previous>>16;
                    unsigned base=(refs[x]>>16)&4095;
                    refs[x]=under(previous,old[x]);
                    out[x]=tag|now[x];
                    if (!now[x] && uint16_t(previous)==old[x] &&
                        ((underTag>=240 && underTag<=248) ||
                         (underTag==Building && base && base<art.nextBase && site.same(owner[base]))))
                        preserve(x0+x,y,old[x],now[x],Machinery);
                }
                continue;
            }
            if (module && refs) {
                // Re-used palette colours can make an opaque upgrade pixel
                // identical to its own roof. Link both keys only where that
                // exact roof still owns the visible pixel. The primary key
                // and colour tag always follow the game's depth test.
                for (int x=0;x<x1-x0;++x) {
                    const bool changed=now[x]!=old[x];
                    const auto id=(refs[x]>>16)&4095u;
                    bool own=false,linked=false;
                    const auto stamp=out[x];
                    if (stamp==((uint32_t(Building)<<16)|old[x]) && id && id<art.nextBase && owner[id].same(site)) {
                        const auto *body=art.record(id,width,height);
                        if (id!=moduleBase && mo_art::equipment::matches(module,body,site.cell)) moduleBase=id;
                        const int wx=x0+x+worldX,wy=y+worldY;
                        if (moduleBase==id && contains(body,wx,wy)) {
                            linked=true;
                            own=!silhouettes.clearAt(site.cell,body[1]&2047,(body[1]>>16)&2047,
                                wx-int16_t(body[0]),wy-int16_t(body[0]>>16),(body[2]>>24)&1u);
                            // The charged version occupies the same steel
                            // frame. Preserve the roof's floor reference in
                            // its holes. Do not shade empty air as glass.
                            if (!own && site.cell==17) {
                                if (changed) {
                                    preserve(x0+x,y,old[x],now[x],Building);
                                    out[x]=(uint32_t(Building)<<16)|now[x];
                                }
                                continue;
                            }
                        }
                    }
                    if (changed) {
                        // The new apron can project past a cutout on the
                        // parent. Retain the proven floor under that cutout,
                        // never the old roof's opaque silhouette.
                        const unsigned floor=refs[x]>>28;
                        if (own) refs[x]=0xb000b000u|sprite|id;
                        else if (linked && floor && floor<=9 && uint16_t(refs[x]))
                            refs[x]=(refs[x]&0xf000ffffu)|sprite;
                        else refs[x]=under(stamp,old[x]);
                        out[x]=tag|now[x];
                        // Opaque black rivets on top of a visible roof or
                        // apron still need the new finish. Upload rechecks
                        // the exact owner, final draw and light on both sides.
                        const unsigned ground=stamp>>16;
                        if (!now[x] && (linked || (ground>=240 && ground<=248 && uint16_t(stamp)==old[x])))
                            preserve(x0+x,y,old[x],now[x],Machinery);
                    } else if (own && old[x]) refs[x]=0xc000c000u|(id<<16)|(sprite>>16);
                }
                continue;
            }
            if (emitter && refs) {
                // A live 25% flash can cross the head that emitted it.
                // Keep the original foreground key, linking just the actual
                // same-site overlap to its already visible moving head.
                for (int x=0;x<x1-x0;++x) if (now[x]!=old[x]) {
                    const auto id=(refs[x]>>16)&4095u;
                    uint32_t v=under(out[x],old[x]);
                    if (now[x] && old[x] && out[x]==(tag|old[x]) &&
                        id>=mo_art::Sprites::split && id<(sprite>>16) && owner[id].same(site)) {
                        const auto *head=art.record(id,width,height);
                        if ((head[2]&0x8000ffffu)==(0x80000000u|(Machinery<<8)|unsigned(site.cell)) &&
                            contains(head,x0+x+worldX,y+worldY))
                            v=0xa000a000u|sprite|id;
                    }
                    refs[x]=v;
                    out[x]=tag|now[x];
                }
                continue;
            }
            if (torn && refs) {
                // Keep the actual underlay only at a newly opaque black
                // thread. The fragment must still prove a lit neighbour
                // on this flag. Transparent and occluded samples never enter.
                const int u=x0+worldX-int16_t(torn[0]);
                const int v=y+worldY-int16_t(torn[0]>>16);
                for (int x=0;x<x1-x0;++x) if (now[x]!=old[x]) {
                    const bool fold=!now[x] && uint16_t(out[x])==old[x] &&
                        mo_art::foundryThread((draw>>19)&31u,u+x,v);
                    refs[x]=fold ? under(out[x],old[x]) : sprite;
                    out[x]=tag|now[x];
                }
                continue;
            }
            if ((pennant || orb) && refs) {
                // Keep the real light background at the membrane and
                // the floor under the torn pennant. Preserve coverage.
                for (int x=0;x<x1-x0;++x) if (now[x]!=old[x]) {
                    refs[x]=under(out[x],old[x]);
                    out[x]=tag|now[x];
                }
                continue;
            }
            if (material!=Blast) {
                int x=0;
#if defined(__aarch64__)
                // The changed-pixel mask also clips each foreground write
                // against the original depth test. This loop dominated the
                // CPU profile of a packed battle. Process eight sites at a
                // time, with no work on untouched transparent spans.
                const int span=x1-x0;
                if (span>=8 && (!sprite || painted)) {
                    // Already painted sprites and unstamped effects need no
                    // underlay or brightness sum. An overlapping last packet
                    // repeats the same writes, so no clipped tail is needed.
                    const auto kind16=vdupq_n_u16(uint16_t(tag>>16));
                    const auto entry=vdupq_n_u32(sprite);
                    for (int i=0;i<span;i+=8) {
                        i=std::min(i,span-8);
                        const auto c=vld1q_u16(now+i);
                        const auto same=vceqq_u16(c,vld1q_u16(old+i));
                        const auto lanes=vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(same,8)),0);
                        if (lanes==~uint64_t(0)) continue;
                        // Little-endian 32-bit stamps have RGB565 in the low
                        // half and the material number in the upper half.
                        const auto lo=vreinterpretq_u32_u16(vzip1q_u16(c,kind16));
                        const auto hi=vreinterpretq_u32_u16(vzip2q_u16(c,kind16));
                        if (!lanes) {
                            vst1q_u32(out+i,lo);
                            vst1q_u32(out+i+4,hi);
                            if (refs) {
                                vst1q_u32(refs+i,entry);
                                vst1q_u32(refs+i+4,entry);
                            }
                        } else {
                            const auto a=vreinterpretq_u32_s32(vmovl_s16(vreinterpret_s16_u16(vget_low_u16(same))));
                            const auto b=vreinterpretq_u32_s32(vmovl_high_s16(vreinterpretq_s16_u16(same)));
                            vst1q_u32(out+i,vbslq_u32(a,vld1q_u32(out+i),lo));
                            vst1q_u32(out+i+4,vbslq_u32(b,vld1q_u32(out+i+4),hi));
                            if (refs) {
                                vst1q_u32(refs+i,vbslq_u32(a,vld1q_u32(refs+i),entry));
                                vst1q_u32(refs+i+4,vbslq_u32(b,vld1q_u32(refs+i+4),entry));
                            }
                        }
                    }
                    continue;
                }
                const int stop=span&~7;
                for (;x<stop;x+=8) {
                    // For a fixed tag and sprite, restamping the last few
                    // lanes has no effect. No overlapping brightness sums.
                    x=std::min(x,span-8);
                    uint16x8_t after=vld1q_u16(now+x), before=vld1q_u16(old+x);
                    uint16x8_t changed=vmvnq_u16(vceqq_u16(before,after));
                    if (!vmaxvq_u16(changed)) continue;
                    auto stamp=[&](int i,uint16x4_t colors,uint16x4_t initial,uint16x4_t valid) {
                        uint32x4_t write=vreinterpretq_u32_s32(vmovl_s16(vreinterpret_s16_u16(valid)));
                        uint32x4_t marks=vld1q_u32(out+i);
                        uint32x4_t result=vorrq_u32(vmovl_u16(colors),vdupq_n_u32(tag));
                        vst1q_u32(out+i,vbslq_u32(write,result,marks));
                        if (!refs) return;
                        uint32x4_t entry=vdupq_n_u32(sprite);
                        if (sprite && !painted) {
                            uint32x4_t pixel=vmovl_u16(initial);
                            uint32x4_t tile=vsubq_u32(vshrq_n_u32(marks,16),vdupq_n_u32(240));
                            uint32x4_t match=vceqq_u32(vandq_u32(marks,vdupq_n_u32(65535)),pixel);
                            uint32x4_t known=vandq_u32(match,vcltq_u32(tile,vdupq_n_u32(9)));
                            uint32x4_t terrain=vandq_u32(known,vshlq_n_u32(vaddq_u32(tile,vdupq_n_u32(1)),28));
                            entry=vorrq_u32(vorrq_u32(pixel,vdupq_n_u32(sprite)),terrain);
                        }
                        vst1q_u32(refs+i,vbslq_u32(write,entry,vld1q_u32(refs+i)));
                    };
                    stamp(x,vget_low_u16(after),vget_low_u16(before),vget_low_u16(changed));
                    stamp(x+4,vget_high_u16(after),vget_high_u16(before),vget_high_u16(changed));
                    if (sprite && !painted) {
                        uint16x8_t ink=vandq_u16(after,changed);
                        uint16x8_t r=vandq_u16(vshrq_n_u16(ink,10),vdupq_n_u16(62));
                        uint16x8_t g=vandq_u16(vshrq_n_u16(ink,4),vdupq_n_u16(126));
                        uint16x8_t b=vandq_u16(ink,vdupq_n_u16(31));
                        brightness+=vaddvq_u16(vaddq_u16(vaddq_u16(r,g),b));
                        covered+=vaddvq_u16(vshrq_n_u16(changed,15));
                    }
                }
#endif
                for (;x<x1-x0;++x) if (now[x]!=old[x]) {
                    if (refs) refs[x]=sprite && !painted ? under(out[x],old[x]) : sprite;
                    unsigned c=now[x];
                    out[x]=tag|c;
                    if (sprite && !painted) {
                        brightness+=2*(c>>11)+2*((c>>5)&63)+(c&31);
                        ++covered;
                    }
                }
            } else {
                int x=0;
#if defined(__aarch64__)
                // The explosion's hottest fragment sets its light position.
                // Keep the first maximum in raster order, including ties.
                for (;x+8<=x1-x0;x+=8) {
                    uint16x8_t c=vld1q_u16(now+x), src=vld1q_u16(old+x);
                    uint16x8_t changed=vmvnq_u16(vceqq_u16(c,src));
                    if (!vmaxvq_u16(changed)) continue;
                    auto stamp=[&](int i,uint16x4_t colors,uint16x4_t initial,uint16x4_t valid) {
                        uint32x4_t m=vreinterpretq_u32_s32(vmovl_s16(vreinterpret_s16_u16(valid)));
                        uint32x4_t value=vorrq_u32(vmovl_u16(colors),vdupq_n_u32(tag));
                        vst1q_u32(out+i,vbslq_u32(m,value,vld1q_u32(out+i)));
                        if (!refs) return;
                        uint32x4_t entry=sprite?vorrq_u32(vmovl_u16(initial),vdupq_n_u32(sprite)):vdupq_n_u32(0);
                        vst1q_u32(refs+i,vbslq_u32(m,entry,vld1q_u32(refs+i)));
                    };
                    stamp(x,vget_low_u16(c),vget_low_u16(src),vget_low_u16(changed));
                    stamp(x+4,vget_high_u16(c),vget_high_u16(src),vget_high_u16(changed));
                    covered+=vaddvq_u16(vshrq_n_u16(changed,15));
                    uint16x8_t red=vshrq_n_u16(c,11);
                    uint16x8_t green=vandq_u16(vshrq_n_u16(c,6),vdupq_n_u16(31));
                    uint16x8_t blue=vandq_u16(c,vdupq_n_u16(31));
                    uint16x8_t heat=vandq_u16(changed,vcgeq_u16(red,vdupq_n_u16(21)));
                    heat=vandq_u16(heat,vcgeq_u16(green,vdupq_n_u16(7)));
                    heat=vandq_u16(heat,vcleq_u16(blue,vaddq_u16(green,vdupq_n_u16(4))));
                    hot+=vaddvq_u16(vshrq_n_u16(heat,15));
                    uint16x8_t power=vandq_u16(heat,vaddq_u16(red,vaddq_u16(green,blue)));
                    int brightest=vmaxvq_u16(power);
                    if (brightest>peak) {
                        constexpr uint16x8_t lane={0,1,2,3,4,5,6,7};
                        uint16x8_t matches=vceqq_u16(power,vdupq_n_u16(brightest));
                        peak=brightest;px=x0+x+vminvq_u16(vorrq_u16(lane,vmvnq_u16(matches)));py=y;
                    }
                }
#endif
                for (;x<x1-x0;++x) {
                    if (now[x]==old[x]) continue;
                    const unsigned c=now[x];
                    out[x]=tag|c;
                    if (refs) refs[x]=sprite ? sprite|old[x] : 0;
                    ++covered;
                    int red=c>>11, green=(c>>6)&31, blue=c&31;
                    // Only an actual hot pixel may light its surroundings.
                    if (red<21 || green<7 || blue>green+4) continue;
                    ++hot;
                    if (int power=red+green+blue;power>peak) {
                        peak=power; px=x+x0; py=y;
                    }
                }
            }
        }
        if (!cache && sprite && layer && material==Vehicle && (painted || covered>=4))
            shieldVehicleDeck(sprite);
        // Worn actors keep a full bank address in the fourth word.
        // Its high byte belongs to the sheet coordinate, not exposure.
        if (sprite && covered && material!=Blast && !wornActor) {
            // Account for the theater's light level without applying local
            // highlights from a different silhouette to the new artwork.
            auto *data=art.record(sprite>>16,width,height);
            if (!cache || unsigned(covered)>=art.sample[sprite>>16]) {
                data[3]=(data[3]&0xffffffu) | (uint32_t(brightness/covered)<<24);
                if (cache) art.sample[sprite>>16]=covered;
            }
        }
        // Fill transparent corners only over known, unchanged ground. This
        // gives the new silhouette room without painting over a vehicle,
        // wall, shroud or another depth-tested sprite. Validate again at upload.
        // A terrain redraw can touch only the transparent part of the stock
        // silhouette on a clipped strip. A previously sampled, still drawn
        // HD body owns its corners even if the strip contains no changed
        // opaque pixels. No draw means no repair (sold, destroyed, shrouded).
        // The sample count is reset on a full redraw and on slot reuse.
        const bool partialBody=cache && material==Building && sprite && !painted &&
            art.sample[sprite>>16] && (site || (art.record(sprite>>16,width,height)[2]>>24)==0);
        int bottom=y1;
        if (sprite && layer && registeredPart && (fittingCell==87 || fittingCell==101)) {
            // Reclaim only the moving upper assembly. The lower 78 rows
            // may contain restored ground, part of an adjacent building,
            // or the independently animated lamps. None belong to it.
            const auto *actor=art.record(sprite>>16,width,height);
            bottom=std::clamp(int16_t(actor[0]>>16)-worldY+keepUpper,y0,y1);
            if (rising && covered) {
                for (int y=y0;y<bottom;++y) {
                    if (memcmp(line(y)+x0,saved.data()+size_t(y-y0)*(x1-x0),(x1-x0)*sizeof(uint16_t))) {
                        openingCage=sprite>>16;
                        break;
                    }
                }
            }
        }
        if (sprite && layer && bottom>y0 && (partialBody || covered*8>=(x1-x0)*(bottom-y0))) {
            // Unchanged areas must wait for evidence that the engine drew
            // the body. Never restore a brand-new, fully occluded sprite.
            if (movingBody && shape && site.cell==138) shieldContact(shape,shapeW,sprite);
            if ((cache || movingBody || liveBody) && shape) for (size_t i:roofClaims) {
                unsigned m=mask[i]>>16;
                const uint32_t old=layer[i];
                if (m>=240 && m<=248) layer[i]=((m-239)<<28)|sprite|uint16_t(mask[i]);
                else {
                    if (m>=176 && m<=184) layer[i]|=(m-175)<<28;
                    layer[i]=(layer[i]&0xf000ffffu)|sprite;
                }
                int x=int(i%width),y=int(i/width);
                const uint16_t live=line(y)[x];
                // This draw has HD ink here, but no original pixel.
                // As in the opposite blit order, present the verified
                // floor with the new roof token. Otherwise the final
                // lighting pass can make a rear roof glow through it.
                // Never modify the game surface or its visibility stamp.
                if (cache && !movingBody && m==Building && uint16_t(mask[i])==live &&
                    uint16_t(old) && uint16_t(old)!=live && (old>>28)>=1 && (old>>28)<=9) {
                    const unsigned id=(old>>16)&4095u;
                    if (id && id<art.nextBase && (id<<16)!=sprite &&
                        ((art.record(id,width,height)[2]>>8)&255)==Building)
                        preserve(x,y,uint16_t(old),live,Building);
                }
                // Use the real floor for a static extension above a lit
                // loading surface. The stamp must still match at upload.
                // The same opposing-light checks as other zero repairs
                // prevent a newly shrouded seam from revealing the roof.
                if (cache && !movingBody && m==Pavement && uint16_t(mask[i])==live &&
                    uint16_t(old) && uint16_t(old)!=live && (old>>28)-1u<9u) {
                    const unsigned id=(old>>16)&4095u;
                    if (id && id<art.nextBase && loadingRecord(art.record(id,width,height)))
                        preserve(x,y,uint16_t(old),live,Building);
                }
                mask[i]=((movingBody ? Machinery : Building)<<16)|live;
            }
            for (int y=y0;y<bottom;++y) {
                auto *row=mask+size_t(y)*width;
                auto *refs=layer+size_t(y)*width;
                auto *now=line(y);
                const auto *ink=shape ? shape+(y-y0)*shapeW : nullptr;
                int x=x0;
#if defined(__aarch64__)
                // A sprite's transparent border often covers several thousand
                // samples. Touch only unchanged, visible ground as above.
                for (;x+8<=x1;x+=8) {
                    uint32x4_t a=vld1q_u32(row+x),b=vld1q_u32(row+x+4);
                    uint16x8_t c=vld1q_u16(now+x);
                    uint16x8_t equal=vceqq_u16(c,vmovn_high_u32(vmovn_u32(a),b));
                    uint16x8_t material=vshrn_high_n_u32(vshrn_n_u32(a,16),b,16);
                    // Untagged foreground also uses Ground (255). Only
                    // actual terrain can support an extended silhouette.
                    uint16x8_t ground=vcleq_u16(vsubq_u16(material,vdupq_n_u16(240)),vdupq_n_u16(8));
                    uint16x8_t valid=vandq_u16(ground,vandq_u16(equal,vtstq_u16(c,c)));
                    if (ink) valid=vandq_u16(valid,vld1q_u16(ink+(x-x0)));
                    if (!vmaxvq_u16(valid)) continue;
                    auto fill=[&](int i,uint32x4_t stamp,uint16x4_t visible,uint16x4_t pixel) {
                        uint32x4_t m=vreinterpretq_u32_s32(vmovl_s16(vreinterpret_s16_u16(visible)));
                        uint32x4_t value=vorrq_u32(vmovl_u16(pixel),vdupq_n_u32(sprite));
                        vst1q_u32(row+i,vsubq_u32(stamp,vandq_u32(m,vdupq_n_u32(64u<<16))));
                        vst1q_u32(refs+i,vbslq_u32(m,value,vld1q_u32(refs+i)));
                    };
                    fill(x,a,vget_low_u16(valid),vget_low_u16(c));
                    fill(x+4,b,vget_high_u16(valid),vget_high_u16(c));
                }
#endif
                for (;x<x1;++x) {
                    uint32_t stamp=row[x];
                    if ((stamp>>16)-240u<=8u && now[x] && uint16_t(stamp)==now[x] && (!ink || ink[x-x0])) {
                        // 176..191 have ground lighting plus a possible
                        // overlay. A tile repaint clears these automatically.
                        row[x]=stamp-(64u<<16);
                        refs[x]=sprite|now[x];
                    }
                }
            }
        }
        if (hot>=4 && !cache && sparkCount<32) {
            const float power=std::min(1.f,sqrtf(float(hot))*.067f)*std::min(1.f,peak/66.f);
            float rad=std::clamp(21.f+sqrtf(float(hot))*2.9f,25.f,118.f);
            sparks[sparkCount++]={px,py,kind>>8,rad,power,(x0+x1)*.5f,(y0+y1)*.5f,mask[size_t(py)*width+px]};
        }
    }
    // Carry material alongside color in the unused alpha byte of the base
    // texture. SDL's RGB565 GPU upload already requires a 32-bit conversion.
    // Sprites use a separate lookup texture in Modern when HD art is available.
    static uint32_t rgba(unsigned c,unsigned a) {
        unsigned r=c>>11, g=(c>>5)&63, b=c&31;
        return (r<<3|r>>2) | ((g<<2|g>>4)<<8) | ((b<<3|b>>2)<<16) | (a<<24);
    }
    // One pass combines RGB565 expansion with depth/overdraw validation.
    // Unaligned loads are deliberate (odd pitch and clipped tactical views).
    static void row(uint32_t *dst,const uint16_t *src,const uint32_t *marks,int end,int w) {
        int x=0;
#if defined(__aarch64__)
        // Each mark is a pair of 16-bit fields (stamp, material) on Mac
        // ARM64. Deinterleave while loading and store 16 RGBA pixels at once.
        for (;x+16<=end;x+=16) {
            uint16x8_t a=vld1q_u16(src+x), b=vld1q_u16(src+x+8);
            uint16x8x2_t u=vld2q_u16(reinterpret_cast<const uint16_t*>(marks+x));
            uint16x8x2_t v=vld2q_u16(reinterpret_cast<const uint16_t*>(marks+x+8));
            uint16x8_t va=vandq_u16(vceqq_u16(a,u.val[0]),vtstq_u16(u.val[1],u.val[1]));
            uint16x8_t vb=vandq_u16(vceqq_u16(b,v.val[0]),vtstq_u16(v.val[1],v.val[1]));
            uint8x16_t red=vshrn_high_n_u16(vshrn_n_u16(a,8),b,8);
            uint8x16_t green=vandq_u8(vshrn_high_n_u16(vshrn_n_u16(a,3),b,3),vdupq_n_u8(252));
            uint8x16_t blue=vshlq_n_u8(vmovn_high_u16(vmovn_u16(a),b),3);
            uint8x16x4_t result;
            result.val[0]=vorrq_u8(vandq_u8(red,vdupq_n_u8(248)),vshrq_n_u8(red,5));
            result.val[1]=vorrq_u8(green,vshrq_n_u8(green,6));
            result.val[2]=vorrq_u8(blue,vshrq_n_u8(blue,5));
            result.val[3]=vmovn_high_u16(vmovn_u16(vornq_u16(u.val[1],va)),vornq_u16(v.val[1],vb));
            vst4q_u8(reinterpret_cast<uint8_t*>(dst+x),result);
        }
#endif
        for (;x<end;++x) {
            uint32_t s=marks[x], c=src[x];
            dst[x]=rgba(c,uint16_t(s)==c && (s>>16) ? s>>16 : unsigned(Ground));
        }
        for (;x<w;++x) dst[x]=rgba(src[x],Ground);
    }
    // The display buffer, final material stamps and source rows are stable
    // between LockTexture and UnlockTexture. Keep all Metal and SDL calls on
    // the main thread. Only the non-overlapping pixel ranges are independent.
    struct Conversion {
        unsigned char *out;
        const unsigned char *data;
        const uint32_t *composite;
        int bytes,pitch,w,h,width,height;
        void rows(int begin,int limit) const {
            for (int y=begin;y<limit;++y) {
                auto *src=reinterpret_cast<const uint16_t *>(data+size_t(y)*pitch);
                auto *dst=reinterpret_cast<uint32_t *>(out+size_t(y)*bytes);
                int end=y<height ? width : 0;
                const uint32_t *marks=end ? composite+size_t(y)*width : nullptr;
                Scene::row(dst,src,marks,end,w);
            }
        }
        void run(bool parallel) {
#if defined(__APPLE__) && defined(__aarch64__)
            if (parallel && size_t(w)*h>=640u*480u && height>=256 && bytes>=w*4) {
                // Bounded synchronous fanout. Reuse the caller for one stripe,
                // leave the GPU upload and any final fitting repairs until all
                // writes are complete.
                dispatch_apply_f(4,DISPATCH_APPLY_AUTO,this,[](void *arg,size_t i) {
                    const auto &job=*static_cast<const Conversion *>(arg);
                    job.rows(int(i*job.h/4),int((i+1)*job.h/4));
                });
                return;
            }
#endif
            rows(0,h);
        }
    };
    #include "mo_monument.hpp"
    bool upload(SDL_Texture *texture,const void *pixels,int w,int h,int pitch,bool playing) {
        void *buffer=nullptr;
        int bytes=0;
        if (!SDL_LockTexture(texture,nullptr,&buffer,&bytes)) return false;
        const bool live=playing && width>0 && height>0 && width<=w && height<=h;
        const auto *data=static_cast<const unsigned char *>(pixels);
        lights={};
        lights.worldX=float(worldX);
        lights.worldY=float(worldY);
        lights.enabled=live?1.f:0.f;
        const bool report=debug && live && (sparkCount || (++draws%60)==1);
        int count[256]={}, hd[256]={}, specialist=0, moving=0;
        static const bool serial=getenv("MO_SERIAL_PIXELS")!=nullptr;
        Conversion conversion{static_cast<unsigned char *>(buffer),data,composite.data(),
                              bytes,pitch,w,h,live?width:0,live?height:0};
        conversion.run(live && !serial);
        if (report) for (int y=0;y<height;++y) {
            auto *dst=reinterpret_cast<uint32_t *>(static_cast<unsigned char *>(buffer)+size_t(y)*bytes);
            for (int x=0;x<width;++x) {
                unsigned tag=dst[x]>>24;
                if (tag>=176 && tag<192) tag+=64;
                ++count[tag];
                if (art.live && tag<=Blast) {
                    auto index=(art.frame[size_t(y)*width+x]>>16)&4095;
                    if (index) {
                        ++hd[tag];
                        if (tag==Infantry) {
                            auto record=art.record(index,width,height);
                            specialist+=(record[2]&255)>=16;
                            unsigned action=((record[1]>>11)&31u)|((record[1]>>27&1u)<<5);
                            // Encoded as action+1. Include the first step of
                            // every active sequence, even with a zero phase.
                            moving+=action>2 || (action && (record[1]>>31));
                        }
                    }
                }
            }
        }
        if (live && art.live) for (const auto &f:fittings) {
            // Re-check after later draws, shroud and selection graphics.
            if (composite[size_t(f.y)*width+f.x]!=(uint32_t(f.tag)<<16|f.after)) continue;
            if (((art.frame[size_t(f.y)*width+f.x]>>16)&4095)!=f.token) continue;
            auto *src=reinterpret_cast<const uint16_t *>(data+size_t(f.y)*pitch);
            if (src[f.x]!=f.after) continue;
            auto *dst=reinterpret_cast<uint32_t *>(static_cast<unsigned char *>(buffer)+size_t(f.y)*bytes);
            if (!f.after) {
                if (!factoryFanBlack(f,data,pitch)) { dst[f.x]=rgba(0,Ground); continue; }
                // Shroud can write black on top of an already black matte.
                // Require live, matching pixels on opposite sides. Stop at
                // any changed stamp, including a newly darkened neighbour.
                auto lit=[&](int dx,int dy) {
                    int x=f.x,y=f.y;
                    for (int k=0;k<16;++k) {
                        x+=dx; y+=dy;
                        if (unsigned(x)>=unsigned(width) || unsigned(y)>=unsigned(height)) return false;
                        auto stamp=composite[size_t(y)*width+x];
                        auto pixel=reinterpret_cast<const uint16_t *>(data+size_t(y)*pitch)[x];
                        if (!(stamp>>16) || uint16_t(stamp)!=pixel) return false;
                        if (pixel) return true;
                    }
                    return false;
                };
                if (!(lit(-1,0) && lit(1,0)) && !(lit(0,-1) && lit(0,1))) {
                    // A rejected pixel must also bypass the shader's
                    // palette-black outline recovery at a fog corner.
                    dst[f.x]=rgba(0,Ground);
                    continue;
                }
            }
            dst[f.x]=rgba(f.before,f.tag);
        }
        if (live && art.live) projectMonument(buffer,bytes,data,pitch);
        SDL_UnlockTexture(texture);
        if (live) for (int i=0;i<sparkCount;++i) {
            const auto &e=sparks[i];
            if (e.x>=width || e.y>=height || composite[size_t(e.y)*width+e.x]!=e.stamp ||
                reinterpret_cast<const uint16_t *>(data+size_t(e.y)*pitch)[e.x]!=uint16_t(e.stamp)) continue;
            // Keep the strongest visible sources in crowded battles.
            int slot=int(lights.count);
            if (slot==8) {
                slot=0;
                for (int j=1;j<8;++j) if (lights.lights[j].energy<lights.lights[slot].energy) slot=j;
                if (e.strength<=lights.lights[slot].energy) continue;
            } else ++lights.count;
            lights.lights[slot]={float(e.x)+.5f,float(e.y)+.5f,e.radius,e.strength};
            // Follow the animation stage, including when a match is paused.
            lights.sources[slot]={e.cx,e.cy,float(e.frame),e.radius};
        }
        if (live && art.live) weather.update(*this,tick,data,pitch);
        if (report) {
            int mapped=0;
            for (int i=240;i<=248;++i) mapped+=count[i];
            if (art.live) fprintf(stderr,"mo-art: ground %d building %d infantry %d blast %d\n",
                mapped,hd[Building],hd[Infantry],hd[Blast]);
            if (art.live) fprintf(stderr,"mo-art17: trees %d walls %d specialists %d motion %d effects %d machinery %d\n",
                hd[Tree],hd[Wall],specialist,moving,hd[Animation],count[Machinery]);
            if (art.live) fprintf(stderr,"mo-art18: vehicles %d shp %d aircraft %d infantry %d machinery %d effects %d\n",
                count[Vehicle],count[UnitShape],count[Aircraft],count[Infantry],count[Machinery],count[Animation]);
            count[Ground]+=mapped;
        }
        if (report)
            fprintf(stderr,"mo-world: origin %d,%d ground %d building %d infantry %d fx %d blast %d shadow %d lights %d\n",
                worldX,worldY,count[Ground],count[Building],count[Infantry],count[Animation],count[Blast],count[Shadow]+count[StructureShadow],int(lights.count));
        if (map && live) lights.enabled=2.f;
        return true;
    }
};
static Scene scene;
} // namespace mo_world
