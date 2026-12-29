# SPDX-License-Identifier: GPL-3.0-or-later
"""Relink build 39's existing objects with only test commands added to yr_harness."""
import argparse, json, hashlib, subprocess, shlex, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
VIBE = HERE.parent
ROOT = HERE.parents[2]
CMAKE = ROOT/'build/mac'
OBJ = VIBE/'objects'

def slot_name(value):
    if not re.fullmatch(r'(v[0-9]+|all|release|final|[.])',value):
        raise argparse.ArgumentTypeError('Use a local slot such as v17, final, release, all or .')
    return value


def contents(stage='dev2'):
    if not re.fullmatch(r'(dev[0-9]+|release|final|[.])',stage):
        raise ValueError('Unexpected build directory')
    return VIBE/stage/'private/Mental Omega Vibe Edition.app/Contents'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def code(p):
    sections = subprocess.check_output(['otool','-l',p], text=True)
    m = re.search(r'sectname __text\s+segname __TEXT\s+addr \S+\s+size (\S+)\s+offset (\d+)',sections)
    start,size = int(m[2]),int(m[1],16)
    return hashlib.sha256(p.read_bytes()[start:start+size]).hexdigest()


def link_inputs():
    ninja = ROOT.parent/'.native-tools/bin/ninja'
    commands = subprocess.check_output([ninja,'-t','commands','yr-native'],cwd=CMAKE,text=True)
    [link]=[shlex.split(s) for s in commands.splitlines()[-1].split(' && ') if ' -o yr-native ' in s]
    link[link.index('libra2_port.a')] = str(OBJ/'libra2_port.a')
    active=json.loads((OBJ/'private/linked.json').read_text())
    for name in active:
        obj=OBJ/name
        if obj.parent not in (OBJ/'common',OBJ/'private') or obj.suffix!='.o' or not obj.is_file():
            raise ValueError('Expected a compiled object from the latest private build')
        [ref]=[x for x in link if x.endswith('/'+obj.name)]
        link[link.index(ref)]=str(obj)
    link=['-Wl,-rpath,@executable_path/../Frameworks' if x.startswith('-Wl,-rpath,') else x for x in link]
    return commands.splitlines(),link


def plant_test(out):
    """Change only the order in which the diagnostic clicks the sidebar."""
    probe=(HERE.parents[1]/'production29/probe.inc').read_text()
    roster=(HERE/'roster.inc').read_text()
    changes={
        'static bool secondBarracks=false,blocked=false;':
            'static bool secondBarracks=false,blocked=false,plantBuilt=false,secondRefinery=false;',
        'if (placed && b && b->PowersUpBuilding[0]) {':
            'if (placed && !stricmp(t->Name(),"NAINDP")) plantBuilt=true;\n'
            '        if (placed && b && b->PowersUpBuilding[0]) {',
        'int n=0; while(n<total && tested[n]!=t) ++n;':
            'if (frame<1900 && !stricmp(t->Name(),"NAINDP")) continue;\n'
            '            int n=0; while(n<total && tested[n]!=t) ++n;',
        'if(blocked && !secondBarracks && !stricmp(t->Name(),"FABARR"))':
            'if(plantBuilt && !secondRefinery && !stricmp(t->Name(),"NAREFN")) secondRefinery=true;\n'
            '                else if(blocked && !secondBarracks && !stricmp(t->Name(),"FABARR"))',
    }
    for marker,replacement in changes.items():
        assert probe.count(marker)==1
        probe=probe.replace(marker,replacement,1)
    assert roster.count('++count;')==1
    roster=roster.replace('++count;',r'fprintf(stderr,"PLANTQUOTE %s price=%d\n",t->Name(),t->Cost_Of(h)); ++count;')
    path=out/'plant.inc'
    path.write_text(probe+'\n'+roster)
    return path


def build(stage,slot,show_sites=False,read_defences=False,production=False,plant=False):
    app=contents(stage)
    out=HERE/slot_name(slot)
    out.mkdir(exist_ok=True)
    _,link=link_inputs()
    src=ROOT/'yr/glue/yr_harness.cpp'
    standard=OBJ/'common/yr_harness.cpp.o'
    args=json.loads(standard.with_suffix('.args').read_text())[0]
    assert args[-1]==str(src)
    src_text=src.read_text()
    markers={'if (words < 1) return(0);':'if (!strcmp(word[0], "capcheck")) return CapCheck(frame,words,word);',
             '#include "slavemgr.h"':'#include "audit.inc"'}
    if show_sites:
        markers['#include "slavemgr.h"']+='\n#include "sites.inc"'
        markers['if (words < 1) return(0);']+='\nif (!strcmp(word[0], "sites")) return AuditSites(frame,words,word);'
    if read_defences:
        markers['#include "slavemgr.h"']+='\n#include "read_defences.inc"'
        markers['if (words < 1) return(0);']+='\nif (!strcmp(word[0], "defences")) return ReadDefences(frame);'
    if production:
        if plant:
            extra=plant_test(out)
            markers['#include "slavemgr.h"']+='\n#include "'+str(extra.relative_to(HERE))+'"'
        else:
            markers['#include "slavemgr.h"']+='\n#include "../../production29/probe.inc"\n#include "roster.inc"'
        markers['if (words < 1) return(0);']+='\nif (!strcmp(word[0], "audit")) return Audit(frame);\nif (!strcmp(word[0], "roster")) return RosterCheck(frame);'
    for marker,text in markers.items():
        assert src_text.count(marker)==1
        src_text=src_text.replace(marker,marker+'\n'+text)
    (HERE/'harness.cpp').write_text(src_text)
    obj=HERE/'harness.cpp.o'
    for opt,v in [('-c',HERE/'harness.cpp'),('-MT',obj),('-MF',HERE/'harness.d'),('-o',obj)]:
        args[args.index(opt)+1]=str(v)
    args.append('-I'+str(src.parent))
    subprocess.run(args,cwd=HERE,check=True)
    reference=app/'MacOS/MentalOmega'
    def relink(out):
        link[link.index('-o')+1]=str(out)
        subprocess.run(link,cwd=CMAKE,check=True)
    baseline=HERE/'baseline'
    relink(baseline)
    sourcehash=code(reference)
    basehash=code(baseline)
    print('Reference __text',sourcehash,'unmodified relink',basehash,flush=True)
    if sourcehash!=basehash:
        raise ValueError('Current objects differ from requested binary. Recheck staging.')
    link[link.index(str(standard))]=str(obj)
    binary=out/'probe'
    relink(binary)
    subprocess.run(['install_name_tool','-change','@rpath/libSDL3.0.dylib',app/'Frameworks/libSDL3.0.dylib',binary],check=True)
    subprocess.run(['codesign','--force','--sign','-','--timestamp=none',binary],check=True)
    provenance=dict(stage=stage,reference=digest(reference),reference_text=sourcehash,relink_text=basehash,probe=digest(binary),
                  gameplay={n:digest(OBJ/'common'/(n+'.cpp.o')) for n in ('house','scenario','session','skirmish','event','netdlg2','aitrig')})
    if production:
        provenance['production']={f.name:digest(f) for f in [HERE/'roster.inc',HERE.parents[1]/'production29/probe.inc']}
        if plant: provenance['plant']=digest(extra)
    (out/'build.json').write_text(json.dumps(provenance,indent=2)+'\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',default='dev2')
    parser.add_argument('--slot',default='.',type=slot_name)
    parser.add_argument('--show-sites',action='store_true')
    parser.add_argument('--read-defences',action='store_true')
    parser.add_argument('--production',action='store_true')
    parser.add_argument('--plant',action='store_true',help='Also test unmodified prices before buying the Industrial Plant')
    args=parser.parse_args()
    if args.plant and (not args.production or args.slot!='v350'):
        parser.error('--plant requires --production --slot v350')
    build(args.stage,args.slot,args.show_sites,args.read_defences,args.production,args.plant)
