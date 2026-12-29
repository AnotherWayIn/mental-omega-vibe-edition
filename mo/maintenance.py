# SPDX-License-Identifier: GPL-3.0-or-later
"""Attach and time repair animations, preserving native active-effect save IDs."""
from payload import sections

# These four warheads only specify a repair animation. The remaining
# regeneration effects already have entries for their combat modifiers.
extra=('EXTENDLIFEWH','NANOCHARGEWH','MAINTENANCEWH','CRANEWEAPONWH')
names=extra+('STALKERDRAINWH','REGENWH','WONDERWH')

def integrate(change):
    rows=[]
    for i,name in enumerate(extra):
        v=sections[name]
        def flag(k,d='NO'):
            return {'YES':1,'NO':0,'UNSET':-1}[v.get(k,d)]
        row=[8192+i,int(v['attacheffect.duration']),0,0,
             *(flag('attacheffect.'+tag) for tag in ('cumulative','discardonentry','penetratesironcurtain','forcedecloak','cloakable')),
             flag('affectsenemies','YES'),flag('affectsowner','UNSET')]
        rows.append('{"'+name+'",'+','.join(map(str,row))+',{1.,1.,1.,1.}}')
    marker='static const MOEffectRule *MOEffectFind(const char *name, int index=0)\n{'
    change('src/techno.cpp',marker,marker+'''
    static MOEffectRule const repairs[]={'''+',\n'.join(rows)+'''};
    if (!name && index>=8192) return index-8192<(int)(sizeof repairs/sizeof repairs[0]) ? &repairs[index-8192] : NULL;
    if (name) for (auto const &r:repairs) if (!stricmp(name,r.name)) return &r;''',
          'keep animation-only restoration effects and timers in the native save with distinct IDs.')
    marker='static void MOEffectAdd(TechnoClass *t, MOEffectRule const *effect)\n{'
    code=r'''
#include "animtype.h"
#include "anim.h"
static const char *MO_RepairArt(MOEffectRule const *rule) {
    @ART@
    return NULL;
}
static void MO_RepairStart(TechnoClass *t,MOEffectRule const *effect) {
    char const *art=MO_RepairArt(effect);
    if (!art) return;
    int which=AnimTypeClass::From_Name(art);
    if (which<0 || which>=AnimTypes.Count()) return;
    AnimTypeClass *type=AnimTypes[which];
    if (!type->Warhead || type->Damage<=0) return;
    for (int i=0;i<AnimClass::Array.Count();++i) {
        AnimClass *a=AnimClass::Array[i];
        if (a && a->OwnerObject==t && a->Type==type) return;
    }
    AnimClass *a=new (ra2port::factory_alloc) AnimClass(type,t->Center_Coord());
    a->Attach_To(t);
    a->Accum=0.;
    a->RemainingIterations=255;
    if (getenv("MO_REPAIR_LOG")) fprintf(stderr,"mo-repair f%d %s start %s %s id%d\n",
        Frame,art,type->Warhead->Name(),t->Techno_Type_Class()->Name(),t->ID);
}
// Native animation state, attachments and cadence survive a save. A
// missing timer or owner expires just this particular attached effect.
int MO_RepairAnimation(AnimClass *a,bool apply,int amount) {
    if (!a->Type || !a->Type->Warhead || a->RemainingIterations!=255) return 0;
    char const *key=a->Type->Name();
    if (@OTHER@) return 0;
    if (!a->OwnerObject || !(a->OwnerObject->AbstractFlags&1)) return -1;
    TechnoClass *t=(TechnoClass *)a->OwnerObject;
    if (!t->IsActive || t->Strength<=0) return -1;
    for (MOEffectNode *n=MOEffects(t);n;n=n->next) {
        if (n->target!=t || n->remaining<=0) continue;
        char const *art=MO_RepairArt(n->rule);
        if (!art || stricmp(key,art)) continue;
        if (!apply || t->IsInLimbo || t->IsBeingWarpedOut()) return 1;
        TechnoTypeClass const *type=t->Techno_Type_Class();
        if (t->Strength>=type->MaxStrength) return 1;
        extern double MO_ArmorDamage(WarheadTypeClass const *,ObjectTypeClass const *);
        int repair=(int)(-MO_ArmorDamage(a->Type->Warhead,type)*amount);
        if (repair<=0) return 1;
        int before=t->Strength;
        t->Strength+=repair;
        if (t->Strength>type->MaxStrength) t->Strength=type->MaxStrength;
        if (getenv("MO_REPAIR_LOG")) fprintf(stderr,"mo-repair f%d %s %s id%d hp%d->%d\n",
            Frame,art,type->Name(),t->ID,before,t->Strength);
        return 1;
    }
    return -1;
}
'''.replace('@ART@','\n    '.join('if (!stricmp(rule->name,"'+name+'")) return "'+sections[name]['attacheffect.animation']+'";' for name in names)).replace('@OTHER@',' && '.join('stricmp(key,"'+art+'")' for art in sorted(set(sections[n]['attacheffect.animation'] for n in names))))
    change('src/techno.cpp',marker,code+marker,'animate healing with the configured art cadence and armor-specific repair ratios.')
    marker='*place=new MOEffectNode{t,effect,effect->duration,NULL};'
    change('src/techno.cpp',marker,marker+'\n    MO_RepairStart(t,effect);','attach one healing animation per type and target.')
    marker='void AnimClass::AI(void)\n{'
    change('src/anim.cpp',marker,marker+'''
    extern int MO_RepairAnimation(AnimClass *,bool,int);
    if (MO_RepairAnimation(this,false,0)<0) { Delete_Me(); return; }''',
           'release an expired or detached maintenance animation.')
    marker='if (strcmp(Type->IniName, "INVISO") == 0) {'
    change('src/anim.cpp',marker,'''if (MO_RepairAnimation(this,true,damage)>0) {
                        // The attached repair already consumed this animation pulse.
                    } else '''+marker, 'apply configured healing to the attached unit instead of the fallback flame explosion.')
