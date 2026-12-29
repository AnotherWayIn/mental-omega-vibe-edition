// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>

// These are snapshots of the top dialog, in the engine's screen coordinates.
// The renderer reads them synchronously on the game's thread.
enum MOControlKind { MO_OTHER, MO_STATIC, MO_BUTTON, MO_CHECK, MO_RADIO,
                     MO_COMBO, MO_SLIDER, MO_EDIT, MO_LIST };
struct MOControl {
    int id,kind,x,y,w,h,enabled,checked,pressed,focus;
    int selected,count,top,pos,minimum,maximum;
    int dropped,dropHeight,itemHeight,data,style,dialog;
    int dropX,dropY,dropWidth,dropSelected,scrollWidth;
    int color; // RRGGBB or -1 for no colour override
    int numberWidth; // numeric part of a slider, 0 when it is hidden
    int caret,scrollStart,caretVisible; // indices in the original UTF-16 edit string
    uint16_t text[256];
};
extern "C" int mo_controls(MOControl *out,int limit);
// Returns 1 for an existing combo/list row. A colour item returns
// its RGB override in data. Non-colour items return -1 there.
extern "C" int mo_control_item(int id,int index,uint16_t *text,int limit,int *data);
