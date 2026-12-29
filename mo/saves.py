# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the MO native object stream separate from incompatible YR and preview saves."""

# "MO", native schema 4, revision 1. Bump on incompatible object changes.
VERSION=0x4d4f0401

def integrate(change):
    old='SpawnManagerClass::SpawnManagerClass(NoInitClass const & x) :\n\tAbstractClass(x),\n\tSpawnedNodes(),\n\tUpdateTimer(),\n\tSpawnTimer()'
    change('src/spawnmanager.cpp',old,
           old.replace('UpdateTimer()', 'UpdateTimer(x)').replace('SpawnTimer()', 'SpawnTimer(x)'),
           'preserve launch and respawn schedules when reconstructing a carrier or missile launcher.')
    old='TunnelLocomotionClass(NoInitClass const & x) : BASECLASS(x) {}'
    change('hdr/tunnel.h',old,old.replace('BASECLASS(x)', 'BASECLASS(x), DigTimer(x)'),
           'continue the saved phase of subterranean travel when restoring a digging unit.')
    change('src/partsys.cpp','Swizzle_Pointer(&Source);',
           'Swizzle_Pointer(&Source);\n\t\tSwizzle_Pointer(&OwnerHouse);',
           'restore the house credited for gas damage from the saved particle system before simulation resumes.')
    old='new (this) HoverLocomotionClass(NoInitClass());'
    change('src/hover.cpp',old,'''FacingClass const savedFacing=Facing;
        new (this) HoverLocomotionClass(NoInitClass());
        Facing=savedFacing;''',
           'restore hover vehicle facing, turn rate and rotation timer when loading a battle in motion.')
    old='DestroyAnim(x),\n\tDamageParticleSystems(),\n\tDestroyParticleSystems(),'
    change('src/techtype.cpp',old,old.replace('ParticleSystems()', 'ParticleSystems(x)'),
           'retain particle lists read by the base class across derived no-init constructors.')
    old='Init_Random();\n\tPlanning_Reset_State();'
    change('src/init.cpp',old,'if (!gameloaded) '+old,
           'do not replace the restored campaign random state with a new seed from the main menu.')
    old='new (this) ScenarioClass(NoInitClass());'
    change('src/scenario.cpp',old,'''// The nominal no-init constructor default-constructs Random2Class.
    Random2Class const loadedRandom=RandomNumber;
    new (this) ScenarioClass(NoInitClass());
    RandomNumber=loadedRandom;''',
           'retain the saved simulation random table instead of re-seeding it at load.')
    old='bool Load_Game(const char * file_name)\n{'
    change('src/saveload.cpp',old,'''static int moLoadUniqueID;
static unsigned char moLoadRandom[sizeof(Scen->RandomNumber)];
'''+old,'hold the saved scenario random state while rebuilding objects.')
    old='Scen->Load(stream);'
    change('src/saveload.cpp',old,old+'''
    moLoadUniqueID=Scen->UniqueID;
    memcpy(moLoadRandom,&Scen->RandomNumber,sizeof moLoadRandom);''',
           'capture the restored state before post-load initialization.')
    old='Get_All(stream, false);'
    change('src/saveload.cpp',old,'bool moLoaded = Get_All(stream, false);',
           'propagate failures when restoring the object stream.')
    old='link->Unlink_Stream(NULL);\n\n\tSwizzler.Reset();'
    change('src/saveload.cpp',old,old+'\n    if (!moLoaded) return false;\n    Scen->UniqueID=moLoadUniqueID;',
           'stop before entering a partially loaded match.')
    old='Post_Load_Game();'
    change('src/saveload.cpp',old,'''// The save serializes each subclass separately. Recombine the
    // global registry in original creation order before targeting resumes.
    for (int i=1; i<Technos.Count(); ++i) {
        TechnoClass *obj=Technos[i];
        int j=i;
        while (j>0 && obj && Technos[j-1] && Technos[j-1]->ID>obj->ID) {
            Technos[j]=Technos[j-1];
            --j;
        }
        Technos[j]=obj;
    }
    Post_Load_Game();''',
           'keep the live creation order when merging vehicle, infantry, building and aircraft saves.')
    old='Map.sub_657CE0();'
    change('src/saveload.cpp',old,old+'''
    memcpy(&Scen->RandomNumber,moLoadRandom,sizeof moLoadRandom);''',
           'exclude load-only random draws from ongoing gameplay.')
    tag=hex(VERSION)
    suffix='.MO%03X.sav'%(VERSION & 0xffff)
    change('src/mainloop.cpp','strcat(name, ".sav");',
           'strcat(name, "'+suffix+'");',
           'use a revision-specific campaign autosave name to preserve old saves on disk.')
    change('src/saveload.cpp','info.Set_Internal_Version(ExpectedGameVersion);',
           'info.Set_Internal_Version('+tag+');',
           'mark saves with the MO native layout revision, since armor and object arrays differ from retail.')
    change('src/loaddlg.cpp','savever.Get_Internal_Version() != ExpectedGameVersion',
           'savever.Get_Internal_Version() != '+tag,
           'treat other layouts as incompatible in the saved game list.')
    change('src/loaddlg.cpp','if (Read_File(fdata, &ff) == true) {',
           'if (Read_File(fdata, &ff) == true && !fdata->Old) {',
           'keep the selected row aligned with the file list when older saves are hidden.')
    place='if (!Get_Savefile_Info(file_name, &info)) {'
    change('src/saveload.cpp',place,
           'if (!Get_Savefile_Info(file_name, &info) || info.Get_Internal_Version() != '+tag+') {\n'
           '        fprintf(stderr,"native-save: unreadable or incompatible save revision\\n");',
           'reject an incompatible save before clearing or deserializing the running scenario.')

    # A drone guarding from outside the map can cache Map's shared
    # InvalidCell sentinel as a return location. It is not a saved cell.
    # Older native saves can contain this expired optional reference.
    # Resolve all valid addresses before falling back to the no-target path.
    change('src/techno.cpp','ArchivedTarget = target;',
           'ArchivedTarget = target==&InvalidCell ? NULL : target;',
           'keep the map placeholder out of archived return destinations.')
    marker='void UnitClass::Assign_Destination(AbstractClass * target, bool immediate)'
    change('src/unit.cpp',marker,'''bool MO_ExpiredDestination(void *field) {
    for (int i=0;i<Units.Count();++i) {
        UnitClass *u=Units[i];
        if (u && field==(void *)&u->ArchivedTarget) {
            if (getenv("MO_SAVE_LOG"))
                fprintf(stderr,"mo-save expired unit destination index %d\\n",i);
            return true;
        }
    }
    return false;
}

'''+marker,'identify the optional archived unit waypoint by its field address in live units.')
    marker='ra2port_swizzle_unmatched(req_id, request_entry->Pointer, &PointerTable[0], PointerTable.Count());'
    change('src/swizzle.cpp',marker,'''extern bool MO_ExpiredDestination(void *);
                if (!MO_ExpiredDestination(request_entry->Pointer))
                    '''+marker,'discard a vanished optional unit destination while requiring every other object reference to resolve.')

    # These arrays are static scratch space in DisplayClass. Neither
    # address belongs to the object stream. Rebuild them after swizzling.
    marker='new (this) MouseClass(NoInitClass());'
    change('src/mouse.cpp', marker,marker+'''
        CursorSize=NULL;
        CurrentFoundationCopy_Data=NULL;
        Swizzle_Pointer(&CurrentBuildingCopy);
        Swizzle_Pointer(&CurrentBuildingTypeCopy);''',
           'drop process-local outline pointers and resolve a pending placement event on load.')
    marker='Map.Init_IO();'
    change('src/saveload.cpp',marker,'''if (Map.PendingObject && Map.PendingObjectPtr) {
        Map.Set_Cursor_Shape(Map.PendingObject->Occupy_List(true));
        if (getenv("MO_SAVE_LOG")) fprintf(stderr,"mo-save restored placement cursor\\n");
    }
    if (Map.CurrentBuildingCopy && Map.CurrentBuildingTypeCopy) {
        Map.FUN_004A8D50(Map.CurrentBuildingTypeCopy->Occupy_List(true));
        if (getenv("MO_SAVE_LOG")) fprintf(stderr,"mo-save restored pending foundation\\n");
    }
    '''+marker,'restore placement highlighting from the resolved building type when reloading mid-construction.')
    change('src/display.cpp','memcpy(_list, list, sizeof(_list));','''unsigned moCount=0;
        while (moCount+1<sizeof(_list)/sizeof(_list[0]) && list[moCount]!=REFRESH_EOL) {
            _list[moCount]=list[moCount];
            ++moCount;
        }
        _list[moCount]=REFRESH_EOL;''',
        'copy placement footprints only up to the terminating cell instead of reading past smaller foundations.')
    marker='new (this) RocketLocomotionClass(NoInitClass());'
    change('src/rocket.cpp',marker,'''auto const moTrailerTimer=TrailerTimer;
        '''+marker+'''
        TrailerTimer=moTrailerTimer;''',
        'retain the exhaust timer of a rocket already in flight across the no-init constructor.')

    # CellClass's no-init constructor unconditionally sets the movement
    # category to land. A wall which becomes passable must still notify
    # its neighbors when it falls, including after a save and restart.
    marker='new (this) CellClass(NoInitClass());'
    change('src/cell.cpp',marker,'''auto const moSavedPassability=Passability;
        '''+marker+'''
        Passability=moSavedPassability;''',
        'preserve wall and terrain passability for subsequent destruction and pathfinding updates.')

    from pathlib import Path
    routes=Path(__file__).with_name('routes.inc').read_text()
    marker='bool Put_All(IStream * stream, int save_net);'
    change('src/saveload.cpp',marker,routes+'\n'+marker,
           'keep ordered hierarchical movement edges in an optional native save stream.')
    marker='content.Release();'
    change('src/saveload.cpp',marker,marker+'\n    if (!result || !MO_RouteState(storage,true)) return false;',
           'write the active map routes alongside the existing game stream.')
    marker='Scen->UniqueID=moLoadUniqueID;'
    change('src/saveload.cpp',marker,marker+'\n    if (!MO_RouteState(storage,false)) return false;',
           'restore dynamic route order before any unit searches for another path.')

    marker='new (this) TiberiumClass(NoInitClass());'
    change('src/tiberium.cpp',marker,'''auto const savedSpreadTimer=SpreadTimer;
        auto const savedGrowthTimer=GrowthTimer;
        '''+marker+'''
        SpreadTimer=savedSpreadTimer;
        GrowthTimer=savedGrowthTimer;''',
           'retain elapsed ore growth and spread intervals when constructing saved resource definitions.')

    marker='int Count(void) const { return(ActiveCount); }'
    change('hdr/priority.h',marker,marker+'''
        T const * MO_HeapNode(int slot) const {
            return slot>0 && slot<=ActiveCount ? Heap[slot] : NULL;
        }''','allow reading active nodes in heap order without changing storage or queue priorities.')
    marker='bool Put_All(IStream * stream, int save_net);'
    change('src/saveload.cpp',marker,Path(__file__).with_name('ore.inc').read_text()+'\n'+marker,
           'store the current ore spread and growth queues with no raw pointers.')
    marker='if (!result || !MO_RouteState(storage,true)) return false;'
    change('src/saveload.cpp',marker,marker+'\n    if (!MO_OreState(storage,true)) return false;',
           'persist queued cells and eligibility separately from the original save.')
    marker='TiberiumClass::Init_Tiberium_Spread_System();'
    change('src/saveload.cpp',marker,marker+'\n    if (!MO_OreState(storage,false)) return false;',
           'restore saved ore priority and eligibility after allocating the map queues.')

    # The count of allocated nodes grows even when the active heap shrinks.
    # Rebuild at the array limit, before the next write can cross that limit.
    for kind,cell in [('Spread','cellptr->CellID'),('Growth','node->Element')]:
        for field in ('Nodes','State'):
            marker='delete '+kind+field+';'
            change('src/tiberium.cpp',marker,'delete [] '+kind+field+';',
                   'release ore cell arrays with the matching array deallocator.')
        check='if ('+kind+'Count >= Map_Cell_Count()) '
        marker=kind+'Nodes['+kind+'Count].Element = '+cell+';'
        change('src/tiberium.cpp',marker,check+'{ Recalc_'+kind+'(); return; }\n                    '+marker,
               'rebuild a fully used node array even when only a few ore cells remain queued.')
        marker=kind+'Nodes['+kind+'Count].Element = cell;'
        change('src/tiberium.cpp',marker,check+'return;\n        '+marker,
               'bound newly queued ore cells after a complete map rescan.')
