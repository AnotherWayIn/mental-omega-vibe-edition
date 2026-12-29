# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the queued release, not a later position sampled by the mouse timer."""


def integrate(change):
    change('src/toggle.cpp', '#include "_xmouse.h"', '''#include "_xmouse.h"
#if defined(__APPLE__)
#include "_keyboar.h"
#include "keyboard.h"
#include <stdio.h>
extern "C" int ra2port_last_frame(void);
#endif''', 'use the keyboard queue position for production tab releases.')
    anchor = 'bool overbutton = ((unsigned)(Get_Mouse_X() - X) < (unsigned)Width && (unsigned)(Get_Mouse_Y() - Y) < (unsigned)Height);'
    change('src/toggle.cpp', anchor, anchor + '''
#if defined(__APPLE__)
    // SidebarClass initializes exactly four sticky category buttons with
    // these IDs. GadgetClass::Input already hit-tests MouseQX/Y. During a
    // deferred trackpad release, a motion can clear IsPressed (the hover
    // highlight) even though the button still has capture. Accept only a
    // captured press followed by a queued release inside that same tab.
    if (IsToggleType == 2 && ID >= 203 && ID < 207 && Keyboard && (flags & (LEFTPRESS | LEFTRELEASE))) {
        bool release = (flags & LEFTRELEASE) != 0;
        bool captured = StuckOn == this;
        bool inside = (unsigned)(Keyboard->MouseQX - X) < (unsigned)Width &&
                      (unsigned)(Keyboard->MouseQY - Y) < (unsigned)Height;
        bool accept = captured && inside && !IsDisabled;
        static const bool trace = getenv("MO_TAB_TRACE") != NULL;
        if (trace) fprintf(stderr,
            "mo-tab-gadget tick %d category %u %s queue %d,%d rect %d,%d,%d,%d capture %d pressed %d hover %d accept %d\\n",
            ra2port_last_frame(), unsigned(ID - 203), release ? "up" : "down", Keyboard->MouseQX, Keyboard->MouseQY,
            X, Y, Width, Height, int(captured), int(IsPressed), int(overbutton), int(release && accept));
        if (release) {
            overbutton = accept;
            IsPressed = accept;
        }
    }
#endif''', 'honor captured production tab releases using event coordinates even after later mouse motion.')
