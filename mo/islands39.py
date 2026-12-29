# SPDX-License-Identifier: GPL-3.0-or-later
"""Give level-four Islands opponents a way to attack bases across water.

Use local map teams. They go through the normal ownership, zone, production,
credit and recruitment checks and cannot affect a subsequent land match.
"""
from pathlib import Path


def integrate(change):
    key = 'TeamTypeClass::Read_All(AIINI, SCOPE_GLOBAL);'
    change('src/scenario.cpp', key, '''if (BuildLevel==4 && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)
        && Session.MPGameMode && Session.MPGameMode->MPModeIndex==12) {
        // A shipyard is available but the main aircraft and amphibious
        // assault groups start at level five. Use the country's own armour.
        static const struct Landing {
            const char *country, *ship, *tank;
            int side;
        } groups[]={
            {"UnitedStates","LCRF","ETNK",1},{"Europeans","LCRF","MTNK",1},
            {"Pacific",NULL,"KTNK",1}, // crosses the channel under its own power
            {"USSR","SAPC","HTNK",2},{"Latin","SAPC","JTNK",2},{"Chinese","SAPC","CTNK",2},
            {"PsiCorps","YHVR","LTNK",3},{"ScorpionCell","YHVR","QTNK",3},{"Headquaters","YHVR","STNK",3},
            {"Guild1","SEAT","CYCL",4},{"Guild2","SEAT","DRACO",4},{"Guild3","SEAT","ROACH",4}
        };
        const char *landing="V39LAND", *hover="V39HOVER";
        ini.Put_String("ScriptTypes",landing,landing);
        ini.Put_String(landing,"Name","Unload armour at enemy base");
        ini.Put_String(landing,"0","14,0"); // board the transport
        ini.Put_String(landing,"1","53,0"); // approach the enemy by water
        ini.Put_String(landing,"2","8,2");  // unload and release the ship
        ini.Put_String(landing,"3","0,2");  // attack structures
        ini.Put_String(landing,"4","0,1");
        ini.Put_String("ScriptTypes",hover,hover);
        ini.Put_String(hover,"Name","Amphibious armour");
        ini.Put_String(hover,"0","0,2");
        ini.Put_String(hover,"1","0,1");
        int n=0;
        for (const Landing &group:groups) {
            char team[16],force[16],trigger[16],value[192];
            sprintf(team,"V39L%02d",n);
            sprintf(force,"V39F%02d",n);
            sprintf(trigger,"V39R%02d",n++);
            ini.Put_String("TaskForces",force,force);
            ini.Put_String(force,"Name","Island armour");
            ini.Put_String(force,"Group","-1");
            if (group.ship) {
                sprintf(value,"1,%s",group.ship);
                ini.Put_String(force,"0",value);
            }
            sprintf(value,"3,%s",group.tank);
            ini.Put_String(force,group.ship?"1":"0",value);
            ini.Put_String("TeamTypes",team,team);
            ini.Put_String(team,"Name","Beachhead");
            ini.Put_String(team,"TaskForce",force);
            ini.Put_String(team,"Script",group.ship?landing:hover);
            ini.Put_String(team,"Max","1");
            ini.Put_String(team,"Priority","60");
            ini.Put_String(team,"Group","-1");
            ini.Put_String(team,"TechLevel","4");
            ini.Put_String(team,"Full","yes");
            ini.Put_String(team,"Autocreate","yes");
            ini.Put_String(team,"Recruiter","yes");
            ini.Put_String(team,"AreTeamMembersRecruitable","no");
            ini.Put_String(team,"Suicide","yes");
            ini.Put_String(team,"OnlyTargetHouseEnemy","yes");
            if (group.ship) ini.Put_String(team,"TransportsReturnOnUnload","yes");
            sprintf(value,"Beachhead,%s,%s,4,-1,<none>,0000000000000000000000000000000000000000000000000000000000000000,160,100,160,1,0,%d,0,<none>,1,1,1",
                    team,group.country,group.side);
            ini.Put_String("AITriggerTypes",trigger,value);
            ini.Put_String("AITriggerTypesEnable",trigger,"yes");
        }
    }
    ''' + key, 'let Islands opponents recruit affordable naval landings at the shipyard era.')

    # The Opus, Draco and Cyclops can carry a passenger. They are cargo
    # here, never the group's boarding destination or returning transport.
    unit = 'src/team.cpp'
    marker = 'void TeamClass::TMission_LOAD(TeamMissionClass * mission, bool)\n{'
    helper = Path(__file__).with_name('landing39.inc').read_text()
    change(unit,marker,helper+'\n'+marker.replace('bool)','bool entering)')+'''
    const bool landing=MO_LandingOrder(Class);
    if (landing && entering) TimeOut=50*TICKS_PER_SECOND;''',
           'identify the level-four landing formation and its boarding time.')
    marker = 'if (trans->HasAnyLink()) {\n\t\treturn;\n\t}'
    change(unit,marker,'''if (landing && TimeOut==0) {
        TimeOut=50*TICKS_PER_SECOND;
        if (MO_RegroupForBoarding(trans,Member)) return;
    }
    '''+marker, 'give stalled loading teams room to board outside a congested factory.')
    marker = 'Find_Gathering_Cell(there, dir, leader, cell);'
    change(unit,marker,'''if (MO_LandingOrder(Class)) {
            cell=MO_LandingSite(enemy,leader,there.As_Cell());
            if (cell==CELL_NONE) {
                IsNextMission=true;
                return;
            }
        } else '''+marker,'land armoured teams near remaining structures even if the original yard is gone.')
    marker = 'if (unit->Techno_Type_Class()->Max_Passengers() > 0 && unit->Cargo.How_Many() < unit->Techno_Type_Class()->Max_Passengers()) {'
    change(unit,marker,marker.replace('if (unit','if ((!landing || unit->TClass->Naval) && unit'),
           'load the assault tanks into the landing craft, including tanks with passenger seats.')
    marker = 'if (unit->TClass->Max_Passengers() == 0 || (transportisaircraft && unit->RTTI != RTTI_AIRCRAFT)) {'
    change(unit,marker,'''if ((!unit->TClass->Naval && MO_LandingOrder(Class)) ||
                unit->TClass->Max_Passengers() == 0 || (transportisaircraft && unit->RTTI != RTTI_AIRCRAFT)) {''',
           'keep the assault group on the shore when the landing craft returns for another trip.')
    marker='if (_Is_It_Playing(unit)) {\n\t\t\tif (unit->Cargo.Is_Something_Attached()) {'
    change(unit,marker,'''if (_Is_It_Playing(unit) && (!MO_LandingOrder(Class) || unit->TClass->Naval)) {
            // Wait for the boat's last unload order to finish. Otherwise
            // closing the door can replace the return trip with guard.
            if (MO_LandingOrder(Class) && !unit->Cargo.Is_Something_Attached() &&
                (unit->Get_Mission()==MISSION_UNLOAD || unit->MissionQueue==MISSION_UNLOAD))
                finished=false;
            if (unit->Cargo.Is_Something_Attached()) {''',
           'unload the landing craft without ejecting the vehicles’ own crews.')
    marker='if (Class->TransportsReturnOnUnload) {\n\t\t\t\t\tRemove(unit);\n\t\t\t\t\tunit->Assign_Target(NULL);\n\t\t\t\t\tunit->Assign_Destination(unit->ArchiveTarget);'
    change(unit,marker,'''if (Class->TransportsReturnOnUnload) {
                    // The original pickup point may have become blocked or
                    // been cleared by the move to the beach. Select reachable
                    // open ground at the current friendly base for reuse.
                    Cell home=CELL_NONE;
                    if (MO_LandingOrder(Class)) {
                        Coord base=unit->House->FUN_0050DF30();
                        if (base!=COORD_NONE) home=MO_LandingSite(unit->House,unit,base.As_Cell());
                    }
                    Remove(unit);
                    // Joining the task force reserves every member against
                    // recruitment. Only the empty ship leaves that force.
                    // Make it available to the next assault once it is idle.
                    if (MO_LandingOrder(Class)) unit->IsAutocreateRecruitable=true;
                    unit->Assign_Target(NULL);
                    unit->Assign_Destination(home!=CELL_NONE ? &Map[home] : unit->ArchiveTarget);''',
           'send the empty craft back to a reachable pickup cell near friendly production.')
    # A landing craft and several tanks can share a pickup cell. Cell_Unit
    # and its first successor can both be other tanks. In that case the
    # boarding tank used to fall back to guard with a stale radio link.
    # Leave all normal size, cargo, ownership and permission checks in place.
    marker='if (Get_Mission() == MISSION_ENTER && techno != NULL && techno != this && Get_Cell() == techno->Get_Cell() && ContainsLink(techno) && techno->Techno_Type_Class()->MaxPassengers > 0) {'
    change('src/unit.cpp',marker,'''extern bool MO_LandingOrder(TeamTypeClass const *);
        if (Get_Mission()==MISSION_ENTER && whom && whom!=techno && whom->RTTI==RTTI_UNIT &&
            Team && Team==((UnitClass *)whom)->Team && MO_LandingOrder(Team->Class) &&
            whom->IsActive && !whom->IsInLimbo && whom->IsDown && whom->Strength>0 &&
            whom->Techno_Type_Class()->Naval && whom->IsOnBridge==IsOnBridge &&
            whom->Get_Cell()==cell && whom->ContainsLink(this)) {
            techno=whom;
            if (getenv("MO_ERA_LOG")) fprintf(stderr,"mo-landing: crowded pickup %d at %d,%d\\n",int(Frame),int(cell.X),int(cell.Y));
        }
        '''+marker,'use the linked landing craft when several waiting tanks occupy the pickup cell.')
