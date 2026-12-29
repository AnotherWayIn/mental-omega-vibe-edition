// SPDX-License-Identifier: GPL-3.0-or-later
#include "mock.hpp"
#include "mo_field_raster.hpp"
#include "binding.inc"
#include "metal.inc"
#include "region.inc"

#define MO_MAC_METAL 1
using mo_world::scene;
using Params=mo_metal::Pipeline::Params;
static_assert(offsetof(Params,pressure)==288 && offsetof(Params,tiles)==384);
mo_metal::Pipeline metal;
SDL_Renderer *renderer;
SDL_Texture pictureBuffer{},voxelBuffer{},*texture=&pictureBuffer,*hd_texture=&voxelBuffer;
constexpr int width=1440,height=900,hd_scale=2;
constexpr SDL_FRect picture{10,20,width,height};
constexpr float density=1.6f;
SDL_ScaleMode picture_scale_mode=SDL_SCALEMODE_PIXELART;
bool menu=false,dialog=false,movie=false,bands=false,hd_shown=true;
int fieldRect[]={0,12,1230,856};
int consoleW,consoleH,alpha;
std::vector<Region> regions;
struct Pass { char name; SDL_FRect src,to; SDL_Texture *output; SDL_Rect clip; bool whole; };
std::vector<Pass> calls;
std::string trace;
bool ra2port_menu_shown() { return menu; }
bool ra2_enh_dialog_screen() { return dialog; }
bool ra2_enh_tactical_rect(int *p) { std::copy_n(fieldRect,4,p); return true; }
namespace ra2port { bool movie_playing() { return movie; } }
bool dialog_box_shown(int *,int *) { return dialog; }
void ui(char key) { assert(!bound && !target && !clipped && !queuedClip.w); trace+=key; }
bool fill_menu_bands(float) { if (bands) ui('B'); return bands; }
void draw_console(float,int w,int h) { ui('C'); consoleW=w; consoleH=h; }
void draw_labels(float) { ui('L'); }
void draw_overlay(float) { ui('O'); }
bool SDL_SetRenderDrawColor(SDL_Renderer *,Uint8,Uint8,Uint8,Uint8) { return true; }
bool SDL_RenderClear(SDL_Renderer *) { assert(!bound); return true; }
bool SDL_SetTextureAlphaMod(SDL_Texture *t,Uint8 opacity) {
    assert(t==hd_texture); alpha=opacity; return true;
}
bool SDL_RenderTexture(SDL_Renderer *r,SDL_Texture *t,const SDL_FRect *src,const SDL_FRect *to) {
    assert(r==renderer && to);
    const char key=bound==nullptr ? (t==texture?'P':t==hd_texture?'V':'X') :
                   bound==metal.state ? 'S' : bound==metal.atlas.fieldState ? 'F' : 'R';
    if (key=='X') assert(!target && !bound && !src && !clipped && t->format==SDL_PIXELFORMAT_BGRA32);
    if (key=='V') assert(!target && !bound && !clipped && !queuedClip.w);
    if (bound) {
        assert(t==texture && bound->fragment && bound->writes);
        assert(bound->fragment->lower==(key=='F'));
        Params expect=metal.last;
        assert(expect.pressure[0]==0.f);
        if (key=='R') {
            assert(bound==metal.atlas.roofState);
            expect.pressure[0]=-1.f;
        }
        assert(!memcmp(&expect,bound->bytes.data(),sizeof(expect)));
        for (int i=0;i<11;++i) {
            auto actual=bound->inputs[i], main=metal.state->inputs[i];
            assert(actual.texture==main.texture && actual.sampler==main.sampler);
        }
    }
    if (!fail.draw.empty() && fail.draw[0]==key) {
        fail.draw.erase(0,1);
        return false;
    }
    calls.push_back({key,src?*src:SDL_FRect{},*to,target,queuedClip,!src});
    trace+=key; return true;
}
void paint(const char *expected,bool hd=true) {
    bool shown=hd_shown;
    alpha=consoleW=consoleH=-1; trace.clear(); calls.clear();
#include "draw.inc"
    draw_picture(hd);
    if (expected && trace!=expected) {
        fprintf(stderr,"expected %s, got %s\n",expected,trace.c_str()); abort();
    }
    assert(!bound && !target && !clipped && !queuedClip.w && hd_shown==shown && fail.draw.empty());
    if (!expected) return;
    for (size_t i=1;i<calls.size();++i) {
        const auto &cur=calls[i],&last=calls[i-1];
        if (last.name!='V' && cur.name!='F') {
            auto src=last.src;
            if (cur.name=='V') {
                src.x*=hd_scale; src.y*=hd_scale; src.w*=hd_scale; src.h*=hd_scale;
            }
            assert(!memcmp(&cur.src,&src,sizeof(src)) && !memcmp(&cur.to,&last.to,sizeof(cur.to)));
        }
    }
}
void start(const char *mode="modern") {
    setenv("MO_GRAPHICS",mode,1);
    renderer=metal.create(&window);
    assert(renderer==&display);
    assert(metal.state && metal.atlas.generation==1 && !metal.initialized);
    metal.deck={31,233,64,48,{32,33,40}};
    scene.tick=91; scene.lights.count=2;
    scene.lights.lights[0]={64,64,12,.7};
    scene.lights.lights[1]={96,96,10,.4};
    scene.lights.sources[1]={28,64,23,2};
}
void clean() {
    assert(!bound && !target && !clipped && !queuedClip.w && programs.empty() && samplers.empty());
    for (const auto &p:pool) assert(!p.fragment);
    for (const auto &t:heap) assert(!t.surface.refcount);
    assert(!scene.equipmentReady && !scene.turnsReady && !scene.enabled && !metal.state);
}
void stop() {
    metal.release(); SDL_DestroyRenderer(renderer); renderer=nullptr;
    clean(); scene={}; fail={};
}
void upload(int w=1230,int h=856,int fw=410,int fh=286,bool next=true) {
    if (next) ++scene.artRevision;
    scene.width=w; scene.height=h;
    scene.art.live=scene.art.active;
    scene.art.frame.resize(size_t(w)*(h+32));
    scene.weather.w=fw; scene.weather.h=fh;
    scene.weather.fog.resize(size_t(fw)*fh);
    scene.lights.enabled=1; metal.uploadArt();
}
void checkMap(int w,int h,int fw,int fh) {
    const auto &slots=metal.state->inputs;
    auto matches=[&](int i,int width,int height) {
        const auto &t=slots[i].texture->surface;
        assert(t.w==width && t.h==height);
    };
    matches(4,w,h+32); matches(7,fw,fh);
    matches(8,2560,2048); matches(9,1536,2560); matches(10,2048,2304);
    std::set<SDL_GPUTexture *> distinct;
    for (auto slot:slots) assert(distinct.insert(slot.texture).second);
}
void setup() {
    start(); upload(); paint("FRVCLO");
    assert(alpha==171 && metal.split && metal.boundGeneration==3);
    assert(scene.equipmentReady && scene.turnsReady);
    checkMap(1230,856,410,286);
    const auto &p=metal.last;
    assert(p.rect[0]==0 && p.rect[1]==12 && p.rect[2]==1230 && p.rect[3]==868);
    assert(p.pressure[1]==91 && p.pressure[2]==1 && p.pressure[3]==1.f/64);
    assert(p.lighting.enabled==3 && p.lighting.count==2);
    assert(p.tiles[0]==1 && p.tiles[1]==1 && p.tiles[32]==1 && p.tiles[33]==3 && p.tiles[34]==0);
    assert(p.cards.flags[1]==33 && p.cards.y==233 && p.lighting.sources[1].age==23);
}
void resize() {
    setup();
    int writes=uniforms,frames=frameUploads;
    auto *a=metal.state,*b=metal.atlas.fieldState,*c=metal.atlas.roofState;
    auto *map=a->inputs[4].texture,*fog=a->inputs[7].texture;
    int weatherBefore=fog->uploads,mapBefore=map->uploads;
    upload(1230,856,410,286,false); paint("FRVCLO");
    assert(uniforms==writes && frameUploads==frames && a==metal.state);
    assert(fog->uploads==weatherBefore+1 && map->uploads==mapBefore);
    scene.surface=&scene;
    upload(1230,856,410,286,false); paint("FRVCLO");
    assert(frameUploads==frames+1 && metal.uploadedRevision==0 && map->uploads==mapBefore+1);
    scene.surface=nullptr;
    upload(); paint("FRVCLO"); assert(uniforms==writes);
    // Replace both textures in one draw while field, lights, tick and deck
    // stay fixed. Allocator must produce A -> B -> A for all three states.
    upload(1254,880,418,294);
    assert(metal.atlas.generation==5 && metal.boundGeneration==3);
    assert(metal.state==a && metal.atlas.fieldState==b && metal.atlas.roofState==c);
    assert(!a->writes && !b->writes && !c->writes);
    paint("FRVCLO"); checkMap(1254,880,418,294);
    assert(metal.boundGeneration==5 && uniforms==writes+3);
    upload(1254,880,420,298,false); paint("FRVCLO");
    assert(metal.atlas.generation==6 && uniforms==writes+6);
    checkMap(1254,880,420,298);
    upload(1260,888,420,298); paint("FRVCLO");
    assert(metal.atlas.generation==7 && uniforms==writes+9);
    checkMap(1260,888,420,298);
    ++metal.deck.flags[1]; paint("FRVCLO");
    assert(uniforms==writes+12 && metal.last.cards.flags[1]==34);
    ++scene.tick; paint("FRVCLO"); assert(uniforms==writes+15 && metal.last.pressure[1]==92);
    // A spatial resize changes the bin size while the light positions stay fixed.
    const int large[]={2,12,2070,1170};
    assert(metal.update(large) && metal.split);
    assert(metal.last.pressure[3]==1.f/128 && metal.last.tiles[0]==3 && !metal.last.tiles[1]);
    paint("FRVCLO"); assert(metal.last.pressure[3]==1.f/64);
    stop();
}
void host() {
    setup();
    regions={{100,32,1130,836,0,0,1230,900},{1230,0,210,900,1230,0,210,900}};
    paint("FRVFVCLO");
    assert(calls[0].to.w==1968 && calls[0].to.h==1440 && calls[3].to.x==1968);
    assert(consoleW==1230 && consoleH==856);
    regions[1].sx=1229; paint("FRVFRVCLO");
    regions[1].sx=1230;
    menu=true; paint("SVSVCLO"); assert(!metal.split && !consoleW && !consoleH);
    menu=false; dialog=true; bands=true; paint("BCLO");
    assert(!metal.split && !consoleW && !consoleH);
    bands=false; paint("SVSVCLO"); dialog=false;
    regions.clear();
    fieldRect[0]=-1; paint("SVCLO"); assert(!consoleW && !consoleH);
    fieldRect[0]=0; fieldRect[2]=1441; paint("SVCLO"); assert(!consoleW && !consoleH);
    fieldRect[2]=0; paint("SVCLO"); assert(!metal.split);
    fieldRect[2]=1230;
    for (float mode:{0.f,1.f,2.f}) {
        scene.lights.enabled=mode; paint("SVCLO"); assert(!metal.split && alpha==255);
    }
    scene.lights.enabled=3.f;
    movie=true; paint("PVCLO"); assert(alpha==255);
    movie=false;
    // The sprite set is a graphics preference. Neither sampler may turn off
    // the Modern terrain, roofs, overlays or the blended vehicle layer.
    for (auto filter:{SDL_SCALEMODE_LINEAR,SDL_SCALEMODE_NEAREST}) {
        picture_scale_mode=filter;
        paint("FRVCLO"); assert(metal.split && alpha==171);
        paint("PLO",false); assert(hd_shown && alpha==255);
        movie=true; paint("PVCLO"); assert(alpha==255); movie=false;
        menu=true; paint("PVCLO"); assert(!consoleW && !consoleH); menu=false;
        dialog=true; paint("PVCLO"); assert(!consoleW && !consoleH); dialog=false;
        fieldRect[2]=0; paint("PVCLO"); assert(alpha==255); fieldRect[2]=1230;
        paint("FRVCLO"); assert(alpha==171 && consoleW==1230 && consoleH==856);
    }
    picture_scale_mode=SDL_SCALEMODE_PIXELART;
    paint("PLO",false); assert(hd_shown && alpha==255);
    paint("FRVCLO"); assert(consoleW==1230 && consoleH==856 && alpha==171);
    hd_shown=false; paint("FRCLO"); hd_shown=true;
    stop();
}
void fallback() {
    setenv("MO_GRAPHICS","modern",1);
    setenv("SDL_RENDER_DRIVER","dummy",1);
    assert(!metal.create(&window)); clean(); unsetenv("SDL_RENDER_DRIVER");
    fail.shader=1; assert(!metal.create(&window)); clean();
    fail.state=1; assert(!metal.create(&window)); clean();
    fail.create=1; assert(!metal.create(&window)); clean();
    fail.shader=2; start(); upload(); paint("SVCLO");
    assert(!metal.fieldShader && !metal.split && metal.last.lighting.enabled==3);
    stop();
    fail.artwork=true; start(); upload(); paint("SVCLO");
    assert(!metal.atlas.ready && !scene.art.active && !metal.atlas.fieldState);
    stop();
    start("performance"); paint("SVCLO");
    assert(!metal.fieldShader && !scene.enabled && metal.last.pressure[2]==0);
    picture_scale_mode=SDL_SCALEMODE_LINEAR; paint("PVCLO"); assert(alpha==255);
    picture_scale_mode=SDL_SCALEMODE_NEAREST; paint("PVCLO"); assert(alpha==255);
    picture_scale_mode=SDL_SCALEMODE_PIXELART;
    stop();

    for (int slot:{1,2}) {
        setup();
        // In-place weather or map write failure cannot expose stale data.
        fail.update=slot; upload(); paint("SVCLO");
        assert(metal.failed && metal.atlas.generation==3 && metal.last.lighting.enabled==1);
        int before=frameUploads; upload(1230,856,410,286,false); paint("FRVCLO");
        assert(!metal.failed && frameUploads==before+1); stop();
    }
    for (int i=0;i<7;i++) {
        setup();
        auto *main=metal.state,*lower=metal.atlas.fieldState,*upper=metal.atlas.roofState;
        // First replacement is weather, second is map.
        if (i==0) fail.frames=true;
        if (i==1 || i==2) fail.create=i;
        if (i==3 || i==4) fail.update=i-2;
        if (i==5 || i==6) fail.state=i==5?1:4;
        upload(1360,900,454,300); paint("SVCLO");
        assert(metal.failed && !metal.split && metal.last.lighting.enabled==1 && alpha==255);
        if (i==2 || i==4 || i==6) {
            checkMap(1230,856,454,300);
            assert(metal.atlas.generation==4);
        } else {
            checkMap(1230,856,410,286);
            assert(metal.atlas.generation==3 && main==metal.state && lower==metal.atlas.fieldState && upper==metal.atlas.roofState);
        }
        fail={}; upload(1360,900,454,300,false); paint("FRVCLO");
        assert(!metal.failed && metal.split); checkMap(1360,900,454,300);
        stop();
    }
    for (int phase:{2,3}) {
        setup();
        fail.state=phase; upload(1260,880); paint("SVCLO");
        assert(!metal.split && !metal.failed && !metal.atlas.fieldState && !metal.atlas.roofState);
        assert(metal.last.lighting.enabled==3 && alpha==171);
        upload(); paint("FRVCLO"); stop();
    }
    for (int push:{1,2,3}) {
        setup(); ++scene.tick; fail.push=push; paint(push==1?"PVCLO":"SVCLO");
        assert(!metal.split && metal.initialized==(push!=1));
        if (push!=1) paint("SVCLO");
        ++scene.tick; paint("FRVCLO"); stop();
    }
    for (int bind:{1,2}) {
        setup(); fail.bind=bind; paint(bind==1?"SVCLO":"FSVCLO");
        assert(!metal.split); ++scene.tick; paint("FRVCLO"); stop();
    }
    for (auto pattern:{"F","R","FS","RS"}) {
        setup(); fail.draw=pattern;
        paint(pattern[0]=='F'?(pattern[1]?"PVCLO":"SVCLO"):(pattern[1]?"FPVCLO":"FSVCLO"));
        assert(!metal.split); ++scene.tick; paint("FRVCLO"); stop();
    }
}
#include "raster.hpp"
int main() {
    unsetenv("MO_ART_PATH"); unsetenv("SDL_RENDER_DRIVER");
    resize(); host(); fallback(); testRaster();
    printf("PASS dual-pass state / resize ABA / weather / HUD / failure and release (%d uniform uploads)\n",uniforms);
}
