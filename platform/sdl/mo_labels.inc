// SPDX-License-Identifier: GPL-3.0-or-later
// The engine uses two-byte text. Never pass the host's four-byte wchar_t
// across the boundary. Capture only in-game message lists and visible timers.
#include "mo_hud.hpp"
namespace {
struct MOBlock {
    MOText rows[32]{};
    int count=0, previous=0, width=0, height=0;
    float scale=0;
    bool dirty=false;
    SDL_Texture *bitmap=nullptr;
    void release() {
        if (bitmap) SDL_DestroyTexture(bitmap);
        bitmap=nullptr;
    }
    bool add(const void *label,int n,const void *timer,unsigned color,bool blink) {
        if (count>=32 || !label || n<0 || n>255) return false;
        MOText item{};
        auto *p=static_cast<const uint16_t *>(label);
        for (int i=0;i<n && p[i];i++) item.label[i]=p[i];
        if (timer) {
            auto *t=static_cast<const uint16_t *>(timer);
            for (int i=0;i<23 && t[i];i++) item.timer[i]=t[i];
        }
        item.color=color;
        item.flash=blink;
        if (memcmp(&rows[count],&item,sizeof(item))) {
            rows[count]=item;
            dirty=true;
        }
        ++count;
        return true;
    }
    bool draw(bool times, SDL_FRect area, float density) {
        if (!count) return true;
        int width=(int)SDL_min(640.f,area.w/density-26);
        int height=(int)(area.h/density*.52f);
        if (width<100 || height<32) return false;
        if (!bitmap || dirty || previous!=count || this->width!=width || this->height!=height || density!=scale) {
            MOBitmap pixels=mo_typeset(rows,count,times,width,height,density);
            if (!pixels.pixels) return false;
            if (bitmap && (bitmap->w!=pixels.w || bitmap->h!=pixels.h)) release();
            if (!bitmap)
                bitmap=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STREAMING,pixels.w,pixels.h);
            bool ok=bitmap && SDL_SetTextureBlendMode(bitmap,SDL_BLENDMODE_BLEND_PREMULTIPLIED)
                && SDL_UpdateTexture(bitmap,nullptr,pixels.pixels,pixels.w*4);
            free(pixels.pixels);
            if (!ok) return false;
            scale=density;
            this->width=width;
            this->height=height;
            previous=count;
            dirty=false;
            if (getenv("MO_HUD_STATS"))
                fprintf(stderr,"mo-hud: %s %d rows %dx%d at %.2fx\n",times?"timer":"messages",count,bitmap->w,bitmap->h,density);
        }
        float pad=roundf(11*density);
        SDL_FRect box={roundf(times ? area.x+area.w-bitmap->w-pad : area.x+pad),
                       roundf(times ? area.y+area.h-bitmap->h-pad : area.y+pad),
                       float(bitmap->w),float(bitmap->h)};
        float x=0,y=0;
        SDL_GetMouseState(&x,&y);
        SDL_FPoint pos={x*density,y*density};
        // Keep the engine's software cursor visible beneath the overlay.
        Uint8 opacity=SDL_PointInRectFloat(&pos,&box)?105:255;
        SDL_SetTextureAlphaMod(bitmap,opacity);
        SDL_SetTextureColorMod(bitmap,opacity,opacity,opacity);
        return SDL_RenderTexture(renderer,bitmap,nullptr,&box);
    }
};
MOBlock subtitles,clocks;
bool taking_labels=false;
Uint64 label_retry_after=0;

// Measure in window points before suppressing the engine text. If a resize
// leaves no room, the game draws the originals until the next usable frame.
bool hud_active(SDL_FRect *result=nullptr) {
    if (!SDL_IsMainThread() || !metal.state || SDL_GetTicks()<label_retry_after || !ra2_enh_game_in_play() ||
        ra2port_menu_shown() || ra2port::movie_playing() || ra2_enh_dialog_screen()) return false;
    int bounds[4];
    if (!ra2_enh_tactical_rect(bounds)) return false;
    SDL_FRect area;
    if (zoom_on && !regions.empty()) {
        const Region &view=regions.front();
        area={float(view.dx),float(view.dy),float(view.dw),float(view.dh)};
    } else {
        area={float(picture.x+bounds[0]*split_scale),float(picture.y+bounds[1]*split_scale),
              float(bounds[2]*split_scale),float(bounds[3]*split_scale)};
    }
    if (area.w<127 || area.h<63) return false;
    if (result) *result=area;
    return true;
}
void draw_labels(float density) {
    SDL_FRect area;
    if (!hud_active(&area)) {
        if (!ra2_enh_game_in_play()) subtitles.count=clocks.count=0;
        return;
    }
    area={area.x*density,area.y*density,area.w*density,area.h*density};
    if (!subtitles.draw(false,area,density) || !clocks.draw(true,area,density)) {
        // A drawable can briefly disappear when moving between displays.
        // Throttle true allocation errors, then try again during play.
        label_retry_after=SDL_GetTicks()+2000;
        fprintf(stderr,"mo-hud: restoring engine text after overlay failure %s\n",SDL_GetError());
    }
}
}
extern "C" void mo_hud_messages(int phase) {
    if (!SDL_IsMainThread()) return;
    if (phase>=0) subtitles.count=0;
    taking_labels=phase>0 && hud_active();
}
extern "C" bool mo_hud_label(const void *text,int chars,unsigned color) {
    return SDL_IsMainThread() && taking_labels && subtitles.add(text,chars,nullptr,color,false);
}
void MO_ResetClocks() { if (SDL_IsMainThread()) clocks.count=0; }
extern "C" bool mo_hud_clock(const void *text,const void *time,unsigned color,bool flash) {
    return hud_active() && clocks.add(text?text:u"",255,time,color,flash);
}
