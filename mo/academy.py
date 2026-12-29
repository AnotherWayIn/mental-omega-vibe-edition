# SPDX-License-Identifier: GPL-3.0-or-later
"""Ares training academies, applied at the same point as other initial ranks.

Integrate after crew.py for the existing rules and mission list parsers.
https://ares-developers.github.io/Ares-docs/new/buildings/academy.html
"""


def integrate(change):
    old = 'void MO_ResetSupers() {'
    change('src/super.cpp', old, _ACADEMIES + '\n' + old + '\n    memset(moAcademy, 0, sizeof moAcademy);',
           'reset academy data when the rules registry is rebuilt, including a loaded save.')
    old = 'void MO_ReadSupers(CCINIClass &ini) {'
    change('src/super.cpp', old, old + '\n    MO_ReadAcademies(ini);',
           'load academy rank and allow/ignore lists with per-map overrides.')
    old = 'Object = (TechnoClass *)object.Create_One_Of(&house);'
    change('src/factory.cpp', old, old + '''
    extern void MO_TrainAtAcademy(TechnoClass *);
    MO_TrainAtAcademy(Object);''',
           'newly manufactured trainable units inherit the best owned applicable academy rank.')


_ACADEMIES = r"""
// Keys are the active BuildingType heap IDs. Only the existing Experience
// field of the produced object is saved, so loading a queue cannot apply
// academy credit twice or promote reinforcements, crews and deployed units.
struct MOAcademy {
    float experience[4];
    char only[512], ignore[512];
};
static MOAcademy moAcademy[MO_BLD_MAX];

static void MO_ReadAcademies(CCINIClass &ini) {
    static char const *const tags[4] = {
        "Academy.InfantryVeterancy", "Academy.VehicleVeterancy",
        "Academy.AircraftVeterancy", "Academy.BuildingVeterancy"
    };
    ini.Reset();
    for (int b=0; b<BuildingTypes.Count(); ++b) {
        BuildingTypeClass const *building=BuildingTypes[b];
        if (!building || (unsigned)building->HeapID>=MO_BLD_MAX) continue;
        char const *key=building->Name();
        if (!ini.Is_Present(key)) continue;
        MOAcademy &a=moAcademy[building->HeapID];
        for (int k=0; k<4; ++k) {
            if (!ini.Is_Present(key,tags[k])) continue;
            double n=ini.Get_Float(key,tags[k],a.experience[k]);
            a.experience[k]=n>=2.0 ? 2.0f : n>0 ? (float)n : 0.0f;
        }
        MO_List(ini,key,"Academy.Types",a.only,sizeof a.only);
        MO_List(ini,key,"Academy.Ignore",a.ignore,sizeof a.ignore);
    }
    ini.Reset();
}

void MO_TrainAtAcademy(TechnoClass *unit) {
    if (!unit || !unit->House) return;
    TechnoTypeClass const *type=unit->Techno_Type_Class();
    if (!type || !type->IsTrainable) return;
    int category;
    switch (unit->Fetch_RTTI()) {
    case RTTI_INFANTRY: category=0; break;
    case RTTI_UNIT: category=type->Organic ? 0 : type->ConsideredAircraft ? 2 : 1; break;
    case RTTI_AIRCRAFT: category=2; break;
    case RTTI_BUILDING: category=3; break;
    default: return;
    }
    HouseClass *h=unit->House;
    char const *key=type->Name();
    BuildingTypeClass const *source=NULL;
    float best=unit->Veterancy.Experience;
    for (int i=0; i<h->Buildings.Count(); ++i) {
        BuildingClass const *b=h->Buildings[i];
        if (!b || !b->IsActive || b->IsInLimbo || b->Strength<=0 || b->House!=h ||
            !b->Class || (unsigned)b->Class->HeapID>=MO_BLD_MAX) continue;
        MOAcademy const &a=moAcademy[b->Class->HeapID];
        float rank=a.experience[category];
        if (rank<=0 || rank<=best || (a.only[0] && !MO_Contains(a.only,key)) ||
            MO_Contains(a.ignore,key)) continue;
        best=rank;
        source=b->Class;
    }
    if (!source) return;
    unit->Veterancy.Experience=best;
    if (getenv("MO_ACADEMY_LOG"))
        fprintf(stderr,"mo-academy f%d h%d %s -> %s rank %.3f\n",Frame,
                (int)h->HeapID,source->Name(),key,(double)best);
}
"""
