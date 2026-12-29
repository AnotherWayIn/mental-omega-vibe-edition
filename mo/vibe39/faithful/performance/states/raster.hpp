// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#ifdef TEST_RASTER_CLOCK
#include "cadence.hpp"
#endif

namespace rasterChecks {
using Raster=mo_motion::FieldRaster;
using View=mo_motion::RasterClock::View;
constexpr View fast{true,true,false,0,2304,1440};
constexpr float field[4]={0,0,1230,868}, inset[4]={30,40,960,680};
constexpr SDL_FRect full{0,0,2304,1440}, play{0,0,1230,868};
constexpr SDL_FRect crop{10,20,1000,680}, destination{12.5f,32.5f,2000,1360};

bool matches(SDL_FRect a,SDL_FRect b) {
    return std::abs(a.x-b.x)<.001f && std::abs(a.y-b.y)<.001f &&
           std::abs(a.w-b.w)<.001f && std::abs(a.h-b.h)<.001f;
}
bool matches(SDL_Rect a,SDL_Rect b) {
    return a.x==b.x && a.y==b.y && a.w==b.w && a.h==b.h;
}
void prime(Raster &test) {
    test.cancel();
    for (int i=1;i<=13;++i) {
        test.begin(i,fast);
        assert(test.queued && !test.active);
        elapsedNS+=19'500'000;
        test.finish(true); test.finish(true);
        assert(!test.queued);
    }
    test.begin(14,fast);
    assert(test.active && test.queued);
}
void timing() {
    Raster test;
    prime(test);
    test.finish(false); assert(!test.queued && !test.active);
    prime(test);
    auto slow=fast; slow.speed=2; test.begin(14,slow);
    assert(!test.queued && !test.active);
    prime(test);
    auto cap=fast; cap.capture=true; test.begin(14,cap);
    assert(!test.queued && !test.active);
    prime(test);
    auto resized=fast; --resized.height; test.begin(14,resized);
    assert(test.queued && !test.active);
    prime(test);
    for (int i=14;i<314;++i) {
        test.begin(i,fast); assert(test.active);
        elapsedNS+=16'666'667; test.finish(true);
    }
    test.begin(314,fast); assert(!test.active);
    test.release();
}
bool draw(const SDL_FRect *src,const SDL_FRect *to) {
    return SDL_SetGPURenderState(renderer,metal.state) && SDL_RenderTexture(renderer,texture,src,to);
}
// This calls the real raster with a one-pass paint callback. The host always
// clears the custom state at the end of each region before starting the HUD.
bool submit(Raster &test,const SDL_FRect *src,const SDL_FRect *dst,
            const float *edge=field,SDL_Texture *image=texture) {
    calls.clear(); trace.clear();
    bool result=test.render(renderer,image,src,dst,edge,draw);
    assert(SDL_SetGPURenderState(renderer,nullptr));
    return result;
}
void expect(Raster &test,const SDL_FRect *src,SDL_FRect dst,const float *edge,
            SDL_FRect tactical,SDL_FRect screen,int w,int h,std::initializer_list<SDL_Rect> clips) {
    assert(submit(test,src,&dst,edge));
    assert(!target && !clipped && !queuedClip.w && !bound && test.announced);
    assert(test.surface && test.surface->w==w && test.surface->h==h);
    assert(w>=tactical.w && h>=tactical.h);
    assert(calls.size()==2+clips.size());
    auto &fieldPass=calls[0], &copy=calls[1];
    assert(fieldPass.name=='S' && fieldPass.output==test.surface && !fieldPass.clip.w &&
           matches(fieldPass.src,tactical) && matches(fieldPass.to,{0,0,float(w),float(h)}));
    assert(copy.name=='X' && copy.whole && !copy.output && !copy.clip.w && matches(copy.to,screen));
    size_t i=2;
    for (auto box:clips) {
        const auto &pass=calls[i++];
        assert(pass.name=='S' && !pass.output && matches(pass.clip,box));
        assert((src?matches(pass.src,*src):pass.whole) && matches(pass.to,dst));
    }
}
void geometry() {
    Raster test;
    assert(!submit(test,nullptr,&full) && calls.empty());
    prime(test);
    unsigned start=madeTargets;
    const SDL_FRect projected{0,0,1968,1388.8f};
    expect(test,nullptr,full,field,play,projected,1722,1215,
           {{0,1389,2304,51},{1968,0,336,1389}});
    const SDL_FRect withStatus{0,0,1230,900};
    expect(test,&withStatus,{0,0,1968,1440},field,play,projected,1722,1215,
           {{0,1389,1968,51}});
    expect(test,&play,projected,field,play,projected,1722,1215,{});
    const SDL_FRect zoom{193.25f,140.25f,768.75f,542.5f};
    expect(test,&zoom,projected,field,zoom,projected,1722,1215,{});
    assert(madeTargets==start+1);
    // Half-pixel boundaries, all four strips, and a different surface size.
    expect(test,&crop,destination,inset,{30,40,930,640},{52.5f,72.5f,1860,1280},1628,1120,
           {{12,32,2000,40},{12,1352,2000,40},{12,72,40,1280},{1912,72,100,1280}});
    const SDL_FRect nearNative{0,0,1380,974};
    expect(test,&play,nearNative,field,play,nearNative,1230,868,{});
    assert(madeTargets==start+3);
    test.release();
}
void ignore() {
    Raster test; prime(test);
    unsigned before=madeTargets;
    const SDL_FRect side{1230,0,210,900}, bar{0,868,1230,32}, small{0,0,1152,720},
                    invalid{0,0,0,868}, sub{0,0,620,480}, oversample{0,0,1000,800};
    assert(!submit(test,&side,&full) && !submit(test,&bar,&full));
    assert(!submit(test,&play,&small) && !submit(test,&sub,&oversample));
    assert(!submit(test,&invalid,&full) && !submit(test,nullptr,&invalid));
    assert(!submit(test,&play,nullptr) && !submit(test,nullptr,&full,field,nullptr));
    viewport=true; assert(!submit(test,nullptr,&full) && viewport); viewport=false;
    SDL_Rect existing{100,120,64,64};
    assert(SDL_SetRenderClipRect(renderer,&existing));
    assert(!submit(test,nullptr,&full) && clipped && matches(existing,queuedClip));
    assert(SDL_SetRenderClipRect(renderer,nullptr));
    SDL_Texture other{}; target=&other;
    assert(!submit(test,nullptr,&full) && target==&other); target=nullptr;
    assert(!test.failed && test.active && calls.empty() && madeTargets==before);
    test.release();
}
void faults() {
    for (int i=0;i<18;i++) {
        Raster test; prime(test);
        if (i==0) fail.create=1;
        if (i==1) fail.blend=1;
        if (i==2) fail.scale=1;
        if (i==3 || i==4) fail.switchTo=i-2;
        if (i==5) fail.clearState=1;
        if (i==6) fail.draw="X";
        if (i>=7 && i<=11) fail.clip=i-6; // top, bottom, left, right, reset
        if (i>=12 && i<=16) fail.bind=i-11; // field and four strip draws
        if (i==17) fail.draw="S";
        auto resetBefore=resets, clearBefore=unclips;
        assert(!submit(test,&crop,&destination,inset));
        assert(!test.queued && !test.active && test.failed && !bound && !target);
        assert(!clipped && !queuedClip.w && fail.draw.empty());
        if (i==4) assert(resets==resetBefore+2);
        if (i==11) assert(unclips==clearBefore+2);
        // A complete fallback can cover the original crop with no residual
        // scissor or offscreen target. No repeated allocations on failure.
        assert(draw(&crop,&destination) && !calls.back().output && !calls.back().clip.w);
        SDL_SetGPURenderState(renderer,nullptr);
        auto before=madeTargets;
        test.begin(15,fast); assert(!test.active && !test.queued);
        assert(!submit(test,nullptr,&full) && calls.empty() && madeTargets==before);
        test.release(); assert(!test.failed && !test.surface);
        fail={};
    }
}
#ifdef TEST_RASTER_WIRED
// With the experiment connected, exercise host -> Pipeline -> FieldRaster
// and back, including the pair, native HUD, and drawing failure fallback.
void integrated() {
    fieldRect[1]=0; fieldRect[3]=868;
    upload(1230,868,410,290);
    regions={{0,0,1230,900,0,0,1230,900},{1230,0,210,900,1230,0,210,900}};
    prime(metal.raster);
    paint(nullptr);
    assert(trace.find("FRX")==0 && trace.substr(trace.size()-3)=="CLO");
    assert(calls[0].output==metal.raster.surface && calls[1].output==metal.raster.surface);
    assert(matches(calls[0].src,play) && matches(calls[0].to,calls[1].to));
    assert(matches(calls[2].to,{0,0,1968,1388.8f}));
    bool bar=false,sidebar=false,voxel=false;
    for (size_t i=3;i<calls.size();++i) {
        auto &c=calls[i];
        assert(!c.output);
        if (c.clip.w) {
            assert(matches(c.clip,{0,1389,1968,51}));
            assert(matches(c.src,{0,0,1230,900}) && matches(c.to,{0,0,1968,1440}));
            bar=true;
        } else if (c.src.x==1230 && c.name!='V') {
            sidebar=matches(c.to,{1968,0,336,1440});
        } else if (c.name=='V' && c.src.x==0) {
            voxel=matches(c.to,{0,0,1968,1440}) && matches(c.src,{0,0,2460,1800});
        }
    }
    assert(bar && sidebar && voxel && alpha==171 && consoleW==1230 && consoleH==868);
    auto prior=regions;
    regions[0]={193.25,140.25,768.75,542.5,0,0,1230,868};
    regions.insert(regions.begin()+1,{0,868,1230,32,0,868,1230,32});
    scene.lights.worldX=97; scene.lights.worldY=142;
    paint(nullptr);
    assert(trace.find("FRXV")==0 && matches(calls[0].src,{193.25f,140.25f,768.75f,542.5f}));
    assert(matches(calls[2].to,{0,0,1968,1388.8f}));
    assert(matches(calls[3].src,{386.5f,280.5f,1537.5f,1085}));
    assert(matches(calls[4].src,{0,868,1230,32}) && !calls[4].output && !calls[4].clip.w);
    assert(metal.last.lighting.worldX==97 && metal.last.lighting.worldY==142);
    regions=prior;
    fail.draw="X"; paint(nullptr);
    assert(metal.raster.failed && calls.size()>3 && !calls[2].output && !calls[2].clip.w);
    assert(matches(calls[2].src,{0,0,1230,900}) && matches(calls[2].to,{0,0,1968,1440}));
    fieldRect[1]=12; fieldRect[3]=856; regions.clear();
    puts("PASS integrated raster, overlays and native redraw");
}
#endif
}
void testRaster() {
    setup();
    pictureBuffer.w=width; pictureBuffer.h=height;
    rasterChecks::timing();
    rasterChecks::geometry();
    rasterChecks::ignore();
    rasterChecks::faults();
#ifdef TEST_RASTER_CLOCK
    clockChecks::check();
#endif
#ifdef TEST_RASTER_WIRED
    rasterChecks::integrated();
#endif
    stop();
    puts("PASS gameplay target, zoom, split status line, clip boundaries and 18 fault cases");
}
