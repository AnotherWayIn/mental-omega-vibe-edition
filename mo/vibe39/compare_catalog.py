# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the build 38 and current map readers inside one unshipped local diagnostic."""
import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import os, re, subprocess, tempfile

HERE=Path(__file__).resolve().parent
def module(name,path):
    spec=spec_from_file_location(name,HERE/path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

audit=module('catalog_link','tech_audit/build.py')
builder=module('builder39','build.py')
CHECK=r"""
            wchar_t oldDescription[64];
            char oldDigest[32], oldModes[256]={};
            memcpy(oldDescription,description,sizeof(description));
            memcpy(oldDigest,digest_buffer,sizeof(oldDigest));
            bool oldOfficial=official;
            int oldMin=min_players,oldMax=max_players;
            static unsigned int sequence=0;
            bool olderFirst=(sequence++ & 1)==0;
            unsigned long long cpu[2];
            for(int pass=0;pass<2;pass++) {
                bool older=olderFirst==(pass==0);
                unsigned long long start=moThreadNS();
                if (older) Read_Map_Header38(file_name,oldDescription,oldDigest,oldModes,&oldOfficial,&oldMin,&oldMax);
                else Read_Map_Header(file_name,description,digest_buffer,game_modes,&official,&min_players,&max_players);
                cpu[older ? 0 : 1]=moThreadNS()-start;
            }
            bool ok=oldOfficial==official && oldMin==min_players && oldMax==max_players &&
                !strcmp(oldDigest,digest_buffer) && !strcmp(oldModes,game_modes);
            for(int j=0; j<64 && ok; j++) {
                ok=oldDescription[j]==description[j];
                if (!oldDescription[j]) break;
            }
            ra2_fprintf(stderr,"index-test %s %d %u %u\n",file_name,(int)ok,
                    (unsigned)cpu[0],(unsigned)cpu[1]);
"""
def build(folder,app):
    builder.ensure_source_alias()
    commands,link=audit.link_inputs()
    source=(HERE/'generated/units/session.cpp').read_text()
    reference=(HERE.parent/'vibe38/generated/units/session.cpp').read_text()
    impl='void __fastcall Read_Map_Header(char const *filename,'
    assert source.count(impl)==reference.count(impl)==1
    prior=reference[reference.index(impl):reference.index('void SessionClass::Read_Scenario_Descriptions')]
    prior=prior.replace('Read_Map_Header(','Read_Map_Header38(')
    marker='Read_Map_Header(file_name, description, digest_buffer, game_modes, &official, &min_players, &max_players);'
    assert source.count(marker)==1
    test=folder/'session.cpp'
    test.write_text(source.replace(impl,prior+'\nextern "C" unsigned long long moThreadNS();\n'+impl).replace(marker,CHECK))
    clock=folder/'clock.o'
    subprocess.run(['clang','-arch','arm64','-mmacosx-version-min=13.0','-x','c','-c','-','-o',clock],check=True,text=True,
        input='#include <time.h>\nunsigned long long moThreadNS(void) { return clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID); }\n')
    _,obj=builder.stage.make_object(('gen-yr/units/session.cpp',test,folder,False),commands)
    def relink(out):
        link[link.index('-o')+1]=str(out)
        subprocess.run(link,cwd=audit.CMAKE,check=True)
    baseline=folder/'reference'
    relink(baseline)
    code=audit.code(app/'MacOS/MentalOmega')
    assert code==audit.code(baseline),'Current objects do not match the requested build'
    print('Reference text matches',code,flush=True)
    link[link.index(str(audit.OBJ/'common/session.cpp.o'))]=obj
    link.append(str(clock))
    exe=folder/'compare'
    relink(exe)
    subprocess.run(['install_name_tool','-change','@rpath/libSDL3.0.dylib',app/'Frameworks/libSDL3.0.dylib',exe],check=True)
    subprocess.run(['codesign','--force','--sign','-','--timestamp=none',exe],check=True)
    return exe

def run(folder,exe,app):
    run=Path(tempfile.mkdtemp(dir=folder))
    print(run,flush=True)
    data=app/'Resources/Game'
    profile=run/'w'
    profile.mkdir()
    env=dict(PATH='/usr/bin:/bin',HOME=str(run),TMPDIR=str(run),RA2_NATIVE_SETTINGS=str(run/'settings'),
        RA2_NATIVE_NO_RELAUNCH='1',SDL_AUDIO_DRIVER='dummy',SDL_VIDEO_DRIVER='dummy',RA2_NATIVE_TEST_LAN_LOOPBACK='1',
        RA2_NATIVE_IPX_PORT='35962',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',MO_DUMP_MAPS='1')
    with (run/'run.log').open('w') as log:
        cmd=[exe,'--data-dir',data,'--write-dir='+str(profile),'--run-to=menu','--run-seconds=160','--game-args=-noaudio -CD.']
        subprocess.run(cmd,env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT,timeout=430,check=True)
    compare(run)

def compare(run):
    text=(run/'run.log').read_text(errors='replace')
    cases=re.findall(r'^index-test (\S+) (\d) (\d+) (\d+)',text,re.M)
    assert len(cases)==len({m[0] for m in cases})==778,len(cases)
    bad=[m[0] for m in cases if m[1]!='1']
    assert not bad,bad
    old,new=[sum(int(row[i]) for row in cases)/1e6 for i in (2,3)]
    print('PASS',len(cases),'actual file headers matched including digest, title, modes, player counts, official flag')
    print(f'Game thread CPU time for all headers, previous {old:.2f} ms, new {new:.2f} ms, saving {(old-new)/old:.2%}')
    print('Reader order alternates, 389 maps in each order. Times cover map header reads, excluding rendering and startup.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',default='.')
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--verify',type=Path)
    args=parser.parse_args()
    if args.verify:
        compare(args.verify)
    else:
        out=HERE/'catalog-test'
        out.mkdir(exist_ok=True)
        app=audit.contents(args.stage)
        if args.run:run(out,out/'compare',app)
        else:build(out,app)
