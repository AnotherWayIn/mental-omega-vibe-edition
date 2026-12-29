# SPDX-License-Identifier: GPL-3.0-or-later
"""Only offer slots and sides that the selected mission can use."""

def integrate(change):
    share='src/netshare.cpp'
    dlg='src/gdlgsupp.cpp'
    for unit,anchor in [(share,'void __fastcall Set_Skirmish_Dialog_Text(HWND dialog)\n{'),
                        (dlg,'void __fastcall FUN_004E3A00(HWND dialog, int id)\n{'),
                        ('src/netdlg2.cpp','bool Net2ReadyToGo(int load_game)\n{')]:
        change(unit,anchor,'extern "C" int mo_mission_info(int *);\n'+anchor,
               'consult the active mission setup before offering lobby options.')
    anchor='int count = HouseTypes.Count();\n\tint i = 0; for(; i < count; i++) {\n\t\tHouseTypeClass *type = HouseTypes[i];\n\t\tif (MO_PlayableCountry(i)) {'
    change(dlg,anchor,'''int rules[10]={};
    const int allowed = mo_mission_info(rules) ? rules[4] : -1;
    '''+anchor.replace('if (MO_PlayableCountry(i)) {','if (MO_PlayableCountry(i) && (allowed == -1 || (i<12 && (allowed & (1<<i))))) {'),
           'show playable factions allowed for the selected operation.')
    anchor='int count = SendDlgItemMessage(dialog, combo, CB_GETCOUNT, 0, 0);\n\tint i = 0; for(; i < count; i++) {\n\t\tif (SendDlgItemMessage(dialog, combo, CB_GETITEMDATA, i, 0) == wanted) {'
    change(dlg,anchor,'''int rules[10]={};
    if ((combo==1697 || combo==1296) && mo_mission_info(rules)) {
        unsigned mask=rules[4];
        if ((mask & (mask-1))==0 || (wanted>=0 && (wanted>=12 || !(mask & (1u<<wanted)))))
            wanted=__builtin_ctz(mask);
    }
    '''+anchor,'display the actual fallback faction for a restricted selection.')
    anchor='HWND item = GetDlgItem(dialog, 0x5a8);\n\tSendMessage(item, 0x4b2, 0, (LPARAM)Session.Options.ScenarioDescription);'
    change(share,anchor,anchor+'''
    // The same lobby can enter and leave mission modes without being recreated.
    extern void __fastcall FUN_004E3A00(HWND, int);
    extern void __fastcall FUN_004E3F70(HWND, int, int);
    int rules[10]={};
    int mode = mo_mission_info(rules);
    for (int pos=0; pos<2; ++pos) {
        const int id = pos==0 ? 1697 : 1296;
        HWND field = GetDlgItem(dialog,id);
        if (!field) continue;
        int old=SendMessage(field,CB_GETCURSEL,0,0);
        int selected=old<0 ? -2 : (int)SendMessage(field,CB_GETITEMDATA,old,0);
        if (selected==-3) continue;
        if (mode || SendMessage(field,CB_GETCOUNT,0,0)<13) {
            FUN_004E3A00(dialog,id);
            FUN_004E3F70(dialog,id,selected);
        }
    }''','restore the faction list after changes of map or mode.')
    anchor='int kind = opts->SlotData[i][0];'
    change(share,anchor,anchor+'''
        int settings[10]={};
        if (mo_mission_info(settings)) kind=i==1 ? 2 : 3;''',
           'reserve a human partner slot in a mission loaded from saved LAN settings.')
    change('src/netdlg2.cpp','if (wasfirst && !isfirst && Reset_AI_Slots(window)) {',
           '''int settings[10]={};
            if (((wasfirst && !isfirst) || mo_mission_info(settings)) && Reset_AI_Slots(window)) {''',
           'release AI placeholders when a LAN host selects a mission.')
    change(share,'if (node && (node == LobbyEasyAIEntry || node == LobbyNormalAIEntry || node == LobbyHardAIEntry)) {\n\t\t\tif (i < limit) {',
           '''int settings[10]={};
        if (node && (node == LobbyEasyAIEntry || node == LobbyNormalAIEntry || node == LobbyHardAIEntry ||
            (i==1 && node==LobbyClosedEntry && mo_mission_info(settings)))) {
            if (i < limit) {''','reopen a closed partner position on switching to a shared mission.')
    house='src/house.cpp'
    anchor='startingqueue.Add((BuildingTypeClass const *)FirstBuildableFromArray(Rule->BuildPower));'
    change(house,anchor,'''const BuildingTypeClass *power=(BuildingTypeClass const *)FirstBuildableFromArray(Rule->BuildPower);
    if (power) startingqueue.Add(power);''','omit unavailable power plants in a mission-restricted AI plan.')
    change(house,'if (buildables[index] == weapons) {','if (buildable_count > 1 && buildables[index] == weapons) {',
           'only move a weapons factory up to a valid second slot.')
    anchor='finalqueue.Add(startingqueue[0]);\n\tfinalqueue.Add(startingqueue[1]);\n\tfinalqueue.Add(startingqueue[2]);\n\n\tfor (index = 3; index < startingqueue.Count(); ++index) {'
    change(house,anchor,'''// Scripted construction yards may have no legal build order at all.
    for (index = 0; index < startingqueue.Count(); ++index) {''',
           'copy only initialized entries when a mission restricts AI construction.')
    change(house, 'finalqueue.Insert_After(Random_Pick(3, finalqueue.Count() - 1), (BuildingTypeClass const *)-1);',
           '''if (finalqueue.Count() <= 3) break;
        finalqueue.Insert_After(Random_Pick(3, finalqueue.Count() - 1), (BuildingTypeClass const *)-1);''',
           'avoid invalid defense placement ranges on small base plans.')
