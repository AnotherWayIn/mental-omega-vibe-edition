// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <SDL3/SDL.h>
#include <algorithm>
#include <cstdio>
#include <string>

namespace mo_atlas {

// All filtered artwork uses premultiplied color. The raw metadata row is
// written separately so the alpha channel can carry coordinate bits.
inline SDL_Surface *readArtwork(const char *path) {
    SDL_Surface *image = SDL_LoadPNG(path);
    if (image && image->format != SDL_PIXELFORMAT_RGBA32) {
        auto *rgba = SDL_ConvertSurface(image, SDL_PIXELFORMAT_RGBA32);
        SDL_DestroySurface(image);
        image = rgba;
    }
    if (image && !SDL_PremultiplySurfaceAlpha(image, false)) {
        SDL_DestroySurface(image);
        return nullptr;
    }
    return image;
}

namespace bank {
constexpr int portraitW = 887, portraitH = 1774, squareW = 1278, squareH = 1246;
constexpr int width = 5 * portraitW, height = 1 + 2 * portraitH + squareH;
constexpr int cells = 10 * 32 + 3 * 16;
constexpr const char *files[] = {
    "roles0.png", "roles1.png", "roles2.png", "roles3.png", "roles4.png", "roles5.png",
    "roles6-cut.png", "stride.png", "stances.png", "effects.png",
    "trees.png", "grove.png", "walls-cut.png"
};

// Find a transparent gutter near each nominal division. The painted grid
// drifts differently in each row, particularly where a tail crosses the
// nominal column edge. A single set of column boundaries cuts off limbs.
inline int gutter(const int *ink, int expected, int radius) {
    int best = expected;
    for (int d = 1; d <= radius && ink[best]; ++d) {
        if (ink[expected-d] < ink[best]) best = expected-d;
        if (ink[expected+d] < ink[best]) best = expected+d;
    }
    if (ink[best]) return best;
    int left = best, right = best;
    while (left > expected-radius && !ink[left-1]) --left;
    while (right < expected+radius && !ink[right+1]) ++right;
    return (left + right + 1) / 2;
}

inline Uint32 pair(int x, int y) {
    return SDL_Swap32LE(Uint32(x) | (Uint32(y) << 16));
}

// Each cell has two RGBA32 texels on row zero: low x/y then inclusive
// high x/y. Filtering must clamp taps to the corresponding texel centers.
inline bool measure(int page, const SDL_Surface *image, SDL_Rect &area, Uint32 *metadata) {
    const bool portrait = page < 10;
    const int w = image->w, h = image->h, rows = portrait ? 8 : 4;
    if (portrait ? (w != portraitW || h != portraitH)
                 : (w < 1200 || h < 1200 || w > squareW || h > squareH))
        return SDL_SetError("Wrong sheet size %s (%dx%d)", files[page], w, h);
    area = portrait ? SDL_Rect{(page % 5)*portraitW, 1 + (page / 5)*portraitH, w, h}
                    : SDL_Rect{(page - 10)*squareW, 1 + 2*portraitH, w, h};
    const int base = portrait ? page*32 : 320 + (page-10)*16;
    const auto alpha = [image](int y) {
        return static_cast<const Uint8 *>(image->pixels) + size_t(y)*image->pitch + 3;
    };
    // Ignore very faint transparency noise for crop detection only.
    constexpr Uint8 cutoff = 64;
    int horizontal[portraitH]{};
    if (page != 9) for (int y=0; y<h; ++y) {
        auto *a = alpha(y);
        for (int x=0; x<w; ++x) horizontal[y] += a[4*x] >= cutoff;
    }
    int top = 0;
    for (int r=0; r<rows; ++r) {
        int bottom = r+1 == rows ? h : gutter(horizontal, (r+1)*h/rows, h/rows/3);
        int vertical[squareW]{};
        if (page != 9) for (int y=top; y<bottom; ++y) {
            auto *a = alpha(y);
            for (int x=0; x<w; ++x) vertical[x] += a[4*x] >= cutoff;
        }
        int left = 0;
        for (int c=0; c<4; ++c) {
            int right = c == 3 ? w : gutter(vertical, (c+1)*w/4, w/12);
            // The two middle lions overlap in horizontal projection. The
            // tail tip belongs to the side view, not the rear three-quarter.
            if (page == 6 && r == 6 && c == 1) right = 393;
            int x0 = right, y0 = bottom, x1 = left-1, y1 = top-1;
            if (page == 9) {
                // Keep every effect frame centered at a constant scale,
                // including sparse ignition sparks and fading smoke.
                x0 = (c*w+2)/4 + 2; y0 = (r*h+4)/8 + 2;
                x1 = x0 + 217; y1 = y0 + 217;
            } else {
                for (int y=top; y<bottom; ++y) {
                    auto *a = alpha(y);
                    int x = left;
                    while (x < right && a[4*x] < cutoff) ++x;
                    if (x == right) continue;
                    x0 = std::min(x0, x);
                    int end = right-1;
                    while (end > x && a[4*end] < cutoff) --end;
                    x1 = std::max(x1, end);
                    y0 = std::min(y0, y);
                    y1 = y;
                }
            }
            int id = base + r*4 + c;
            if (x1 <= x0 || y1 <= y0) return SDL_SetError("Empty sprite %d in %s", id, files[page]);
            metadata[id*2] = pair(area.x+x0, area.y+y0);
            metadata[id*2+1] = pair(area.x+x1, area.y+y1);
            left = right;
        }
        top = bottom;
    }
    return true;
}

inline SDL_Texture *load(SDL_Renderer *renderer, const std::string &root) {
    auto *texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, width, height);
    if (!texture) return nullptr;
    Uint32 metadata[cells*2]{};
    // Upload each page as it is decoded, avoiding a second full-size CPU
    // atlas. Neither the scan nor these transfers run during gameplay.
    for (int page=0; page<13; ++page) {
        SDL_Surface *image = readArtwork((root + "/" + files[page]).c_str());
        SDL_Rect area;
        bool ok = image && measure(page, image, area, metadata) &&
                  SDL_UpdateTexture(texture, &area, image->pixels, image->pitch);
        if (image) SDL_DestroySurface(image);
        if (!ok) {
            SDL_DestroyTexture(texture);
            return nullptr;
        }
    }
    SDL_Rect header{0, 0, cells*2, 1};
    if (!SDL_UpdateTexture(texture, &header, metadata, sizeof(metadata))) {
        SDL_DestroyTexture(texture);
        return nullptr;
    }
    std::fprintf(stderr, "mo-atlas: %d additional cells in %dx%d\n", cells, width, height);
    return texture;
}
} // namespace bank
} // namespace mo_atlas
