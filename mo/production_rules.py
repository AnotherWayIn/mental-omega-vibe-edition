# SPDX-License-Identifier: GPL-3.0-or-later
"""Production prerequisites for subfaction tech, host upgrades and alternate paths."""
from pathlib import Path

def integrate(change):
    # Load extended building data along with the rest of the active rule overlays.
    anchor='static void MO_ReadPrerequisites(CCINIClass &ini) {'
    change('src/super.cpp',anchor,r'''
struct MOProductionRules {
    int factoryOwners;
    int alternative[16];
    int count;
};
static MOProductionRules moProduction[1024];
int MO_FactoryMask(int id) {
    return id>=0 && id<1024 ? moProduction[id].factoryOwners : 0;
}
extern bool MO_OwnsPrerequisite(HouseClass const *,int);
bool MO_AlternativeAvailable(HouseClass const *house,int id) {
    if (id<0 || id>=1024) return false;
    auto const &rule=moProduction[id];
    if (rule.count<=0) return false;
    for (int j=0;j<rule.count;++j)
        if (!MO_OwnsPrerequisite(house,rule.alternative[j])) return false;
    return true;
}
'''+anchor+'''
    for (int i=0;i<BuildingTypes.Count() && i<1024;++i) {
        auto &rule=moProduction[i];
        auto *section=BuildingTypes[i]->Name();
        if (ini.Is_Present(section,"FactoryOwners"))
            rule.factoryOwners=ini.Get_Owners(section,"FactoryOwners",0);
        // The supplied rules use one alternative list of concrete buildings.
        if (ini.Is_Present(section,"Prerequisite.Lists") && ini.Get_Int(section,"Prerequisite.Lists",0)==0)
            rule.count=0;
        else if (ini.Is_Present(section,"Prerequisite.List1")) {
            char text[512]={};
            ini.Get_String(section,"Prerequisite.List1","",text,sizeof(text));
            char *items=text;
            rule.count=0;
            while (char *token=MO_Token(items)) {
                int member=BuildingTypeClass::From_Name(token);
                if (member<0 || rule.count>=16) { rule.count=0; break; }
                rule.alternative[rule.count++]=member;
            }
        }
    }
''','read factory countries and the alternate building prerequisite list from scenario rules.')
    anchor='void MO_ResetPrerequisites() { moGroupCount=moRuleCount=0;'
    change('src/super.cpp',anchor,anchor+' memset(moProduction,0,sizeof moProduction);',
           'clear extended production restrictions before reloading base rules.')
    change('src/super.cpp','if (house->ABQuantity.Value(id)>0) return true;',
           'if (MO_OwnsPrerequisite(house,id)) return true;', 'include installed upgrades in scenario prerequisite groups.')

    anchor='int ownable = Get_Ownable();'
    change('src/objtype.cpp',anchor,anchor+'''
    extern int MO_FactoryMask(int);
    int factoryOwners = RTTI==RTTI_BUILDINGTYPE ? MO_FactoryMask(Fetch_Heap_ID()) : 0;''',
           'resolve subfaction restrictions on construction yards.')
    anchor='if (!building->IsInLimbo &&\n\t\t\tbuilding->Class->ToBuild == RTTI &&'
    change('src/objtype.cpp',anchor,anchor+'''
            (!factoryOwners || (building->InitialOwner && building->InitialOwner->Class &&
                (unsigned)building->InitialOwner->Class->House < 32 &&
                (factoryOwners & (1u << building->InitialOwner->Class->House)))) &&''',
           'select only factories whose original country can build the requested item, including captured yards.')

    signature='int HouseClass::Can_Build(ObjectTypeClass const * type, bool forced, bool include_in_progress) const'
    change('src/house.cpp',signature,'''extern int MO_FactoryMask(int);
extern bool MO_AlternativeAvailable(HouseClass const *,int);
bool MO_OwnsPrerequisite(HouseClass const *house,int id) {
    if (id<0 || id>=BuildingTypes.Count()) return false;
    auto *type=BuildingTypes[id];
    if (!type->PowersUpBuilding[0]) return house->ABQuantity.Value(id)>0;
    for (int n=0;n<house->Buildings.Count();++n) {
        auto *host=house->Buildings[n];
        if (!host || host->IsInLimbo || !host->IsOn || !host->UpgradeLevel ||
            host->Get_Mission()==MISSION_DECONSTRUCTION || host->MissionQueue==MISSION_DECONSTRUCTION) continue;
        for (int slot=0;slot<BUILDING_UPGRADE_MAX;++slot)
            if (host->Upgrades[slot]==type) return true;
    }
    return false;
}
'''+signature,'match upgrades on all active hosts, including grouped prerequisites.')
    anchor='if (!MO_AdditionalPrerequisites(this,ttype,false,NULL,0)) return 0;'
    change('src/house.cpp',anchor,anchor+'''
        if (ttype->Fetch_RTTI()==RTTI_BUILDINGTYPE && MO_FactoryMask(ttype->Fetch_Heap_ID()) &&
            !ttype->Who_Can_Build_Me(true,false,false,const_cast<HouseClass *>(this))) return 0;''',
           'exclude unavailable country technologies before adding a sidebar icon.')
    anchor='if (!MO_AdditionalPrerequisites(this,ttype,true,NULL,0)) return 0;'
    change('src/house.cpp',anchor,anchor+'''
        if (ttype->Fetch_RTTI()==RTTI_BUILDINGTYPE && MO_AlternativeAvailable(this,ttype->Fetch_Heap_ID())) goto classify;''',
           'allow the power turbine via a repair depot without bypassing country, level or build limits.')
    change('src/house.cpp','ABQuantity.Value(idMO)>0','MO_OwnsPrerequisite(this,idMO)',
           'recognize Epsilon vaults and Foehn research upgrades in generic groups.')
    text=Path('vendor/ra2-decomp/src/house.cpp').read_text(encoding='latin1')
    start=text.index('BuildingTypeClass * btype = BuildingTypes[pre[i]];')
    end=text.index('\n\t\t\t\t}',start)
    old=text[start:end].replace('for (int j = Buildings.Count() - 1;', 'int j = Buildings.Count() - 1; for(;').replace('for (int k = 0;', 'int k = 0; for(;')
    change('src/house.cpp',old,'if (!MO_OwnsPrerequisite(this,pre[i])) return(0);',
           'a new building must not hide upgrades installed on earlier structures.')
    change('src/objtype.cpp','#include "building.h"','#include "building.h"\n#include "houstype.h"','read the original country of a construction yard.')
    anchor='int queued = 0;\n\tFactoryClass * factory = Primary_Factory(this, type->Fetch_RTTI(), type->Naval, 0);'
    change('src/house.cpp',anchor,'''if (type->Fetch_RTTI()==RTTI_BUILDINGTYPE) {
        auto *upgrade=static_cast<BuildingTypeClass const *>(type);
        if (upgrade->PowersUpBuilding[0]) {
            bool slot=false;
            for (int n=0;n<Buildings.Count();++n) {
                auto *host=Buildings[n];
                if (host && !host->IsInLimbo && host->Get_Mission()!=MISSION_DECONSTRUCTION &&
                    host->MissionQueue!=MISSION_DECONSTRUCTION && host->Can_Upgrade(upgrade,this)) {
                    slot=true;
                    break;
                }
            }
            if (!slot) return true;
        }
    }
    '''+anchor,'disable an upgrade order while every compatible building has its slots filled.')
    change('src/building.cpp','return(SecretProduction);','''// A map can contain more labs than the number of distinct rewards.
    // Keep explicit assignments. The single configured reward needs no random draw.
    if (!SecretProduction && Class->SecretLab && Rule->SecretSum==1 && Rule->SecretUnits.Count()==1)
        return Rule->SecretUnits[0];
    return(SecretProduction);''','allow a captured lab to grant the configured unique unit even on multi-lab maps.')
