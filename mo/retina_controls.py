# SPDX-License-Identifier: GPL-3.0-or-later
"""Mirror owner-drawn values the normal Win32 control procedures never see."""


def integrate(change):
    def after(anchor, code):
        change('src/ownrdraw.cpp', anchor,
               anchor + '\n#if defined(__APPLE__)\n' + code + '\n#endif\n',
               'copy final control presentation data to the Mac dialog renderer.')

    after('extern DynamicVectorClass<char const *> DAT_00ABF390;', '''
extern "C" void mo_capture_caption(void *, const void *, int);
extern "C" void mo_capture_edit(void *, const void *, int, int, int);
extern "C" void mo_capture_row(void *, int, const void *, int);
extern "C" void mo_capture_range(void *, int, int, int, int);
extern "C" void mo_capture_selection(void *, int, int, int);
''')
    after('bool text = data->StaticDrawMode == 0;', '''
            mo_capture_caption(window, text || data->StaticDrawMode == 1 ? data->text : NULL, -1);''')
    after('trect.Left += 26;', '''
            mo_capture_caption(window, data->text, checked ? 1 : 0);''')
    after('int max_width = client_rect.right - 20;', '''
            mo_capture_row(window, sel, _buffer, data->UseItemColorOverrides && sel >= 0 && sel < 50
                ? data->ComboBox.itemColors[sel] : -1);''')
    after('result = CallWindowProc(proc, window, CB_SETITEMDATA, index, (LPARAM)node);', '''
            mo_capture_row(window, index, node->text, -1);''')
    after('result = CallWindowProc(previous, window, LB_SETITEMDATA, position, (LPARAM)node);', '''
            mo_capture_row(window, (int)position, node->text, -1);''')
    after('int first = data->ComboDrop.scrollTop;', '''
            mo_capture_selection(window, selected, first, need_scrollbar && data->attachedWindow ? scrollbar_width : 0);''')
    after('Get_Item_Text(DAT_00AC48D0, index, text, 0x80);', '''
            mo_capture_row(DAT_00AC48D0, index, text, master && master->UseItemColorOverrides && index >= 0 && index < 50
                ? master->ComboBox.itemColors[index] : -1);''')
    after('index = SendMessage(window, LB_GETTOPINDEX, 0, 0);', '''
            mo_capture_selection(window, data->ListBox.curSel, index,
                data->attachedWindow ? data->scrollBarWidth : 0);''')
    after('Get_Item_Text(window, index, string, 512);', '''
            mo_capture_row(window, index, string, -1);''')
    after('Rect grip_rect(paint_rect.left + grip_left, paint_rect.top, grip_right - grip_left, paint_rect.bottom - paint_rect.top);', '''
            mo_capture_range(window, minimum, minimum + range, step * ((minimum + value) / step), number_width);''')
    after('FUN_006149B0(window, _buffer, 0x1400, &cursor);', '''
            if (!(GetWindowLongA(window, GWL_STYLE) & ES_PASSWORD))
                mo_capture_caption(window, _buffer, -1);''')
    after('(data->styleFlags & ES_PASSWORD) != 0, 0, 0);', '''
            mo_capture_edit(window, (data->styleFlags & ES_PASSWORD) ? NULL : data->editText->get(),
                data->caretIndex, data->scrollStart, data->hasFocus && !data->caretBlink);''')
    after('UI::GetKeyboardKeyString(key, text);', '''
            mo_capture_caption(window, text, -1);''')


def sidebar(change):
    """Mirror the visible sidebar without changing its controls or production."""
    def after(anchor, code):
        # Both anchors are inside the existing Apple-only visual_hooks block.
        change('src/sidebar.cpp', anchor, anchor + code,
               'mirror final sidebar values and button rectangles for the Mac HUD.')

    after('MO_Tabs(ActiveTabIndex,available,flash);', '''
        extern void MO_SideButton(int,int,int,int,int,int,int);
        bool moVisible=IsSidebarActive && !Unsorted::ArmageddonMode && PlayerPtr!=DAT_00AC1198;
        extern void MO_Economy(int,int,int);
        if (moVisible && PlayerPtr) {
            const int level=Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX ? PlayerPtr->Control.TechLevel : 10;
            MO_Economy(PlayerPtr->Power_Output(),PlayerPtr->Power_Drain(),level);
        } else MO_Economy(-1,-1,10);
        // The sidebar resizes and repositions these gadgets independently
        // of the cards. Use their hit rectangles including each shape size.
        for (int moTab=0;moTab<STRIPS;++moTab) {
            ShapeButtonClass &b=TabButtons[moTab];
            MO_SideButton(6+moTab,b.X,b.Y,b.Width,b.Height,
                moTab==ActiveTabIndex,moVisible && b.Is_Enabled());
        }
        MO_SideButton(0,Repair.X,Repair.Y,Repair.Width,Repair.Height,
            IsRepairMode,moVisible && Repair.Is_Enabled());
        // The gadget named Power is ID 102, the SELL.SHP button.
        MO_SideButton(1,Power.X,Power.Y,Power.Width,Power.Height,
            IsSellMode,moVisible && Power.Is_Enabled());''')

    after('MO_Card(row*2+col,x,y,name,(darken?1:0)|(hover?2:0)|(production?4:0)|(completed?8:0)|(moHeld?16:0));', '''
                    extern void MO_Production(int,int,int,const void *);
                    // This runs before the per-slot redraw guard, so it also
                    // clears stale queue numbers when a strip is reused.
                    int moQueue=0;
                    if (obj) {
                        FactoryClass *moBuilder=PlayerPtr->Fetch_Factory(obj->Fetch_RTTI(),obj->Naval,0);
                        if (moBuilder) {
                            int moTotal=moBuilder->Total(obj);
                            if (moTotal>1 || (moTotal>0 && !moBuilder->Is_Currently_Producing(obj)))
                                moQueue=moTotal;
                        }
                    }
                    // Use the exact clock stage selected for this icon, including
                    // its smoothing and the superweapon's charge/drain animation.
                    int moSteps=obj ? int(FactoryClass::STEP_COUNT) : int(SuperClass::ANIMATION_STAGES);
                    int moPercent=!production ? -1 : completed ? 100 : stage*100/moSteps;
                    wchar_t const *moCaption=moHeld
                        ? StringTable::LoadString("TXT_HOLD", NULL, "Sidebar.cpp", 3636) : state;
                    MO_Production(row*2+col,moPercent,moQueue,moCaption);
                    extern void MO_Portrait(int,const char *,int);
                    char const *moTypeName=obj ? obj->Name() : "";
                    if (!obj && index>=0 && index<BuildableCount && Buildables[index].BuildableType==RTTI_SPECIAL)
                        moTypeName=SuperWeaponTypes[Buildables[index].BuildableID]->Name();
                    // Match the alternate veteran cameo used by cameos.py.
                    bool moVeteran=obj && PlayerPtr && obj->IsTrainable &&
                        ((PlayerPtr->BarracksInfiltrated && obj->Fetch_RTTI()==RTTI_INFANTRYTYPE) ||
                         (PlayerPtr->WarFactoryInfiltrated && (obj->Fetch_RTTI()==RTTI_UNITTYPE ||
                           (obj->Fetch_RTTI()==RTTI_BUILDINGTYPE && obj->UndeploysInto))));
                    MO_Portrait(row*2+col,moTypeName,moVeteran);''')

    after('IsSellMode,moVisible && Power.Is_Enabled());', '''
        MO_SideButton(2,Waypoint.X,Waypoint.Y,Waypoint.Width,Waypoint.Height,
            0,moVisible && Waypoint.Is_Enabled());
        MO_SideButton(3,Upgrade.X,Upgrade.Y,Upgrade.Width,Upgrade.Height,
            0,moVisible && Upgrade.Is_Enabled());''')
    # GCLOCK2 includes baked-in percentage glyphs. Retain them in the
    # classic renderer and whenever the replacement is not available.
    anchor='Draw_Shape(*SidebarSurface, *SidebarDrawer, (ShapeSet const *)FileSystem::GCLOCK2_SHP, stage + 1,'
    change('src/sidebar.cpp',anchor,'''
#if defined(__APPLE__)
                            extern bool MO_HDCounter(int);
                            if (!MO_HDCounter(row*2+col))
#endif
                            '''+anchor,'draw the clock percentage exactly once.')
    anchor='ToolTips->Add(&tip);\n\n\tFullRedraw = true;'
    change('src/radar.cpp',anchor,anchor+'''
#if defined(__APPLE__)
    extern void MO_SideButton(int,int,int,int,int,int,int);
    MO_SideButton(4,RadarStatics::DAT_00B04978.X,RadarStatics::DAT_00B04978.Y,
        RadarStatics::DAT_00B04978.Width,RadarStatics::DAT_00B04978.Height,
        Session.Type==GAME_NORMAL,RadarStatics::DAT_00B04978.Is_Enabled());
    MO_SideButton(5,RadarStatics::DAT_00B04910.X,RadarStatics::DAT_00B04910.Y,
        RadarStatics::DAT_00B04910.Width,RadarStatics::DAT_00B04910.Height,
        0,RadarStatics::DAT_00B04910.Is_Enabled());
#endif''','use the engine positions of briefing, diplomacy and options controls.')
    anchor='Process_Radar_Events();\n\tRender_Radar();'
    change('src/radar.cpp',anchor,anchor+'''
#if defined(__APPLE__)
    extern void MO_RadarStandby(int);
    MO_RadarStandby(RadarState==RSTATE_INACTIVE && !RadarAnimFrame && PlayerPtr &&
        PlayerPtr->Class ? PlayerPtr->Class->Side : -1);
#endif''','show the house insignia on a completely idle radar only.')
    anchor='int num = Max_Power_Height() - RedPipCount - YellowPipCount - GreenPipCount;'
    change('src/power.cpp',anchor,anchor+'''
#if defined(__APPLE__)
        extern void MO_Gauge(int,int,int,int,int,int);
        MO_Gauge(y,Max_Power_Height(),GreenPipCount,YellowPipCount,RedPipCount,
            FlashCount>0 && FlashCount%2==0);
#endif''','mirror the power indicators and shortage warning in the high-resolution sidebar.')
