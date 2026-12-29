# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the supplied MO group names and building alternatives into native rule checks."""
from content import data
import re
section=data('rulesmo.ini').decode('latin1').split('[GenericPrerequisites]',1)[1].split('[',1)[0]
groups={}
for line in section.splitlines():
    line=line.split(';')[0].strip()
    if not line:continue
    key,items=line.split('=')
    groups[key]=items.split(',')
    assert all(re.fullmatch('[A-Z0-9_]+',s) for s in [key]+groups[key])
def integrate(change):
    base='if (!isgroup) {\n\t\t\t\tint building = BuildingTypeClass::From_Name(token);'
    cases=[]
    for idx,key in enumerate(groups):
        cases.append('if (!strcmpi(token, "%s")) { list.Add(%d); isgroup = true; }'%(key,-100-idx))
    change('src/ccini.cpp',base,'if (!strcmpi(entry, "Prerequisite")) {\n                '+'\n                '.join(cases)+'\n            }\n            '+base,'resolve generic prerequisite names as separate groups.')
    def check(ai):
        lines=['if (preMO <= -100) {','    bool ownsMO = false;', '    switch (preMO) {']
        for idx,options in enumerate(groups.values()):
            lines.append('        case %d: {'%(-100-idx))
            for name in options:
                lines.append('            { int idMO = BuildingTypeClass::From_Name("%s");'%name)
                if ai:lines.append('              if (idMO >= 0) for (int jMO=0; jMO<ownedcount; ++jMO) if (owned[jMO] == BuildingTypes[idMO]) ownsMO=true; }')
                else:lines.append('              if (idMO >= 0 && ABQuantity.Value(idMO)>0) ownsMO=true; }')
            lines.append('            break; }')
        lines+=['    }','    if (!ownsMO) return 0;', '    continue;', '}']
        return 'int preMO = '+('pre' if ai else 'pre[i]')+';\n        '+'\n        '.join(lines)
    human='switch (pre[i]) {'
    ai='int pre = type->Prerequisite[i];'
    change('src/house.cpp',human,check(False)+'\n            '+human,'make the production sidebar use the mod’s building alternatives.')
    change('src/house.cpp',ai,ai+'\n        '+check(True),'use the same prerequisite groups when planning AI production.')
