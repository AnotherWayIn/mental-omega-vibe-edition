// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_hud.hpp"
#include <cstdlib>

// Menu text and sidebar tiles share the same upload lifetime. Keep a brief
// failure entry to avoid rerasterising a missing glyph on every draw. Only
// successful reads refresh the LRU stamp, so a persistent label can recover.
namespace mo_overlay {
inline bool reuse(SDL_Texture *texture, unsigned &stamp, unsigned now) {
    if (texture) {stamp=now; return true;}
    return now-stamp < 12;
}
inline SDL_Texture *upload(SDL_Renderer *renderer,MOBitmap bitmap,bool premultiplied) {
    if (!bitmap.pixels) return nullptr;
    auto *texture=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,
                                    bitmap.w,bitmap.h);
    if (texture && (!SDL_UpdateTexture(texture,nullptr,bitmap.pixels,bitmap.w*4) ||
                    (premultiplied && !SDL_SetTextureBlendMode(texture,SDL_BLENDMODE_BLEND_PREMULTIPLIED)) ||
                    !SDL_SetTextureScaleMode(texture,SDL_SCALEMODE_LINEAR))) {
        SDL_DestroyTexture(texture);
        texture=nullptr;
    }
    std::free(bitmap.pixels);
    return texture;
}
}
