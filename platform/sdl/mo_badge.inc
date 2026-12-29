// SPDX-License-Identifier: GPL-3.0-or-later
// Keep the entire edition badge in the unused band to the left of a menu.
// No pixels or controls inside the original game panel are covered.
extern "C" int ra2port_top_dialog_control_center(int,int *,int *);
namespace {
SDL_Texture *edition_badge=nullptr;
void draw_edition_badge(const SDL_FRect &panel,float density) {
    if (density<=0 || panel.x<89*density || panel.h<160*density || !menu_like()) return;
    // The main and single-player menus already carry the large edition mark.
    int x,y;
    if (ra2port_top_dialog_control_center(1818,&x,&y)) return;
    if (!edition_badge) {
        MOBitmap data=mo_badge_pixels();
        if (!data.pixels) return;
        auto *t=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,data.w,data.h);
        bool ok=t && SDL_SetTextureBlendMode(t,SDL_BLENDMODE_BLEND_PREMULTIPLIED) &&
            SDL_UpdateTexture(t,nullptr,data.pixels,data.w*4);
        free(data.pixels);
        if (!ok) {if (t) SDL_DestroyTexture(t);return;}
        edition_badge=t;
        if (getenv("MO_HUD_STATS")) fprintf(stderr,"mo-menu: edition badge %dx%d\n",t->w,t->h);
    }
    float w=floorf(SDL_min(130*density,panel.x-12*density));
    float h=roundf(w*edition_badge->h/edition_badge->w);
    SDL_FRect to={roundf((panel.x-w)*.5f),roundf(panel.y+panel.h-h-12*density),w,h};
    if (to.y>=0) SDL_RenderTexture(renderer,edition_badge,nullptr,&to);
}
}
