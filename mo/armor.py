# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate ordered armor inheritance for the supplied 3.3.6 roster."""
from content import data
import re
names='none flak plate light medium heavy wood steel concrete special_1 special_2'.split()
parents=[-1]*len(names)
for line in data('rulesmo.ini').decode('latin1').split('[ArmorTypes]',1)[1].split('[')[0].splitlines():
    text=line.partition(';')[0].strip().lower()
    if not text: continue
    key,base=map(str.strip,text.split('='))
    assert re.fullmatch('[a-z0-9_]{1,31}',key) and key not in names,key
    parents.append(-1 if base=='0%' else names.index(base))
    names.append(key)
assert len(names)==249

def integrate(change):
    change('hdr/armor.hh','ARMOR_COUNT,','ARMOR_COUNT,\n\tMO_ARMOR_COUNT = %d,'%len(names),'extend the enum range while preserving the original array bound.')
    change('hdr/armor.hh','ARMOR_FIRST=0\n};','ARMOR_FIRST=0\n};\nstatic const char MOArmorName[MO_ARMOR_COUNT][32]={'+','.join('"'+k+'"' for k in names)+'};','index all named armors in rules order.')
    change('hdr/warhead.h','double Modifier[ARMOR_COUNT];','''double Modifier[MO_ARMOR_COUNT];
        unsigned char MOFlags[MO_ARMOR_COUNT];
        unsigned char MOExplicit[MO_ARMOR_COUNT];''','store per-armor damage and the three independent targeting decisions.')
    change('src/weapon.cpp','index < ARMOR_COUNT;','index < MO_ARMOR_COUNT;','look up the complete set.')
    for unit,index in [('weapon','index'),('ccini','defvalue'),('ccini','value'),('dropship','techtype->Armor')]:
        change('src/'+unit+'.cpp','ArmorName['+index+']','MOArmorName['+index+']','keep custom armor names across INI reads, writes and display.')
    change('src/warhead.cpp','armor < ARMOR_COUNT; armor++) {\n\t\tModifier[armor] = 1;', '''armor < MO_ARMOR_COUNT; armor++) {
        MOExplicit[armor] = 0;
        MOFlags[armor] = 7;
        Modifier[armor] = 1;''','initialize native armor tables.')
    change('src/warhead.cpp','armor < ARMOR_COUNT; armor++) {\n\t\tcrc(Modifier[armor]);','''armor < MO_ARMOR_COUNT; armor++) {
        crc(Modifier[armor]);
        crc(MOFlags[armor]);''','include damage and target-selection behavior in the simulation check.')
    change('src/warhead.cpp','Modifier[armor] = _Parse_Percentage(aval);','if (!aval) break;\n                Modifier[armor] = _Parse_Percentage(aval);','accept shortened lists without losing remaining multipliers.')
    line='IsOrganic = (Modifier[ARMOR_MEDIUM] == 0 && Modifier[ARMOR_WOOD] == 0);'
    code='''static const int parent[MO_ARMOR_COUNT]={'''+','.join(map(str,parents))+'''};
        // Read only explicit fields. A map may override just one part of a warhead.
        int entriesMO = ini.Entry_Count(Name());
        for (int i=0; i<entriesMO; ++i) {
            char const *entry = ini.Get_Entry(Name(),i);
            if (!entry || strnicmp(entry,"Versus.",7)) continue;
            char const *armorName=entry+7;
            char const *suffix=strchr(armorName,'.');
            int n=suffix ? (int)(suffix-armorName) : (int)strlen(armorName);
            if (n<=0 || n>=32) continue;
            int a=0;
            while (a<MO_ARMOR_COUNT && (strnicmp(armorName,MOArmorName[a],n) || MOArmorName[a][n])) ++a;
            if (a>=MO_ARMOR_COUNT) continue;
            if (!suffix) {
                char value[48]={};
                if (ini.Get_String(Name(),entry,"",value,sizeof(value)) && *value) {
                    Modifier[a]=atof(value)/(strchr(value,'%') ? 100.0 : 1.0);
                    MOExplicit[a]|=8;
                }
            } else {
                int bit= !stricmp(suffix,".ForceFire") ? 1 : !stricmp(suffix,".Retaliate") ? 2 : !stricmp(suffix,".PassiveAcquire") ? 4 : 0;
                if (!bit) continue;
                MOExplicit[a]|=bit;
                if (ini.Get_Bool(Name(),entry,false)) MOFlags[a]|=bit;
                else MOFlags[a]&=~bit;
            }
        }
        for (int a=0; a<MO_ARMOR_COUNT; ++a) {
            bool inherited=a>=ARMOR_COUNT && !(MOExplicit[a]&8);
            if (inherited) Modifier[a]=parent[a]<0 ? 0.0 : Modifier[parent[a]];
            double amount=Modifier[a];
            int defaults=amount==0 ? 0 : (float)amount==0.01f ? 1 : (float)amount==0.02f ? 3 : 7;
            if (inherited && parent[a]>=0) defaults=MOFlags[parent[a]];
            MOFlags[a]=(MOFlags[a]&MOExplicit[a]) | (defaults&~MOExplicit[a]);
        }
        if (getenv("MO_DUMP_ARMOR")) {
            fprintf(stderr,"mo-armor %s",Name());
            for(int a=0;a<MO_ARMOR_COUNT;++a) fprintf(stderr," %.7g/%d",Modifier[a],MOFlags[a]);
            fprintf(stderr,"\\n");
        }
        '''
    change('src/warhead.cpp',line,code+line,'apply inherited multipliers and the individual Versus fields.')
    change('src/techno.cpp','(float)weapon->WarheadPtr->Modifier[object->TClass->Armor]\n\t\t\t<= 0.02f','!(weapon->WarheadPtr->MOFlags[object->TClass->Armor] & 4)','respect PassiveAcquire.')
    change('src/techno.cpp','(float)weapon->WarheadPtr->Modifier[attacker->Techno_Type_Class()->Armor] > 0.01f','weapon->WarheadPtr->MOFlags[attacker->Techno_Type_Class()->Armor] & 2','respect Retaliate.')
    change('src/techno.cpp','weapon->WarheadPtr->Modifier[techno->Techno_Type_Class()->Armor] == 0.0','!(weapon->WarheadPtr->MOFlags[techno->Techno_Type_Class()->Armor] & 1)','respect ForceFire independently of damage.')
