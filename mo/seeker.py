# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the synchronized scenario RNG for target selection and re-acquisition."""
from pathlib import Path


def integrate(change):
    source=Path(__file__).with_name('powers.inc').read_text()
    old=source[source.index('static TechnoClass *MO_Victim'):source.index('static bool MO_SendSeekers')]
    change('src/super.cpp',old,'''#include "session.h"
static bool MO_Seekable(TechnoClass *t,HouseClass *h, MOSuperDefinition const &d) {
    if (!t || !t->House || !t->IsActive || t->IsInLimbo || t->Strength<=0 || !t->IsDown ||
        t->Techno_Type_Class()->IsInsignificant || t->IsIronCurtained() || t->IsBeingWarpedOut() ||
        (t->RTTI==RTTI_BUILDING && ((BuildingClass *)t)->Class->IsInvisibleInGame)) return false;
    bool owner=t->House==h, ally=owner || h->Is_Ally(t->House);
    if (d.affects[0]) {
        if (!MO_Contains(d.affects,"all") && !(ally && MO_Contains(d.affects,"team")) &&
            !MO_Contains(d.affects,owner?"owner":ally?"allies":"enemies")) return false;
    } else if (ally) return false;
    if (d.targets[0] && !MO_Contains(d.targets,"all") &&
        !MO_Contains(d.targets,t->RTTI==RTTI_BUILDING ? "buildings" : t->RTTI==RTTI_INFANTRY ?
            "infantry" : t->RTTI==RTTI_AIRCRAFT ? "aircraft" : "units")) return false;
    MORadius *r=MO_Radius(t->Techno_Type_Class()->Name());
    return !r || !r->ignored;
}
static TechnoClass *MO_Victim(HouseClass *h,MOSuperDefinition const &d) {
    // Keep the object list in simulation order. Select with a single
    // random draw even when the list exceeds the usual map population.
    bool prefer=!d.randomOnly && Session.Type!=GAME_NORMAL && h->Is_Human_Player();
    int eligible=0,preferred=0;
    for (int i=0;i<Technos.Count();++i) {
        TechnoClass *t=Technos[i];
        if (!MO_Seekable(t,h,d)) continue;
        ++eligible;
        if (prefer && !t->House->Class->IsMultiplayPassive) ++preferred;
    }
    if (!eligible) return NULL;
    int index=Scen->RandomNumber(0,(preferred?preferred:eligible)-1);
    for (int j=0;j<Technos.Count();++j) {
        TechnoClass *t=Technos[j];
        if (!MO_Seekable(t,h,d) || (preferred && t->House->Class->IsMultiplayPassive)) continue;
        if (!index--) return t;
    }
    return NULL;
}
''','pick a random eligible target and respect the multiplayer preference for non-civilians.')
    change('src/super.cpp','bool water, randomOnly;','''bool water, randomOnly;
    char affects[80],targets[80];''','retain hunter seeker target and house filters.')
    mark='def.randomOnly=ini.Get_Bool(key,"HunterSeeker.RandomOnly",def.randomOnly);'
    change('src/super.cpp',mark,mark+'''
        if (ini.Is_Present(key,"SW.AffectsHouse"))
            ini.Get_String(key,"SW.AffectsHouse","",def.affects,sizeof def.affects);
        if (ini.Is_Present(key,"SW.AffectsTarget"))
            ini.Get_String(key,"SW.AffectsTarget","",def.targets,sizeof def.targets);''','read per-map hunter targeting masks.')
    change('src/super.cpp','MO_Victim(h,b->Center_Coord())','MO_Victim(h,d)','apply the launching power targeting mask.')
    change('src/super.cpp','''if (!target || target->IsInLimbo || !target->IsActive || u->House->Is_Ally(target->House)) {
        target=MO_Victim(u->House,u->Center_Coord());''','''int power=0;
    while (power<SuperWeaponTypes.Count() && power<MO_SW_MAX && (!moSW[power].hunter ||
        stricmp(moSW[power].hunterType,u->Class->Name()))) ++power;
    static MOSuperDefinition const fallback={};
    MOSuperDefinition const &d=(power<SuperWeaponTypes.Count() && power<MO_SW_MAX)?moSW[power]:fallback;
    if (!MO_Seekable(target,u->House,d)) {
        target=MO_Victim(u->House,d);''','re-evaluate invulnerability, allegiance and phasing when a victim changes in flight.')
