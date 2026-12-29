# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply map-specific armor definitions on top of the fixed rulesmo roster.

Keep the saved type's Armor in range for stock callers. Rebuild the extra
per-mission definitions from source INIs on both scenario load and resume.
"""

REGISTRY = r'''
#include "ccini.h"

namespace {
struct MOArmorValue {
    double amount;
    int flags;
};
struct MOExtraArmor {
    char name[32];
    int parent, original, first;
    double fallback;
};
struct MOArmorAssignment { char name[32]; int armor; };
struct MOArmorOverride {
    char warhead[32];
    int next, mask, flags;
    double amount;
};

// The campaign's largest extension contains 48 types. Keep INI-owned
// pointers out of this state, since the INI is released after each load.
MOExtraArmor moExtra[128];
MOArmorAssignment moAssignments[1024];
MOArmorOverride moVersus[4096];
int moExtraCount, moAssignmentCount, moVersusCount;
int moReplace[MO_ARMOR_COUNT];

int MO_BaseIndex(char const *name) {
    for (int a=0; a<MO_ARMOR_COUNT; ++a)
        if (!stricmp(name, MOArmorName[a])) return a;
    return -1;
}

int MO_ExtraIndex(char const *name) {
    for (int a=0; a<moExtraCount; ++a)
        if (!stricmp(name, moExtra[a].name)) return a;
    return -1;
}

double MO_Amount(char const *value) {
    return atof(value) / (strchr(value, '%') ? 100.0 : 1.0);
}

MOArmorValue MO_Defaults(double amount) {
    int flags = !amount ? 0 : (float)amount==.01f ? 1 : (float)amount==.02f ? 3 : 7;
    return {amount, flags};
}

void MO_AddVersus(CCINIClass &ini, char const *section, char const *entry, char const *value) {
    char const *start=entry+7, *suffix=strchr(start,'.');
    size_t n=suffix ? size_t(suffix-start) : strlen(start);
    char name[32]={};
    if (!n || n>=sizeof name || strlen(section)>=sizeof moVersus[0].warhead) return;
    memcpy(name,start,n);
    int a=MO_ExtraIndex(name);
    if (a<0) return;
    int bit=!suffix ? 8 : !stricmp(suffix,".PassiveAcquire") ? 4 :
        !stricmp(suffix,".Retaliate") ? 2 : !stricmp(suffix,".ForceFire") ? 1 : 0;
    if (!bit) return;
    MOExtraArmor &armor=moExtra[a];
    int index=armor.first;
    while (index>=0 && stricmp(moVersus[index].warhead,section)) index=moVersus[index].next;
    if (index<0) {
        if (moVersusCount>=int(sizeof moVersus/sizeof *moVersus)) return;
        index=moVersusCount++;
        moVersus[index]={};
        strcpy(moVersus[index].warhead,section);
        moVersus[index].next=armor.first;
        armor.first=index;
    }
    MOArmorOverride &rule=moVersus[index];
    rule.mask|=bit;
    if (bit==8) rule.amount=MO_Amount(value);
    else if (ini.Get_Bool(section,entry,false)) rule.flags|=bit;
    else rule.flags&=~bit;
    if (getenv("MO_MAP_ARMOR_LOG"))
        fprintf(stderr,"mo-map-versus %s %s=%s\n",section,entry,value);
}

MOArmorValue MO_Inherit(WarheadTypeClass const *wh, int armor, int depth) {
    if (armor<0 || depth>moExtraCount) return MO_Defaults(0);
    if (armor<MO_ARMOR_COUNT) return {wh->Modifier[armor],wh->MOFlags[armor]};
    MOExtraArmor const &a=moExtra[armor-MO_ARMOR_COUNT];
    MOArmorValue hit = a.parent<0 ? MO_Defaults(a.fallback) : MO_Inherit(wh,a.parent,depth+1);
    // A few campaigns redefine an existing armor. Preserve the explicit
    // fields already supplied by rulesmo for that name.
    if (a.original>=0) {
        int mask=wh->MOExplicit[a.original];
        if (mask&8) hit=MO_Defaults(wh->Modifier[a.original]);
        hit.flags=(hit.flags&~mask) | (wh->MOFlags[a.original]&mask);
    }
    for (int i=a.first; i>=0; i=moVersus[i].next) {
        MOArmorOverride const &rule=moVersus[i];
        if (stricmp(wh->Name(),rule.warhead)) continue;
        if (rule.mask&8) hit=MO_Defaults(rule.amount);
        hit.flags=(hit.flags&~rule.mask) | (rule.flags&rule.mask);
        break;
    }
    return hit;
}

MOArmorValue MO_ResolveArmor(WarheadTypeClass const *wh, ObjectTypeClass const *type) {
    int armor=type->Armor;
    if ((unsigned)armor>=MO_ARMOR_COUNT) return MO_Defaults(0);
    if (moExtraCount) {
        for (int i=0; i<moAssignmentCount; ++i)
            if (!stricmp(moAssignments[i].name,type->Name()))
                return MO_Inherit(wh,MO_ARMOR_COUNT+moAssignments[i].armor,0);
        if (moReplace[armor]>=0) return MO_Inherit(wh,MO_ARMOR_COUNT+moReplace[armor],0);
    }
    return {wh->Modifier[armor],wh->MOFlags[armor]};
}
}

void MO_ResetMapArmor() {
    moExtraCount=moAssignmentCount=moVersusCount=0;
    for (int i=0; i<MO_ARMOR_COUNT; ++i) moReplace[i]=-1;
}

void MO_ReadMapArmor(CCINIClass &ini) {
    ini.Reset();
    auto *types=ini.Find_Section("ArmorTypes");
    if (!types) return;
    MO_ResetMapArmor();
    // rulesmo.ini defines the fixed 238 custom armors baked into armor.py.
    if (ini.Is_Present("ArmorTypes",MOArmorName[ARMOR_COUNT]) &&
        ini.Is_Present("ArmorTypes",MOArmorName[MO_ARMOR_COUNT-1])) return;
    for (auto *e=types->EntryList.First(); e && e->Is_Valid(); e=e->Next()) {
        if (!e->Entry || strlen(e->Entry)>=sizeof moExtra[0].name || MO_ExtraIndex(e->Entry)>=0) continue;
        if (moExtraCount>=int(sizeof moExtra/sizeof *moExtra)) break;
        MOExtraArmor &armor=moExtra[moExtraCount];
        strcpy(armor.name,e->Entry);
        armor.original=MO_BaseIndex(e->Entry);
        if (armor.original>=0) moReplace[armor.original]=moExtraCount;
        armor.first=-1;
        ++moExtraCount;
    }
    // Resolve after registering every name, so parents may appear later.
    for (int i=0; i<moExtraCount; ++i) {
        MOExtraArmor &armor=moExtra[i];
        char base[64]={};
        ini.Get_String("ArmorTypes",armor.name,"",base,sizeof base);
        int parent=MO_ExtraIndex(base);
        armor.parent=parent>=0 && parent!=i ? MO_ARMOR_COUNT+parent : MO_BaseIndex(base);
        armor.fallback=armor.parent<0 ? MO_Amount(base) : 0.0;
    }
    for (auto *s=ini.SectionList.First(); s && s->Is_Valid(); s=s->Next()) {
        if (!s->Section) continue;
        for (auto *field=s->EntryList.First(); field && field->Is_Valid(); field=field->Next()) {
            if (!field->Entry || !field->Value) continue;
            if (!strnicmp(field->Entry,"Versus.",7))
                MO_AddVersus(ini,s->Section,field->Entry,field->Value);
            if (stricmp(field->Entry,"Armor")) continue;
            int a=MO_ExtraIndex(field->Value);
            if (a<0 || strlen(s->Section)>=sizeof moAssignments[0].name ||
                moAssignmentCount>=int(sizeof moAssignments/sizeof *moAssignments)) continue;
            MOArmorAssignment &assignment=moAssignments[moAssignmentCount++];
            strcpy(assignment.name,s->Section);
            assignment.armor=a;
            if (getenv("MO_MAP_ARMOR_LOG"))
                fprintf(stderr,"mo-map-armor %s %s parent %d\n",s->Section,moExtra[a].name,moExtra[a].parent);
        }
    }
    ini.Reset();
}

int MO_ArmorParent(char const *name) {
    int index=MO_ExtraIndex(name);
    if (index<0) return -1;
    if (moExtra[index].original>=0) return moExtra[index].original;
    for (int depth=0; depth<moExtraCount; ++depth) {
        int parent=moExtra[index].parent;
        if (parent<MO_ARMOR_COUNT) return parent<0 ? ARMOR_NONE : parent;
        index=parent-MO_ARMOR_COUNT;
    }
    return ARMOR_NONE;
}

double MO_ArmorDamage(WarheadTypeClass const *wh, ObjectTypeClass const *type) {
    return MO_ResolveArmor(wh,type).amount;
}

int MO_ArmorFlags(WarheadTypeClass const *wh, ObjectTypeClass const *type) {
    return MO_ResolveArmor(wh,type).flags;
}

static int MO_ComputeDamage(int, WarheadTypeClass const *, ArmorType, int, ObjectTypeClass const *);

int MO_ModifyDamage(int damage, WarheadTypeClass const *wh, ObjectTypeClass const *type, int distance) {
    return MO_ComputeDamage(damage,wh,type->Armor,distance,type);
}

'''

DECLARATIONS = '''
class WarheadTypeClass;
class ObjectTypeClass;
extern int MO_ModifyDamage(int, WarheadTypeClass const *, ObjectTypeClass const *, int);
extern double MO_ArmorDamage(WarheadTypeClass const *, ObjectTypeClass const *);
extern int MO_ArmorFlags(WarheadTypeClass const *, ObjectTypeClass const *);'''


def integrate(change):
    for hook, call in [('void MO_ResetSupers() {', 'extern void MO_ResetMapArmor(); MO_ResetMapArmor();'),
                       ('void MO_ReadSupers(CCINIClass &ini) {', 'extern void MO_ReadMapArmor(CCINIClass &); MO_ReadMapArmor(ini);')]:
        change('src/super.cpp', hook, hook+'\n    '+call, 'restore mission armor with its scenario.')
    old='return(Armor_From_Name(buffer));'
    change('src/ccini.cpp', old, '''extern int MO_ArmorParent(char const *);
    int parent=MO_ArmorParent(buffer);
    if (parent>=0) return (ArmorType)parent;
    '''+old, 'resolve new armor names to an in-range fallback for legacy code.')
    signature='int Modify_Damage(int damage, WarheadTypeClass const * warhead, ArmorType armor, int distance)'
    change('src/combat.cpp', signature, REGISTRY+signature+'''
{
    return MO_ComputeDamage(damage,warhead,armor,distance,NULL);
}

static int MO_ComputeDamage(int damage, WarheadTypeClass const *warhead, ArmorType armor,
                            int distance, ObjectTypeClass const *type)''',
           'inherit armor and keep explicit Versus fields per mission without extending saved objects.')
    change('src/combat.cpp', 'damage * warhead->Modifier[armor]',
           'damage * (type ? MO_ArmorDamage(warhead,type) : warhead->Modifier[armor])',
           'use the original type for damage falloff and mission armor.')
    for unit in ('object','techno'):
        inc='#include "combat.h"'
        change('src/'+unit+'.cpp', inc, inc+DECLARATIONS, 'declare the object-aware damage helpers.')
    for unit, wh, target in [('object','warhead','Class_Of()'), ('techno','warhead','Class_Of()'),
                             ('techno','weapon->WarheadPtr','target->Class_Of()')]:
        change('src/'+unit+'.cpp', f'Modify_Damage(damage, {wh}, {target}->Armor,',
               f'MO_ModifyDamage(damage, {wh}, {target},', 'retain target type when scaling damage.')
    for unit, wh, target, field in [
        ('combat','warhead','type','Modifier'),
        ('techno','wh','type','Modifier'),
        ('techno','secondary->WarheadPtr','techno->TClass','Modifier'),
        ('techno','primary->WarheadPtr','techno->TClass','Modifier'),
        ('techno','target_warhead','ttype','Modifier'),
        ('techno','my_weapon->WarheadPtr','target->Class_Of()','Modifier'),
        ('techno','weapon->WarheadPtr','object->TClass','MOFlags'),
        ('techno','weapon->WarheadPtr','techno->Techno_Type_Class()','MOFlags'),
        ('techno','weapon->WarheadPtr','attacker->Techno_Type_Class()','MOFlags')]:
        helper='MO_ArmorFlags' if field=='MOFlags' else 'MO_ArmorDamage'
        change('src/'+unit+'.cpp', f'{wh}->{field}[{target}->Armor]', f'{helper}({wh},{target})',
               'apply mission armor to effect eligibility, weapon choice and targeting.')
