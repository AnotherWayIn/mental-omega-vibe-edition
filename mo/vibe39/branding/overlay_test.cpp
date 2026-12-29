// SPDX-License-Identifier: GPL-3.0-or-later
// Render the production menu and sidebar into an in-memory SDL surface.
// No window, player data, fonts, art installation or GPU is required.
#include <SDL3/SDL.h>
#include "mo_hud.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>

static SDL_Renderer *renderer;
static SDL_Texture *texture;
static int pointer_x=0,pointer_y=0,pic_w=1398,pic_h=900;
struct Region {float sx,sy,sw,sh;};
static std::vector<Region> regions;
static void game_to_window(float x,float y,float *u,float *v) { *u=x;*v=y; }
static bool ra2port_menu_shown() {return false;}
static bool ra2port_top_dialog_rect(int *) {return false;}
static int ra2port_last_frame() {return 0;}
static bool ra2_enh_game_in_play() {return true;}
static bool ra2_enh_loading_shown() {return false;}
namespace ra2port { bool movie_playing() {return false;} }
namespace mo_world { struct {bool enabled=true;} scene; }
static struct {struct {int x,y,dx,dy,flags[60];} deck;} metal;
static int uploads=0;
static bool failUpload=false;
static bool upload(SDL_Texture *t,const SDL_Rect *r,const void *p,int stride) {
    ++uploads;
    return !failUpload && SDL_UpdateTexture(t,r,p,stride);
}
#define SDL_UpdateTexture upload
#include "mo_console.inc"
#undef SDL_UpdateTexture

TRect<int> *DAT_00B0FC60=nullptr,*DAT_00B0FC64=nullptr;
extern "C" int mo_preview_snapshot(unsigned short *,int,int *,int) {return 0;}
extern "C" int mo_tech_era() {return 0;}
extern "C" int mo_mission_info(int *) {return 0;}
extern "C" int mo_era_minimum() {return 2;}
extern "C" int mo_era_mode() {return 0;}
extern "C" int mo_map_query(uint16_t *,int,int,int *) {return 0;}
extern "C" int mo_faces(MOFace *,int) {return 0;}
extern "C" void mo_set_face(void *,const void *,int) {}
extern "C" int mo_controls(MOControl *,int) {return 0;}
extern "C" int mo_control_item(int,int,uint16_t *,int,int *) {return 0;}
extern "C" void mo_lobby_status(MOLobby *) {}
extern "C" const char *ra2_enh_help(int) {return "";}
static MOBitmap bitmap() {
    auto *pixels=static_cast<unsigned char *>(std::malloc(4*4*4));
    assert(pixels);
    std::memset(pixels,32,64);
    for (int i=3;i<64;i+=4) pixels[i]=255;
    return {pixels,4,4};
}
MOBitmap mo_interface_art(const uint16_t *,int,int,int,int) {return bitmap();}
MOBitmap mo_panel_tile(int,int,int,int,const uint16_t *) {return bitmap();}

static void recoverText() {
    int first=uploads;
    const uint16_t text[]={'A',0};
    failUpload=true;
    hdMenu.tick=console.serial=1;
    assert(!hdMenu.fetch(u"Label",MO_MEDIUM));
    assert(!console.tile(1,60,12,0,text));
    failUpload=false;
    for (int frame=2;frame<13;++frame) {
        hdMenu.tick=console.serial=frame;
        assert(!hdMenu.fetch(u"Label",MO_MEDIUM));
        assert(!console.tile(1,60,12,0,text));
    }
    assert(uploads==first+2);
    for (int frame=13;frame<=52;++frame) {
        hdMenu.tick=console.serial=frame;
        assert(hdMenu.fetch(u"Label",MO_MEDIUM));
        assert(console.tile(1,60,12,0,text));
    }
    assert(uploads==first+4);
}

static void pointer(float density,int left,int right,int rows) {
    constexpr int side=1230,top=228;
    MO_Cards(0,rows,0);
    for (int j=0;j<rows*2;j++)
        MO_Card(j,j%2?right:left,top+(j/2)*50,u"Label",0);
    console.checkedSeal=console.bank.attempted=true;
    auto check=[&](int x,int y,bool painted) {
        pointer_x=x; pointer_y=y;
        SDL_SetRenderDrawColor(renderer,8,23,37,255);
        assert(SDL_RenderClear(renderer));
        draw_console(density,side,880);
        assert(console.cursor==painted);
        SDL_Rect pick{int((x+1)*density),int((y+4)*density),1,1};
        auto *patch=SDL_RenderReadPixels(renderer,&pick);
        Uint8 r=0,g=0,b=0,a=0;
        assert(patch && SDL_ReadSurfacePixel(patch,0,0,&r,&g,&b,&a));
        SDL_DestroySurface(patch);
        assert((r>200 && g>200 && b>200)==painted);
    };
    check(side+150,top+16,true); // exposed right gutter
    check(side+18,top+16,true);
    check(side+left+60,top+16,true);
    check(side+left+8,top+48,true); // row spacing
    check(side+left+8,top+40,true); // caption
    check(side+left+8,top+8,false); // original cameo
    check(side+60,top-10,true); // tab strip
    check(side+3,80,true); // bezel
    check(side+75,80,false); // live radar
    check(side-80,top+16,false); // tactical map
}
int main() {
    setenv("MO_GRAPHICS","modern",1);
    for (int density:{1,2}) {
        auto *surface=SDL_CreateSurface(pic_w*density,pic_h*density,SDL_PIXELFORMAT_RGBA32);
        renderer=SDL_CreateSoftwareRenderer(surface);
        assert(renderer);
        recoverText();
        pointer(density,22,85,9);
        pointer(density,20,84,12);
        console.release();
        SDL_DestroyRenderer(renderer);
        SDL_DestroySurface(surface);
    }
    puts("PASS menu and card upload recovery, pointer pixels on trim, original map, cameo and radar at 1x and 2x");
}
