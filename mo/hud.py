# SPDX-License-Identifier: GPL-3.0-or-later
"""Hand finished game labels to the high-density Mac renderer.

Only the last text draw is intercepted. Message timing, typed characters,
chat editing and timer state still belong to the game.
"""

def integrate(change):
    def insert(file, pattern, body, reason):
        change('src/' + file + '.cpp', pattern, '#if defined(__APPLE__)\n' + body +
               '\n#endif\n' + pattern, reason)

    insert('gscreen', 'void GScreenClass::Render(void)', '''extern "C" void mo_hud_messages(int);''',
           'declare a presentation hook for the in-game message list.')
    change('src/gscreen.cpp', 'Session.Messages.Draw();', '''#if defined(__APPLE__)
    mo_hud_messages(Session.Messages.Is_Edit() ? 0 : 1);
#endif
    Session.Messages.Draw();
#if defined(__APPLE__)
    mo_hud_messages(-1);
#endif''', 'limit high-resolution labels to the active message list, keeping the native chat editor and its cursor.')
    insert('txtlabel', 'int TextLabelClass::Draw_Me(int forced)', '''extern "C" bool mo_hud_label(const void *, int, unsigned);''',
           'declare the high-density text draw.')
    insert('txtlabel', 'FUN_00623880(LogicalSurface, &rect, Text, length, font, color, &ScrollPosition, Has_Focus(), 0, 1,',
           '''                if (mo_hud_label(Text, Animate && AnimPos < length ? AnimPos : length, color)) return true;''',
           'show the same text and animated character count in the Mac overlay.')
    insert('tactical', 'void Tactical::DrawTimer(int index, ColorScheme * scheme, int time, wchar_t const * text, unsigned __int64 * flashtime, bool * flashstate)',
           '''extern "C" bool mo_hud_clock(const void *, const void *, unsigned, bool);''',
           'declare a high-density timer presentation hook.')
    insert('tactical', 'int line = 0;\n\t\tif (Scen->MissionTimer.Is_Active()) {',
           '''        extern void MO_ResetClocks();
        MO_ResetClocks();''', 'clear the previous timer list before the tactical pass.')
    insert('tactical', 'int corner_w = TacticalRect.Width, corner_h = TacticalRect.Height;',
           '''    if (scheme) {
        RGBClass accent(scheme->HSV);
        unsigned rgb = accent.Get_Red() | (accent.Get_Green()<<8) | (accent.Get_Blue()<<16);
        if (mo_hud_clock(text, buf3, rgb, flash != scheme)) return;
    }''', 'preserve timer labels, house colours and blink state at Retina resolution.')
    old = 'Draw_Shape(*SidebarSurface, *drawer, (ShapeSet const *)RadarAnim, 32, Point2D(RadX, RadWidth), SidebarSurface->Get_Rect());'
    change('src/radar.cpp',old,'''// The live map replaces the static animation. Repaint the entire
                // 110-row backing so transparent margins do not retain noise.
                const char *look = getenv("MO_GRAPHICS");
                if (look && (!strcmp(look,"modern") || !strcmp(look,"performance"))) {
                    int ink=DSurface::Build_Hicolor_Pixel(6,12,18);
                    int rim=DSurface::Build_Hicolor_Pixel(55,68,81);
                    int tick=DSurface::Build_Hicolor_Pixel(98,113,126);
                    SidebarSurface->Fill_Rect(Rect(RadX,RadWidth,SidebarWidth,110),ink);
                    for (int j=0;j<2;j++) {
                        int edge=RadX+(j?SidebarWidth-1:0), step=j?-1:1;
                        SidebarSurface->Fill_Rect(Rect(edge+step*3,RadWidth,1,110),rim);
                        for (int y=7;y<110;y+=12) {
                            int len=(y==55)?7:3;
                            SidebarSurface->Fill_Rect(Rect(edge+step*4-(j?len-1:0),RadWidth+y,len,1),tick);
                        }
                    }
                    SidebarClass::IsToBlitSidebar=true;
                } else {
                    '''+old+'''
                }''','clear remnants of the power-up animation around an active radar without changing its map or input region.')
