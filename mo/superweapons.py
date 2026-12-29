# SPDX-License-Identifier: GPL-3.0-or-later
"""Native plural grants and targeted delivery. Install after events.integrate()."""


def integrate(change):
    def patch(unit, old, new, why):
        change('src/' + unit + '.cpp', old, new, why)

    change('hdr/super.hh', 'SUPER_ANY=1', 'SUPER_ANY=1, MO_SW_INDEX_MAX=511',
           'keep custom superweapon indexes representable without extending the stock type-name table.')
    old = 'void RulesClass::Initialize(CCINIClass & ini)\n{'
    patch('rules', old, old + '\n    extern void MO_ResetSupers(); MO_ResetSupers();',
          'discard superweapon definitions when the rules registry is rebuilt.')
    old = 'bool RulesClass::Objects(CCINIClass & ini)\n{'
    patch('rules', old, old + '\n    extern void MO_ReadSupers(CCINIClass &); MO_ReadSupers(ini);',
          'apply plural grants and delivery properties in native INI overlay order.')
    patch('saveload', 'Post_Load_Game();',
          'extern void MO_RestoreSupers(); MO_RestoreSupers();\n\tPost_Load_Game();',
          'restore mission-specific definitions after swizzling saved object references.')
    old = 'extern Cell DAT_00B0C038[9];'
    patch('super', old, _IMPLEMENTATION + '\n' + old,
          'resolve campaign grants and validate native unit delivery before consuming the charge.')
    # SuperClass has seven explicitly unused bytes in the serialized object.
    # A marker distinguishes legacy saves from our finite shot counter.
    old = 'ChargeDrainState(SUSPENDED)\n{'
    patch('super', old, old + '\n    memset(unused_41,0,sizeof unused_41);',
          'initialize the reserved shot-counter bytes in fresh superweapons only.')
    old = 'crc(NeedsBuilding);'
    patch('super', old, old + '\n    if (MO_ShotsUsed(this)) crc(MO_ShotsUsed(this));',
          'include finite shot consumption in native simulation checksums.')
    old = 'bool SuperClass::Grant(bool oneTime, bool announce, bool onHold)\n{'
    patch('super', old, old + '''
    if (!MO_ShotsLeft(this)) return false;
    if (!Is_Powered()) onHold=false;''',
          'prevent depleted powers reappearing and allow unpowered grants during an outage.')
    patch('super', 'if (IsOneTime) Forced_Charge(announce);',
          '''if (IsOneTime || (MO_InitiallyReady(this) && !MO_ShotsUsed(this))) Forced_Charge(announce);
        if (onHold && !IsOneTime && IsSuspended) Control.Stop();
        if (MO_IsDelivery(Class->HeapID) && getenv("MO_ACTION_LOG"))
            fprintf(stderr,"mo-grant %s h%d once %d ready %d suspended %d\\n",Class->Name(),
                    (int)House->HeapID,(int)IsOneTime,(int)IsReady,(int)IsSuspended);''',
          'respect SW.InitialReady on the first grant without bypassing power suspension.')
    old = 'void HouseClass::Update_Present_Super_Weapons(void)'
    patch('house', old, '''extern bool MO_ExtraGrant(BuildingTypeClass const *,HouseClass *,int);
extern bool MO_ShotsLeft(SuperClass const *);
extern bool MO_CanShowSuper(int);
''' + old, 'share plural grant checks between the native grant and withdrawal paths.')
    for old in ('upgrade->SuperWeapon2 == s', 'b->SecondActiveSWIdx() == s'):
        arg = 'upgrade' if old.startswith('upgrade') else 'b->Class'
        patch('house', old, old + ' || MO_ExtraGrant(' + arg + ',this,s)',
              'retain grants from live buildings and upgrades using the existing power and ownership checks.')
    patch('house', 'if (!SuperWeapon[s]->Is_Present() || SuperWeapon[s]->Is_One_Time()) {',
          '''if (!MO_ShotsLeft(SuperWeapon[s])) continue;
            if (!SuperWeapon[s]->Is_Present() || SuperWeapon[s]->Is_One_Time()) {''',
          'keep exhausted delivery powers off the sidebar on subsequent recalculations.')
    old = 'SuperWeapon[s]->Grant(false, this == PlayerPtr, Power_Fraction() < 1.0);\n\t\t\t\t\tif (this == PlayerPtr) {'
    patch('house', old, old.replace('if (this == PlayerPtr)', 'if (this == PlayerPtr && MO_CanShowSuper(s))'),
          'leave hidden support effects out of the visible build list.')
    old = 'if (PlayerPtr->SuperWeapon[spc]->Class->Action == ACTION_NONE) {'
    patch('sidebar', old, '''extern bool MO_CustomTarget(int);
                    if (PlayerPtr->SuperWeapon[spc]->Class->Action == ACTION_NONE && !MO_CustomTarget(spc)) {''',
          'ask for a target cell for Custom actions instead of silently targeting the origin.')
    old = 'ActionType SuperWeaponTypeClass::What_Action(Cell const & cell, ObjectClass * object)\n{'
    patch('suprtype', old, old + '''
    extern bool MO_CustomTarget(int);
    if (MO_CustomTarget(HeapID)) return ACTION_PARA_DROP;''',
          'use the native drop cursor for targetable custom powers.')
    old = 'SuperWeaponTypeClass * stype = SuperWeaponTypeClass::From_Action(action);'
    patch('display', old, '''// Several custom powers share one cursor. Queue the selected
        // registry index, preserving the native SPECIAL_PLACE event path.
        SuperWeaponTypeClass * stype = NULL;
        int selectedSW=(int)IsTargettingMode;
        if ((unsigned)selectedSW<(unsigned)SuperWeaponTypes.Count() &&
            SuperWeaponTypes[selectedSW]->What_Action(cell,object)==action) {
            extern bool MO_SWVisible(int,Cell const &);
            if (!MO_SWVisible(selectedSW,cell)) goto done;
            stype=SuperWeaponTypes[selectedSW];
            IsTargettingMode=SUPER_NONE;
        } else {
            stype=SuperWeaponTypeClass::From_Action(action);
        }''', 'preserve the selected superweapon index when several powers use a common cursor.')
    old = 'SuperClass * super = SuperWeapon[id];\n\tSuperClass * linked = NULL;'
    patch('house', old, '''if ((unsigned)id>=(unsigned)SuperWeapon.Count() || !SuperWeapon[id]) return false;
    ''' + old, 'reject invalid special placement indexes before resolving a superweapon.')
    # Keep pre/post-click and native recharge handling in Discharged. The
    # previous events hook was ahead of the switch, even for SUPER_NONE.
    old = 'MO_Notify_Super(House,(int)Class->HeapID,Class->Name(),cell,true);'
    patch('super', old, 'if (Class->Type==SUPER_NONE) return;\n    ' + old,
          'unsupported effects cannot advance launch objectives by falling through an empty switch.')
    old = 'Launch(cell, player);\n\tif (!Class->PostClick) IsReady = false;'
    patch('super', old, '''if (MO_IsDelivery(Class->HeapID)) {
        if (!CanFire() || !MO_Deliver(this,cell)) return false;
        MO_RecordShot(this);
        MO_Notify_Super(House,(int)Class->HeapID,Class->Name(),cell,true);
        if (!MO_ShotsLeft(this)) {
            IsOneTime=false;
            House->IsRecalcNeeded=true;
            return Lose();
        }
    } else {
        if (Class->Type==SUPER_NONE) return false;
        Launch(cell,player);
    }
    if (!Class->PostClick) IsReady = false;''',
          'only signal a delivery launch after a payload is placed; leave invalid targets charged.')


_IMPLEMENTATION = r'''
#include "ccini.h"
#include "ccfile.h"
#include "scenario.h"
#include "voc.h"

// Identifiers are stable for the lifetime of a rules registry. No side
// table holds pointers into a scenario and no serialized type is enlarged.
enum { MO_SW_MAX=512, MO_BLD_MAX=4096, MO_LIST_MAX=32 };
struct MOSuperDefinition {
    bool delivery, pod, custom, initial, hidden, empty, land, noShroud, automatic;
    int shots, podMin, podMax, veteran;
    double distance;
    char sidebarPCX[64];
    char payload[512], dropTypes[256], negative[256];
};
static MOSuperDefinition moSW[MO_SW_MAX];
static unsigned char moGranted[MO_BLD_MAX][MO_SW_MAX/8];
// Load the placement cue alongside the other building overrides. A name
// survives sound registry reloads and permits a mission to specify Dummy.
static char moPlacementSound[MO_BLD_MAX][32];
int MO_BuildingSlam(int id, int fallback) {
    if ((unsigned)id>=MO_BLD_MAX || !moPlacementSound[id][0]) return fallback;
    int sound=VocClass::FindIndex(moPlacementSound[id]);
    return sound<0 ? fallback : sound;
}

void MO_ResetSupers() {
    memset(moSW,0,sizeof moSW);
    memset(moGranted,0,sizeof moGranted);
    memset(moPlacementSound,0,sizeof moPlacementSound);
}
static char *MO_Token(char *&cursor) {
    if (!cursor || !*cursor) return NULL;
    char *start=cursor;
    char *end=strchr(cursor,',');
    if (end) { *end=0; cursor=end+1; }
    else { end=start+strlen(start); cursor=NULL; }
    while (start<end && (unsigned char)*start<=32) ++start;
    while (end>start && (unsigned char)end[-1]<=32) *--end=0;
    return start;
}
void MO_ReadSupers(CCINIClass &ini) {
    ini.Reset();
    for (int b=0;b<BuildingTypes.Count() && b<MO_BLD_MAX;++b) {
        char const *key=BuildingTypes[b]->Name();
        if (ini.Is_Present(key,"SlamSound"))
            ini.Get_String(key,"SlamSound","",moPlacementSound[b],sizeof moPlacementSound[b]);
        if (!ini.Is_Present(key,"SuperWeapons")) continue;
        memset(moGranted[b],0,sizeof moGranted[b]);
        char text[512]={};
        ini.Get_String(key,"SuperWeapons","",text,sizeof text);
        char *cursor=text;
        while (char *name=MO_Token(cursor)) {
            int id=SuperWeaponTypeClass::From_Name(name);
            if ((unsigned)id<MO_SW_MAX) moGranted[b][id/8]|=1u<<(id%8);
        }
    }
    for (int s=0;s<SuperWeaponTypes.Count() && s<MO_SW_MAX;++s) {
        char const *key=SuperWeaponTypes[s]->Name();
        if (!ini.Is_Present(key)) continue;
        MOSuperDefinition &def=moSW[s];
        if (ini.Is_Present(key,"SidebarPCX")) {
            ini.Get_String(key,"SidebarPCX","",def.sidebarPCX,sizeof def.sidebarPCX);
            for (char *p=def.sidebarPCX;*p;++p)
                if (*p>='A' && *p<='Z') *p+='a'-'A';
        }
        char text[64]={};
        if (ini.Get_String(key,"Type","",text,sizeof text)) {
            def.delivery=!stricmp(text,"UnitDelivery");
            def.pod=!stricmp(text,"DropPod");
        }
        if (ini.Get_String(key,"Action","",text,sizeof text)) def.custom=!stricmp(text,"Custom");
        if (ini.Get_String(key,"SW.RequiresTarget","",text,sizeof text)) {
            def.empty=!stricmp(text,"empty");
            def.land=!stricmp(text,"land");
        }
        def.noShroud=!ini.Get_Bool(key,"SW.FireIntoShroud",!def.noShroud);
        def.hidden=!ini.Get_Bool(key,"SW.ShowCameo",!def.hidden);
        def.initial=ini.Get_Bool(key,"SW.InitialReady",def.initial);
        def.automatic=ini.Get_Bool(key,"SW.AutoFire",def.automatic);
        def.shots=ini.Get_Int(key,"SW.Shots",def.shots);
        def.distance=ini.Get_Float(key,"SW.RangeMaximum",def.distance);
        def.podMin=ini.Get_Int(key,"DropPod.Minimum",def.podMin);
        def.podMax=ini.Get_Int(key,"DropPod.Maximum",def.podMax);
        def.veteran=ini.Get_Int(key,"DropPod.Veterancy",def.veteran);
        if (ini.Is_Present(key,"Deliver.Types"))
            ini.Get_String(key,"Deliver.Types","",def.payload,sizeof def.payload);
        if (ini.Is_Present(key,"DropPod.Types"))
            ini.Get_String(key,"DropPod.Types","",def.dropTypes,sizeof def.dropTypes);
        if (ini.Is_Present(key,"SW.NegBuildings"))
            ini.Get_String(key,"SW.NegBuildings","",def.negative,sizeof def.negative);
    }
    ini.Reset();
}

void MO_RestoreSupers() {
    MO_ResetSupers();
    CCINIClass rules;
    CCFileClass file("rulesmd.ini");
    if (rules.Load(file,true,false)) MO_ReadSupers(rules);
    if (Scen && Scen->ScenarioName[0]) {
        CCINIClass mission;
        CCFileClass mapFile(Scen->ScenarioName);
        if (mission.Load(mapFile,true,false)) MO_ReadSupers(mission);
    }
}

static bool MO_IsDelivery(int id) {
    return (unsigned)id<MO_SW_MAX && moSW[id].delivery;
}
bool MO_CustomTarget(int id) {
    return (unsigned)id<MO_SW_MAX && moSW[id].custom;
}
char const *MO_SidebarPCX(int id) {
    return (unsigned)id<MO_SW_MAX ? moSW[id].sidebarPCX : "";
}
bool MO_CanShowSuper(int id) {
    return (unsigned)id>=MO_SW_MAX || !moSW[id].hidden;
}
bool MO_ExtraGrant(BuildingTypeClass const *type,HouseClass *house,int id) {
    if (!type || !house || (unsigned)id>=MO_SW_MAX || id>=SuperWeaponTypes.Count() ||
        (unsigned)type->HeapID>=MO_BLD_MAX || !(moGranted[type->HeapID][id/8]&(1u<<(id%8)))) return false;
    BuildingTypeClass const *aux=SuperWeaponTypes[id]->AuxBuilding;
    if (aux && house->ABQuantity.Value(aux->HeapID)<=0) return false;
    if (moSW[id].negative[0]) {
        char text[sizeof moSW[id].negative];
        memcpy(text,moSW[id].negative,sizeof text);
        char *cursor=text;
        while (char *name=MO_Token(cursor)) {
            int b=BuildingTypeClass::From_Name(name);
            if (b>=0 && b<BuildingTypes.Count() && house->ABQuantity.Value(b)>0) return false;
        }
    }
    return true;
}

static int MO_ShotsUsed(SuperClass const *power) {
    unsigned char const *p=power->unused_41;
    if (memcmp(p,"MOSW",4)!=0 || p[6]!=(unsigned char)(p[4]^p[5]^0xa5)) return 0;
    return p[4]+256*p[5];
}
static void MO_RecordShot(SuperClass *power) {
    unsigned char *p=power->unused_41;
    int used=MO_ShotsUsed(power);
    if (used<65535) ++used;
    memcpy(p,"MOSW",4);
    p[4]=(unsigned char)used; p[5]=(unsigned char)(used>>8);
    p[6]=(unsigned char)(p[4]^p[5]^0xa5);
}
bool MO_ShotsLeft(SuperClass const *power) {
    int id=power->Class->HeapID;
    if (!MO_IsDelivery(id) || moSW[id].shots<=0) return true;
    return moSW[id].shots<=65535 && MO_ShotsUsed(power)<moSW[id].shots;
}
static bool MO_InitiallyReady(SuperClass const *power) {
    int id=power->Class->HeapID;
    return MO_IsDelivery(id) && moSW[id].initial;
}
'''

_IMPLEMENTATION += r'''
static int MO_Payload(char const *text,TechnoTypeClass **out) {
    char copy[512];
    if (!text || !*text || strlen(text)>=sizeof copy) return 0;
    memcpy(copy,text,strlen(text)+1);
    char *cursor=copy;
    int count=0;
    while (char *name=MO_Token(cursor)) {
        if (count>=MO_LIST_MAX) return 0;
        TechnoTypeClass *type=NULL;
        for (int i=0;i<TechnoTypes.Count();++i) {
            if (!stricmp(TechnoTypes[i]->Name(),name)) { type=TechnoTypes[i]; break; }
        }
        if (!type || (type->RTTI!=RTTI_INFANTRYTYPE && type->RTTI!=RTTI_UNITTYPE &&
                      type->RTTI!=RTTI_BUILDINGTYPE)) return 0;
        out[count++]=type;
    }
    return count;
}

// Visibility belongs to the issuing player. Never consult local fog during
// execution of a synchronized order on another player's machine.
bool MO_SWVisible(int id,Cell const &cell) {
    return !MO_IsDelivery(id) || (Map.In_Radar(cell) &&
        (!moSW[id].noShroud || !Map.Is_Shrouded(Map[cell].Center_Coord())));
}

static bool MO_CanDeliver(SuperClass *power,Cell const &cell) {
    HouseClass *h=power->House;
    int id=power->Class->HeapID;
    MOSuperDefinition const &def=moSW[id];
    if (!h || !MO_ShotsLeft(power) || !Map.In_Radar(cell) || !Map.In_Local_Radar(cell)) return false;
    if (def.land && Map[cell].Land_Type()==LAND_WATER) return false;
    if (def.empty && (Map[cell].Cell_Occupier() || Map[cell].Cell_Bridge_Occupier())) return false;
    if (power->NeedsBuilding && !power->IsOneTime) {
        if (power->Is_Powered() && h->Power_Fraction()<1.) return false;
        for (int j=0;j<h->Buildings.Count();++j) {
            BuildingClass *b=h->Buildings[j];
            if (!b || !b->IsActive || b->IsInLimbo || b->House!=h || b->Strength<=0 ||
                (power->Is_Powered() && !b->IsOn)) continue;
            bool source=b->FirstActiveSWIdx()==id || b->SecondActiveSWIdx()==id || MO_ExtraGrant(b->Class,h,id);
            for (int k=0;!source && k<3;++k) {
                BuildingTypeClass const *u=b->Upgrades[k];
                source=u && (u->SuperWeapon==id || u->SuperWeapon2==id || MO_ExtraGrant(u,h,id));
            }
            if (!source) continue;
            Cell base=b->Center_Coord().As_Cell();
            int dx=base.X-cell.X,dy=base.Y-cell.Y;
            if (def.distance<=0 || dx*dx+dy*dy<=def.distance*def.distance) return true;
        }
        return false;
    }
    return true;
}

// Choose free cells in stable ring order. Avoid ForceCreate, which can
// displace or destroy existing occupants at the target.
static bool MO_Place(TechnoTypeClass *type,HouseClass *h,Cell center,int veteran,int radius) {
    for (int r=0;r<=radius;++r) {
        for (int y=-r;y<=r;++y) {
            for (int x=-r;x<=r;++x) {
                if (x!=-r && x!=r && y!=-r && y!=r) continue;
                Cell here(center.X+x,center.Y+y);
                if (!Map.In_Radar(here) || !Map.In_Local_Radar(here) || Map[here].Cell_Occupier() ||
                    Map[here].Cell_Bridge_Occupier() || !type->Legal_Placement(here,h)) continue;
                TechnoClass *t=(TechnoClass *)type->Create_One_Of(h);
                if (!t) return false;
                Coord point=Map[here].Center_Coord();
                if (!t->Unlimbo(point,DIR_N)) {
                    t->Delete_Me();
                    return false;
                }
                if (t->RTTI==RTTI_BUILDING) ((BuildingClass *)t)->Grand_Opening(false);
                else {
                    if (veteran>=2) t->Veterancy.Set_Elite(true);
                    else if (veteran==1) t->Veterancy.Set_Veteran(true);
                    t->QueueMission(MISSION_GUARD,false);
                }
                return true;
            }
        }
    }
    return false;
}

static bool MO_Deliver(SuperClass *power,Cell const &cell) {
    if (!MO_CanDeliver(power,cell)) return false;
    int id=power->Class->HeapID;
    TechnoTypeClass *types[MO_LIST_MAX];
    int count=MO_Payload(moSW[id].payload,types);
    int placed=0;
    for (int i=0;i<count;++i) {
        TechnoTypeClass *type=types[i];
        // An invisible reinforcement beacon with an automatic DropPod
        // weapon delivers its infantry at the selected point. Resolve the
        // map overlay too, since SHAND changes both roster and pod count.
        int next=type->RTTI==RTTI_BUILDINGTYPE ? (int)((BuildingTypeClass *)type)->SuperWeapon : -1;
        if ((unsigned)next<MO_SW_MAX && moSW[next].pod && moSW[next].automatic) {
            MOSuperDefinition const &pods=moSW[next];
            TechnoTypeClass *roster[MO_LIST_MAX];
            int choices=MO_Payload(pods.dropTypes,roster);
            if (!choices || pods.podMin<1 || pods.podMax<pods.podMin || pods.podMax>MO_LIST_MAX) continue;
            int n=Scen->RandomNumber(pods.podMin,pods.podMax);
            for (int p=0;p<n;++p) {
                TechnoTypeClass *chosen=roster[Scen->RandomNumber(0,choices-1)];
                if (MO_Place(chosen,power->House,cell,pods.veteran,4)) ++placed;
            }
        } else if (MO_Place(type,power->House,cell,0,count==1 && type->RTTI==RTTI_BUILDINGTYPE ? 0 : 4)) {
            ++placed;
        }
    }
    if (getenv("MO_ACTION_LOG"))
        fprintf(stderr,"mo-delivery %s h%d at %d,%d placed %d used %d limit %d\n",power->Class->Name(),
                (int)power->House->HeapID,cell.X,cell.Y,placed,MO_ShotsUsed(power)+(placed!=0),moSW[id].shots);
    return placed!=0;
}
'''
