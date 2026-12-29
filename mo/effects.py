# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary Ares stat and cloak effects, compiled from the local 3.3.6 rules.

References Ares-docs/new/attacheffect.html. Only effects with gameplay tags
implemented here are registered. Animated damage and art are separate.
"""
import re
from payload import sections

stats=('speedmultiplier','armormultiplier','firepowermultiplier','rofmultiplier')
effects={name:v for name,v in sections.items() if 'attacheffect.duration' in v and
         any('attacheffect.'+tag in v for tag in stats+('cloakable','forcedecloak'))}
intrinsic={name for name,v in effects.items() if 'verses' not in v}
assert intrinsic=={'NATBNKK','MOTHRA','YMIN'}

def entries():
    for i,(name,v) in enumerate(sorted(effects.items(),key=lambda x:x[0].lower()),1):
        assert re.fullmatch('[A-Z0-9_]+',name)
        def flag(tag,default='NO'):
            return {'YES':1,'NO':0,'UNSET':-1}[v.get(tag,default)]
        duration=int(v['attacheffect.duration'])
        assert duration>0 and 'attacheffect.initialdelay' not in v
        flags=[flag('attacheffect.'+s) for s in ['cumulative','discardonentry','penetratesironcurtain','forcedecloak','cloakable']]
        values=[v.get('attacheffect.'+s,'1') for s in stats]
        assert all(re.fullmatch(r'-?[0-9]+(\.[0-9]+)?',s) for s in values)
        row=[i,duration,int(name in intrinsic),int(v.get('attacheffect.delay',0)),*flags,
             flag('affectsenemies','YES'),flag('affectsowner','UNSET'),*values]
        yield '{"'+name+'",'+','.join(map(str,row))+'}'

# Each target has an ordered list of active effects. Lookup is keyed by the
# original object's ID. The CRC includes rule index, stacking order and remaining
# frames, never the storage address or other objects in the same bucket.
state=r'''
struct MOEffectRule {
    const char *name;
    int index, duration, innate, delay, cumulative, discard, penetrate, reveal, cloak, enemies, owner;
    double factors[4];
};
static const MOEffectRule *MOEffectFind(const char *name, int index=0)
{
    static const MOEffectRule rules[]={@RULES@};
    int low=0, high=(int)(sizeof(rules)/sizeof(rules[0]));
    if (!name) return index>0 && index<=high ? &rules[index-1] : NULL;
    while (low<high) {
        int mid=low+(high-low)/2;
        int cmp=stricmp(name,rules[mid].name);
        if (cmp==0) return &rules[mid];
        if (cmp<0) high=mid; else low=mid+1;
    }
    return NULL;
}
struct MOEffectNode {
    TechnoClass const *target;
    MOEffectRule const *rule;
    int remaining;
    MOEffectNode *next;
};
static MOEffectNode *moEffectTable[1024]={};
static MOEffectNode *&MOEffects(TechnoClass const *t)
{
    return moEffectTable[(unsigned)t->ID & 1023];
}
static double MOEffectValue(TechnoClass const *t, int stat)
{
    double scale=1;
    for (MOEffectNode *n=MOEffects(t);n;n=n->next)
        if (n->target==t && n->remaining>0) scale*=n->rule->factors[stat];
    // Bound extreme stacked armor penalties before division when converting
    // the damage back to an engine integer.
    return stat==1 && scale<0.0001 ? 0.0001 : scale;
}
double MOEffectSpeed(TechnoClass const *t) { return MOEffectValue(t,0); }
static bool MOEffectCloak(TechnoClass const *t)
{
    for (MOEffectNode *n=MOEffects(t);n;n=n->next)
        if (n->target==t && n->remaining>0 && n->rule->cloak) return true;
    return false;
}
static void MOEffectCRC(TechnoClass const *t, CRCEngine &crc)
{
    for (MOEffectNode *n=MOEffects(t);n;n=n->next) {
        if (n->target!=t) continue;
        crc(n->rule->index);
        crc(n->remaining);
    }
}
static void MOEffectLog(TechnoClass *t, MOEffectRule const *effect, const char *verb)
{
    if (getenv("MO_EFFECT_LOG")) {
        fprintf(stderr,"mo-effect f%d %s %s %s speed %.6g armor %.6g fire %.6g rof %.6g cloak %d\n",
            Frame,verb,effect->name,t->Techno_Type_Class()->Name(),MOEffectValue(t,0),
            MOEffectValue(t,1),MOEffectValue(t,2),MOEffectValue(t,3),(int)MOEffectCloak(t));
    }
}
static void MOEffectAdd(TechnoClass *t, MOEffectRule const *effect)
{
    MOEffectNode **place=&MOEffects(t);
    while (*place) {
        MOEffectNode *node=*place;
        if (node->target==t && node->rule==effect && !effect->cumulative) {
            if (effect->innate) return; // leaving a transport never restarts a one-time effect
            node->remaining=effect->duration;
            if (effect->reveal) t->Do_Uncloak(true);
            MOEffectLog(t,effect,"refresh");
            return;
        }
        place=&node->next;
    }
    *place=new MOEffectNode{t,effect,effect->duration,NULL};
    if (effect->reveal) t->Do_Uncloak(true);
    MOEffectLog(t,effect,"apply");
}
enum MOEffectAction { MOEffectTick, MOEffectEnter, MOEffectDelete };
static void MOEffectUpdate(TechnoClass *t, MOEffectAction action)
{
    MOEffectNode **place=&MOEffects(t);
    while (*place) {
        MOEffectNode *node=*place;
        if (node->target!=t) { place=&node->next; continue; }
        const MOEffectRule *rule=node->rule;
        bool remove=action==MOEffectDelete || (action==MOEffectEnter && rule->discard);
        if (action==MOEffectTick) {
            if (node->remaining<0 && ++node->remaining==0) {
                node->remaining=rule->duration;
                MOEffectLog(t,rule,"renew");
            } else if (node->remaining>0 && --node->remaining==0) {
                if (!rule->innate) remove=true;
                else {
                    node->remaining=rule->delay<0 ? 0 : rule->delay==0 ? rule->duration : -rule->delay;
                    MOEffectLog(t,rule,"expire");
                }
            }
        }
        if (remove) {
            *place=node->next;
            delete node;
            if (action!=MOEffectDelete) MOEffectLog(t,rule,action==MOEffectTick?"expire":"discard");
        } else place=&node->next;
    }
}
'''

save_effects=r'''
// The MO native revision adds per-techno state after the base object. Store
// rule numbers and timer ticks, never addresses. Rebuilding the list directly
// avoids applying one-shot decloak or resetting intrinsic cooldowns on load.
static HRESULT MOSaveEffects(TechnoClass *t, IStream *stream) {
    int count=0;
    for (auto item=MOEffects(t);item;item=item->next) if (item->target==t) ++count;
    if (count>4096 || stream->Write(&count,sizeof count,NULL)!=S_OK) return E_FAIL;
    for (auto n=MOEffects(t);n;n=n->next) if (n->target==t) {
        int row[]={n->rule->index,n->remaining};
        if (stream->Write(row,sizeof row,NULL)!=S_OK) return E_FAIL;
        if (getenv("MO_EFFECT_LOG")) fprintf(stderr,"mo-save effect %s %d\n",n->rule->name,n->remaining);
    }
    return S_OK;
}
static HRESULT MOLoadEffects(TechnoClass *t, IStream *stream) {
    int count=-1;
    if (stream->Read(&count,sizeof count,NULL)!=S_OK || count<0 || count>4096) return E_FAIL;
    MOEffectUpdate(t,MOEffectDelete);
    MOEffectNode **place=&MOEffects(t);
    while (*place) place=&(*place)->next;
    for (int i=0;i<count;++i) {
        int row[2]={};
        if (stream->Read(row,sizeof row,NULL)!=S_OK) return E_FAIL;
        auto rule=MOEffectFind(NULL,row[0]);
        if (!rule || row[1]>rule->duration ||
            (row[1]<=0 && (!rule->innate || (row[1]<0 && row[1]<-rule->delay)))) return E_FAIL;
        *place=new MOEffectNode{t,rule,row[1],NULL};
        place=&(*place)->next;
        if (getenv("MO_EFFECT_LOG")) fprintf(stderr,"mo-load effect %s %d\n",rule->name,row[1]);
    }
    return S_OK;
}
'''

impact=r'''
void MOEffectImpact(Coord const &impact, WarheadTypeClass const *wh, TechnoClass *source, HouseClass *owner)
{
    const MOEffectRule *effect=MOEffectFind(wh->Name());
    if (!effect || effect->innate) return;
    if (source) owner=source->House;
    int radius=(int)(wh->SpreadFactor*256.0f);
    for (int j=0;j<Technos.Count();++j) {
        TechnoClass *t=Technos[j];
        if (!t || !t->House || !t->IsActive || t->IsInLimbo || !t->IsDown || t->Strength<=0) continue;
        if (!effect->penetrate && t->IsIronCurtained()) continue;
        if (t->RTTI==RTTI_BUILDING && ((BuildingClass *)t)->Class->IsInvisibleInGame) continue;
        auto type=t->Techno_Type_Class();
        if (!type || (unsigned)type->Armor>=MO_ARMOR_COUNT || !wh->Modifier[type->Armor]) continue;
        if (source && type->IsTypeImmune && source->House==t->House && source->Techno_Type_Class()==type) continue;
        if (owner) {
            bool ally=owner==t->House || owner->Is_Ally(t->House);
            bool accepts=owner==t->House && effect->owner>=0 ? effect->owner : (ally ? wh->AffectsAllies : effect->enemies);
            if (!accepts) continue;
        }
        int distance=impact.Distance_To(t->Target_Coord());
        if (t->RTTI==RTTI_AIRCRAFT && t->In_Air()) distance/=2;
        if (distance>radius && impact.Distance_To(t->Center_Coord())>radius) {
            if (t->RTTI!=RTTI_BUILDING || Map[impact.As_Cell()].Cell_Building()!=t) continue;
        }
        MOEffectAdd(t,effect);
    }
}
'''

def integrate(change):
    def techno(old,new,why):
        change('src/techno.cpp',old,new,why)
    marker='CDTimerClass<FrameTimerClass> TechnoClass::ActionLineTimer;'
    techno(marker,state.replace('@RULES@',',\n'.join(entries()))+save_effects+impact+marker,
           'track temporary stat and cloaking effects without changing the object layout or permanent bonuses.')
    target='PlayingVoiceIndex = -1;\n\t\tresult = S_OK;'
    techno(target,target.replace('result = S_OK;', 'result = MOLoadEffects(this,stream);'),
           'restore stack order and signed timers from a native save without replaying the impact.')
    target='HRESULT STDMETHODCALLTYPE TechnoClass::Save(IStream * stream, BOOL cleardirty)\n{\n\tBASECLASS::Save(stream, cleardirty);\n\treturn(S_OK);'
    techno(target,target.split('BASECLASS::')[0]+'HRESULT hr=BASECLASS::Save(stream, cleardirty);\n    return FAILED(hr) ? hr : MOSaveEffects(this,stream);',
           'persist temporary effects for each techno in the versioned native format.')
    target='TechnoClass::~TechnoClass(void)\n{'
    techno(target,target+'\n    MOEffectUpdate(this,MOEffectDelete);','release effect state when an object is deleted.')
    target='bool TechnoClass::Limbo(void)\n{'
    techno(target,target+'\n    if (!IsInLimbo) MOEffectUpdate(this,MOEffectEnter);','discard applicable effects on transport or structure entry.')
    target='House->Tracking_Active_Add(this, false);'
    techno(target,target+'''
        if (TClass) {
            auto effect=MOEffectFind(TClass->Name());
            if (effect && effect->innate) MOEffectAdd(this,effect);
        }''','apply intrinsic timed effects on deployment without renewing expired one-shot effects.')
    target='void TechnoClass::AI(void)\n{'
    techno(target,target+'\n    if (MOEffects(this) && !IsInLimbo && !IsBeingWarpedOut()) MOEffectUpdate(this,MOEffectTick);',
           'tick effects in simulation frames and pause in transport or during temporal attacks.')
    techno('crc(ArmorBias);','MOEffectCRC(this,crc);\n    crc(ArmorBias);','include active timers and stack order in simulation checksums.')
    techno('if (IsCloakable) {','if (IsCloakable || MOEffectCloak(this)) {','temporarily allow cloaking without modifying saved innate abilities.')
    techno('House->FirepowerBias * FirepowerBias *','House->FirepowerBias * FirepowerBias * MOEffectValue(this,2) *',
           'scale actual and estimated weapon damage by temporary firepower.')
    techno('target->House->GetArmorMultiplier(Techno_Type_Class()) * ArmorBias)', 'target->House->GetArmorMultiplier(Techno_Type_Class()) * ArmorBias * MOEffectValue(target,1))','include temporary target armor in damage estimates.')
    techno('(House->GetArmorMultiplier(Techno_Type_Class()) * ArmorBias)', '(House->GetArmorMultiplier(Techno_Type_Class()) * ArmorBias * MOEffectValue(this,1))','apply temporary armor in the actual damage calculation.')
    techno('weapon->ROF * House->ROFBias +','weapon->ROF * House->ROFBias * MOEffectValue(this,3) +','apply temporary reload penalties when the cooldown starts.')
    target='int speed = Get_Max_Speed() * House->Speed_Multiplier(TClass) * SpeedBias;'
    change('src/foot.cpp',target,'extern double MOEffectSpeed(TechnoClass const *);\n    '+target[:-1]+' * MOEffectSpeed(this);',
           'include temporary movement multipliers in current unit speed.')
    target='if (!strength || Scen->Special.IsInert || warhead == 0) {'
    change('src/combat.cpp',target,'''if (warhead && !Scen->Special.IsInert) {
        extern void MOEffectImpact(Coord const &,WarheadTypeClass const *,TechnoClass *,HouseClass *);
        MOEffectImpact(coord,warhead,source,house);
    }
    '''+target,'apply warhead stat effects once per affected techno, independently of ordinary damage.')
