# SPDX-License-Identifier: GPL-3.0-or-later
"""Ares EMP rules for the supplied Mental Omega 3.3.6 roster.

Use the original techno's network-checksummed EMPLockRemaining and locomotor
power state. Apply one pulse per object, before ordinary damage, even when a
warhead's normal damage is zero. See Ares-docs/restored/emp.html.
"""
from payload import sections
import re

warheads={name:v for name,v in sections.items() if 'emp.duration' in v}
profiles={name:v for name,v in sections.items() if any(k in v for k in ('emp.threshold','immunetoemp','emp.modifier'))}
assert len(warheads)==28
assert all(v.get('emp.threshold','NO')=='NO' for v in profiles.values())
assert all(re.fullmatch('[A-Z0-9_]+',n) for n in list(warheads)+list(profiles))

counter=r'''
static int MOEmpCounter(int old, int amount, int cap, int percent)
{
    // Do not round through a floating-point machine state shared with rendering.
    long long n=old;
    if (amount>0) {
        long long add=(long long)amount*percent/100;
        n=cap<0 ? add : n+add;
        if (cap>0 && n>cap) n=cap;
        if (n<old) n=old;
    } else if (amount<0) {
        n+=amount;
        if (cap>=0 && n>cap) n=cap;
    }
    return n<0 ? 0 : n>2147483647 ? 2147483647 : (int)n;
}
'''

def flag(v,k,default):
    if k not in v:return default
    return {'NO':0,'YES':1}[v[k]]

def entries():
    for name,v in sorted(warheads.items()):
        anim=v.get('emp.sparkles','')
        assert anim in ('','EMP_FX01','EMP_FX02')
        yield '{"%s",%d,%d,%d,%d,"%s"}'%(name,int(v['emp.duration']),int(v.get('emp.cap',-1)),flag(v,'affectsenemies',1),flag(v,'affectsowner',-1),anim)

def targets():
    for name,v in sorted(profiles.items(),key=lambda item:item[0].lower()):
        factor=v.get('emp.modifier','100%')
        assert factor in ('100%','50%','25%')
        yield '{"%s",%d,%d,%d}'%(name,flag(v,'immunetoemp',-1),int(factor[:-1]),int('emp.threshold' not in v))

helpers=r'''
struct MOEmpPulse { const char *name; int duration,cap,enemies,owner; const char *spark; };
struct MOEmpUnit { const char *name; int immune,percent,airCrash; };
static const MOEmpPulse *MOEmpLookup(const char *name)
{
    static const MOEmpPulse pulses[]={@PULSES@};
    for (auto const &p:pulses) if (!stricmp(p.name,name)) return &p;
    return NULL;
}
static const MOEmpUnit *MOEmpProfile(const char *name)
{
    static const MOEmpUnit roster[]={@ROSTER@};
    // The generated ASCII names are sorted independently of the system locale.
    int lo=0, hi=(int)(sizeof(roster)/sizeof(roster[0]));
    while (lo<hi) {
        int m=lo+(hi-lo)/2;
        int cmp=stricmp(name,roster[m].name);
        if (!cmp) return &roster[m];
        if (cmp<0) hi=m; else lo=m+1;
    }
    return NULL;
}
static bool MOEmpImmune(TechnoClass *t, const MOEmpUnit *profile)
{
    if (profile && profile->immune>=0) return profile->immune!=0;
    if (t->RTTI==RTTI_BUILDING) {
        auto b=((BuildingClass *)t)->Class;
        return !((b->IsPowered && b->Power<0) || b->IsRadar || b->SuperWeapon>=0 ||
                 b->SuperWeapon2>=0 || b->UndeploysInto || b->PowersUnit || b->GapGenerator ||
                 b->IsSensorArray || b->IsLaserFencePost);
    }
    if (t->RTTI==RTTI_INFANTRY) return !((InfantryClass *)t)->Class->IsCyborg;
    return t->Techno_Type_Class()->Organic;
}
static bool MOEmpLive(TechnoClass *t, int id)
{
    return t && Technos.ID(t)>=0 && t->ID==id && t->IsActive && t->Strength>0;
}
static void MOEmpApply(Coord const &impact, WarheadTypeClass const *warhead, const MOEmpPulse &pulse,
                       TechnoClass *source, HouseClass *owner)
{
    if (source) owner=source->House;
    const int sid=source ? source->ID : -1;
    int radius=(int)(warhead->SpreadFactor*256.0f);
    // Traverse the synchronized techno list in creation order. This avoids
    // repeated hits on large foundations and supports full-map pulses.
    DynamicVectorClass<TechnoClass *> victims;
    DynamicVectorClass<int> ids;
    for (int scan=0;scan<Technos.Count();++scan) {
        TechnoClass *t=Technos[scan];
        if (!t || !t->House || !t->IsActive || t->IsInLimbo || !t->IsDown ||
            t->Strength<=0 || t->IsIronCurtained()) continue;
        if (t->RTTI==RTTI_BUILDING && ((BuildingClass *)t)->Class->IsInvisibleInGame) continue;
        auto type=t->Techno_Type_Class();
        if (!type || (unsigned)type->Armor>=MO_ARMOR_COUNT || !warhead->Modifier[type->Armor]) continue;
        if (source && type->IsTypeImmune && source->House==t->House && source->Techno_Type_Class()==type) continue;
        if (owner) {
            bool ally=owner==t->House || owner->Is_Ally(t->House);
            if (owner==t->House && pulse.owner>=0 ? !pulse.owner : ally ? !warhead->AffectsAllies : !pulse.enemies) continue;
        }
        int distance=impact.Distance_To(t->Target_Coord());
        if (t->RTTI==RTTI_AIRCRAFT && t->In_Air()) distance/=2;
        if (distance>radius && impact.Distance_To(t->Center_Coord())>radius) {
            if (t->RTTI!=RTTI_BUILDING || Map[impact.As_Cell()].Cell_Building()!=t) continue;
        }
        victims.Add(t);
        ids.Add(t->ID);
    }
    for (int j=0;j<victims.Count();++j) {
        TechnoClass *t=victims[j];
        if (!MOEmpLive(t,ids[j]) || t->IsInLimbo) continue;
        if (source && !MOEmpLive(source,sid)) source=NULL;
        const char *name=t->Techno_Type_Class()->Name();
        const MOEmpUnit *profile=MOEmpProfile(name);
        if (MOEmpImmune(t,profile)) continue;
        int old=(int)t->EMPLockRemaining;
        int next=MOEmpCounter(old,pulse.duration,pulse.cap,profile ? profile->percent : 100);
        if (old==next) continue;
        if (getenv("MO_EMP_LOG"))
            fprintf(stderr,"mo-emp f%d %s %s %d -> %d\n",Frame,pulse.name,name,old,next);
        if (next>0 && (!profile || profile->airCrash) && t->Is_Foot() &&
            t->In_Air() && !t->Parachute && !((FootClass *)t)->IsAttackedByLocomotor &&
            !((FootClass *)t)->IsLetGoByLocomotor && t->Crash(source)) continue;
        t->EMPLockRemaining=next;
        if (old && next) continue;
        if (t->RTTI==RTTI_BUILDING) {
            auto b=(BuildingClass *)t;
            if (next) b->Power_Off(); else b->Power_On();
            b->House->RecalcPower=true;
            b->House->RecalcRadar=true;
        } else if (t->Is_Foot()) {
            auto foot=(FootClass *)t;
            if (foot->Locomotion!=NULL) {
                if (next) {
                    foot->Locomotion->Power_Off();
                    if (foot->Locomotion->Is_Moving()) foot->Locomotion->Stop_Moving();
                } else foot->Locomotion->Power_On();
            }
        }
        if (next && *pulse.spark) {
            int a=AnimTypeClass::From_Name(pulse.spark);
            if (a>=0 && a<AnimTypes.Count()) {
                AnimClass *fx=new AnimClass(AnimTypes[a],t->Center_Coord(),0,255);
                if (fx) fx->Attach_To(t);
            }
        }
        if (!next) {
            for (int k=0;k<AnimClass::Array.Count();++k) {
                AnimClass *fx=AnimClass::Array[k];
                if (fx && fx->OwnerObject==t && fx->Type &&
                    (!stricmp(fx->Type->Name(),"EMP_FX01") || !stricmp(fx->Type->Name(),"EMP_FX02")))
                    fx->RemainingIterations=0;
            }
        }
        if (t->Tag && source) t->Tag->Spring((TEventType)(next?63:65),t,CELL_NONE,false,source);
        if (MOEmpLive(t,ids[j]) && t->Tag)
            t->Tag->Spring((TEventType)(next?62:64),t,CELL_NONE,false,MOEmpLive(source,sid)?source:NULL);
    }
}
'''

def integrate(change):
    code=helpers.replace('@PULSES@',',\n'.join(entries())).replace('@ROSTER@',',\n'.join(targets()))
    marker='extern int const DAT_007ED3D0[];'
    change('src/combat.cpp',marker,'#include "house.h"\n#include "animtype.h"\n#include "tag.h"\n'+counter+code+marker,'apply EMP attributes from the supplied warheads and techno types in stable object order.')
    guard='if (!strength || Scen->Special.IsInert || warhead == 0) {'
    change('src/combat.cpp',guard,'''if (warhead && !Scen->Special.IsInert) {
        const MOEmpPulse *pulse=MOEmpLookup(warhead->Name());
        if (pulse) {
            int sid=source ? source->ID : -1;
            MOEmpApply(coord,warhead,*pulse,source,house);
            if (source && !MOEmpLive(source,sid)) source=NULL;
        }
    }
    '''+guard,'apply pulse and recovery effects independently of damage, including zero-strength weapons.')
    target='if (EMPLockRemaining == 0) {'
    change('src/techno.cpp',target,target+'''
            if (getenv("MO_EMP_LOG")) fprintf(stderr,"mo-emp recovered f%d %s\\n",Frame,Techno_Type_Class()->Name());
            if (RTTI==RTTI_BUILDING) House->RecalcPower=true;
            for (int k=0;k<AnimClass::Array.Count();++k) {
                AnimClass *fx=AnimClass::Array[k];
                if (fx && fx->OwnerObject==this && fx->Type &&
                    (!stricmp(fx->Type->Name(),"EMP_FX01") || !stricmp(fx->Type->Name(),"EMP_FX02")))
                    fx->RemainingIterations=0;
            }''','finish custom EMP sparkles and recompute power on natural recovery.')
