// SPDX-License-Identifier: GPL-3.0-or-later
// Read after each layer of the game's INI stack. Indices are stable within
// a scenario. Only simulation state belongs in a saved game.
#include "combat.h"
#include "warhead.h"
#include "bullettype.h"
#include "animtype.h"
#include "voc.h"
#include "airctype.h"
#include "aircraft.h"
#include "velocity.h"
#include "side.h"
enum { MO_FLIGHT_MAX=16 };
struct MOManifest {
    int index,plane,count;
    char owner[32],types[256],nums[160],aircraft[48];
};
static MOManifest moPlanes[512];
static int moPlaneCount;
struct MORadius {
    char name[48];
    int inhibitor,designator;
    bool ignored;
};
static MORadius moRadius[2048];
static int moRadiusCount;
void MO_ClearManifests() { moPlaneCount=0; moRadiusCount=0; }
static MORadius *MO_Radius(char const *name) {
    for (int i=0;i<moRadiusCount;++i) if (!stricmp(name,moRadius[i].name)) return &moRadius[i];
    return NULL;
}
static void MO_ReadRadii(CCINIClass &ini) {
    ini.Reset();
    for (int i=0;i<TechnoTypes.Count();++i) {
        char const *key=TechnoTypes[i]->Name();
        if (!ini.Is_Present(key) || (!ini.Is_Present(key,"DesignatorRange") &&
            !ini.Is_Present(key,"InhibitorRange") && !ini.Is_Present(key,"HunterSeeker.Ignore"))) continue;
        MORadius *r=MO_Radius(key);
        if (!r) {
            if (moRadiusCount>=2048 || strlen(key)>=sizeof moRadius[0].name) continue;
            r=&moRadius[moRadiusCount++];
            strcpy(r->name,key);
            r->designator=r->inhibitor=-1;
            r->ignored=false;
        }
        r->designator=ini.Get_Int(key,"DesignatorRange",r->designator);
        r->inhibitor=ini.Get_Int(key,"InhibitorRange",r->inhibitor);
        r->ignored=ini.Get_Bool(key,"HunterSeeker.Ignore",r->ignored);
    }
    ini.Reset();
}
static MOManifest *MO_Manifest(int index,char const *owner,int plane,bool create=false) {
    for (int i=0;i<moPlaneCount;++i) {
        MOManifest &m=moPlanes[i];
        if (m.index==index && m.plane==plane && !stricmp(m.owner,owner)) return &m;
    }
    if (!create || moPlaneCount>=int(sizeof moPlanes/sizeof *moPlanes) ||
        strlen(owner)>=sizeof moPlanes[0].owner) return NULL;
    MOManifest &m=moPlanes[moPlaneCount++];
    m={};
    m.index=index; m.plane=plane; m.count=-1;
    strcpy(m.owner,owner);
    return &m;
}

static void MO_ReadParaDefaults(CCINIClass &ini) {
    // Keep the General list layers separate from the country and side
    // defaults. A mission may replace just one of the original General keys.
    static char const *defaults[]={"Ally","Sov","Yuri","Amer"};
    for (char const *prefix:defaults) {
        char types[48],nums[48];
        snprintf(types,sizeof types,"%sParaDropInf",prefix);
        snprintf(nums,sizeof nums,"%sParaDropNum",prefix);
        if (!ini.Is_Present("General",types) && !ini.Is_Present("General",nums)) continue;
        MOManifest *m=MO_Manifest(-2,prefix,1,true);
        if (!m) continue;
        MO_List(ini,"General",types,m->types,sizeof m->types);
        MO_List(ini,"General",nums,m->nums,sizeof m->nums);
    }
    for (int i=0;i<HouseTypes.Count()+Sides.Count();++i) {
        char const *owner=i<HouseTypes.Count()?HouseTypes[i]->Name():Sides[i-HouseTypes.Count()]->Name();
        if (!ini.Is_Present(owner,"ParaDrop.Types") && !ini.Is_Present(owner,"ParaDrop.Num") &&
            !ini.Is_Present(owner,"ParaDrop.Aircraft")) continue;
        MOManifest *m=MO_Manifest(-1,owner,1,true);
        if (!m) continue;
        MO_List(ini,owner,"ParaDrop.Types",m->types,sizeof m->types);
        MO_List(ini,owner,"ParaDrop.Num",m->nums,sizeof m->nums);
        MO_List(ini,owner,"ParaDrop.Aircraft",m->aircraft,sizeof m->aircraft);
    }
    ini.Reset();
}

static void MO_ReadPara(CCINIClass &ini,char const *key,int s) {
    auto *section=ini.Find_Section(key);
    if (!section) return;
    for (auto *e=section->EntryList.First();e && e->Is_Valid();e=e->Next()) {
        char const *tag=e->Entry;
        if (!tag || strnicmp(tag,"ParaDrop.",9)) continue;
        char const *part=tag+9;
        char owner[32]={};
        int plane=1;
        // ParaDrop.[Country|Side.][PlaneX.]Types/Num/Aircraft.
        char const *sep=strchr(part,'.');
        if (sep && strnicmp(part,"Plane",5)) {
            if (sep==part || size_t(sep-part)>=sizeof owner) continue;
            memcpy(owner,part,sep-part);
            part=sep+1;
        }
        if (!strnicmp(part,"Plane",5)) {
            char *end=NULL;
            long n=strtol(part+5,&end,10);
            if (part[5]=='0' || n<2 || n>MO_FLIGHT_MAX || !end || *end!='.') continue;
            plane=(int)n;
            part=end+1;
        }
        MOManifest *m=MO_Manifest(s,owner,plane,true);
        if (!m) continue;
        if (!stricmp(part,"Types")) MO_List(ini,key,tag,m->types,sizeof m->types);
        else if (!stricmp(part,"Num")) MO_List(ini,key,tag,m->nums,sizeof m->nums);
        else if (!stricmp(part,"Aircraft")) MO_List(ini,key,tag,m->aircraft,sizeof m->aircraft);
        else if (plane==1 && !stricmp(part,"Count")) m->count=ini.Get_Int(key,tag,0);
    }
}
static bool MO_ParaDefined(int s) { return moSW[s].para; }
static bool MO_Country(HouseClass *h,char const *list) {
    return MO_Contains(list,h->Class->Name()) || MO_Contains(list,h->Class->ParentCountry.Buffer);
}
static bool MO_OwnsAny(HouseClass *h,char const *list) {
    for (int i=0;i<h->Buildings.Count();++i) {
        BuildingClass *b=h->Buildings[i];
        if (b && b->IsActive && !b->IsInLimbo && b->Strength>0 && b->House==h && MO_Contains(list,b->Class->Name())) return true;
    }
    return false;
}
bool MO_Allowed(HouseClass *h,int s) {
    if (!h || !h->Class || (unsigned)s>=MO_SW_MAX) return false;
    MOSuperDefinition const &d=moSW[s];
    return (!d.required[0] || MO_Country(h,d.required)) &&
           (!d.forbidden[0] || !MO_Country(h,d.forbidden)) &&
           (!d.aux[0] || MO_OwnsAny(h,d.aux)) && (!d.negative[0] || !MO_OwnsAny(h,d.negative));
}

// ---- dispatch
static bool MO_Usable(BuildingClass *b,HouseClass *h) {
    return b && b->IsActive && !b->IsInLimbo && b->House==h && b->Strength>0 &&
           b->IsOn && !b->EMPLockRemaining && !b->IsBeingDrained();
}
static bool MO_GrantSource(BuildingClass *b,int s) {
    return b->FirstActiveSWIdx()==s || b->SecondActiveSWIdx()==s || MO_ExtraGrant(b->Class,b->House,s);
}
static bool MO_ClearForLaunch(HouseClass *h,MOSuperDefinition const &d,Cell cell) {
    if (!d.designators[0] && !d.inhibitors[0]) return true;
    bool marked=!d.designators[0];
    for (int j=0;j<Technos.Count();++j) {
        TechnoClass *t=Technos[j];
        if (!t || !t->House || !t->IsActive || t->IsInLimbo || t->Strength<=0 ||
            t->EMPLockRemaining || t->Deactivated) continue;
        bool own=t->House==h;
        if (!own && (h->Is_Ally(t->House) || !d.inhibitors[0])) continue;
        if (own && marked) continue;
        char const *name=t->Techno_Type_Class()->Name();
        if (!MO_Contains(own?d.designators:d.inhibitors,name)) continue;
        if (t->RTTI==RTTI_BUILDING && !MO_Usable((BuildingClass *)t,t->House)) continue;
        MORadius *r=MO_Radius(name);
        int radius=r?(own?r->designator:r->inhibitor):-1;
        if (radius<0) radius=t->Techno_Type_Class()->SightRange;
        Cell p=t->Center_Coord().As_Cell();
        int x=p.X-cell.X,y=p.Y-cell.Y;
        if (radius<0 || x*x+y*y>radius*radius) continue;
        if (!own) return false;
        marked=true;
    }
    return marked;
}
static void MO_FX(char const *anim,Coord pos,int height) {
    if (!anim[0]) return;
    int id=AnimTypeClass::From_Name(anim);
    if (id>=0 && id<AnimTypes.Count()) {
        pos.Z+=height;
        new (ra2port::factory_alloc) AnimClass(AnimTypes[id],pos,0,1,(ShapeFlags_Type)0x600,0,false);
    }
}
static int MO_Wait(SuperClass const *sw) {
    return sw->unused_61==0xb7 ? sw->unused_66[0]+256*sw->unused_66[1] : 0;
}
static void MO_WaitFor(SuperClass *sw,int ticks) {
    sw->unused_61=ticks?0xb7:0;
    sw->unused_66[0]=(unsigned char)ticks;
    sw->unused_66[1]=(unsigned char)(ticks>>8);
}
static bool MO_Blast(SuperClass *sw, Cell cell,bool commit) {
    MOSuperDefinition const &d=moSW[sw->Class->HeapID];
    WarheadTypeClass *wh=WarheadTypeClass::From_Name(d.warhead);
    if (!wh || !Map.In_Radar(cell)) return false;
    if (commit) {
        Coord pos=Map[cell].Center_Coord();
        if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-blast f%d %s %s at %d,%d damage %d\n",
            Frame,sw->Class->Name(),wh->Name(),cell.X,cell.Y,d.damage);
        Explosion_Damage(pos,d.damage,NULL,wh,false,sw->House);
    }
    return true;
}
static bool MO_Cannon(SuperClass *sw,Cell cell,bool commit) {
    HouseClass *h=sw->House;
    int id=sw->Class->HeapID;
    MOSuperDefinition const &d=moSW[id];
    int fired=0;
    bool inRange=false;
    for (int pass=0;pass<2;++pass) {
        for (int i=0;i<h->Buildings.Count();++i) {
            BuildingClass *b=h->Buildings[i];
            if (!MO_Usable(b,h)) continue;
            if (d.cannons[0] ? !MO_Contains(d.cannons,b->Class->Name()) :
                (!b->Class->IsEMPulseCannon || !MO_GrantSource(b,id))) continue;
            WeaponTypeClass *w=b->Get_Primary_Weapon();
            if (!w || !w->WarheadPtr || !w->Bullet) continue;
            Coord base=b->Center_Coord();
            Cell origin=base.As_Cell();
            int x=cell.X-origin.X,y=cell.Y-origin.Y;
            double lo=d.minimum<0?w->MinimumRange/256.:d.minimum;
            double hi=d.distance<0?w->Range/256.:d.distance;
            bool valid=d.self || (x*x+y*y>=lo*lo && (hi<=0 || x*x+y*y<=hi*hi));
            if (!pass) { if (valid) { inRange=true; break; } continue; }
            if (!valid && !d.linked) continue;
            Cell target=d.self?origin:cell;
            if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-pulse f%d %s %s %s at %d,%d\n",
                Frame,sw->Class->Name(),b->Class->Name(),w->WarheadPtr->Name(),target.X,target.Y);
            if (d.self || w->Bullet->IsInvisible) {
                Explosion_Damage(d.self?base:Map[target].Center_Coord(),w->Attack,b,w->WarheadPtr,false,h);
            } else {
                BulletClass *shot=Create_Bullet(w->Bullet,&Map[target],b,w->Attack,w->WarheadPtr,w->MaxSpeed,w->IsBright);
                if (!shot) continue;
                TVelocity3D<double> v;
                v.Set(0,0,0);
                shot->Set_Weapon_Type(w);
                if (!shot->Unlimbo(b->Fire_Coord(0,Coord(0,0,0)),v)) { shot->Release(); continue; }
            }
            if (++fired==d.maximum) break;
        }
        if (!inRange || !commit) return inRange;
    }
    return fired>0;
}
extern AircraftClass *MO_PreparePlane(HouseClass *,int,AbstractClass *);
struct MOFlight {
    AircraftClass *plane;
    int air, size;
    TechnoTypeClass *cargo[MO_LIST_MAX];
};

static bool MO_PlanFlight(SuperClass *sw,int number,MOFlight &plan,int &total) {
    int s=sw->Class->HeapID;
    HouseTypeClass const *country=sw->House->Class;
    int side=country->Side;
    char const *sideName=(unsigned)side<(unsigned)Sides.Count()?Sides[side]->Name():NULL;
    char const *scopes[]={country->Name(),country->ParentCountry.Buffer,sideName,""};
    MOManifest const *load=NULL;
    char const *air=NULL;
    // Numbered overrides outrank every first-plane setting. Aircraft and
    // payload inherit independently, but Types and Num must form a pair.
    auto consider=[&](MOManifest const *m) {
        if (!m) return;
        if (!air && *m->aircraft) air=m->aircraft;
        if (!load && *m->types && *m->nums) load=m;
        if (number==1 && total<0 && m->count!=-1) total=m->count;
    };
    for (int flight=number;flight>0;flight=flight==1?0:1) {
        for (int j=0;j<4;++j) {
            if (!scopes[j] || (j!=3 && !*scopes[j])) continue;
            consider(MO_Manifest(s,scopes[j],flight));
        }
    }
    if (moSW[s].american && !load) consider(MO_Manifest(-2,"Amer",1));
    for (int k=0;k<3;++k)
        if (scopes[k] && *scopes[k]) consider(MO_Manifest(-1,scopes[k],1));
    consider(MO_Manifest(-2,side==0?"Ally":side==2?"Yuri":"Sov",1));
    if (!load) return false;
    if (total<0) total=1;
    if (!total || total>MO_FLIGHT_MAX) return false;
    plan.air=AircraftTypeClass::From_Name(air?air:"PDPLANE");
    if ((unsigned)plan.air>=(unsigned)AircraftTypes.Count()) return false;
    TechnoTypeClass *types[MO_LIST_MAX];
    int count=MO_Payload(load->types,types);
    if (!count) return false;
    char text[sizeof load->nums]; strcpy(text,load->nums);
    char *next=text;
    for (int i=0;i<count;++i) {
        char *token=MO_Token(next),*end=NULL;
        if (!token || (types[i]->RTTI!=RTTI_INFANTRYTYPE && types[i]->RTTI!=RTTI_UNITTYPE)) return false;
        long n=strtol(token,&end,10);
        if (!end || *end || n<1 || n>MO_LIST_MAX-plan.size) return false;
        while (n-->0) plan.cargo[plan.size++]=types[i];
    }
    return !MO_Token(next);
}

static bool MO_Parachute(SuperClass *sw, Cell cell) {
    if (!sw->House->Class) return false;
    MOFlight flights[MO_FLIGHT_MAX]={};
    int total=-1;
    if (!MO_PlanFlight(sw,1,flights[0],total)) return false;
    for (int i=1;i<total;++i)
        if (!MO_PlanFlight(sw,i+1,flights[i],total)) return false;
    if (Map[cell].Is_Tile_Water()) {
        if (moSW[sw->Class->HeapID].land) return false;
        cell=Map.Nearby_Location(cell,SPEED_FOOT);
        if (cell==CELL_NONE || !Map.In_Local_Radar(cell) || Map[cell].Is_Tile_Water()) return false;
    }
    // Validate and prepare the complete formation before discharging the
    // power. The aircraft destructor cleans up any passengers on failure.
    int ready=0;
    for (;ready<total;++ready) {
        MOFlight &f=flights[ready];
        f.plane=MO_PreparePlane(sw->House,f.air,&Map[cell]);
        if (!f.plane) break;
        // Cargo.Attach prepends; the first listed unit should exit first.
        for (int j=f.size-1;j>=0;--j) {
            FootClass *passenger=(FootClass *)f.cargo[j]->Create_One_Of(sw->House);
            if (!passenger) break;
            f.plane->Cargo.Attach(passenger);
        }
        if (f.plane->Cargo.How_Many()!=f.size) break;
    }
    if (ready<total) {
        for (int k=0;k<=ready;++k) if (flights[k].plane) delete flights[k].plane;
        return false;
    }
    for (int p=0;p<total;++p) {
        AircraftClass *a=flights[p].plane;
        a->Commence();
        if (getenv("MO_AIRLIFT_LOG")) fprintf(stderr,"mo-flight f%d %s %d/%d %s id%d cargo %d owner %s at %d,%d\n",
            Frame,sw->Class->Name(),p+1,total,a->Class->Name(),a->ID,a->Cargo.How_Many(),sw->House->Class->Name(),cell.X,cell.Y);
    }
    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-airlift f%d %s planes %d\n",Frame,sw->Class->Name(),total);
    return true;
}
static TechnoClass *MO_Victim(HouseClass *h, Coord pos) {
    int best=-1;
    TechnoClass *target=NULL;
    for (int j=0;j<Technos.Count();++j) {
        TechnoClass *t=Technos[j];
        if (!t || !t->House || t->House->Class->IsMultiplayPassive || !t->IsActive || t->IsInLimbo ||
            t->Strength<=0 || !t->IsDown || h==t->House || h->Is_Ally(t->House) ||
            t->Techno_Type_Class()->IsInsignificant || t->IsIronCurtained() ||
            (t->RTTI==RTTI_BUILDING && ((BuildingClass *)t)->Class->IsInvisibleInGame)) continue;
        int distance=pos.Distance_To(t->Center_Coord());
        if (best>=0 && distance>=best) continue;
        MORadius *r=MO_Radius(t->Techno_Type_Class()->Name());
        if (r && r->ignored) continue;
        best=distance; target=t;
    }
    return target;
}
static bool MO_SendSeekers(SuperClass *sw) {
    HouseClass *h=sw->House;
    int id=sw->Class->HeapID;
    MOSuperDefinition const &d=moSW[id];
    int unit=UnitTypeClass::From_Name(d.hunterType);
    if ((unsigned)unit>=(unsigned)UnitTypes.Count()) return false;
    UnitTypeClass *type=UnitTypes[unit];
    int launched=0;
    for (int j=0;j<h->Buildings.Count();++j) {
        BuildingClass *b=h->Buildings[j];
        if (!MO_Usable(b,h) || (d.pads[0]?!MO_Contains(d.pads,b->Class->Name()):!MO_GrantSource(b,id))) continue;
        TechnoClass *t=type->IsHunterSeeker?MO_Victim(h,b->Center_Coord()):NULL;
        if (type->IsHunterSeeker && !t) continue;
        Cell center=b->Center_Coord().As_Cell();
        Cell dest=Map.Nearby_Location(center,SPEED_TRACK);
        if (dest==CELL_NONE || !Map.In_Radar(dest)) continue;
        UnitClass *u=(UnitClass *)type->Create_One_Of(h);
        if (!u) continue;
        if (!u->Unlimbo(Map[dest].Center_Coord(),DIR_N)) { u->Delete_Me(); continue; }
        if (t) {
            u->Assign_Target(t);
            u->Assign_Destination(t,true);
            u->QueueMission(MISSION_ATTACK,false);
        } else u->QueueMission(MISSION_GUARD,false);
        if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-seeker f%d %s %s from %s target %s\n",
            Frame,sw->Class->Name(),type->Name(),b->Class->Name(),t?t->Techno_Type_Class()->Name():"none");
        if (++launched==d.maximum) break;
    }
    return launched>0;
}
bool MO_Seek(UnitClass *u) {
    if (!u->Class->IsHunterSeeker || u->IsInLimbo || !u->IsActive || !u->House || u->Strength<=0 || u->EMPLockRemaining) return false;
    TechnoClass *target=NULL;
    if (u->TarCom && (u->TarCom->AbstractFlags&1)) target=(TechnoClass *)(AbstractClass *)u->TarCom;
    if (!target || target->IsInLimbo || !target->IsActive || u->House->Is_Ally(target->House)) {
        target=MO_Victim(u->House,u->Center_Coord());
        if (!target) return false;
        u->Assign_Target(target);
        u->Assign_Destination(target,true);
    }
    Coord c=u->Center_Coord(),t=target->Center_Coord();
    c.Z=t.Z;
    if (c.Distance_To(t)>256) {
        if (!u->NavCom) u->Assign_Destination(target,true);
        return false;
    }
    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-seeker hit f%d %s %s\n",Frame,u->Class->Name(),target->Techno_Type_Class()->Name());
    int dmg=u->Strength+1;
    u->Take_Damage(dmg,0,Rule->C4Warhead,NULL,true,false,NULL);
    return true;
}
static bool MO_SendPods(SuperClass *sw, Cell cell) {
    MOSuperDefinition const &d=moSW[sw->Class->HeapID];
    TechnoTypeClass *types[MO_LIST_MAX];
    int count=MO_Payload(d.dropTypes,types),placed=0;
    if (!count || d.podMin<=0 || d.podMax<d.podMin || d.podMax>MO_LIST_MAX) return false;
    int n=Scen->RandomNumber(d.podMin,d.podMax);
    for (int i=0;i<n;++i) {
        TechnoTypeClass *type=types[Scen->RandomNumber(0,count-1)];
        if (MO_Place(type,sw->House,cell,d.veteran,4)) ++placed;
    }
    return placed>0;
}
static bool MO_FirePower(SuperClass *sw, Cell cell) {
    int s=sw->Class->HeapID;
    MOSuperDefinition const &d=moSW[s];
    HouseClass *h=sw->House;
    if (!h || sw->unused_61==0xb7 || !MO_ShotsLeft(sw) || d.delay>65535 ||
        d.cost< -100000000 || d.cost>100000000 || (d.cost<0 && h->Available_Money() < -d.cost)) return false;
    if (sw->NeedsBuilding && !sw->IsOneTime && !MO_Allowed(h,s)) return false;
    if (d.hunter || d.self) {
        if (sw->Is_Powered() && !sw->IsOneTime && sw->NeedsBuilding && h->Power_Fraction()<1.) return false;
    } else if (!MO_CanDeliver(sw,cell) || !MO_ClearForLaunch(h,d,cell)) return false;
    bool ok=false;
    if (d.generic) ok=MO_Blast(sw,cell,d.delay<=0);
    else if (d.pulse) ok=MO_Cannon(sw,cell,d.delay<=0);
    else if (d.hunter) ok=MO_SendSeekers(sw);
    else if (d.para) ok=MO_Parachute(sw,cell);
    else if (d.pod) ok=MO_SendPods(sw,cell);
    else if (d.delivery) ok=MO_Deliver(sw,cell);
    if (!ok) return false;
    if (d.cost<0) h->Spend_Money(-d.cost);
    if (d.cost>0) h->Refund_Money(d.cost);
    if (d.delay>0 && (d.generic || d.pulse)) {
        // ChronoMapCoords is unused for these types and is serialized by
        // the stock engine. Reserved bytes carry a tagged countdown.
        sw->ChronoMapCoords=cell;
        MO_WaitFor(sw,(Frame+d.delay)&65535);
        sw->unused_61=0xb7;
    }
    if (Map.In_Radar(cell)) {
        Coord p=Map[cell].Center_Coord();
        MO_FX(d.animation,p,d.altitude);
        if (d.audio[0]) {
            int sound=VocClass::FindIndex(d.audio);
            if (sound>=0) VocClass::PlayAt(sound,p,NULL);
        }
    }
    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-power f%d %s h%d at %d,%d wait %d money %d\n",
        Frame,sw->Class->Name(),(int)h->HeapID,cell.X,cell.Y,d.delay,d.cost);
    return true;
}
static void MO_PowerTick(SuperClass *sw) {
    if (!sw->Class || !sw->House) return;
    int s=sw->Class->HeapID;
    if ((unsigned)s>=MO_SW_MAX) return;
    MOSuperDefinition const &d=moSW[s];
    int remaining=MO_Wait(sw);
    if (sw->unused_61==0xb7 && (d.generic || d.pulse)) {
        if (remaining==(Frame&65535)) {
            MO_WaitFor(sw,0);
            if (d.generic) MO_Blast(sw,sw->ChronoMapCoords,true);
            else MO_Cannon(sw,sw->ChronoMapCoords,true);
        }
    }
    if (!sw->IsPresent || !sw->CanFire() || !d.automatic || !MO_IsDelivery(s) || remaining) return;
    if (d.self || d.hunter) sw->Discharged(false,CELL_NONE);
    else if (d.para || d.pod) {
        for (int j=0;j<sw->House->Buildings.Count();++j) {
            BuildingClass *b=sw->House->Buildings[j];
            if (!MO_Usable(b,sw->House) || !MO_GrantSource(b,s)) continue;
            sw->Discharged(false,b->Center_Coord().As_Cell());
            break;
        }
    }
}
