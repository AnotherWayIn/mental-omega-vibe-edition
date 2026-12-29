# SPDX-License-Identifier: GPL-3.0-or-later
"""Ares action 147 for the supplied campaign triggers."""
import re
from payload import sections


def integrate(change):
    protected = sorted(k for k, v in sections.items() if v.get('protecteddriver') == 'YES')
    assert protected and all(re.fullmatch(r'[A-Z0-9_]+', k) for k in protected)
    inc = '#include "taction.h"'
    change('src/taction.cpp', inc, inc + '\n#include "capmgr.h"\n#include "ccfile.h"\n#include "ccini.h"\n#include "inline.h"',
           'use campaign-specific driver protection and capture state.')
    hook = 'case 145: success = TAction_CENTER_ON_BASE(house, object, trig, cell); break;'
    change('src/taction.cpp', hook, r'''case 147: {
            if (Data.Value < -1 || Data.Value >= Houses.Count()) return false;
            HouseClass *owner = Data.Value == -1 ?
                House_From_HousesType(HouseTypeClass::From_Name("Special")) :
                Houses[Data.Value];
            if (!owner || !trig) { success = false; break; }
            // Some missions (including Eagle Fly Free) explicitly remove
            // protection from vehicles protected by the global rules.
            static char const *const protectedDrivers[] = {''' + ','.join(
                '"' + k + '"' for k in protected) + r'''};
            CCINIClass overrides;
            CCFileClass mapFile(Scen->ScenarioName);
            if (!overrides.Load(mapFile, true, false)) { success = false; break; }
            for (int moIndex = 0; moIndex < Technos.Count(); ++moIndex) {
                TechnoClass *t = Technos[moIndex];
                if (!t || t->RTTI != RTTI_UNIT || !t->IsActive || !t->IsDown || t->IsInLimbo ||
                    !t->House || !t->Tag || !t->Tag->Is_Trigger_Attached(trig) ||
                    t->Strength <= 0 || t->IsIronCurtained() || t->IsBeingWarpedOut()) continue;
                TechnoTypeClass const *type = t->Techno_Type_Class();
                if (!type || type->Natural || type->Organic) continue;
                bool immune = false;
                for (auto key : protectedDrivers) {
                    if (!stricmp(type->Name(), key)) { immune = true; break; }
                }
                if (overrides.Get_Bool(type->Name(), "ProtectedDriver", immune)) continue;
                FootClass *vehicle = (FootClass *)t;
                if (vehicle->MindControlledBy && vehicle->MindControlledBy->CaptureManager)
                    vehicle->MindControlledBy->CaptureManager->FreeUnit(vehicle);
                if (!vehicle->IsActive) continue;
                vehicle->Remove_From_Team();
                char driver[64] = {};
                overrides.Get_String(type->Name(), "Operator", "", driver, sizeof(driver));
                while (vehicle->Cargo.Is_Something_Attached()) {
                    FootClass *p = vehicle->RemoveFirstPassenger();
                    if (!p) break;
                    if (*driver && (!stricmp(driver, "_ANY_") ||
                                    !stricmp(driver, p->Techno_Type_Class()->Name()))) {
                        driver[0] = 0;
                        if (type->OpenTopped) vehicle->ExitedOpenTopped(p);
                        p->Transporter = NULL;
                        p->RegisterDestruction(NULL);
                        p->Delete_Me();
                        continue;
                    }
                    // Use the native unloading order, starting behind the carrier.
                    bool placed = false;
                    for (int offset = 0; offset < FACING_COUNT && !placed; ++offset) {
                        FacingType facing = (FacingType)((vehicle->PrimaryFacing.Current().Right_180().Round_To_8() + offset) & 7);
                        Cell dest = Adjacent_Cell(vehicle->PositionCell, facing);
                        if (!Map.In_Radar(dest) || Map[dest].IsUnderBridge ||
                            p->Can_Enter_Cell(&Map[dest], facing, vehicle->Get_Cell_Height(), NULL, true) != MOVE_OK) continue;
                        Coord pos(dest);
                        if (p->RTTI == RTTI_INFANTRY) pos = Map.Closest_Free_Spot(pos, false);
                        ++ScenarioInit;
                        placed = p->Unlimbo(pos, DirType(facing).As_Dir256());
                        --ScenarioInit;
                    }
                    if (placed) {
                        if (type->OpenTopped) vehicle->ExitedOpenTopped(p);
                        p->Transporter = NULL;
                        p->Assign_Target(NULL);
                        p->QueueMission(MISSION_GUARD, false);
                    } else {
                        p->Transporter = vehicle;
                        vehicle->AddPassenger(p);
                        break;
                    }
                }
                if (vehicle->House != owner) vehicle->Captured(owner, false);
                if (vehicle->IsActive && vehicle->House == owner) {
                    vehicle->Assign_Target(NULL);
                    vehicle->Assign_Destination(NULL, true);
                    vehicle->QueueMission(owner->Class->IsMultiplayPassive ? MISSION_SLEEP : MISSION_GUARD, true);
                    if (getenv("MO_DRIVERS_LOG") || getenv("MO_ACTION_LOG"))
                        fprintf(stderr, "mo-driver %s %s -> house %d\n", Scen->ScenarioName, type->Name(), (int)owner->HeapID);
                }
            }
            break;
        }
        ''' + hook, 'apply Kill Drivers Of to tagged vehicles with mission overrides and passenger ejection.')
