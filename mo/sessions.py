# SPDX-License-Identifier: GPL-3.0-or-later
"""Connect the AppKit session choices to native YR menus."""
def integrate(change):
    # A delayed UDP update for 99% can arrive after both reliable 100%
    # packets. The host is then in the game and no longer reports loading.
    # Progress resets for each new map. Only remote reports need this guard.
    change('src/conquer.cpp','Progress.Set_Progress_Percent(i, Session.GPacket.Progress.Percent);',
           '''const int reported = Session.GPacket.Progress.Percent;
                                const double previous = Progress.Get_Current_Progress(i);
                                if (reported >= 0 && reported <= 100 && reported * 0.01 > previous) {
                                    Progress.Set_Progress_Percent(i, reported);
                                } else if (previous >= 0.9995 && reported < 100 && getenv("RA2_NATIVE_NET_LOG")) {
                                    fprintf(stderr, "mo-network kept completed load for player %d after delayed %d percent\\n", i, reported);
                                }''',
           'ignore stale network progress reports after a peer finishes loading the map.')
    name='OwnerDraw::WideToCharString(Handle, handle, -1);'
    change('src/session.cpp',name,name+'''
    // Give fresh installations different names in the Network lobby.
    char const *role = getenv("MO_NATIVE_ROLE");
    if (role && (!*Handle || !strcmp(Handle, "[New Player]") ||
                 !strcmp(Handle, "MacHost") || !strcmp(Handle, "MacGuest"))) {
        if (!strcmp(role, "host")) strcpy(Handle, "MacHost");
        if (!strcmp(role, "guest")) strcpy(Handle, "MacGuest");
    }''','provide distinct initial names for the private match.')
    change('src/init.cpp','selection = Main_Menu(3600);','''static bool moMissionOffered = false;
                if (!moMissionOffered && getenv("MO_MISSION_ID")) {
                    moMissionOffered = true;
                    selection = 8;
                } else {
                    selection = Main_Menu(3600);
                }''','open the selected mission on first entry only.')
    change('src/init.cpp','Scen->Campaign = Choose_Campaign();','''static bool moMissionTaken = false;
                    if (!moMissionTaken && getenv("MO_MISSION_ID")) {
                        moMissionTaken = true;
                        if (!Campaigns.Count()) Init_Campaigns();
                        Scen->Campaign = CampaignClass::From_Name(getenv("MO_MISSION_ID"));
                        Options.Difficulty = DIFF_NORMAL;
                        const char *level = getenv("MO_DIFFICULTY");
                        if (level && !strcmp(level, "0")) Options.Difficulty = DIFF_EASY;
                        if (level && !strcmp(level, "2")) Options.Difficulty = DIFF_HARD;
                        ScenarioClass::WasGameSaved = false;
                    } else {
                        Scen->Campaign = Choose_Campaign();
                    }''','start the requested campaign entry using normal game initialization.')
    # Choose_Campaign and Read_Scenario both use 0..2. Only the old
    # pre-scenario switch still expects a five-position slider.
    change('src/options.cpp','Difficulty = MIN(Difficulty, 4);',
           'Difficulty = MIN(Difficulty, (int)DIFF_HARD);',
           'bound legacy profile values to the three valid house handicaps.')
    change('src/init.cpp','switch (Options.Difficulty) {',
           'switch (Options.Difficulty * 2) {',
           'map the three difficulty levels to the corresponding pre-game presets.')
    line='Scen->CDifficulty = (DiffType)(DIFF_COUNT - 1 - Options.Difficulty);'
    change('src/scenario.cpp',line,line+'''
        if (getenv("MO_ACTION_LOG")) fprintf(stderr, "mo-level player %d cpu %d\\n", (int)Scen->Difficulty, (int)Scen->CDifficulty);''',
           'log actual campaign handicaps in the opt-in mission test harness.')

    change('src/rules.cpp','bool RulesClass::Objects(CCINIClass & ini)\n{','''bool RulesClass::Objects(CCINIClass & ini)
{
    // The mod lists auxiliary weapons which are referenced only by projectiles.
    for (int table = 0; table < 2; ++table) {
        char const *section = table == 0 ? "WeaponTypes" : "Projectiles";
        int entries = ini.Entry_Count(section);
        for (int k = 0; k < entries; ++k) {
            char entry[128] = {};
            ini.Get_String(section, ini.Get_Entry(section, k), "", entry, sizeof(entry));
            if (!entry[0] || strlen(entry) > 31) continue;
            if (!table) WeaponTypeClass::Find_Or_Make(entry);
            else BulletTypeClass::Find_Or_Make(entry);
        }
    }''','register the weapon and projectile lists before reading references.')
    target='BulletTypeClass const * type = weapon->Bullet;'
    change('src/bullet.cpp',target,target+'\n\tif (!type || !weapon->WarheadPtr) return;','skip an incomplete fragment definition instead of creating an invalid projectile.')
    # Use the saved original MO 3.3.6 spawn profile at the network handoff.
    line='Session.MaxAhead = MAX(((int)Ipx.Global_Response_Time() / 8), NETWORK_MIN_MAX_AHEAD);\n\t\t\t}'
    change('src/netdlg2.cpp',line,line+'''
            if (getenv("MO_CNCNET_PAIR")) {
                Session.CommProtocol=COMM_PROTOCOL_MULTI_E_COMP;
                Session.FrameSendRate=4;
                Session.MaxAhead=24;
                fprintf(stderr,"MO relay start: protocol %d, send %d, ahead %d\\n",(int)Session.CommProtocol,(int)Session.FrameSendRate,(int)Session.MaxAhead);
            }''','match the Windows test profile timing when handing a private relay match to the simulation.')
    for kind in ['Min','Max']:
        field=kind.lower()+'_players'
        change('src/session.cpp', 'ini.Get_Int("Basic", "'+kind+'Players", *'+field+')',
               'ini.Get_Int("Basic", "'+kind+'Players", ini.Get_Int("Basic", "'+kind+'Player", *'+field+'))',
               'read the singular player limits used by the supplied maps.')
    mode='ini.Get_String("Basic", "GameMode", "", modes, 0x100);'
    change('src/session.cpp',mode,mode+'''
    for (char *ch=modes; *ch; ++ch)
        if (*ch>='A' && *ch<='Z') *ch+='a'-'A';
    if (getenv("MO_DUMP_MAPS")) fprintf(stderr,"mo-map %s %d %d %s\\n",filename,*min_players,*max_players,modes);''','recognize Standard in mixed-case mode lists without changing the map file.')
    change('src/session.cpp','char game_modes[256];','char game_modes[256] = {};','initialize the map mode buffer.')
    # For 3.3.6 every explicit KeepAlive override is negative. BQuantity
    # already excludes Insignificant and DontScore, unlike ABQuantity.
    from payload import sections,buildings
    import re
    overrides={k:row['keepalive'] for k,row in sections.items() if 'keepalive' in row}
    assert all(v=='NO' for v in overrides.values())
    excluded=sorted(buildings & overrides.keys())
    assert all(re.fullmatch('[A-Z0-9_]+',name) for name in excluded)
    old="""if (CurBuildings <= 0 && units <= 0)
\t\t\t\tdefeated = true;"""
    change('src/house.cpp',old,'''bool hasBase=units>0;
            bool hasBuilding=false;
            if (!hasBase) for (int i=0;i<BuildingTypes.Count();++i) {
                if (BQuantity.Value(i)<=0) continue;
                char const *name=BuildingTypes[i]->Name();
                static char const *const excluded[]={'''+','.join('"'+s+'"' for s in excluded)+'''};
                bool ignored=false;
                for (auto id:excluded) if (!stricmp(name,id)) { ignored=true; break; }
                if (!ignored) { hasBuilding=true; break; }
            }
            defeated=!hasBase && !hasBuilding;
            if (this==PlayerPtr && getenv("MO_SURVIVAL_LOG") && (Frame%30==0 || defeated))
                fprintf(stderr,"mo-survival f%d base %d building %d defeated %d\\n",Frame,hasBase,hasBuilding,defeated);''','apply Short Game survival to every MCV and honor KeepAlive exclusions.')
    old="""if (ABQuantity.Value(Rule->BuildConst[0]->HeapID) > 0 || ABQuantity.Value(Rule->BuildConst[1]->HeapID) > 0 ||
\t\t\t\t    ABQuantity.Value(Rule->BuildConst[2]->HeapID) > 0) {"""
    change('src/house.cpp',old,'''bool ownsYard=false;
                for (int i=0;i<Rule->BuildConst.Count();++i) {
                    auto yard=Rule->BuildConst[i];
                    if (yard && ABQuantity.Value(yard->HeapID)>0) { ownsYard=true; break; }
                }
                if (ownsYard) {''','check all four construction yards before warning about low power.')

    # List data is a NodeNameType pointer even when the 32-bit original calls
    # the result an int. A truncated row crashes on a smaller map or AI edit.
    def lobby(old,new):
        change('src/netshare.cpp',old,new,'preserve 64-bit player and AI slots in map selection, settings and combo box callbacks.')
    lobby('int data = SendDlgItemMessage(dialog, id, CB_GETITEMDATA,', 'intptr_t data = SendDlgItemMessage(dialog, id, CB_GETITEMDATA,')
    lobby('int __fastcall FUN_005E9B20(HWND dialog, int id, int index)','NodeNameType * __fastcall FUN_005E9B20(HWND dialog, int id, int index)')
    lobby('return((data == -1) ? 0 : data);','return data == -1 ? NULL : (NodeNameType *)data;')
    lobby('Select_Combo_By_Data(HWND dialog, int id, int data)','Select_Combo_By_Data(HWND dialog, int id, intptr_t data)')
    lobby('Select_Combo_By_Data(dialog, id, (int)node);','Select_Combo_By_Data(dialog, id, (intptr_t)node);')
    lobby('Select_Combo_By_Data(dialog, other, (int)LobbyClosedEntry);','Select_Combo_By_Data(dialog, other, (intptr_t)LobbyClosedEntry);')
    change('src/gdlgsupp.cpp','int __fastcall FUN_005E9B20(HWND dialog, int slot, int arg);',
           'NodeNameType * __fastcall FUN_005E9B20(HWND dialog, int slot, int arg);','use the native slot pointer in the observer combo.')
