# SPDX-License-Identifier: GPL-3.0-or-later
"""Implement the supplied map editor's KeepAlive building condition (event 88).

Low Rider uses separate checks for the two Confederation bases. An unknown
event otherwise falls through to true, starting the victory timer at briefing.
"""


def integrate(change):
    # Count deployed buildings directly. Both score counters exclude DontScore,
    # but a mission can explicitly set KeepAlive=yes even on those types.
    rules = 'src/rules.cpp'
    change(rules,'#include "builtype.h"','#include "builtype.h"\n#include "building.h"',
           'check live mission structures rather than score counters.')
    anchor = 'void RulesClass::Initialize(CCINIClass & ini)\n{'
    change(rules, anchor, r'''static DynamicVectorClass<int> moBuildingSurvival;

bool MO_HasMissionBuildings(HouseClass const *owner)
{
    for (int j = 0; j < owner->Buildings.Count(); ++j) {
        const BuildingClass *b = owner->Buildings[j];
        if (!b || !b->Class || b->IsInLimbo || !b->IsActive || b->Strength <= 0) continue;
        int i = b->Class->HeapID;
        int flag = i >= 0 && i < moBuildingSurvival.Count() ? moBuildingSurvival[i] : 0;
        if (flag > 0 || (flag == 0 && !b->Class->IsInsignificant && !b->Class->DontScore))
            return true;
    }
    return false;
}

''' + anchor + '''
    moBuildingSurvival.Clear();''',
           'reset the per-building KeepAlive overrides when starting a new ruleset.')
    anchor = 'BuildingTypes[bindex]->Read_INI(ini);'
    change(rules, anchor, anchor + '''
        if (bindex == moBuildingSurvival.Count()) moBuildingSurvival.Add(0);
        const char *section = BuildingTypes[bindex]->Name();
        if (bindex < moBuildingSurvival.Count() && ini.Is_Present(section, "KeepAlive"))
            moBuildingSurvival[bindex] = ini.Get_Bool(section, "KeepAlive") ? 1 : -1;''',
           'layer the base, mode and local scenario KeepAlive settings in the same order as other building options.')
    events = 'src/tevent.cpp'
    anchor = 'case TEVENT_GAME_TIME:\n\t\t\tif (Data.Value > (Frame / TICKS_PER_SECOND))'
    change(events, anchor, r'''case 88: {
            // Player @ A to H use starts 4475..4482. Two houses can have the
            // same country, so use the same start lookup as trigger actions.
            extern bool __fastcall FUN_00510F60(int);
            extern HouseClass * __fastcall FUN_00510ED0(int);
            extern bool MO_HasMissionBuildings(HouseClass const *);
            HouseClass *target = FUN_00510F60(Data.Value)
                ? FUN_00510ED0(Data.Value) : HouseClass::FindByCountryIndex(Data.Value);
            if (!target) return false;
            const bool gone = !MO_HasMissionBuildings(target);
            if ((Frame % 150 == 0 || gone) && getenv("MO_EVENT_LOG"))
                fprintf(stderr, "mo-event 88 f%d player %d h%d gone %d\n",
                        Frame, Data.Value, (int)target->HeapID, gone);
            return gone;
        }
        ''' + anchor, 'wait until the specified house loses its last KeepAlive building.')
    anchor = 'case TEVENT_THIEVED:\n\t\tcase TEVENT_PLAYER_ENTERED:'
    change(events, anchor, 'case 88:\n\t\t' + anchor, 'retain event 88 as a numeric house condition.')
    anchor = 'case TEVENT_GAME_TIME:\n\t\tcase TEVENT_TIME:'
    change(events, anchor, 'case 88:\n\t\t' + anchor,
           'poll survival even when there is no timer or attached object on this trigger.')


def _check_low_rider():
    """Check the local trigger data and expected opening for the LAN regression."""
    import re
    from content import game
    from payload import sections

    original = (game / 'MapsMO/Cooperative/coop_ala.map').read_text(encoding='latin1')
    assert 'COOPWIN03=3,88,0,4477,88,0,4478,13,0,5' in original
    buildings = original.split('[Structures]\n', 1)[1].split('\n[', 1)[0]
    tags = {4477: '01000005', 4478: '01000007'}
    for difficulty in ('Easy', 'Medium', 'Hard'):
        overlay = (game / f'INI/Map Code/Co-Op {difficulty}.ini').read_text(encoding='latin1')
        ignored = set(re.findall(r'(?im)^\[(\w+)\]\nKeepAlive=no$', overlay))
        assert {'NALASR', 'NAFLAK'} <= ignored
        for player, tag in tags.items():
            assert f'{int(tag) - 1:08}=1,14,0,{player},0,0,0,0,A' in original
            owned = {line.split(',')[1] for line in buildings.splitlines() if f',{tag},' in line}
            alive = {name for name in owned - ignored
                     if sections[name].get('keepalive') != 'NO'
                     and sections[name].get('insignificant') != 'YES'
                     and sections[name].get('dontscore') != 'YES'}
            assert {'NAPOWR', 'NAREFN', 'NAWEAP'} <= alive
            assert not {'NALASR', 'NAFLAK', 'CAMISC06'} & alive
            print(f'Low Rider {difficulty} player {player} starts with {len(alive)} survival building types')


if __name__ == '__main__':
    _check_low_rider()
