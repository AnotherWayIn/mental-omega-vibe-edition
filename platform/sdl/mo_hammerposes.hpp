// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

namespace mo_art {
// Combined pose numbers 0..1 are the idle B clip, 2..25 are the A stroke.
// The registered actor is always -21 pixels horizontally from its pivot.
inline bool hammerSize(unsigned n,int w,int h) {
    static constexpr int heights[]={81,81,40,76,44,46,47,49,51,53,54,56,58,
                                    60,62,63,65,67,68,70,72,74,76,77,79,81};
    return n<26u && w==44 && h==heights[n];
}
// NGHAMM_BD, then the independent NGHAMM_AD stroke. Each damaged
// drawing still ends 26 pixels below its pivot. No displaced tail.
inline bool damagedHammerSize(unsigned n,int w,int h) {
    static constexpr int heights[]={80,80,42,43,45,47,48,50,51,53,55,56,58,
                                    60,61,63,64,65,67,69,70,72,74,75,77,79};
    return n<26u && w==44 && h==heights[n];
}
// Two isolated palette-198 points in A frame 1 extend that actor by
// 34 rows past the true 42-pixel assembly. Use only after hammerSize.
// This evidence does not authorize replacing a unit or any hidden ground.
inline bool hammerTail(unsigned n,int x,int y) {
    return n==3u && x==4 && (y==74 || y==75);
}
} // namespace mo_art
