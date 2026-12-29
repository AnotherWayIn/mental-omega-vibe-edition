# SPDX-License-Identifier: GPL-3.0-or-later
"""Mixed paradrop flights in native reinforcement and landing code.

Run after powers.integrate. Aircraft, count and payload precedence follow
https://ares-developers.github.io/Ares-docs/new/superweapons/types/paradrop.html
"""


def integrate(change):
    def edit(unit, old, new, why):
        change('src/'+unit+'.cpp', old, new, why)

    edit('super','char paraTypes[256], paraNums[160], aircraft[48];','bool american;',
         'store scoped paradrop manifests separately from ordinary superweapon data.')
    edit('super','def.para=!stricmp(text,"ParaDrop") || !stricmp(text,"AmerParaDrop");',
         '''def.american=!stricmp(text,"AmerParaDrop");
            def.para=def.american || !stricmp(text,"ParaDrop");''',
         'keep the original American fallback roster separate from country defaults.')
    for tag,field in [('Types','paraTypes'),('Num','paraNums'),('Aircraft','aircraft')]:
        edit('super',f'MO_List(ini,key,"ParaDrop.{tag}",def.{field},sizeof def.{field});','',
             'read these keys with the per-plane overrides.')
    edit('super','MO_ReadRadii(ini);','MO_ReadRadii(ini);\n    MO_ReadParaDefaults(ini);',
         'layer the General, side and country flight defaults on scenario load and resume.')

    # Reuse the original map edge, scenario initialization and placement.
    # Hold the aircraft before Commence until its entire flight is ready.
    sig='int __fastcall Create_Paradrop_Planes(HouseClass * house, int air, int number, MissionType mission, AbstractClass * tarcom, AbstractClass * navcom, int passenger, int passengers)'
    core='static int MO_CreatePlanes('+sig.split('(',1)[1][:-1]+', AircraftClass **prepared)'
    edit('reinf',sig+'\n{',core+';\n'+sig+'''
{
    return MO_CreatePlanes(house,air,number,mission,tarcom,navcom,passenger,passengers,NULL);
}

AircraftClass *MO_PreparePlane(HouseClass *house,int air,AbstractClass *target) {
    AircraftClass *plane=NULL;
    MO_CreatePlanes(house,air,1,MISSION_PARADROP_APPROACH,target,NULL,-1,0,&plane);
    return plane;
}

'''+core+'\n{','allow custom manifests to use the original reinforcement aircraft creation path.')
    old='obj->Commence();\n\t}\n\treturn sub;\n}\n\n// FUNCTION: GAMEMD 0x0065E850'
    edit('reinf',old,'''if (prepared) {
            *prepared=(AircraftClass *)obj;
            (*prepared)->Passenger=true;
            return 1;
        }
        '''+old,'attach the mixed manifest before the aircraft starts its approach.')
    old='if (passenger->Paradrop(drop)) {'
    edit('aircraft',old,old+r'''
                    if (getenv("MO_AIRLIFT_LOG"))
                        fprintf(stderr,"mo-airdrop f%d plane %d %s id%d at %d,%d height %d left %d\n",
                            Frame,ID,passenger->Techno_Type_Class()->Name(),passenger->ID,drop.As_Cell().X,drop.As_Cell().Y,
                            (int)passenger->HeightAGL,Cargo.How_Many());''',
         'trace passengers only after the native terrain and parachute checks succeed.')
    old='IsFalling = false;\n\t\t\tPer_Cell_Process(PCP_END);'
    edit('object',old,old+r'''
            if (Parachute && Is_Foot() && !IsInLimbo && Strength>0 && getenv("MO_AIRLIFT_LOG"))
                fprintf(stderr,"mo-touchdown f%d %s id%d at %d,%d height %d\n",
                    Frame,Techno_Type_Class()->Name(),ID,Get_Coord().As_Cell().X,Get_Coord().As_Cell().Y,(int)HeightAGL);''',
         'distinguish touchdown on a playable cell from approach and descent in tests.')
    old='if (!CanFire() || !MO_FirePower(this,cell)) return false;'
    edit('super',old,r'''if (!CanFire() || !MO_FirePower(this,cell)) {
            if (getenv("MO_AIRLIFT_LOG") && moSW[Class->HeapID].para)
                fprintf(stderr,"mo-flight-rejected f%d %s at %d,%d ready %d shots %d\n",
                    Frame,Class->Name(),cell.X,cell.Y,(int)IsReady,MO_ShotsUsed(this));
            return false;
        }''','trace a refused airlift before any charge or shot is spent.')
