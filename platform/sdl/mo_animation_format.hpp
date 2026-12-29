// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <cstddef>

namespace mo_animation {
inline constexpr char magic[8]="MOAN034";
inline constexpr char theaters[]="TSUNDL";
struct Header {
    char signature[8];
    uint32_t clips, stages;
};
// A different animation can use the same file with different material or
// palette settings. The logical ID is the primary key, not the filename.
struct Clip {
    char id[32], file[32];
    uint32_t first, count;
    uint8_t maps, building, remap, reserved;
};
struct Stage {
    uint64_t offset;
    uint32_t bytes, frame;
    uint16_t w,h;
    uint8_t scale, reserved[3];
};
static_assert(sizeof(Header)==16 && sizeof(Clip)==76 && sizeof(Stage)==24);
inline size_t directory(unsigned count) {
    return (sizeof(Header)+sizeof(Clip)*count+7u)&~size_t(7);
}
}
