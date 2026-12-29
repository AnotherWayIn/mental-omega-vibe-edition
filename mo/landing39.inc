// SPDX-License-Identifier: GPL-3.0-or-later
// The boarding timer belongs to the team and is part of the normal save
// stream and multiplayer checksum. No per-frame or machine-local clock.
bool MO_LandingOrder(TeamTypeClass const *group)
{
    // These local team and script IDs are made only at L4 on Islands.
    // A loaded game must not consult a later lobby's chosen map or cap.
    return group && group->Script && !strncmp(group->IniName,"V39L",4) &&
        !stricmp(group->Script->IniName,"V39LAND") &&
        (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX);
}

static bool MO_RegroupForBoarding(FootClass *boat,FootClass *members)
{
    // A blocked passenger sometimes falls back to guard without releasing
    // the radio link. Only clear an expired contact with our own idle
    // passenger. Never interrupt a live docking order or touch its cargo.
    if (!boat || boat->Get_Mission()!=MISSION_GUARD || boat->MissionQueue!=MISSION_NONE) return false;
    if (boat->HasAnyLink()) {
        for (FootClass *tank=members;tank;tank=tank->Member) {
            if (tank==boat || tank->TClass->Naval || !_Is_It_Playing(tank) ||
                !boat->ContainsLink(tank) || tank->Get_Mission()!=MISSION_GUARD ||
                tank->MissionQueue!=MISSION_NONE) continue;
            boat->Transmit_Message(RADIO_OVER_OUT,tank);
            break;
        }
        if (boat->HasAnyLink()) return false;
    }
    // Move to clear ground in the passenger's land zone so that there
    // is room to approach from all eight directions.
    for (FootClass *tank=members;tank;tank=tank->Member) {
        if (tank==boat || tank->TClass->Naval || !_Is_It_Playing(tank)) continue;
        Cell pos=tank->Center_Coord().As_Cell();
        MZoneType zoneType=tank->TClass->MZone;
        int zone=Map.Get_Cell_Zone(&pos,zoneType,tank->IsOnBridge);
        if (zone<0 || zone==0xffff) continue;
        Cell area=Map.Nearby_Location(pos,SPEED_TRACK,zone,zoneType,false,Point2D(3,3));
        if (area==CELL_NONE) continue;
        Cell target(area.X+1,area.Y+1);
        if (!Map.In_Radar(target)) continue;
        boat->Assign_Target(NULL);
        boat->QueueMission(MISSION_MOVE,false);
        boat->Assign_Destination(&Map[target]);
        if (getenv("MO_ERA_LOG")) fprintf(stderr,"mo-landing: pickup %d at %d,%d\n",int(Frame),int(target.X),int(target.Y));
        return true;
    }
    return false;
}

// Once a yard has been packed up or destroyed, the next wave must still
// cross the channel. Prefer active factories over outlying defenses and
// choose land that is open to both the hovercraft and tracked vehicles.
static Cell MO_LandingSite(HouseClass *enemy,FootClass *boat,Cell center)
{
    int rank=0;
    for (int i=0;i<Buildings.Count();++i) {
        BuildingClass *b=Buildings[i];
        if (!b || b->House!=enemy || !b->IsActive || b->IsInLimbo || !b->IsDown ||
            b->Strength<=0 || b->Class->IsWall || b->Class->Naval) continue;
        int priority=b->Class->IsConstructionYard ? 3 : b->Class->IsWeaponsFactory ? 2 : 1;
        if (priority>rank) {
            rank=priority;
            center=b->Center_Coord().As_Cell();
        }
        if (rank==3) break;
    }
    MZoneType route=boat->TClass->MZone;
    Cell origin=boat->Center_Coord().As_Cell();
    int zone=Map.Get_Cell_Zone(&origin,route,boat->IsOnBridge);
    Cell exit=Map.Nearby_Location(center,SPEED_TRACK,zone,route,false,Point2D(2,2));
    if (exit==CELL_NONE) exit=Map.Nearby_Location(center,SPEED_TRACK,zone,route);
    if (getenv("MO_ERA_LOG")) fprintf(stderr,"mo-landing: %s %d rank %d at %d,%d\n",
        enemy==boat->House ? "return" : "approach",int(Frame),rank,int(exit.X),int(exit.Y));
    return exit;
}
