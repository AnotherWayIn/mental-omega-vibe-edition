// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>
struct MOText {
    uint16_t label[256], timer[24];
    unsigned color;
    bool flash;
};
// Read by AppKit on the main thread. It returns a premultiplied RGBA bitmap.
struct MOBitmap {
    unsigned char *pixels;
    int w, h;
};
MOBitmap mo_typeset(const MOText *rows, int count, bool clocks, int width, int height, float density);
MOBitmap mo_badge_pixels();

// The low bits come directly from the production strip. A held order can
// also have the stock darken flag, but the player can still resume it.
namespace mo_card {
enum : int { locked=1, hover=2, producing=4, ready=8, held=16, occupied=32 };
inline int accent(int state) {
    if (state&held) return 0xffad56;
    if (state&locked) return 0x626b79;
    if (state&ready) return 0xffd05c;
    if (state&producing) return 0xffab87;
    return (state&hover)?0xc2f6ff:0x7ee4ff;
}
}
MOBitmap mo_panel_tile(int kind, int w, int h, int state, const uint16_t *caption);
