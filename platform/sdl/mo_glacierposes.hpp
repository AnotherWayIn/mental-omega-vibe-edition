// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <cstring>

namespace mo_art {
// The Plasmerizer chassis has independent powered animations and a
// separate shadow bank. Only the original 32 turret headings qualify.
inline bool glacierPose(unsigned cell,const char *name,unsigned frame,int w,int h) {
    constexpr std::uint8_t size[32][2]={
        {94,91},{99,92},{114,90},{132,86},{144,81},{151,86},{156,90},{161,94},
        {158,97},{160,100},{156,105},{149,116},{142,125},{130,132},{112,137},{101,139},
        {94,138},{98,139},{115,137},{132,132},{144,126},{151,117},{156,106},{161,101},
        {159,98},{160,96},{156,92},{149,88},{142,82},{130,85},{112,90},{100,92}
    };
    return cell==125 && name && frame<32 && w==size[frame][0] && h==size[frame][1] &&
           std::strcmp(name,"FAAVALTUR")==0;
}
}
