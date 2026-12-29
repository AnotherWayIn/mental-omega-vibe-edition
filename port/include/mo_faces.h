// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>
struct MOFace {
    int x,y,w,h,pressed,disabled;
    uint16_t text[96];
};
extern "C" int mo_faces(MOFace *,int);
extern "C" void mo_set_face(void *,const void *,int);
