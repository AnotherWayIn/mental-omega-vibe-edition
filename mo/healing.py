# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Ares self-healing for campaign and skirmish rules.

Integrate after superweapons so rule overlays and post-load map reloads share
the existing CCINI lifecycle. See https://ares-developers.github.io/Ares-docs/new/selfheal.html
"""
def integrate(change):
    def patch(old, new, why):
        change('src/techno.cpp', old, new, why)

    for signature, call in [('void MO_ResetSupers() {', 'extern void MO_ResetHealing(); MO_ResetHealing();'),
                            ('void MO_ReadSupers(CCINIClass &ini) {',
                             'extern void MO_ReadHealing(CCINIClass &); MO_ReadHealing(ini);')]:
        change('src/super.cpp', signature, signature + '\n    ' + call,
               'keep per-type self-healing aligned with the active rules and saved scenario.')

    # Helper declarations are needed before AI and Take_Damage, and both are
    # in this one translation unit. Keep engine headers and save layout intact.
    anchor = 'void TechnoClass::AI(void)'
    patch(anchor, _HEALING + '\n' + anchor,
          'read mission healing overrides, resolve veteran levels and cap health at the requested maximum.')
    old = '''if ((Unsorted::CurrentFrame % (int)(Rule->RepairRate * TICKS_PER_MINUTE)) != 0) {
		return(false);
	}
	int health = Strength;
	if (health == TClass->MaxStrength) {
		return(false);
	}
	if (health != 0) {
		return(true);
	}
	return(false);'''
    patch(old, 'return MO_HealAmount(this) > 0;',
          'honor combat recovery delays and per-type repair cadence, including sub-frame rates.')
    patch('if (Should_Self_Heal_Now()) {\n\t\tStrength++;',
          '''if (Should_Self_Heal_Now()) {
        int restored = MO_HealAmount(this);
        Strength += restored;
        if (getenv("MO_HEAL_LOG"))
            fprintf(stderr,"mo-heal f%d %s id%d +%d hp%d\\n",Unsorted::CurrentFrame,
                    Techno_Type_Class()->Name(),ID,restored,Strength);''',
          'restore the configured hit points without overrunning a partial cap.')
    old = 'ResultType result = ObjectClass::Take_Damage(damage, distance, warhead, source, forced, no_crew, house);'
    patch(old, 'int const moBeforeHit = Strength;\n    ' + old + '''
    if (Strength > 0 && Strength < moBeforeHit) {
        MOHealRule const *healing = MO_Healing(Techno_Type_Class());
        if (healing && healing->delay > 0) {
            // Both are previously unused fields in the existing serialized
            // TechnoClass. The bool prevents older saves reading an unset word.
            Unused1 = true;
            unknown_34C = (unsigned)Unsorted::CurrentFrame;
        }
    }''',
          'only a real health decrease starts a new self-heal delay.')
    patch('crc((int)Unused1);', 'crc((int)Unused1);\n    if (Unused1) crc((int)unknown_34C);',
          'include the last damaging frame in simulation checksums for units with combat delay.')


_HEALING = r"""
#include "ccini.h"

struct MOHealRule {
    TechnoTypeClass const *type;
    double rate, limit[4];
    int amount[4], delay;
};
// The 3.3.6 map overlays only change a handful of types. Store no game
// object pointers across a registry reset and keep stock types on the
// regular repair interval. No new fields in the native object stream.
static MOHealRule moHealRules[4096];
static int moHealCount;
void MO_ResetHealing() { moHealCount = 0; }
static MOHealRule *MO_Healing(TechnoTypeClass const *type)
{
    for (int i=0; i<moHealCount; ++i)
        if (moHealRules[i].type == type) return &moHealRules[i];
    return NULL;
}
static double MO_HealReal(CCINIClass &ini, char const *key, char const *tag, double fallback)
{
    char value[64]={};
    if (!ini.Get_String(key,tag,"",value,sizeof value)) return fallback;
    char *end=NULL;
    double d=strtod(value,&end);
    if (!end || end==value || !(d>=0.0)) return fallback;
    return strchr(end,'%') ? d/100.0 : d;
}
void MO_ReadHealing(CCINIClass &ini)
{
    static char const *const amountKey[4]={"SelfHealing.Amount", "SelfHealing.RookieAmount",
                                           "SelfHealing.VeteranAmount", "SelfHealing.EliteAmount"};
    static char const *const limitKey[4]={"SelfHealing.Max", "SelfHealing.RookieMax",
                                          "SelfHealing.VeteranMax", "SelfHealing.EliteMax"};
    ini.Reset();
    for (int i=0; i<TechnoTypes.Count(); ++i) {
        TechnoTypeClass *type=TechnoTypes[i];
        if (!type) continue;
        char const *key=type->Name();
        if (!ini.Is_Present(key)) continue;
        bool any=ini.Is_Present(key,"SelfHealing.Rate") || ini.Is_Present(key,"SelfHealing.CombatDelay");
        for (int k=0; !any && k<4; ++k)
            any=ini.Is_Present(key,amountKey[k]) || ini.Is_Present(key,limitKey[k]);
        if (!any) continue;
        MOHealRule *r=MO_Healing(type);
        if (!r) {
            if (moHealCount>=4096) break;
            r=&moHealRules[moHealCount++];
            r->type=type;
            r->rate=-1;
            r->delay=0;
            for (int j=0; j<4; ++j) { r->amount[j]=-1; r->limit[j]=-1.0; }
        }
        r->rate=MO_HealReal(ini,key,"SelfHealing.Rate",r->rate);
        r->delay=ini.Get_Int(key,"SelfHealing.CombatDelay",r->delay);
        for (int j=0; j<4; ++j) {
            if (ini.Is_Present(key,amountKey[j])) {
                int value=ini.Get_Int(key,amountKey[j],0);
                r->amount[j]=value<0 ? 0 : value;
            }
            r->limit[j]=MO_HealReal(ini,key,limitKey[j],r->limit[j]);
        }
        if (getenv("MO_HEAL_LOG"))
            fprintf(stderr,"mo-heal rule %s amount %d delay %d\n",key,r->amount[0],r->delay);
    }
    ini.Reset();
}
static int MO_HealAmount(TechnoClass const *unit)
{
    TechnoTypeClass const *type=unit->Techno_Type_Class();
    if (!type || unit->Strength<=0 || unit->Strength>=type->MaxStrength) return 0;
    MOHealRule const *r=MO_Healing(type);
    double rate=(r && r->rate>=0) ? r->rate : Rule->RepairRate;
    double frames=rate*TICKS_PER_MINUTE;
    int period=frames>=2147483647.0 ? 2147483647 : frames>=1.0 ? (int)frames : 1;
    if ((Unsorted::CurrentFrame % period) != 0) return 0;
    if (!r) return 1;
    if (r->delay>0 && unit->Unused1 &&
        (unsigned)Unsorted::CurrentFrame-unit->unknown_34C < (unsigned)r->delay) return 0;
    int rank=unit->Veterancy.Is_Elite() ? 3 : unit->Veterancy.Is_Veteran() ? 2 : 1;
    double fraction=r->limit[0]>=0 ? r->limit[0] : r->limit[rank];
    int cap=fraction>=0 && fraction<1.0 ? (int)(type->MaxStrength*fraction + 1e-8) : type->MaxStrength;
    if (unit->Strength>=cap) return 0;
    int amount=r->amount[0]>=0 ? r->amount[0] : r->amount[rank];
    if (amount<0) amount=1;
    return amount < cap-unit->Strength ? amount : cap-unit->Strength;
}
"""
