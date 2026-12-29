# SPDX-License-Identifier: GPL-3.0-or-later
"""Build constructor payloads from the packaged rules. Skip the save constructors."""
from content import data
import re
sections={}
block={}
for raw in data('rulesmo.ini').decode('latin1').splitlines():
    line=raw.partition(';')[0].strip()
    if line.startswith('['):
        block=sections.setdefault(line[1:].split(']')[0].upper(),{})
    elif '=' in line:
        k,v=line.split('=',1)
        block[k.strip().lower()]=v.strip().upper()
infantry=set(sections['INFANTRYTYPES'].values())
vehicles=set(sections['VEHICLETYPES'].values())
buildings=set(sections['BUILDINGTYPES'].values())
payloads={}
for key,info in sections.items():
    if 'initialpayload.types' in info:
        types=info['initialpayload.types'].split(',')
        counts=list(map(int,info['initialpayload.nums'].split(',')))
        assert len(types)==len(counts) and 0<sum(counts)<=32
        payloads[key]=list(zip(types,counts))
assert len(payloads)==9

def integrate(change):
    for unit in [True,False]:
        code=['if (Class && House && '+('Class->MaxPassengers>0' if unit else '(Class->CanBeOccupied || Class->InfantryAbsorb)')+') {']
        for key,items in payloads.items():
            if key not in (vehicles if unit else buildings):continue
            assert re.fullmatch('[A-Z0-9_]+',key)
            code.append('    if (!stricmp(Class->Name(), "'+key+'")) {')
            for name,count in items:
                assert name not in payloads and re.fullmatch('[A-Z0-9_]+',name)
                assert name in infantry or (unit and name in vehicles)
                kind='Infantry' if name in infantry else 'Unit'
                code+=['        { int id = '+kind+'TypeClass::From_Name("'+name+'");',
                       '          if (id>=0 && id<'+kind+'Types.Count()) {',
                       '            for (int k=0;k<'+str(count)+';++k) {']
                garrison=not unit and sections[key].get('canbeoccupied')=='YES'
                if garrison:
                    code.append('                if (Occupants.Count() >= Class->MaxNumberOccupants) break;')
                else:code.append('                if (Cargo.How_Many() >= Class->MaxPassengers) break;')
                code+=['                '+kind+'Class *p = new '+kind+'Class('+kind+'Types[id],House);',
                       '                if (!p) break;']
                if garrison:
                    code.append('                Occupants.Add(p);')
                else:
                    code+=['                Cargo.Attach(p);']
                    if unit:
                        code+=['                p->Transporter=this;',
                               '                if (Class->Gunner && Cargo.How_Many()==1) ReceiveGunner(p);',
                               '                if (Class->OpenTopped) EnteredOpenTopped(p);']
                    else:
                        code+=['                p->Absorbed=true;',
                               '                if (p->CountedAsOwnedSpecial) { p->CountedAsOwnedSpecial=false; --House->CurInfantry; }',
                               '                House->RecalcPower=true;']
                code+=['            }','          }','        }']
            code.append('    }')
        code.append('}')
        target='Init();\n\n\tTargetTracker.Add_Index(Fetch_ID(), this);' if unit else 'FactoryPtrTracker.Add(this);\n\tAnimPtrTracker.Add(this);\n\tTargetTracker.Add_Index(Fetch_ID(), this);'
        change('src/'+('unit' if unit else 'building')+'.cpp',target,target+'\n    '+'\n    '.join(code),'supply initial occupants and passengers on creation.')
