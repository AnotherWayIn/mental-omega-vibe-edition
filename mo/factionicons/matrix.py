# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive every production type through the native sidebar in an isolated test build."""
from pathlib import Path
import json,sys,hashlib,concurrent.futures
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'voice21'))
import roster,play
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def setup(i,root,controls,orders,pages):
    meta=json.loads((here/'probe/build.json').read_text())
    binary=here/'probe/game'
    assert digest(binary)==meta['probe'] and digest(here.parents[1]/'build/mac/yr-native')==meta['native']
    game=here/'Game'
    definitions=roster.parse((game/'rulesmd.ini').read_bytes())
    entries=json.loads((here/'roster.json').read_text())
    bytab=[[],[],[],[]]
    for name,v in entries.items():
        if not v['candidate']:continue
        tab=2 if v['kind']=='infantry' else 3 if v['kind']!='building' else int(definitions[name].get('BUILDCAT')=='COMBAT')
        bytab[tab].append(name)
    batches=[(tab,ids[start:start+16]) for tab,ids in enumerate(bytab) for start in range(0,len(ids),16)]
    mcv,power,barracks,ref,war,troop=play.assets[i//3].split()
    orders += [f'150 spawn {ref} -5 0',f'165 spawn {war} -5 5','180 spawn GAAIRC 4 4','200 spawn NANRCT 8 0']
    f=225
    cases=[]
    for tab,ids in batches[:pages]:
        for limit in (999,0,999):
            cases.append([tab,limit,ids])
            for n,name in enumerate(ids):
                orders.append(f'{f} paint {name} {tab} {n} {limit}')
            controls.append(f'{f+2} dump')
            f+=5
    controls.append(f'{f+1} quit')
    (root/'cases.json').write_text(json.dumps(cases))
    return game,binary
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda n:play.run(int(n),'matrix'),sys.argv[1:]))
