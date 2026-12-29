# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep explicit and random skirmish choices in step with the loaded country list."""
def integrate(change):
    dialog = 'src/gdlgsupp.cpp'
    session = 'src/session.cpp'
    helper = """
static bool MO_PlayableCountry(int index)
{
    if (index < 0 || index >= HouseTypes.Count()) return false;
    HouseTypeClass *type = HouseTypes[index];
    return type && type->House == index && type->IsMultiplay &&
           !type->IsMultiplayPassive && *type->UIName;
}
"""
    for file, anchor in [(dialog, '// FUNCTION: GAMEMD 0x004E3560'),
                         (session, '// FUNCTION: GAMEMD 0x0069B670')]:
        change(file, anchor, helper+'\n'+anchor, 'use the active multiplayer country list for side selection.')
    change(session, '#include "session.h"', '#include "session.h"\n#include "houstype.h"', 'read the loaded country list for random selection.')
    change(dialog, 'type && type->IsMultiplay && type->House > -3 && type->House <= 9 && *type->UIName',
           'MO_PlayableCountry(i)', 'show all playable countries including the last two Foehn entries.')
    old='if (selection < -3 || selection > 9)'
    change(dialog,old,'if (selection < -3 || (selection >= 0 && !MO_PlayableCountry(selection)))',
               'accept valid extended countries in the selector and preview.')
    change(dialog, 'if (side == -2) return StringTable::LoadString("STT:PlayerSideRandom"',
           'if (MO_PlayableCountry(side)) return HouseTypes[side]->UIName;\n\tif (side == -2) return StringTable::LoadString("STT:PlayerSideRandom"',
           'show the actual country name for each multiplayer selection.')
    change(session, 'return Scen->RandomNumber(0, 9);', '''int count = 0;
    for (int i = 0; i < HouseTypes.Count(); ++i)
        if (MO_PlayableCountry(i)) ++count;
    if (!count) return 0;
    int pick = Scen->RandomNumber(0, count - 1);
    for (int country = 0; country < HouseTypes.Count(); ++country)
        if (MO_PlayableCountry(country) && pick-- == 0) return country;
    return 0;''', 'sample all eligible countries with one synchronized draw.')
    change(session, '= Scen->RandomNumber(0, 9);', '= FUN_0069B670();', 'use the same pool for random players and fallback slots.')

    load = 'src/ldprgmgr.cpp'
    change(load, '#include "ccini.h"', '#include "ccini.h"\n#include "_rules.h"\n#include "houstype.h"',
           'read country loading metadata from active rules.')
    marker='static void Background_Name(char * name, int country)'
    change(load,marker,'''static bool MO_LoadField(int country, char const *key, char *value, int size)
{
    if (!RuleINI || Is_Observer() || country < 0 || country >= HouseTypes.Count() || !HouseTypes[country]) return false;
    return RuleINI->Get_String(HouseTypes[country]->Name(),key,"",value,size) && *value;
}

static wchar_t const *MO_LoadText(int country, char const *key, wchar_t const *fallback)
{
    char label[128];
    if (MO_LoadField(country,key,label,sizeof(label))) {
        wchar_t const *text = StringTable::LoadString(label,NULL,__FILE__,__LINE__);
        if (text && *text) return text;
    }
    return fallback ? fallback : L"";
}

'''+marker, 'allow extended countries without indexing the retail-only loading table.')
    change(load,'''if (found == false) {
			Background_Name(name, country);''','''char palette[64];
        if (!found && MO_LoadField(country,"File.LoadScreen",name,sizeof(name)) &&
            MO_LoadField(country,"File.LoadScreenPAL",palette,sizeof(palette))) {
            FUN_0072B820(palette);
            drawer = FUN_0072B520();
            found = true;
        }
        if (found == false) {
            name[0] = 0;
			Background_Name(name, country);''','load the configured skirmish portrait and its matching palette.')
    change(load,'= Country_Name(country);','= MO_LoadText(country,"LoadScreenText.Name",Country_Name(country));',
           'show the active faction name in the loading screen.')
    change(load,'wcscpy(unit_name, Country_Unit_Name(country));',
           '''wchar_t const *special = MO_LoadText(country,"LoadScreenText.SpecialName",Country_Unit_Name(country));
            int n = 0;
            while (n < 127 && special[n]) { unit_name[n] = special[n]; ++n; }
            unit_name[n] = 0;''', 'handle absent or long special names without a null or unbounded copy.')
    change(load,'= Country_Brief(country);','= MO_LoadText(country,"LoadScreenText.Brief",Country_Brief(country));',
           'load the correct country briefing for all factions.')
