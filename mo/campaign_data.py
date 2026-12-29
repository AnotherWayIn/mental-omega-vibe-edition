# SPDX-License-Identifier: GPL-3.0-or-later
"""Build immutable payload and effect data from the local campaign maps.

Read the same unmodified expansion entries as the engine. Keep extra effect
IDs separate from the existing 0.4 save roster. No game assets are fetched.
"""
from content import data
from payload import sections
from functools import lru_cache
import re

def ini(text):
    result={}
    active={}
    for line in text.decode('latin1').splitlines():
        line=line.partition(';')[0].strip()
        if line.startswith('['):
            active=result.setdefault(line[1:].partition(']')[0].upper(),{})
        elif '=' in line:
            k,v=line.split('=',1)
            active[k.strip().lower()]=v.strip().upper()
    return result

def identifier(name):
    assert re.fullmatch(r'[A-Z0-9_.$-]{1,64}',name),name
    return '"'+name+'"'

@lru_cache()
def records():
    from effects import stats
    payloads=[]
    effects=[]
    names={row['scenario'] for row in ini(data('battlemo.ini')).values() if 'scenario' in row}
    for name in sorted(names):
        entry=data(name)
        if not entry: continue
        for key,override in sorted(ini(entry).items()):
            v=sections.get(key,{})|override
            if 'initialpayload.types' in override:
                namestr=v['initialpayload.types']
                amounts=v.get('initialpayload.nums','1')
                if namestr in ('NONE','<NONE>',''): namestr=amounts=''
                assert re.fullmatch('[A-Z0-9_,]*',namestr) and re.fullmatch('[0-9,]*',amounts)
                payloads.append('{%s,%s,"%s","%s"}'%(identifier(name),identifier(key),namestr,amounts))
            tags=['attacheffect.'+s for s in stats+('cloakable','forcedecloak')]
            if not any(t in override for t in tags):continue
            duration=int(v.get('attacheffect.duration','0'))
            if duration==0:continue
            if duration==-1:duration=2147483647
            assert duration>0
            def flag(k,default='NO'):
                return {'YES':1,'NO':0,'UNSET':-1}[v.get(k,default)]
            properties=['cumulative','discardonentry','penetratesironcurtain','forcedecloak','cloakable']
            factors=[v.get('attacheffect.'+s,'1') for s in stats]
            assert all(re.fullmatch(r'-?[0-9]*\.?[0-9]+',f) for f in factors), (key,factors)
            row=[4096+len(effects),duration,int('verses' not in v),int(v.get('attacheffect.delay','0')),
                 *(flag('attacheffect.'+s) for s in properties),flag('affectsenemies','YES'),
                 flag('affectsowner','UNSET'),*factors]
            effects.append('{'+identifier(name)+',{'+identifier(key)+','+','.join(map(str,row))+'}}')
    assert any('"ADEMON.MAP","SHINBOT","SUPR,DUNE"' in x for x in payloads)
    assert any('"SP_SHINBOTNERFWH"' in x for x in effects)
    return payloads,effects

def integrate(change):
    cargo,fx=records()
    old='static const MOEffectRule *MOEffectFind(const char *name, int index=0)\n{'
    change('src/techno.cpp',old,'#include "scenario.h"\n'+old+'''
    struct LocalRule { char const *scenario; MOEffectRule rule; };
    static LocalRule const mission[]={'''+',\n'.join(fx)+'''};
    int const total=sizeof(mission)/sizeof(mission[0]);
    if (!name && index>=4096) return index-4096<total?&mission[index-4096].rule:NULL;
    if (name && Scen && Scen->ScenarioName[0]) {
        for (int x=0;x<total;++x) {
            if (!stricmp(name,mission[x].rule.name) && !stricmp(Scen->ScenarioName,mission[x].scenario))
                return &mission[x].rule;
        }
    }''','honor the campaign-specific attachment table with separate stable save IDs.')
    change('src/techno.cpp','else if (node->remaining>0 && --node->remaining==0)',
           'else if (node->remaining>0 && node->remaining!=2147483647 && --node->remaining==0)',
           'keep permanent effects active until explicitly discarded.')
    for file,decl in [('unit','Class->MaxPassengers>0'),('building','(Class->CanBeOccupied || Class->InfantryAbsorb)')]:
        old='if (Class && House && '+decl+') {'
        change('src/'+file+'.cpp',old,'''extern bool MO_LoadManifest(TechnoClass *);
    if (Class && House && '''+decl+''' && !MO_LoadManifest(this)) {''',
               'use the mission payload before falling back to the rules roster.')
    old='// Visibility belongs to the issuing player.'
    change('src/super.cpp',old,PAYLOAD.replace('@CARGO@',',\n'.join(cargo))+'\n'+old,
           'load map-specific passengers, garrisons and gunners only in fresh constructors.')
    change('src/super.cpp','bool noEnter, noSteal, byCount;', 'bool noEnter, noSteal, byCount, noUnload;',
           'retain manual unloading permissions independently from boarding.')
    old='c.noEnter=ini.Get_Bool(key,"NoManualEnter",c.noEnter);'
    change('src/super.cpp',old,old+'\n        c.noUnload=ini.Get_Bool(key,"NoManualUnload",c.noUnload);',
           'load manual unloading permissions with the other crew settings.')
    old='if (IsUnderEMP() || unit->CurrentTube >= TUBE_FIRST) return(false);'
    change('src/techno.cpp',old,'''extern bool MO_CanUnload(UnitClass const *);
            if (!MO_CanUnload(unit)) return false;
            '''+old,'keep sealed mission passengers aboard during manual deployment.')

PAYLOAD=r'''
bool MO_CanUnload(UnitClass const *u) {
    unsigned id=u->Class->HeapID;
    return id>=2048 || !moCrew[id].noUnload || !u->Cargo.How_Many();
}
bool MO_LoadManifest(TechnoClass *t) {
    if (!Scen || !Scen->ScenarioName[0]) return false;
    struct Manifest { char const *map,*key,*types,*nums; };
    static Manifest const data[]={@CARGO@};
    static int depth;
    if (depth>=4) return true;
    char const *key=t->Techno_Type_Class()->Name();
    for (auto const &m:data) {
        if (stricmp(m.key,key) || stricmp(m.map,Scen->ScenarioName)) continue;
        if (!m.types[0]) return true;
        TechnoTypeClass *types[MO_LIST_MAX];
        int count=MO_Payload(m.types,types);
        char buf[128];
        if (strlen(m.nums)>=sizeof buf) return true;
        strcpy(buf,m.nums);
        char *cursor=buf;
        BuildingClass *b=t->RTTI==RTTI_BUILDING?(BuildingClass *)t:NULL;
        ++depth;
        for (int i=0;i<count;++i) {
            char *num=MO_Token(cursor);
            int n=num?atoi(num):1;
            bool garrison=b && b->Class->CanBeOccupied;
            if (types[i]->RTTI!=RTTI_INFANTRYTYPE && (b || types[i]->RTTI!=RTTI_UNITTYPE)) continue;
            for (int j=0;j<n && j<32;++j) {
                if (garrison ? b->Occupants.Count()>=b->Class->MaxNumberOccupants :
                               t->Cargo.How_Many()>=t->Techno_Type_Class()->MaxPassengers) break;
                FootClass *p=(FootClass *)types[i]->Create_One_Of(t->House);
                if (!p) break;
                if (garrison) b->Occupants.Add((InfantryClass *)p);
                else {
                    t->Cargo.Attach(p);
                    if (b) {
                        InfantryClass *u=(InfantryClass *)p;
                        u->Absorbed=true;
                        if (u->CountedAsOwnedSpecial) { u->CountedAsOwnedSpecial=false; --t->House->CurInfantry; }
                        t->House->RecalcPower=true;
                    } else {
                        p->Transporter=t;
                        if (t->Techno_Type_Class()->Gunner && t->Cargo.How_Many()==1) ((UnitClass *)t)->ReceiveGunner(p);
                        if (t->Techno_Type_Class()->OpenTopped) t->EnteredOpenTopped(p);
                    }
                }
                if (getenv("MO_CREW_LOG")) fprintf(stderr,"mo-manifest %s %s added %s\n",m.map,key,types[i]->Name());
            }
        }
        --depth;
        return true;
    }
    return false;
}
'''
