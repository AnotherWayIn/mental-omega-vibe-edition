# SPDX-License-Identifier: GPL-3.0-or-later
"""Private two-Mac map signals. The simulation and saved object layouts are untouched."""
from pathlib import Path

def integrate(change):
    root=Path(__file__).resolve().parent
    old='extern bool UserInputLocked;'
    change('src/mainloop.cpp',old,old+'\n'+(root/'pings.inc').read_text(),
           'store short-lived attack, defend and help markers outside the simulation.')
    old='if (!Session.Play) {\n\t\tif (SpecialDialog == 0 && GameInFocus) {'
    change('src/mainloop.cpp',old,'MO_PingUpdate();\n\t'+old,
           'receive game link notifications even when a chat field has focus.')
    old='Message_Input(input);'
    change('src/mainloop.cpp',old,old+'''
    if (MO_PingSpace(input)) { input=KN_NONE; return; }''',
           'center on a recent shared ping after chat handling and before normal Space commands.')
    old='if (IgnoreInput != false && message != WM_CAPTURECHANGED) {\n\t\treturn;\n\t}'
    change('src/scroll.cpp',old,old+'''
    // Consume the matching button press and release before they reach either
    // the order path or the sidebar's queued mouse gadget.
    extern bool MO_PingClick(UINT, LPARAM);
    if (!IsMouseDown && MO_PingClick(message,lParam)) {
        message=WM_NULL;
        return;
    }''','keep ping gestures separate from tactical orders, drag selection and radar actions.')
    old='Draw_Screen_Text(ScreenText);'
    change('src/tactical.cpp',old,old+'''
        extern void MO_PingOverlay(Surface *);
        MO_PingOverlay(surface);''','show the marker at terrain height and a jump hint even before radar has power.')
    old='if (IsToRedraw || OldRadarViewRect != RadarViewRect'
    change('src/radar.cpp',old,'''extern bool MO_PingRadarRefresh(bool);
    bool refresh_ping=MO_PingRadarRefresh(is_tactical);
    if (refresh_ping || IsToRedraw || OldRadarViewRect != RadarViewRect''',
           'refresh the radar while the signal fades and erase the last frame.')
    old='if (LastDrawRect.Is_Valid()) {'
    change('src/radar.cpp',old,'''if (refresh_ping) {
                LastDrawRect=RadarRect;
                SidebarClass::IsToBlitSidebar=true;
            }
            '''+old,'restore the clean radar image under each new pulse.')
    old='SidebarSurface->Draw_Rect(RadarViewRect, RadPHeight);'
    change('src/radar.cpp',old,old+'''
            extern void MO_PingRadar(Surface *);
            if (refresh_ping) MO_PingRadar(SidebarSurface);''',
           'draw the transient minimap ping on the sidebar without modifying the map or radar cache.')
