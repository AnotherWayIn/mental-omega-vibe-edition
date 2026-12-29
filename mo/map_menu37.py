# SPDX-License-Identifier: GPL-3.0-or-later
"""Connect the packaged MO mode table to the native LAN and Skirmish chooser."""


def integrate(change):
    modes = 'src/multiplayer.cpp'
    menu = 'src/netshare.cpp'
    anchor = 'static inline void Trim_Trailing(Wstring & string)'
    change(modes, anchor, '''wchar_t * __fastcall Narrow_To_Wide(char const * text);

''' + anchor, 'use the engine text converter for local game mode labels.')
    for token in ('name', 'tip'):
        csf = f'StringTable::LoadString({token}.get(), NULL, __FILE__, __LINE__)'
        change(modes, csf,
               f'!strncmp({token}.get(), "MO:", 3) ? Narrow_To_Wide({token}.get()+3) : {csf}',
               'show literal MO game mode names and descriptions while preserving CSF labels.')

    anchor = 'void __fastcall Fill_Game_Mode_Combo(HWND combo, int id)'
    change(modes, anchor, r'''// The MO catalog uses m<ID> filters. Its Battle class also backs
// multiplayer-only missions, so AI support alone does not identify these.
bool MO_MenuModeAllowed(MultiplayerGameMode *mode)
{
    if (!mode) return false;
    if (Session.Type != GAME_SKIRMISH) return true;
    const char *filter = mode->MapFilter.get();
    const int id = mode->MPModeIndex;
    if (!filter || filter[0] != 'm' || atoi(filter + 1) != id)
        return mode->vt_entry_40();
    return id != 3 && id != 24 && id != 25 && id != 20; // Co-Op and No Rush
}

void MO_DumpMenuModes()
{
    if (!getenv("MO_DUMP_MAPS") || !Session.Scenarios.Count()) return;
    for (int n = 0; n < Game_Mode_Count(); ++n) {
        MultiplayerGameMode *mode = Game_Modes()[n];
        int count = 0;
        for (int k = 0; k < Session.Scenarios.Count(); ++k) {
            MultiMission *map = Session.Scenarios[k];
            if (map && mode->IsMapAllowed(map)) ++count;
        }
        fprintf(stderr, "mo-mode id %d session %d visible %d maps %d filter %s\n",
                mode->MPModeIndex, int(Session.Type), int(MO_MenuModeAllowed(mode)),
                count, mode->MapFilter.get());
    }
}

''' + anchor, 'check actual map membership and keep multiplayer-only modes out of Skirmish.')
    change(modes, 'bool listed = Session.Type == 5;', 'MO_DumpMenuModes();',
           'report the real mode counts on opening the chooser when diagnostics are enabled.')
    change(modes, 'if (!listed || mode->vt_entry_40()) {', 'if (MO_MenuModeAllowed(mode)) {',
           'use identical LAN and Skirmish visibility rules for lists and drop-downs.')

    anchor = 'MultiplayerGameMode * Get_Current_Game_Mode(void)\n{'
    change(menu, anchor, '''bool MO_MenuModeAllowed(MultiplayerGameMode *);
void MO_DumpMenuModes();

''' + anchor + '''
    MO_DumpMenuModes();''', 'include per-mode counts in Skirmish setup diagnostics.')
    anchor = 'void __fastcall FUN_005ED5A0(HWND dialog, SessionOptionsClass * opts)\n{'
    change(menu, anchor, anchor + '\n    MO_DumpMenuModes();',
           'check the complete mode catalog when a LAN host opens the lobby.')
    for source in ('GameModeOptionsClass::Instance', 'GameModeOptionsClass::Instance = opts->MPGameMode'):
        anchor = f'MultiplayerGameMode * mode = MultiplayerGameMode::Get({source});\n\tif (mode == NULL) {{'
        change(menu, anchor, anchor.replace('mode == NULL', '!MO_MenuModeAllowed(mode)'),
               'fall back to the first playable mode if the saved mode belongs to another lobby.')

    anchor = 'int Select_List_Item_By_Data(HWND dialog, MultiMission * map)'
    change(menu, anchor, '''// Keep the selected row on screen without leaving blank space below the
// final row. The native list control does not automatically scroll on select.
static void MO_SelectMenuRow(HWND list, int row)
{
    const int count = SendMessage(list, LB_GETCOUNT, 0, 0);
    if (count <= 0) return;
    if (row < 0 || row >= count) row = 0;
    RECT rect = {};
    GetClientRect(list, &rect);
    const int height = SendMessage(list, LB_GETITEMHEIGHT, 0, 0);
    int rows = height > 0 ? (rect.bottom - rect.top) / height : 1;
    if (rows < 1) rows = 1;
    int top = count > rows ? count - rows : 0;
    if (row < top) top = row;
    SendMessage(list, LB_SETCURSEL, row, 0);
    SendMessage(list, LB_SETTOPINDEX, top, 0);
    InvalidateRect(list, NULL, FALSE);
}

''' + anchor, 'make the restored game type and map visible in long selection lists.')
    for dialog, message in (('dialog', '0x197'), ('window', 'LB_SETTOPINDEX')):
        change(menu, f'''SendDlgItemMessage({dialog}, 0x553, LB_SETCURSEL, found, 0);
\tSendDlgItemMessage({dialog}, 0x553, {message}, found, 0);''',
               f'MO_SelectMenuRow(GetDlgItem({dialog}, 0x553), found);',
               'clamp the map list to a full page after a change of game type.')

    anchor = 'mode->DrawTeamDropdown(list, &maps, NULL);'
    change(menu, anchor, '''// Arrange only the filtered chooser rows. Session.Scenarios and its
    // indices belong to saved settings and the LAN protocol.
    static INIClass catalog;
    if (!catalog.Is_Loaded()) {
        CCFileClass file("moindex.ini");
        if (file.Is_Available(false)) catalog.Load(file, false);
    }
    if (catalog.Is_Loaded()) {
        const int ranks = 778; // 766 release maps plus 12 bundled extras
        MultiMission const *ranked[ranks] = {};
        DynamicVectorClass<MultiMission const *> custom;
        int pos;
        for (pos = 0; pos < maps.Count(); ++pos) {
            MultiMission const *entry = maps[pos];
            catalog.Reset(); // INI sections are cached by pointer identity.
            const int rank = catalog.Get_Int(entry->Get_Filename(), "Order", -1);
            if (rank >= 0 && rank < ranks && !ranked[rank]) ranked[rank] = entry;
            else custom.Add(entry);
        }
        int row = 0;
        for (pos = 0; pos < ranks; ++pos)
            if (ranked[pos]) maps[row++] = ranked[pos];
        for (pos = 0; pos < custom.Count(); ++pos) maps[row++] = custom[pos];
    }
    ''' + anchor + r'''
    int shown = SendMessage(list, LB_GETCOUNT, 0, 0);
    EnableWindow(GetDlgItem(window, 0x6c5), shown > 0);
    if (shown > 0) MO_SelectMenuRow(list, 0);
    DAT_00AC0D30 = -1;
    if (getenv("MO_DUMP_MAPS"))
        fprintf(stderr, "mo-map-list id %d session %d eligible %d rows %d\n",
                mode->MPModeIndex, int(Session.Type), maps.Count(), shown);''',
           'show maps in catalog order and refresh the preview before restoring a retained map.')
    change(menu, 'mode->vt_entry_10();\n\t\t\t\t\t\t\tPopulate_Scenario_List(window, mode);',
           '''// Several distinct maps share a displayed name. Retain the exact
                            // scenario when possible, otherwise select the first valid row.
                            HWND previousList = GetDlgItem(window, 0x553);
                            int previousRow = SendMessage(previousList, LB_GETCURSEL, 0, 0);
                            MultiMission *previousMap = NULL;
                            if (previousRow >= 0) {
                                LRESULT data = SendMessage(previousList, LB_GETITEMDATA, previousRow, 0);
                                if (data != LB_ERR) previousMap = (MultiMission *)data;
                            }
                            mode->vt_entry_10();
                            Populate_Scenario_List(window, mode);''',
           'capture the prior scenario identity before rebuilding the map list.')
    change(menu, 'Select_Scenario_By_Name(window, DAT_00AC0EC8);',
           '''if (previousMap) Select_List_Item_By_Data(window, previousMap);
                            else Select_Scenario_By_Name(window, DAT_00AC0EC8);''',
           'keep distinct maps with identical names separate when changing modes.')
    change(menu, '''Fill_Game_Mode_List(list, mode->MPModeIndex);
\t\tif (mode) {
\t\t\tPopulate_Scenario_List(window, mode);
\t\t}
\t\tEnable_Random_Scenario(window, mode);
\t\tif (Session.Options.ScenarioIndex != -1) {
\t\t\tSelect_Scenario_Index(window, Session.Options.ScenarioIndex);
\t\t}''',
           '''Fill_Game_Mode_List(list, mode ? mode->MPModeIndex : 0);
        MO_SelectMenuRow(list, SendMessage(list, LB_GETCURSEL, 0, 0));
        DAT_008316FC = SendMessage(list, LB_GETCURSEL, 0, 0);
        DAT_00AC11C9 = false;
        mode = Get_Selected_Game_Mode(window);
        if (mode) {
            Populate_Scenario_List(window, mode);
            Enable_Random_Scenario(window, mode);
            if (Session.Options.ScenarioIndex >= 0)
                Select_Scenario_Index(window, Session.Options.ScenarioIndex);
        }''', 'restore the visible mode and clear the previous dialog selection on every open.')
    change(menu, 'Session.MPGameMode = mode;\n\tbool first = mode->vt_entry_40();',
           '''if (!MO_MenuModeAllowed(mode) || !mode->IsMapAllowed(Session.Scenarios[index]))
        return false;
    Session.MPGameMode = mode;
    bool first = mode->vt_entry_40();''',
           'reject stale map selections that no longer match the active mode.')
    change(menu, 'Session.Options.ScenarioIndex = index;\n\tif (mode != NULL) {\n\t\tmode->vt_entry_24();',
           r'''Session.Options.ScenarioIndex = index;
    if (getenv("MO_DUMP_MAPS"))
        fprintf(stderr, "mo-map-use id %d session %d index %d file %s\n", mode->MPModeIndex,
                int(Session.Type), index, Session.Scenarios[index]->Get_Filename());
    if (mode != NULL) {
        mode->vt_entry_24();''', 'log the accepted map and mode for menu regression tests.')
