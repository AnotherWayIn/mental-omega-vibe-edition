# SPDX-License-Identifier: GPL-3.0-or-later
"""Read transport admission, operator and power settings from the active scenario."""

def integrate(change):
    def patch(unit,old,new,why):
        change('src/'+unit+'.cpp',old,new,why)

    old='void MO_ResetSupers() {'
    patch('super',old,CREW+'\n'+old+'\n    memset(moCrew,0,sizeof moCrew);',
          'reset vehicle operator, passenger, power and theft overrides with the scenario.')
    old='void MO_ReadSupers(CCINIClass &ini) {'
    patch('super',old,old+'\n    MO_ReadCrew(ini);',
          'overlay transport rules from the mission and rebuild them on reload.')
    old='void UnitClass::AI(void)\n{'
    patch('unit',old,old+'''
    extern void MO_CheckCrew(UnitClass *);
    MO_CheckCrew(this);''','check crew and power before accepting movement or firing.')
    old='if (HeightAGL > 208) {\n\t\t\tKill_Cargo(source);'
    patch('unit',old,'''extern int MO_PassengerChance(UnitTypeClass const *, int);
        int const moRank=Veterancy.Is_Elite()?2:Veterancy.Is_Veteran()?1:0;
        int const moChance=MO_PassengerChance(Class,moRank);
        if (HeightAGL > 208 && moChance<0) {
            Kill_Cargo(source);''',
          'use the transport rank and current mission override for passenger survival.')
    old='if (!Class->Crashable) {\n\t\t\twhile (Cargo.Is_Something_Attached())'
    patch('unit',old,old.replace('!Class->Crashable','!Class->Crashable || moChance>=0'),
          'allow passengers of a configured crashing transport to use parachutes.')
    old='if (!forced && !IsToExplode && canenter && object->Unlimbo(coord, PrimaryFacing.Current().As_Dir256())) {'
    patch('unit',old,r'''bool survived=false;
                if (moChance<0) {
                    survived=!forced && !IsToExplode && canenter && object->Unlimbo(coord, PrimaryFacing.Current().As_Dir256());
                } else {
                    bool const success=!forced && !IsToExplode && moChance>0 &&
                        (moChance==100 || Scen->RandomNumber(0,99)<moChance);
                    if (success) {
                        Cell origin=PositionCoord.As_Cell();
                        // Search in a stable order. Retain the passenger's
                        // health, experience and owner while disembarking.
                        for (int side=0;side<8 && !survived;++side) {
                            Cell nearCell=Adjacent_Cell(origin,(FacingType)side);
                            if (!Map.In_Radar(nearCell)) continue;
                            CellClass *landing=&Map[nearCell];
                            object->IsOnBridge=IsOnBridge && landing->IsUnderBridge && landing->IsBridgeTraversable;
                            if (object->Can_Enter_Cell(landing)!=MOVE_OK) continue;
                            Coord spot=landing->Center_Coord();
                            if (HeightAGL>208) {
                                spot.Z=PositionCoord.Z;
                                survived=object->Paradrop(spot);
                            } else {
                                if (object->IsOnBridge) spot.Z=As_Coord().Z;
                                survived=object->Unlimbo(spot,PrimaryFacing.Current().As_Dir256());
                            }
                        }
                    }
                    if (getenv("MO_CREW_LOG"))
                        fprintf(stderr,"mo-survivor f%d %s %s rank %d chance %d survived %d\n",Frame,
                            Class->Name(),object->Techno_Type_Class()->Name(),moRank,moChance,(int)survived);
                }
                if (survived) {''',
          'roll separately for every passenger and retain the existing ownership and destruction accounting.')
    old='static inline bool _Has_Room(int maxpass, CargoClass const & cargo, RadioClass * from)\n{'
    patch('unit',old,old.replace('int maxpass','UnitTypeClass const *transport, int maxpass')+'''
    extern int MO_Admission(UnitTypeClass const *, RadioClass *);
    int mode=MO_Admission(transport,from);
    if (!mode) return false;
    if (mode==2) return cargo.How_Many()<maxpass;''',
          'filter passenger types and support capacity by count or size on every boarding route.')
    patch('unit','_Has_Room(Class->MaxPassengers, Cargo, from)',
        '_Has_Room(Class, Class->MaxPassengers, Cargo, from)','apply transport-specific boarding rules.')
    old='if (House->Is_Player_Control() && Class->IsVehicleThief && object->IsStrange()) {'
    patch('infantry',old,old+'''
        extern bool MO_CanSteal(ObjectClass const *);
        if (!MO_CanSteal(object)) return ACTION_SELECT;''','hide theft orders for excluded vehicles.')
    old='if (Class->IsVehicleThief && obj->IsStrange() && NavCom == obj && !obj->Techno_Type_Class()->IsTrain) {'
    patch('infantry',old,old+'''
                extern bool MO_CanSteal(ObjectClass const *);
                if (!MO_CanSteal(obj)) return MOVE_NO;''','enforce theft protection when stepping onto the target.')

CREW=r'''
#include "unittype.h"
struct MOCrewConfig {
    char operators[128], poweredBy[192], allowed[256], denied[256];
    bool noEnter, noSteal, byCount;
    unsigned char passengerChance[3]; // zero means unset, otherwise percent plus one
};
static MOCrewConfig moCrew[2048];
static void MO_List(CCINIClass &ini,char const *section,char const *key,char *buffer,int capacity) {
    if (!ini.Is_Present(section,key)) return;
    ini.Get_String(section,key,"",buffer,capacity);
    if (!stricmp(buffer,"none") || !stricmp(buffer,"<none>")) buffer[0]=0;
}
static bool MO_Contains(char const *list,char const *key) {
    if (!key || !*key || !*list) return false;
    size_t n=strlen(key);
    while (*list) {
        while (*list==' ' || *list==',' || *list=='\t') ++list;
        char const *end=list;
        while (*end && *end!=',') ++end;
        char const *next=end;
        while (end>list && (end[-1]==' ' || end[-1]=='\t')) --end;
        if (size_t(end-list)==n && !strnicmp(list,key,n)) return true;
        list=next;
    }
    return false;
}
static void MO_ReadCrew(CCINIClass &ini) {
    ini.Reset();
    for (int i=0;i<UnitTypes.Count() && i<2048;++i) {
        char const *key=UnitTypes[i]->Name();
        if (!ini.Is_Present(key)) continue;
        MOCrewConfig &c=moCrew[i];
        MO_List(ini,key,"Operator",c.operators,sizeof c.operators);
        MO_List(ini,key,"PoweredBy",c.poweredBy,sizeof c.poweredBy);
        MO_List(ini,key,"Passengers.Allowed",c.allowed,sizeof c.allowed);
        MO_List(ini,key,"Passengers.Disallowed",c.denied,sizeof c.denied);
        c.noEnter=ini.Get_Bool(key,"NoManualEnter",c.noEnter);
        c.noSteal=!ini.Get_Bool(key,"VehicleThief.Allowed",!c.noSteal);
        c.byCount=!ini.Get_Bool(key,"Passengers.BySize",!c.byCount);
        static char const * const tags[]={"Survivor.RookiePassengerChance","Survivor.VeteranPassengerChance","Survivor.ElitePassengerChance"};
        for (int rank=0;rank<3;++rank) {
            char text[24]={};
            if (!ini.Get_String(key,tags[rank],"",text,sizeof text)) continue;
            char *end=NULL;
            long chance=strtol(text,&end,10);
            if (end==text || chance < -1 || chance>100) continue;
            if (*end=='%') ++end;
            while (*end==' ' || *end=='\t') ++end;
            if (!*end) c.passengerChance[rank]=(unsigned char)(chance+1);
        }
    }
    ini.Reset();
}
int MO_PassengerChance(UnitTypeClass const *type,int rank) {
    if (!type || (unsigned)type->HeapID>=2048 || (unsigned)rank>=3) return -1;
    return int(moCrew[type->HeapID].passengerChance[rank])-1;
}
bool MO_CanSteal(ObjectClass const *victim) {
    if (victim->RTTI!=RTTI_UNIT) return true;
    unsigned int i=((UnitClass const *)victim)->Class->HeapID;
    return i>=2048 || !moCrew[i].noSteal;
}
int MO_Admission(UnitTypeClass const *type, RadioClass *source) {
    if (!source || !source->Techno_Type_Class()) return 0;
    unsigned int i=type->HeapID;
    if (i>=2048) return 1;
    MOCrewConfig const &c=moCrew[i];
    char const *key=source->Techno_Type_Class()->Name();
    if (c.noEnter || (c.allowed[0] && !MO_Contains(c.allowed,key)) || MO_Contains(c.denied,key)) {
        if (getenv("MO_CREW_LOG")) fprintf(stderr,"mo-crew refused %s on %s\n",key,type->Name());
        return 0;
    }
    return c.byCount?2:1;
}
void MO_CheckCrew(UnitClass *u) {
    if (!u->Class || !u->House || u->IsInLimbo || !u->IsActive || u->Strength<=0 ||
        u->EMPLockRemaining>0 || (unsigned)u->Class->HeapID>=2048) return;
    MOCrewConfig const &c=moCrew[(int)u->Class->HeapID];
    if (!c.operators[0] && !c.poweredBy[0]) return;
    bool ready=!c.operators[0];
    if (!ready) {
        for (FootClass *p=u->Cargo.Attached_Object();p;p=(FootClass *)(ObjectClass *)p->Next) {
            if (!stricmp(c.operators,"_ANY_") || MO_Contains(c.operators,p->Techno_Type_Class()->Name())) {
                ready=true;
                break;
            }
        }
    }
    if (ready && c.poweredBy[0]) {
        ready=false;
        for (int k=0;k<u->House->Buildings.Count();++k) {
            BuildingClass *b=u->House->Buildings[k];
            if (b && b->IsActive && !b->IsInLimbo && b->Strength>0 && b->IsOn &&
                b->EMPLockRemaining<=0 && !b->IsBeingDrained() && MO_Contains(c.poweredBy,b->Class->Name())) {
                ready=true;
                break;
            }
        }
    }
    if (ready!=u->IsDeactivated()) return;
    if (ready) u->Reactivate(); else u->Deactivate();
    if (getenv("MO_CREW_LOG")) fprintf(stderr,"mo-crew f%d %s %d ready %d aboard %d\n",
        Frame,u->Class->Name(),u->ID,ready,u->Cargo.How_Many());
}
'''
