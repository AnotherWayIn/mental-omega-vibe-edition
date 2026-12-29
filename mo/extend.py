# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply native MO engine extensions through the upstream source generator."""
from pathlib import Path
import json
p=Path('yr/fixups.json')
j=json.loads(p.read_text())
rows=j['fixups']
rows[:]=[r for r in rows if not r.get("why","").startswith("Mental Omega 3.3.6: ")]
def change(file,old,new,why):
    item={'file':file,'old':old,'new':new,'why':'Mental Omega 3.3.6: '+why}
    if item not in rows:rows.append(item)
for table in ['ChargerBarrels','ChargerTurrets']:
    change('hdr/objtype.h',table+'[18]',table+'[64]','the largest vehicle has 56 turret slots.')
change('src/objtype.cpp','index < 18;', 'index < 64;', 'initialize and release all turret and barrel slots.')
change('hdr/techtype.h','MAX_WEAPONS = 18','MAX_WEAPONS = 64','provide space for the full 56-weapon loadout.')
change('src/techno.cpp','which < 18)', 'which < TechnoTypeClass::MAX_WEAPONS)', 'allow the extended set of weapons.')
change('src/techtype.cpp','TurretCount(0),','TurretCount(0), WeaponCount(0),','initialize the count before reading type-specific options.')
change('src/techtype.cpp','WeaponCount = ini.Get_Int(IniName, "WeaponCount", WeaponCount);','''WeaponCount = ini.Get_Int(IniName, "WeaponCount", WeaponCount);
        if (WeaponCount < 0 || WeaponCount > MAX_WEAPONS || TurretCount < 0 || TurretCount > MAX_WEAPONS) return false;''','reject unsupported loadouts before writing arrays.')
text=Path('vendor/ra2-decomp/src/techtype.cpp').read_text(encoding='latin1')
start=text.index('if (Palette_Scheme_Count() > 1)')
change('src/techtype.cpp',text[start:text.index('}',start)+1], '// Each unique named palette has its own SchemeLibrary entry.', 'retain all per-type palettes in the dynamically allocated theme library.')
from groups import integrate
integrate(change)
import cameos
cameos.integrate(change)
change("src/object.cpp","if (Class_Of()->UseLineTrail) {","if (Class_Of() != NULL && Class_Of()->UseLineTrail) {","spotlights have no ObjectType and cannot create a type-specific line trail.")
change("src/house.cpp","int counter[100];","int counter[1024]; if (UnitTypes.Count() > 1024 || AircraftTypes.Count() > 1024 || InfantryTypes.Count() > 1024) return TICKS_PER_SECOND;","allocate type counters, priorities and candidate lists for the larger mod rosters.")
import pings, hud, world, ground, poses, scenery, vehicles, frames, spawn_cost
pings.integrate(change)
hud.integrate(change)
world.integrate(change)
ground.integrate(change)
poses.integrate(change)
scenery.integrate(change)
vehicles.integrate(change)
frames.integrate(change)
spawn_cost.integrate(change)
from graphics19 import shroud
shroud.integrate(change)
import reconnect
reconnect.integrate(change)
import sessions
sessions.integrate(change)
import spawn
spawn.integrate(change)
import armor
armor.integrate(change)
import payload
payload.integrate(change)
import events
events.integrate(change)
import superweapons
superweapons.integrate(change)
import crew
crew.integrate(change)
import academy
academy.integrate(change)
import powers
powers.integrate(change)
import airlift
airlift.integrate(change)
import cannon
cannon.integrate(change)
import seeker
seeker.integrate(change)
import delivery
delivery.integrate(change)
import healing
healing.integrate(change)
import emp
emp.integrate(change)
import effects
effects.integrate(change)
import campaign_data
campaign_data.integrate(change)
import mission_fixes, saves
mission_fixes.integrate(change)
saves.integrate(change)
import actions, drivers
actions.integrate(change)
drivers.integrate(change)
import mission_armor
mission_armor.integrate(change)
import airburst
airburst.integrate(change)
import maintenance, prerequisites
maintenance.integrate(change)
prerequisites.integrate(change)
import target_ai
target_ai.integrate(change)
import foundations
foundations.integrate(change)
import production_voice
production_voice.integrate(change)
import menu_actions
menu_actions.integrate(change)
import visual_hooks
visual_hooks.integrate(change)
import faction_choices
faction_choices.integrate(change)
import production_rules
production_rules.integrate(change)
import scrolling
scrolling.integrate(change)
import lan_sync
lan_sync.integrate(change)
import retina_controls
retina_controls.integrate(change)
retina_controls.sidebar(change)
import tab33
tab33.integrate(change)
import pacing33
pacing33.integrate(change)
import animation34
animation34.integrate(change)
import scenario34
scenario34.integrate(change)
import lan_pacing
lan_pacing.integrate(change)
import map_catalog37, map_menu37
map_catalog37.integrate(change)
map_menu37.integrate(change)
import map_special37
map_special37.integrate(change)
import mission_event37, mission_lobby37
mission_event37.integrate(change)
mission_lobby37.integrate(change)
import lan_join, save_dialog39, era39
lan_join.integrate(change)
save_dialog39.integrate(change)
era39.integrate(change)
import lan_responsive39
lan_responsive39.integrate(change)
import foehn39
foehn39.integrate(change)
import islands39
islands39.integrate(change)
import catalog39
catalog39.integrate(change)
p.write_text(json.dumps(j,indent=1,ensure_ascii=False)+'\n')
