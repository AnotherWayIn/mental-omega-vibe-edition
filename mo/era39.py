# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind the lobby's tech setting to the engine's existing level checks."""
from pathlib import Path
from map_special37 import _forced_code
from voice21.roster import parse


def _aliases():
    # The game uses -1 to hide AI-only duplicates and deployed forms from
    # human sidebars. Their real tier is stored on the player-facing type.
    rules=parse(Path(__file__).with_name('Game').joinpath('rulesmd.ini').read_bytes())
    yards=set(rules['AI']['BUILDCONST'].split(','))
    lines=[]
    for name in sorted(set(rules['BUILDINGTYPES'].values())-yards):
        r=rules.get(name,{})
        if r.get('TECHLEVEL')!='-1': continue
        if '(AI)' not in r.get('NAME','') and r.get('AIBUILDTHIS')!='YES': continue
        base=r.get('IMAGE') or r.get('UNDEPLOYSINTO')
        tier=int(rules.get(base,{}).get('TECHLEVEL','-1'))
        if tier<=2: continue
        if not name.replace('_','').isalnum(): raise ValueError(name)
        lines.append(f'    if (cap<{tier} && !stricmp(name,"{name}")) return true;')
    return '\n'.join(lines)

def integrate(change):
    def after(unit, old, extra, why):
        change('src/'+unit+'.cpp',old,old+'\n'+extra,why)
    unit='src/session.cpp'
    openfn='void SessionOptionsClass::Read(CCINIClass & ini, char const * section, int default_slot, int default_first_slot)'
    change(unit,openfn,Path(__file__).with_suffix('.inc').read_text()+'\n'+openfn,
           'keep solo, host and remote tech choices distinct without changing the save format.')
    after('session','LAN.Read(INI_RA2MD, "LAN", 2, 2);','''    moSoloLevel=MO_ValidLevel(INI_RA2MD.Get_Int("Skirmish","TechLevel",10));
    moHostedLevel=MO_ValidLevel(INI_RA2MD.Get_Int("LAN","TechLevel",10));''',
          'load separate optional tech limits, defaulting to all tech.')
    after('session','LAN.Write(INI_RA2MD, "LAN");','''    INI_RA2MD.Put_Int("Skirmish","TechLevel",moSoloLevel);
    INI_RA2MD.Put_Int("LAN","TechLevel",moHostedLevel);''',
          'remember the local tech limits alongside the other match settings.')
    after('skirmish','Session.Options.FUN_0069B540();','    extern void MO_OpenSetup(int); MO_OpenSetup(1);',
          'use the local skirmish preference on entering setup.')
    # A saved index can refer to a different mode after a map pack update.
    # Refresh the scenario used for launch, its preview and the description
    # together, just as the LAN host does.
    change('src/skirmish.cpp','strcpy(Session.ScenarioFileName, map->Get_Filename());',
           'Set_Scenario_Info_From_Index(index);',
           'launch the legal fallback map after a saved map and game mode mismatch.')
    after('netdlg2','VerNum.Init_Clipping();','        extern void MO_OpenSetup(int); MO_OpenSetup(2);',
          'use the host preference for a new LAN lobby.')
    marker='dialog = WS_Create_Dialog(ProgramInstance, IDD_MPLAYER_GUEST, MainWindow, MPlayer_Guest_Dialog_Proc, FALSE);'
    change('src/netdlg2.cpp',marker,'extern void MO_OpenSetup(int); MO_OpenSetup(3);\n                '+marker,
           'reset the read-only tech view before any options from a new host arrive.')
    change('src/netshare.cpp','packet.Options.Color = Session.PrefColor;','''extern int MO_LobbyField(int);
        packet.Options.Color = MO_LobbyField(Session.PrefColor);''',
           'include the tech level on each LAN host options update.')
    marker='int __fastcall FUN_005EA920(int index)\n{'
    # Generated units only search the emulated SDK. Embed the same
    # declaration used by SDL without mixing the two header search paths.
    api=Path('port/include/mo_lobby.hpp').read_text().replace('#pragma once','')
    view=Path(__file__).with_name('ready39.inc').read_text().replace('#include "mo_lobby.hpp"',api)
    change('src/netshare.cpp',marker,view+'\n'+marker,
           'expose the existing live LAN ready lights to the high-resolution menu.')
    marker=r'StringTable::LoadString("GUI:HostGameStartJoiner", NULL, "D:\\ra2mdpost\\netdlg2.cpp", 0x14b4)'
    change('src/netdlg2.cpp',marker,
           'L"The host wants to start. Review the settings and choose Accept when ready."',
           'make the ready reminder accurate in the classic and modern lobbies.')
    marker='DecodePubGameopt(Session.GPacket.Options.Buf, Session.GPacket.Name);'
    change('src/netdlg2.cpp',marker,'''extern int MO_HostField(int);
                        extern bool MO_CurrentAcceptance(int);
                        extern void FUN_005E3AB0(void);
                        if (Session.GPacket.Options.Buf[0]=='A' && !MO_CurrentAcceptance(Session.GPacket.Options.Color)) break;
                        int changed=Session.HostAddress==Session.GAddress ? MO_HostField(Session.GPacket.Options.Color) : 0;
                        if (changed<0) break;
                        '''+marker+'''
                        if (changed) FUN_005E3AB0();''',
           'require a guest to confirm modified tech settings as for other rule changes.')
    marker='for (i = 0; i < count; i++) {\n\t\t\t\t\tif (Session.Players[i]->Slot.Unknown77 == 0) {'
    change('src/netdlg2.cpp',marker,'''extern unsigned MO_RefreshHostLevel();
                MO_RefreshHostLevel();
                '''+marker,'check for an implicit map or mission level change before testing cached guest readiness.')
    change('src/netdlg2.cpp','gpacket.ResponseTime.OneWay = Session.MaxAhead;', '''extern int MO_StartField();
            gpacket.ResponseTime.OneWay = MO_StartField();''',
           'repeat the chosen tech cap in the final reliable LAN start message.')
    after('netdlg2','Session.MaxAhead = Session.GPacket.ResponseTime.OneWay;', '''                if (Session.GPacket.Command==NET_GO && !getenv("MO_CNCNET_PAIR")) {
                    extern void MO_AcceptStart(unsigned);
                    MO_AcceptStart(Session.GPacket.ResponseTime.OneWay);
                }''','use the authoritative host cap even when the last refresh was late.')
    marker='Session.NetOpen = false;\n\t\t\tSession.Write_MultiPlayer_Settings();\n\t\t\treturn(true);'
    change('src/netdlg2.cpp',marker,'''extern void MO_ApplyStartTiming();
            MO_ApplyStartTiming();
            '''+marker, 'apply the host frame delay before the guest issues any game orders.')
    marker='        Assign_Houses();\n        if (mission) MOApplyMissionColors(*mission, playerColors);'
    change('src/scenario.cpp',marker,'''        extern int MO_MatchLevel();
        if (!mission && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)) {
            const int cap=MO_MatchLevel();
            if (cap) {
                BuildLevel=cap;
                if (!Session.Options.SWAllowed) {
'''+_forced_code('SWNone.ini')+'''
                }
            }
        }
'''+marker+'''
        if (getenv("MO_ERA_LOG")) {
            fprintf(stderr, "mo-era: match %d mission %d\\n",int(BuildLevel),mission!=NULL);
            for (int n=0;n<Houses.Count();n++) if (!Houses[n]->Class->IsMultiplayPassive)
                fprintf(stderr,"mo-era: house %d human %d cap %d\\n",n,int(Houses[n]->IsHuman),int(Houses[n]->Control.TechLevel));
        }''','apply the same chosen limit to all human and AI players before assigning starting forces.')
    after('scenario','Rule->Addition(ini);','''    if (getenv("MO_ERA_LOG") && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)) {
        static const char *const sites[]={"GAWEAT","NAMISL","YAPPET","FAELEV","FABTRC","GAAIRC","FACYBR"};
        fprintf(stderr,"mo-era: supers %d mode %d",int(Session.Options.SWAllowed),int(Session.MPGameMode->MPModeIndex));
        for (auto key:sites) {
            int id=BuildingTypeClass::From_Name(key);
            if (id>=0 && id<BuildingTypes.Count()) fprintf(stderr," %s=%d",key,int(BuildingTypes[id]->Level));
        }
        fprintf(stderr,"\\n");
    }''','report the effective mode and superweapon rules in isolated setup tests.')
    start='int HouseClass::Can_Build(ObjectTypeClass const * type, bool forced, bool include_in_progress) const'
    change('src/house.cpp',start,'''static bool MO_AboveTechLimit(TechnoTypeClass const *type,int cap)
{
    if (cap<2 || cap>=10 || (Session.Type!=GAME_SKIRMISH && Session.Type!=GAME_IPX)) return false;
    if (type->Level>=0) return type->Level>cap;
    if (type->Fetch_RTTI()!=RTTI_BUILDINGTYPE) return false;
    char const *name=type->Name();
'''+_aliases()+'''
    return false;
}
'''+start, 'resolve AI-only aliases and deployed structures to their owner-facing technology level.')
    # This early check matters for both captured factories and lab overrides.
    anchor='TechnoTypeClass const * ttype = (TechnoTypeClass const *)type;\n\n\tif (!forced) {'
    change('src/house.cpp', anchor,anchor.replace('if (!forced) {','''if (MO_AboveTechLimit(ttype,Control.TechLevel)) return 0;
    if (!forced) {'''), 'do not let prerequisites or a captured factory bypass a selected cap.')
    after('house','bool HouseClass::AI_Has_Prerequisites(TechnoTypeClass const * type, DynamicVectorClass<BuildingTypeClass const *> & owned, int ownedcount) const\n{',
          '''    if (MO_AboveTechLimit(type,Control.TechLevel)) return false;''',
          'filter buildings and units above the cap in AI prerequisite planning.')
    marker='!b->CanAIBuildThis || b->Level > Control.TechLevel)'
    change('src/house.cpp',marker,marker[:-1]+' || MO_AboveTechLimit(b,Control.TechLevel))',
           'exclude hidden over-level building variants from the initial AI build order.')
    # Preserve the losing-side recovery MCV and replacement miner. An
    # ordinary unit crate cannot smuggle a late-game tank into an early era.
    marker='if (Rule->UnitCrateType != NULL) {'
    change('src/cell.cpp', marker, '''const bool recovery = utp != NULL && Rule->UnitCrateType == NULL;
                '''+marker, 'identify scripted recovery rewards before choosing an ordinary unit crate.')
    marker='if (utp != NULL) {\n\t\t\t\t\tUnitClass * goodie_unit = (UnitClass *)utp->Create_One_Of(object->House);'
    change('src/cell.cpp', marker, '''if (utp && !recovery && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)) {
                    const int cap=object->House->Control.TechLevel;
                    if (cap>=2 && cap<10 && utp->Level>cap) {
                        powerup=CRATE_MONEY;
                        data=Powerups::Arguments[powerup];
                        goto crate_money;
                    }
                }
                '''+marker, 'convert over-level vehicle crates to a normal cash reward without re-rolling.')
