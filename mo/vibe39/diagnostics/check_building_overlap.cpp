// SPDX-License-Identifier: GPL-3.0-or-later
// From NativeRetail:
// clang++ -std=c++17 -O1 -g -fsanitize=address,undefined -Iplatform/sdl mo/vibe39/diagnostics/check_building_overlap.cpp -o /tmp/check-building-overlap
// /tmp/check-building-overlap
//
// Exercise the production scene and upload paths in memory. No art files,
// Metal device, game state or installed game are required.
#ifdef NDEBUG
#error This diagnostic requires assertions. Compile without -DNDEBUG.
#endif
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <utility>
#include <vector>

constexpr int W=521, H=96;
struct SDL_Texture { uint32_t rows[H][W+3]; };
static bool SDL_LockTexture(SDL_Texture *t,void *,void **buffer,int *pitch) {
    *buffer=t->rows;
    *pitch=sizeof t->rows[0];
    return true;
}
static void SDL_UnlockTexture(SDL_Texture *) {}
#include "mo_world.hpp"

namespace {
constexpr int sheet=3840;
constexpr uint16_t grass=0x43c7, sand=0xd60e;
constexpr int top=24, width=80, height=48;
struct Body {
    const char *name;
    int cell, centerX, centerY, left, nativeLeft;
    uint16_t color;
    int y=top;
};
// Coordinates from the extended atlas layout. Both rectangles overlap from
// x=216 to 275. Only the *outside* 20 columns have legacy silhouette pixels.
constexpr Body yard={"GACNST",126,2080,3360,196,196,0x7c6e};
constexpr Body barracks={"GAPILE",16,1440,160,216,276,0xa8fc};
constexpr Body refinery={"GAREFN",18,2080,160,140,144,0x7728,8};
constexpr uint16_t pavement=0x94b4;
enum class Paint { Normal, Edge, Damaged, Occluded };

void placementOrders() {
    using mo_world::Scene;
    // Full, uncropped records from the Lost Alley frames. The special
    // bits are deliberately nonzero to exercise pose and damage masking.
    for (auto camera:{std::pair{0,0},std::pair{-98,1456},std::pair{-1024,-512}}) {
        const int dx=camera.first,dy=camera.second;
        auto record=[&](int x,int y,int w,int h,int cell) {
            return std::array<uint32_t,4>{mo_art::Sprites::pair(x+dx,y+dy),
                mo_art::Sprites::pair(w,h)|0xf800f800u,uint32_t(cell)|(mo_world::Building<<8)|0x01090000u,0};
        };
        auto a=record(563,245,212,148,yard.cell);
        auto check=[&](int left,int top,int order,int cell) {
            auto b=record(left,top,130,125,cell);
            assert(Scene::buildingOrder(b.data(),a.data())==order);
            assert(Scene::buildingOrder(a.data(),b.data())==-order);
        };
        check(737,288, 1,barracks.cell); // reported placement
        check(677,348, 1,barracks.cell); // well in front
        check(497,288, 1,barracks.cell); // opposite corner
        check(557,318, 1,barracks.cell); // mast in front of live yard
        check(677,198,-1,barracks.cell); // dish in front of door
        check(737,228,-1,barracks.cell); // distant corner behind
        check(737,268, 0,barracks.cell); // equal bases
        check(737,270, 0,barracks.cell); // ordering changes within contact
        check(775,288, 0,barracks.cell); // no common column
        for (int cell:{42,54,255}) check(737,288,0,cell); // irregular or missing
        std::printf("PASS full building depth records with camera %d,%d in both orders\n",dx,dy);
    }
}

// Check every atlas entry in the side-by-side case, where comparing the
// two bounding boxes alone cannot establish a foreground building. Use a
// slow floating-point reference that visits every pixel centre, independent
// of the renderer's integer two-endpoint shortcut.
void catalogueOrders() {
    struct Shape { int id, w, h; };
    constexpr Shape shapes[]={
#define MO_STRUCTURE(name,id,family,w,h) {id,w,h},
#include "mo_structure_list.inc"
#undef MO_STRUCTURE
    };
    static_assert(std::size(shapes)==128);
    std::array<bool,256> used{};
    for (auto s:shapes) {
        assert(s.id>=16 && s.id<144 && !used[s.id] && s.w>0 && s.h>0);
        used[s.id]=true;
    }
    auto widthOf=[](Shape s){return 30*(s.w+s.h)+10+(s.id&1);};
    auto regular=[](Shape s){return s.id!=42 && s.id!=54;};
    auto record=[&](Shape s,int x,int bottom) {
        return std::array<uint32_t,4>{mo_art::Sprites::pair(x,bottom-127),
            mo_art::Sprites::pair(widthOf(s),127)|0xf800f800u,
            uint32_t(s.id)|(mo_world::Building<<8)|0x01090000u,0};
    };
    unsigned total=0,native=0;
    for (auto a:shapes) for (auto b:shapes) {
        const int aw=widthOf(a),bw=widthOf(b);
        constexpr int left=-200,base=-23;
        const auto first=record(a,left,base);
        for (int overlap:{1,17,std::min(aw,bw)/2})
        for (int start:{left+aw-overlap,left-bw+overlap})
        for (int rise:{-13,-4,0,3,12}) {
            const auto second=record(b,start,base+rise);
            const double peakA=left+aw*.5+15*(a.w-a.h);
            const double peakB=start+bw*.5+15*(b.w-b.h);
            assert(std::abs(rise)*2 <= std::abs((left+aw*.5)-(start+bw*.5)));
            int expected=0;
            if (rise && regular(a) && regular(b)) {
                bool near=true,far=true;
                for (int x=std::max(left,start);x<std::min(left+aw,start+bw);++x) {
                    double ay=base-.5*std::abs(x+.5-peakA);
                    double by=base+rise-.5*std::abs(x+.5-peakB);
                    near &= ay>by;
                    far &= ay<by;
                }
                expected=near ? 1 : far ? -1 : 0;
            }
            assert(mo_world::Scene::buildingOrder(first.data(),second.data())==expected);
            assert(mo_world::Scene::buildingOrder(second.data(),first.data())==-expected);
            ++total;
            native+=expected==0;
        }
    }
    assert(native>0 && native<total);
    std::printf("PASS %zu structure IDs, %u synthetic contacts in both orders, %u kept native depth\n",
                std::size(shapes),total,native);
}

void loadAtlas(mo_world::Scene &scene) {
    std::vector<uint8_t> rgba(size_t(sheet)*sheet*4);
    auto at=[&](int x,int y) {return rgba.data()+4*(size_t(y)*sheet+x);};
    for (const auto *b:{&yard,&barracks,&refinery}) {
        constexpr int rx=112, ry=84;
        auto extent=at(b->cell,1279);
        extent[0]=rx;
        extent[1]=ry;
        extent[3]=255;
        // Each building has one deep, transparent upper corner. The yard
        // has ink on the left, the barracks on the right. Both have ink
        // on the bottom, useful for checking isometric depth separately.
        for (int y=-ry;y<ry;++y) for (int x=-rx;x<rx;++x) {
            if (y<0 && ((x<0)!=(b==&yard))) continue;
            auto p=at(b->centerX+x,b->centerY+y);
            p[0]=204; p[1]=78; p[2]=151; p[3]=255;
        }
    }
    scene.silhouettes.load(rgba.data(),sheet,sheet,sheet*4);
    // The production binding releases its decoded image after loading.
}

struct World {
    mo_world::Scene scene;
    std::array<uint16_t,W*H> pixels{};
    SDL_Texture screen{};
    int cx=0,cy=0;
    int pos(int x,int y) const {
        assert(unsigned(x-cx)<W && unsigned(y-cy)<H);
        return (y-cy)*W+(x-cx);
    }
    void begin(bool cache,bool reset=false) {
        scene.begin(pixels.data(),pixels.data(),W*2,2,W,H,W,H,cx,cy,cache,reset);
        assert(scene.art.live);
    }
    void setup() {
        cx=cy=0;
        pixels.fill(grass);
        begin(true,true);
        std::fill(scene.tiles.begin(),scene.tiles.end(),(241u<<16)|grass);
        // An earlier, depth-tested opaque object in otherwise free ground.
        scene.kind=mo_world::Tree;
        assert(scene.before(pixels.data(),0,0,W,H,263,41,2,1,false));
        pixels[pos(263,41)]=pixels[pos(264,41)]=0x3273;
        scene.after();
        // Non-illuminated terrain and a stale ground stamp must not extend
        // the HD silhouette. Both lie deep in the barracks' opaque half.
        pixels[pos(265,41)]=0;
        scene.tiles[pos(265,41)]=241u<<16;
        pixels[pos(266,41)]=0x1812;
    }
    void body(const Body &b,int bx=0,int by=0,int bw=W,int bh=H,Paint paint=Paint::Normal) {
        scene.kind=mo_world::Building;
        scene.selectPose(1,b.name,0,paint==Paint::Damaged,0,0x247fe0);
        assert(scene.art.pose.cell==b.cell);
        assert(scene.before(pixels.data(),bx,by,bw,bh,b.left-cx-bx,b.y-cy-by,width,height,false));
        for (int y=b.y;y<b.y+height;++y) for (int x=b.nativeLeft;x<b.nativeLeft+20;++x)
            if (paint!=Paint::Occluded && x-cx>=bx && x-cx<bx+bw && y-cy>=by && y-cy<by+bh)
                pixels[pos(x,y)]=b.color;
        if (paint==Paint::Edge) {
            // The legacy edge is opaque precisely where this body has no
            // HD paint, crossing the other building's exposed HD corner.
            int edge=b.cell==yard.cell ? 262 : 222;
            for (int y=33;y<=37;++y) for (int i=0;i<8;++i)
                pixels[pos(edge+i,y)]=(i==2 && y==34) ? 0 : b.color;
            // Palette black inside the native AND painted roof, surrounded
            // by a ring of lit body pixels. The shader needs the floor key.
            for (int y=31;y<=35;++y) for (int i=5;i<10;++i) pixels[pos(b.nativeLeft+i,y)]=0;
        }
        scene.after();
    }
    void full(const Body &b,Paint paint) {body(b,0,0,W,H,paint);}
    void upload() {
        auto before=pixels;
        assert(scene.upload(&screen,pixels.data(),W,H,W*2,true));
        assert(pixels==before);
    }
    void sample(int x,int y,uint16_t value,unsigned tag) {
        uint32_t actual=screen.rows[y-cy][x-cx];
        uint32_t expected=mo_world::Scene::rgba(value,tag);
        if (actual!=expected) {
            std::fprintf(stderr,"Upload at (%d,%d) expected %08x got %08x\n",x,y,expected,actual);
            std::exit(1);
        }
    }
    void floor(int x,int y,uint16_t rgb) {
        uint32_t ref=scene.art.frame[pos(x,y)];
        assert((ref>>28)==2 && uint16_t(ref)==rgb);
    }
    void owner(const Body &expected,int x,int y,unsigned material) {
        auto i=pos(x,y);
        auto stamp=scene.composite[i];
        unsigned id=(scene.art.frame[i]>>16)&4095u;
        auto record=id && id<scene.art.nextBase ? scene.art.record(id,W,H) : nullptr;
        if (!record || (stamp>>16)!=material || uint16_t(stamp)!=pixels[i] ||
            (record[2]&65535u)!=((mo_world::Building<<8)|unsigned(expected.cell)) ||
            int16_t(record[0])!=expected.left || int16_t(record[0]>>16)!=expected.y) {
            std::fprintf(stderr,"At world (%d,%d) camera (%d,%d) expected %s tag %u, got cell %d tag %u\n",
                         x,y,cx,cy,expected.name,material,record ? int(record[2]&255) : -1,stamp>>16);
            std::exit(1);
        }
    }
    void check(unsigned overlay) {
        begin(false);
        for (int y=31;y<=38;++y) for (int x=222;x<=229;++x) {
            owner(yard,x,y,overlay);
            owner(barracks,x+40,y,overlay);
        }
        owner(yard,206,35,mo_world::Building);
        owner(barracks,286,35,mo_world::Building);
        for (int x:{263,264}) assert((scene.composite[pos(x,41)]>>16)==mo_world::Tree);
        for (int x:{265,266}) assert((scene.composite[pos(x,41)]>>16)==241);
        // A later shroud or selection overlay takes priority even when
        // coverage has already been recorded for this same frame.
        auto saved=pixels;
        pixels[pos(264,34)]=0;
        pixels[pos(226,34)]=0xffff;
        upload();
        auto checkPixel=[&](int x,int y,unsigned tag) {
            sample(x,y,pixels[pos(x,y)],tag);
        };
        checkPixel(264,34,mo_world::Ground);
        checkPixel(226,34,mo_world::Ground);
        checkPixel(263,41,mo_world::Tree);
        checkPixel(266,41,mo_world::Ground);
        checkPixel(225,34,overlay);
        checkPixel(263,34,overlay);
        pixels=saved;
    }
    void strips(const Body &first,const Body &second) {
        begin(true);
        for (int x0:{220,260}) {
            for (int y=30;y<40;++y) for (int x=x0;x<x0+12;++x) {
                auto i=pos(x,y);
                pixels[i]=sand;
                scene.tiles[i]=(242u<<16)|sand;
                // Ground redraws replace the color stamp. A stale atlas
                // index or no previous index should give the same result.
                if (y&1) scene.art.tiles[i]=0;
            }
            body(first,x0-cx,30-cy,12,10);
            body(second,x0-cx,30-cy,12,10);
        }
    }
    void pan(int x,int y) {
        auto old=pixels;
        pixels.fill(0);
        for (int j=0;j<H;++j) for (int i=0;i<W;++i) {
            int u=i+x-cx,v=j+y-cy;
            if (unsigned(u)<W && unsigned(v)<H) pixels[j*W+i]=old[v*W+u];
        }
        cx=x; cy=y;
        begin(true);
    }
    void run(const Body &first,const Body &second) {
        setup();
        body(first);
        body(second);
        check(177);
        strips(first,second);
        check(178);
        pan(13,7);
        check(178);
        strips(second,first);
        check(178);
        pan(0,0);
        check(178);
        std::printf("PASS %s then %s, both exposed corners, opaque foreground, shroud, stale stamps, clipped strips and pan\n",
                    first.name,second.name);
    }
    void edges(const Body &first,const Body &second) {
        setup();
        full(first,Paint::Edge);
        full(second,Paint::Edge);
        begin(false);
        upload();
        for (const Body *b:{&yard,&barracks}) {
            const int x0=b==&yard ? 222 : 262;
            const auto native=b==&yard ? barracks.color : yard.color;
            for (int y=33;y<=37;++y) for (int x=x0;x<x0+8;++x) {
                owner(*b,x,y,mo_world::Building);
                floor(x,y,grass);
                // One opaque black seam is part of the source drawing,
                // unlike zero ground. Its recorded, lit floor proves it.
                assert(pixels[pos(x,y)]==((x==x0+2 && y==34) ? 0 : native));
                // The lighting input under a replacement-only corner
                // must match the floor in BOTH orders, including black.
                sample(x,y,grass,mo_world::Building);
            }
            owner(*b,x0,32,177);
            const int k=b->nativeLeft+7;
            owner(*b,k,33,mo_world::Building);
            floor(k,33,grass);
            sample(k,33,0,mo_world::Building);
            sample(k+3,33,b->color,mo_world::Building);
        }
        std::printf("PASS %s then %s, old opaque and black edges yield to HD-only ink, black interior retains floor and body tag\n",
                    first.name,second.name);
    }
    void stackedEdge(bool frontLast,bool damaged) {
        setup();
        // The old barracks edge is inside the replacement yard roof.
        // Vary the surface underneath so a constant fill cannot pass.
        for (int x:{223,224}) for (int y:{33,34}) {
            pixels[pos(x,y)]=sand;
            scene.tiles[pos(x,y)]=(241u<<16)|sand;
        }
        auto front=[&]{full(yard,damaged ? Paint::Damaged : Paint::Normal);};
        if (!frontLast) front();
        full(barracks,Paint::Edge);
        if (frontLast) front();
        auto checkEdge=[&](const Body &last) {
            begin(false);
            upload();
            for (int y=33;y<=37;++y) for (int x=222;x<=229;++x) {
                const int i=pos(x,y);
                const uint16_t source=x==224 && y==34 ? 0 : last.color;
                const uint16_t ground=(x==223 || x==224) && y<=34 ? sand : grass;
                assert(pixels[i]==source);
                owner(yard,x,y,mo_world::Building);
                floor(x,y,ground);
                sample(x,y,ground,mo_world::Building);
                const auto id=(scene.art.frame[i]>>16)&4095;
                assert(((scene.art.record(id,W,H)[2]>>24)&1u)==unsigned(damaged));
            }
            // No correction on the foreground building's genuine body.
            owner(yard,206,35,mo_world::Building);
            sample(206,35,yard.color,mo_world::Building);
        };
        checkEdge(barracks);

        // Rebuild the sparse cache index while translating it. Two more
        // native colours must leave the first verified floor untouched.
        pan(13,5);
        Body third=barracks;
        ++third.left; ++third.nativeLeft; third.color=0xf81f;
        full(third,Paint::Edge);
        checkEdge(third);
        sample(235,38,grass,177);
        pan(0,0);
        Body fourth=barracks;
        fourth.left+=2; fourth.nativeLeft+=2; fourth.color=0xffe0;
        full(fourth,Paint::Edge);
        checkEdge(fourth);

        // Change each piece of evidence independently after the draw.
        // A valid but unrelated sprite with the same RGB must win too.
        const auto i=pos(223,33);
        const auto original=scene.art.frame[i],mark=scene.composite[i];
        constexpr uint32_t token=4095u<<16;
        const auto other=scene.art.frame[pos(285,40)]&token;
        assert(other && other!=(original&token));
        scene.art.frame[i]=(original&~token)|other;
        upload();
        sample(223,33,fourth.color,mo_world::Building);
        scene.art.frame[i]=original;
        scene.composite[i]=(mo_world::Tree<<16)|fourth.color;
        upload();
        sample(223,33,fourth.color,mo_world::Tree);
        scene.composite[i]=mark^1u;
        upload();
        sample(223,33,fourth.color,mo_world::Ground);
        scene.composite[i]=mark;
        pixels[i]=0xffff;
        upload();
        sample(223,33,0xffff,mo_world::Ground);
        pixels[i]=fourth.color;

        // The previous black edge is still black under fog. Two lit
        // neighbours meeting at the corner do not establish visibility.
        auto kept=pixels;
        for (int y=34;y<H;++y) for (int x=224;x<W;++x) pixels[pos(x,y)]=0;
        upload();
        sample(223,34,sand,mo_world::Building);
        sample(224,33,sand,mo_world::Building);
        sample(224,34,0,mo_world::Ground);
        sample(225,34,0,mo_world::Ground);
        pixels=kept;
        checkEdge(fourth);

        // The next foreground pass must evict stale cached repairs, even
        // when later terrain restores exactly the old words at that point.
        const auto j=pos(226,33);
        const auto otherMark=scene.tiles[j];
        scene.art.tiles[i]=(original&~token)|other;
        scene.tiles[j]=(mo_world::Tree<<16)|fourth.color;
        begin(false);
        upload();
        sample(223,33,fourth.color,mo_world::Building);
        sample(226,33,fourth.color,mo_world::Tree);
        scene.art.tiles[i]=original;
        scene.tiles[j]=otherMark;
        begin(false);
        upload();
        sample(223,33,fourth.color,mo_world::Building);
        sample(226,33,fourth.color,mo_world::Building);
        sample(225,33,grass,mo_world::Building);
    }
    void shade(bool twice=false) {
        scene.kind=scene.cache ? mo_world::Building : mo_world::Machinery;
        assert(scene.before(pixels.data(),0,0,W,H,247,41,35,1,true));
        // A strip crossing bare ground, a newly covered corner, an opaque
        // tree, shroud, unmatched terrain and the legacy barracks wall.
        for (int x:{248,261,262,263,264,266,267,269,280}) {
            if (twice && x!=267 && x!=248 && x!=263) continue;
            auto &c=pixels[pos(x,41)];
            c=x==269 ? 0 : ((c>>1)&0x7bef);
        }
        scene.after();
    }
    void shadows(bool before) {
        setup();
        if (!before) body(barracks);
        shade();
        shade(true);
        if (before) body(barracks);
        begin(false);
        upload();
        for (int x:{261,262,267,280}) {
            owner(barracks,x,41,mo_world::Building);
            sample(x,41,pixels[pos(x,41)],mo_world::Building);
        }
        floor(261,41,pixels[pos(261,41)]);
        if (before) floor(267,41,pixels[pos(267,41)]);
        if (!before) floor(280,41,grass);
        for (int x:{263,264,266,269}) {
            assert(!scene.art.frame[pos(x,41)]);
            sample(x,41,pixels[pos(x,41)],mo_world::Shadow);
        }
        sample(248,41,pixels[pos(248,41)],mo_world::Shadow);
        floor(248,41,pixels[pos(248,41)]);
        sample(265,41,0,241);
        std::printf("PASS shadows %s roof, two casts on grass vs tree, stale stamp and shroud\n",before ? "before" : "after");
    }
    void machineryShadow() {
        setup();
        body(barracks);
        auto saved=pixels;
        auto stamps=scene.tiles, refs=scene.art.tiles;
        begin(false);
        owner(barracks,261,41,177);
        shade();
        assert(!scene.cache && scene.kind==mo_world::Machinery);
        upload();
        for (int x:{261,262,267,280}) {
            owner(barracks,x,41,mo_world::Building);
            sample(x,41,pixels[pos(x,41)],mo_world::Building);
        }
        for (int x:{248,263,264,266}) sample(x,41,pixels[pos(x,41)],mo_world::Shadow);
        assert(scene.tiles==stamps && scene.art.tiles==refs);
        // The cast belongs to one live animation frame only.
        pixels=saved;
        begin(false);
        assert(scene.composite==stamps && std::equal(refs.begin(),refs.end(),scene.art.frame.begin()));
        owner(barracks,261,41,177);
        std::puts("PASS live machinery shadow preserves HD extension without modifying cached terrain or next frame");
    }
    bool occluded() {
        setup();
        full(yard,Paint::Edge);
        shade();
        int cast=pos(261,41), rim=pos(262,34);
        assert(scene.tiles[cast]==((mo_world::StructureShadow<<16)|pixels[cast]));
        assert(scene.art.tiles[cast]==((2u<<28)|grass));
        assert((scene.tiles[rim]>>16)==mo_world::Building && (scene.art.tiles[rim]>>28)==2);
        auto oldTiles=scene.tiles, oldRefs=scene.art.tiles;
        // This is a fresh ID, with no earlier visible draw to justify a
        // clipped-strip repair. A fully depth-rejected body must not own
        // either the darkened grass or a neighbour's obsolete roof edge.
        full(barracks,Paint::Occluded);
        begin(false);
        if (oldTiles!=scene.composite || !std::equal(oldRefs.begin(),oldRefs.end(),scene.art.frame.begin())) {
            std::fprintf(stderr,"FAIL no visible body. Ownership changed at shadow=%d, legacy edge=%d\n",
                         oldRefs[cast]!=scene.art.frame[cast],oldRefs[rim]!=scene.art.frame[rim]);
            return false;
        }
        std::puts("PASS zero-change new body leaves shadow and neighbouring roof untouched");
        return true;
    }
    bool flag(const char *clip,Paint mode,bool repair) {
        setup();
        full(barracks,mode);
        begin(false);
        scene.kind=mo_world::Machinery;
        scene.art.pose.material=mo_world::Machinery;
        scene.art.pose.cell=255;
        assert(scene.before(pixels.data(),0,0,W,H,248,39,42,4,false));
        scene.fitting(clip);
        auto anim=scene.art.current;
        assert(anim);
        for (int x:{251,261,280,281}) pixels[pos(x,40)]=0;
        pixels[pos(262,40)]=0x001f;
        pixels[pos(284,40)]=0xf800;
        pixels[pos(264,40)]=0x07e0;
        pixels[pos(264,41)]=pixels[pos(266,41)]=0;
        scene.after();
        // Later UI and fog must take priority over the captured animation.
        pixels[pos(281,40)]=0xffff;
        pixels[pos(264,40)]=0;
        upload();
        sample(281,40,0xffff,mo_world::Ground);
        sample(264,40,0,mo_world::Ground);
        sample(264,41,0,mo_world::Machinery);
        sample(266,41,0,mo_world::Machinery);
        sample(262,40,0x001f,mo_world::Machinery);
        sample(284,40,0xf800,mo_world::Machinery);
        for (int x:{262,284}) assert(scene.art.frame[pos(x,40)]==anim);
        if (repair) {
            sample(251,40,grass,241);
            sample(261,40,grass,177);
            sample(280,40,barracks.color,mo_world::Building);
            for (int x:{261,280}) assert(scene.art.frame[pos(x,40)]==scene.art.tiles[pos(x,40)]);
        } else {
            assert(scene.fittings.empty());
            for (int x:{251,261,280}) sample(x,40,0,mo_world::Machinery);
        }
        const char *state=mode==Paint::Occluded ? "occluded" : mode==Paint::Damaged ? "damaged" : "intact";
        std::printf("PASS %s on %s body, matte %s, live blue/red cloth, later UI and shroud\n",
                    clip,state,repair?"repaired":"untouched");
        if (repair) {
            // Two lit neighbours on *adjacent* sides of a shrouded corner
            // would let Metal sample a black pixel still tagged Building.
            // Remove eligibility for that fallback, not just the RGB.
            for (int y=40;y<H;++y) for (int x=280;x<W;++x) pixels[pos(x,y)]=0;
            upload();
            sample(279,40,barracks.color,mo_world::Building);
            sample(280,39,barracks.color,mo_world::Building);
            sample(280,40,0,mo_world::Ground);
            sample(261,40,grass,177);
            std::puts("PASS partial shroud suppresses roof fallback at a black matte corner with lit top and left neighbours");
            // A later shroud writes zero over a matte that was already
            // zero. The equality test alone cannot establish visibility.
            pixels.fill(0);
            upload();
            unsigned lit=0;
            for (int y=0;y<H;++y) for (int x=0;x<W;++x)
                lit+=bool(screen.rows[y][x]&0xffffffu);
            if (lit) {
                std::fprintf(stderr,"FAIL %u lit pixels under full shroud after zero-to-zero matte\n",lit);
                return false;
            }
            std::puts("PASS zero-to-zero flag matte stays dark under full shroud");
        }
        return true;
    }
    void flagAcrossYard(int contact) {
        setup();
        Body nearby=barracks;
        nearby.left=202;
        nearby.nativeLeft=262;
        body(yard);
        if (contact) body(nearby);
        begin(false);
        owner(yard,213,34,mo_world::Building); // painted over legacy pixels
        owner(yard,226,34,177);               // HD-only roof extension
        constexpr int left=210, pole=242;
        int right=pole+std::max(1,contact);
        if (contact) {
            // Above the middle of the synthetic atlas cells, the first
            // barracks ink is at 242. The narrow clip contains only that
            // one column, which the original x += 3 sampling missed.
            assert((scene.composite[pos(pole-1,34)]>>16)==241);
            for (int x=pole;x<right;++x) owner(nearby,x,34,177);
        }
        // A stale yard stamp in the same clip must not be recovered.
        pixels[pos(230,34)]=0x1aaa;
        scene.kind=mo_world::Machinery;
        scene.art.pose.material=mo_world::Machinery;
        scene.art.pose.cell=255;
        assert(scene.before(pixels.data(),0,0,W,H,left,32,right-left,5,false));
        scene.fitting("GAPILE_A");
        const auto anim=scene.art.current;
        assert(anim);
        for (int x:{213,226,230,pole}) pixels[pos(x,34)]=0;
        pixels[pos(212,34)]=0x001f;
        pixels[pos(225,34)]=0xf800;
        pixels[pos(pole,33)]=0x7bef;
        scene.after();
        upload();
        sample(212,34,0x001f,mo_world::Machinery);
        sample(225,34,0xf800,mo_world::Machinery);
        sample(pole,33,0x7bef,mo_world::Machinery);
        sample(230,34,0,mo_world::Machinery);
        for (int x:{212,225,230}) assert(scene.art.frame[pos(x,34)]==anim);
        if (!contact) {
            assert(scene.fittings.empty());
            for (int x:{213,226,pole}) sample(x,34,0,mo_world::Machinery);
            std::puts("PASS standalone flag over construction yard requires its own barracks");
            return;
        }
        sample(213,34,yard.color,mo_world::Building);
        sample(226,34,grass,177);
        sample(pole,34,grass,177);
        for (int x:{213,226,pole}) {
            assert(scene.art.frame[pos(x,34)]==scene.art.tiles[pos(x,34)]);
            assert(pixels[pos(x,34)]==0);
        }
        // The leading black pixel lies at a later fog corner with both
        // top and left lit. Neither roof may reappear through the shroud.
        for (int y=34;y<H;++y) for (int x=213;x<W;++x) pixels[pos(x,y)]=0;
        upload();
        sample(212,34,0x001f,mo_world::Machinery);
        sample(213,33,yard.color,mo_world::Building);
        for (int x:{213,226,pole}) sample(x,34,0,mo_world::Ground);
        std::printf("PASS flag touches %d barracks column(s), preserves adjacent yard roof and live cloth, respects later fog\n",contact);
    }
    bool depth(bool lower,bool reverse) {
        setup();
        // At y=60 both painted roofs are solid between x=244 and 275.
        // Legacy pixels span 252..271 on the left and 264..283 on the
        // right. This gives four distinct depth cases in one scanline.
        Body a=yard, b=barracks;
        a.nativeLeft=252;
        b.left=a.left+8;
        b.nativeLeft=264;
        if (lower) b.y+=24;
        body(reverse ? b : a);
        body(reverse ? a : b);
        begin(false);
        upload();
        // When the right side is 24 pixels lower, its base is closer on
        // both isometric axes regardless of the original blit order. On
        // equal footing the accepted legacy writes determine ownership.
        const Body &last=reverse ? a : b;
        owner(lower ? b : a,258,60,mo_world::Building);
        owner(lower ? b : last,268,60,mo_world::Building);
        owner(b,274,60,mo_world::Building);
        assert(pixels[pos(258,60)]==a.color);
        sample(258,60,lower ? grass : a.color,mo_world::Building);
        sample(268,60,last.color,mo_world::Building);
        sample(274,60,b.color,mo_world::Building);
        if (lower) {
            auto i=pos(248,60);
            unsigned tag=scene.composite[i]>>16;
            assert(tag==177 || tag==mo_world::Building);
            owner(b,248,60,tag);
            sample(248,60,grass,tag);
            // On an HD-only overlap the same ground remains underneath.
            // Conversion to a body tag must move the tile key to the ref.
            if (tag==mo_world::Building && ((scene.art.frame[i]>>28)!=2 ||
                                           uint16_t(scene.art.frame[i])!=grass)) {
                std::fprintf(stderr,"FAIL promoted HD-only overlap lost grass key at (248,60), ref=%08x\n",
                             scene.art.frame[i]);
                return false;
            }
        }
        std::printf("PASS %s then %s, %s\n",reverse ? b.name : a.name,last.name,
                    lower ? "lower barracks wins on both axes" : "equal footing respects accepted native writes");
        return true;
    }
    void sideDoor(bool reverse,bool narrow) {
        setup();
        // Eleven columns overlap. The two bases aren't strictly ordered
        // on the whole map. The nearer door wins across all shared columns
        // even where just the older yard drawing touched the original RGB.
        Body a=yard,b=barracks;
        a.nativeLeft=250;
        b.left=a.left+69;
        b.y+=18;
        b.nativeLeft=269;
        body(reverse ? b : a);
        if (narrow) body(reverse ? a : b,265,66,11,6);
        else body(reverse ? a : b);
        begin(false);
        upload();
        for (int x=265;x<276;++x) {
            owner(b,x,68,mo_world::Building);
            // Keep the original buffer intact. Only the HD extension
            // (265..268) must shield lighting from the rear roof.
            const auto native=x<269 || (reverse && x==269) ? a.color : b.color;
            assert(pixels[pos(x,68)]==native);
            sample(x,68,x<269 ? grass : native,mo_world::Building);
        }
        std::printf("PASS side door over apron, %s first, %s repaint\n",
                    reverse ? b.name : a.name,narrow ? "clipped" : "full");
    }
    void endPose(bool expected) {
        scene.selectPose(0,nullptr,0,0,0,0);
        assert(!scene.art.pose.material && scene.foundationAfterBody==expected);
    }
    void ramp(bool blackStroke=false) {
        // A separate colour pass within the same building subject, after
        // the body pose ends. No ID is supplied for the ramp itself.
        scene.kind=mo_world::Building;
        assert(scene.before(pixels.data(),0,0,W,H,218,34,67,8,false));
        assert(!scene.art.current);
        pixels[pos(225,34)]=pavement;
        for (int x:{245,261,262,263,266,267,280}) pixels[pos(x,41)]=pavement;
        if (blackStroke) pixels[pos(262,41)]=pixels[pos(265,41)]=0;
        scene.after();
    }
    void foundation(bool rampFirst) {
        setup();
        if (!rampFirst) full(barracks,Paint::Edge);
        body(refinery);
        endPose(true);
        ramp();
        if (rampFirst) full(barracks,Paint::Edge);
        begin(false);
        assert(!scene.foundationAfterBody);
        upload();
        owner(refinery,150,41,mo_world::Building);
        // The foundation remains visible where there is no HD ink.
        sample(245,41,pavement,mo_world::Building);
        floor(245,41,pavement);
        assert(!(scene.art.frame[pos(245,41)]&0x0fff0000u));
        if (rampFirst) {
            // At a transparent legacy edge the shader's underlay is
            // the previously painted ramp, not the colour of the roof.
            owner(barracks,225,34,mo_world::Building);
            assert(uint16_t(scene.art.frame[pos(225,34)])==pavement);
        } else {
            sample(225,34,pavement,mo_world::Building);
            floor(225,34,pavement);
            assert(!(scene.art.frame[pos(225,34)]&0x0fff0000u));
        }
        for (int x:{261,262,267}) {
            owner(barracks,x,41,mo_world::Building);
            floor(x,41,pavement);
            sample(x,41,pavement,mo_world::Building);
        }
        owner(barracks,280,41,mo_world::Building);
        sample(280,41,rampFirst ? barracks.color : pavement,mo_world::Building);
        // Neither a tree nor a stale stamp proves that a ramp crossed free
        // ground. A tree skipped by the native draw and shroud stay intact.
        for (int x:{263,266}) assert(!scene.art.frame[pos(x,41)]);
        sample(264,41,0x3273,mo_world::Tree);
        sample(265,41,0,241);
        pixels[pos(261,41)]=0;
        pixels[pos(267,41)]=0xffff;
        upload();
        sample(261,41,0,mo_world::Ground);
        sample(267,41,0xffff,mo_world::Ground);
        std::printf("PASS untyped refinery ramp %s neighbour, exposed paving, clear edge, roof, tree, stale stamp, later shroud\n",
                    rampFirst?"before":"after");
    }
    void ordinary(const char *name,int cell) {
        setup();
        body(barracks);
        scene.selectPose(1,name,0,0,0,0);
        assert(scene.art.pose.cell==cell && !scene.foundationAfterBody);
        assert(scene.before(pixels.data(),0,0,W,H,110,34,12,8,false));
        for (int x=110;x<122;++x) for (int y=34;y<42;++y) pixels[pos(x,y)]=0x1357;
        scene.after();
        endPose(false);
        ramp();
        begin(false);
        upload();
        sample(110,34,0x1357,mo_world::Building);
        auto id=(scene.art.frame[pos(110,34)]>>16)&4095;
        if (cell<0) assert(!id);
        else assert(id && int(scene.art.record(id,W,H)[2]&255)==cell);
        for (int x:{245,261,280}) {
            sample(x,41,pavement,mo_world::Building);
            assert(!scene.art.frame[pos(x,41)]);
        }
        std::printf("PASS ordinary %s body and its untyped follow-up keep native writes\n",name);
    }
    void blackRamp(bool rampFirst) {
        setup();
        if (!rampFirst) body(barracks);
        body(refinery);
        endPose(true);
        assert(pixels[pos(262,41)]==grass && !pixels[pos(265,41)]);
        ramp(true);
        if (rampFirst) body(barracks);
        begin(false);
        upload();
        // Both source pixels are now black. Only the stroke over a known
        // nonzero floor is eligible for the roof shader's seam recovery.
        owner(barracks,262,41,mo_world::Building);
        sample(262,41,0,mo_world::Building);
        floor(262,41,grass);
        owner(barracks,261,41,mo_world::Building);
        floor(261,41,pavement);
        sample(265,41,0,241);
        assert(!scene.art.frame[pos(265,41)]);
        std::printf("PASS black ramp stroke %s roof preserves known grass key and leaves never-lit ground dark\n",
                    rampFirst ? "before" : "after");
    }
    void liveAnimation(int dy,const Body &source,const char *part) {
        setup();
        Body baseBody=source;
        baseBody.left=refinery.left;
        baseBody.nativeLeft=refinery.nativeLeft;
        baseBody.y=refinery.y;
        Body nearby=source.cell==barracks.cell ? refinery : barracks;
        nearby.left=refinery.left+8;
        nearby.nativeLeft=nearby.left+60;
        nearby.y=refinery.y+dy;
        body(baseBody);
        endPose(true);
        body(nearby);
        endPose(true);
        begin(false);
        owner(baseBody,150,44,mo_world::Building);
        owner(baseBody,175,44,177);
        owner(nearby,211,44,mo_world::Building);
        // For this eight-pixel horizontal offset, a four-pixel vertical
        // offset puts one contact axis exactly level. Only the 24-pixel
        // drop moves the barracks strictly ahead on both axes.
        if (dy==24) owner(nearby,196,44,mo_world::Building);
        auto base=pixels;
        scene.kind=mo_world::Machinery;
        scene.art.pose.material=mo_world::Machinery;
        scene.art.pose.cell=255;
        assert(scene.before(pixels.data(),0,0,W,H,148,42,68,6,false));
        scene.fitting(part);
        auto anim=scene.art.current;
        assert(anim);
        constexpr uint16_t active=0x07df;
        for (int x:{150,175,196,211}) pixels[pos(x,44)]=active;
        scene.after();
        upload();
        for (int x:{150,175,196,211}) {
            auto i=pos(x,44);
            assert(pixels[i]==active);
            if (dy==24 && x>=196) {
                sample(x,44,base[i],mo_world::Building);
                assert(scene.art.frame[i]==scene.art.tiles[i]);
            } else {
                sample(x,44,active,mo_world::Machinery);
                assert(scene.art.frame[i]==anim);
            }
        }
        pixels[pos(211,44)]=0;
        upload();
        sample(211,44,0,mo_world::Ground);
        std::printf("PASS %s live paint at vertical offset %d, respecting strict near-roof depth and later shroud\n",part,dy);
    }
    void resetFoundation(bool foreground) {
        setup();
        body(barracks);
        body(refinery);
        endPose(true);
        if (foreground) {
            auto saved=pixels;
            auto refs=scene.art.tiles, stamps=scene.tiles;
            begin(false);
            assert(!scene.foundationAfterBody);
            // Ending even a known pose in a live frame must not enable
            // static foundation treatment for the rest of the frame.
            body(refinery);
            endPose(false);
            ramp();
            upload();
            sample(261,41,pavement,mo_world::Building);
            assert(!scene.art.frame[pos(261,41)]);
            assert(scene.tiles==stamps && scene.art.tiles==refs);
            pixels=saved;
            begin(false);
            owner(barracks,261,41,177);
            std::puts("PASS foreground clears and cannot re-arm foundation state, next frame keeps cached roof");
        } else {
            pixels.fill(grass);
            begin(true,true);
            assert(!scene.foundationAfterBody);
            std::fill(scene.tiles.begin(),scene.tiles.end(),(241u<<16)|grass);
            ramp();
            begin(false);
            upload();
            for (int x:{245,261}) {
                sample(x,41,pavement,mo_world::Building);
                assert(!scene.art.frame[pos(x,41)]);
            }
            std::puts("PASS screen reset clears pending foundation and previous roof ownership");
        }
    }
};
}

int main() {
    placementOrders();
    catalogueOrders();
    World world;
    world.scene.enabled=world.scene.art.active=true;
    loadAtlas(world.scene);
    world.run(yard,barracks);
    world.run(barracks,yard);
    world.edges(yard,barracks);
    world.edges(barracks,yard);
    world.shadows(true);
    world.shadows(false);
    world.machineryShadow();
    bool covered=world.occluded();
    bool hidden=world.flag("GAPILE_A",Paint::Normal,true);
    world.flag("GAPILE_A",Paint::Damaged,false);
    world.flag("GAPILE_A",Paint::Occluded,false);
    world.flag("GAPILE_AB",Paint::Normal,false);
    world.flagAcrossYard(0);
    world.flagAcrossYard(6);
    world.flagAcrossYard(1);
    bool depth=true;
    for (bool lower:{false,true}) for (bool reverse:{false,true}) depth&=world.depth(lower,reverse);
    for (bool narrow:{false,true}) for (bool reverse:{false,true}) world.sideDoor(reverse,narrow);
    world.foundation(true);
    world.foundation(false);
    world.ordinary("UNKNOWN",-1);
    world.ordinary("GAFACT",5);
    world.resetFoundation(false);
    world.resetFoundation(true);
    world.blackRamp(true);
    world.blackRamp(false);
    for (int dy:{0,4,24}) {
        world.liveAnimation(dy,refinery,"GAREFNL1");
        world.liveAnimation(dy,yard,"GACNST_E");
        world.liveAnimation(dy,yard,"GACNST_F");
        world.liveAnimation(dy,barracks,"GAPILE_B");
    }
    for (bool last:{false,true}) for (bool damaged:{false,true}) world.stackedEdge(last,damaged);
    std::puts("PASS four roof draws in both orders, pan, damage, replacement owner, stale mark and shroud");
    return covered && hidden && depth ? 0 : 1;
}
