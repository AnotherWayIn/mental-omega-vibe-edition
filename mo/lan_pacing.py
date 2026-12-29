# SPDX-License-Identifier: GPL-3.0-or-later
"""Pace the Mac LAN simulation without changing any synchronized game state."""
from pathlib import Path


def integrate(change):
    loop='src/mainloop.cpp'
    anchor='bool Main_Loop(void)\n{'
    code=Path(__file__).with_suffix('.inc').read_text()
    change(loop,anchor,code+'\n'+anchor,'track the native LAN clock separately from the single-player renderer.')
    anchor='while (!GameInFocus) {'
    change(loop,anchor,'''#if defined(__APPLE__)
    moLanClock.begin();
#endif
    '''+anchor,'include focus and input handling in the current LAN tick.')
    anchor='Sleep(10);\n\t\t\tWindows_Message_Handler();'
    change(loop,anchor,'''#if defined(__APPLE__)
            if (!moLanClock.active)
#endif
                '''+anchor,'keep the shared LAN simulation running at the selected speed while unfocused.')
    anchor='Queue_AI();\n\tPlanning_Free_Nodes();'
    change(loop,anchor,'''#if defined(__APPLE__)
    moLanClock.beforeQueue();
#endif
    Queue_AI();
#if defined(__APPLE__)
    moLanClock.afterQueue();
#endif
    Planning_Free_Nodes();''','distinguish peer delays from local simulation cost in the performance log.')
    anchor='while (NetFrameTimer) {'
    change(loop,anchor,'''#if defined(__APPLE__)
        if (moLanClock.active) {
            while (ra2port_monotonic_ns() < moLanClock.deadline) {
                Call_Back();
                if (SpecialDialog == SDLG_NONE && GameInFocus && moLanClock.drawDue(false)) {
                    KeyNumType input = KN_NONE;
                    int x, y;
                    Map.Input(input, x, y);
                    Keyboard_Process(input);
                    TacticalMap->AI();
                    Map.Render();
                }
                moLanClock.rest(false);
            }
        } else
#endif
        '''+anchor,'schedule optional LAN redraws independently of packet and audio service.')
    anchor='if (!first_time && !SpecialDialog && !reconnect_dlg) {'
    change('src/queue.cpp',anchor,'''#if defined(__APPLE__)
        extern bool MO_LanPeerRepaint();
        if (!first_time && !SpecialDialog && !reconnect_dlg && MO_LanPeerRepaint()) {
#else
        '''+anchor+'''
#endif''','avoid saturating the renderer while waiting for a network command.')
    anchor='Session.DesiredFrameRate = Data.Timing.DesiredFrameRate;'
    change('src/event.cpp',anchor,anchor+'''
#if defined(__APPLE__)
            if (Session.Type == GAME_IPX) {
                extern void MO_LanTimingReceived();
                MO_LanTimingReceived();
            }
#endif''','follow the first shared TIMING decision and all subsequent changes.')
