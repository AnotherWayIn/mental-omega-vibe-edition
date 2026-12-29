# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate timed combat stat effects in the native engine on an unedited map."""
from pathlib import Path
import os,re,subprocess,tempfile,sys,concurrent.futures
from effects import effects, intrinsic

here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'

def unit():
    from effects import state, entries
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        src=Path(tmp)/'state.cpp'
        exe=Path(tmp)/'check'
        src.write_text(r"""
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <strings.h>
#include <vector>
#define stricmp strcasecmp
int Frame=0;
struct TechnoClass {
    int ID;
    bool hidden;
    void Do_Uncloak(bool) { hidden=false; }
    TechnoClass *Techno_Type_Class() {return this;}
    const char *Name() {return "TEST";}
};
struct CRCEngine {
    std::vector<int> words;
    void operator()(int value) {words.push_back(value);}
};
""" +state.replace('@RULES@',',\n'.join(entries()))+''.join(['\nint main(){\n']+
 ['assert(MOEffectFind("%s"));\n'%k.lower() for k in effects])+r"""
    TechnoClass a{42,true}, b{1066,true};
    auto bond=MOEffectFind("BONDBREAKERWH");
    auto gas=MOEffectFind("GENETICGASWH");
    auto paint=MOEffectFind("BULLDOGPAINTERWH");
    MOEffectAdd(&a,bond);
    MOEffectAdd(&b,gas);
    MOEffectAdd(&a,bond);
    MOEffectAdd(&a,gas);
    assert(std::abs(MOEffectValue(&a,1)-.64)<1e-9);
    assert(MOEffectSpeed(&a)==.75 && MOEffectValue(&a,3)==1.75);
    assert(MOEffectValue(&b,1)==1);
    CRCEngine snapshot;
    MOEffectCRC(&a,snapshot);
    assert(snapshot.words==std::vector<int>({bond->index,85,bond->index,85,gas->index,120}));
    for(int i=0;i<85;i++) MOEffectUpdate(&a,MOEffectTick);
    assert(MOEffectValue(&a,1)==1 && MOEffectSpeed(&a)==.75);
    MOEffectAdd(&a,paint);
    assert(!a.hidden && b.hidden);
    MOEffectUpdate(&a,MOEffectEnter);
    assert(MOEffectValue(&a,1)==1 && MOEffectSpeed(&a)==.75);
    MOEffectAdd(&a,gas);
    assert(MOEffectSpeed(&a)==.75);
    CRCEngine refreshed;
    MOEffectCRC(&a,refreshed);
    assert(refreshed.words==std::vector<int>({gas->index,120}));
    MOEffectUpdate(&a,MOEffectDelete);
    assert(MOEffectSpeed(&a)==1 && MOEffectSpeed(&b)==.75);
    MOEffectUpdate(&b,MOEffectDelete);
    auto mine=MOEffectFind("YMIN");
    MOEffectAdd(&a,mine);
    for(int i=0;i<1500;i++) MOEffectUpdate(&a,MOEffectTick);
    assert(!MOEffectCloak(&a));
    for(int i=0;i<150;i++) MOEffectUpdate(&a,MOEffectTick);
    assert(MOEffectCloak(&a));
    MOEffectUpdate(&a,MOEffectDelete);
    assert(!MOEffects(&a));
}
""")
        subprocess.run(['clang++','-std=c++17',src,'-o',exe],check=True)
        subprocess.run([exe],check=True)
    print('PASS effect lookup, stacking, expiration, decloak, discard, refresh, checksum inputs, renewal and cleanup',flush=True)

def skirmish(binary,orders):
    out=Path(tempfile.mkdtemp(dir=here,prefix='effect-'))
    print(out,flush=True)
    script=out/'play.script'
    script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n790 quit\n')
    env=dict(os.environ,HOME=str(out),RA2_NATIVE_ORDERS=orders,MO_EFFECT_LOG='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
             RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1')
    with (out/'run.log').open('w') as log:
        subprocess.run([binary,'--data-dir',app/'Resources/Game','--write-dir='+str(out/'w'),'--input-script='+str(script),
                        '--run-to=never','--run-seconds=70','--game-args=-noaudio -CD.'],
                       env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=90)
    trace=(out/'run.log').read_text(errors='replace')
    for line in trace.splitlines():
        if line.startswith(('mo-effect ','harness-order ')):print(line)
    assert 'harness-order 760 rects: 1' in trace and 'signal ' not in trace and 'unrecovered' not in trace
    return trace

base='30 deploy AMCV; 100 spawn NATBNKK; 120 spawn SIEG; 140 spawn MTNK near SIEG 4 0; 150 fire SIEG MTNK; 310 kill SIEG; 760 rects'
paint='30 deploy AMCV; 120 spawn ETNK2; 140 spawn MTNK enemy near ETNK2 4 0; 150 fire ETNK2 MTNK; 250 kill ETNK2; 760 rects'
slow=paint.replace('ETNK2','HBIRD')
stack=paint.replace('ETNK2','SYNC').replace('MTNK','GAPOWR').replace('250 kill','420 kill')
# CYCL_1 is an area-fire passenger. Firing it outside its carrier tests a
# different configuration and never exercises the intended self buff.
cyclops='30 deploy AMCV; 120 spawn CYCL; 140 spawn MTNK enemy near CYCL 2 0; 150 fire CYCL MTNK; 300 list; 400 kill CYCL; 760 rects'

def verify(trace,source,target,stat,want,frames,refresh=False):
    matches=re.findall(r'^mo-effect f(\d+) (apply|refresh|expire) '+source+' '+target+r' (.*)$',trace,re.M)
    assert matches and matches[0][1]=='apply' and matches[-1][1]=='expire',(source,matches)
    if refresh:assert any(step=='refresh' for _,step,_ in matches)
    for _,step,row in matches:
        values=row.split()
        value=float(values[values.index(stat)+1])
        assert abs(value-(1 if step=='expire' else want)) < .0001,(source,value,want)
    elapsed=int(matches[-1][0])-int(matches[-2][0])
    # Timer ticks use TechnoClass::AI, which can precede or follow the impact
    # within its frame, and may be skipped by the base engine for one update.
    assert abs(elapsed-frames)<=1,(source,elapsed)
    print('PASS',source,target,stat,want,'for',frames,'ticks, observed interval',elapsed,'frames')

def verify_stack(trace):
    rows=re.findall(r'^mo-effect f(\d+) (apply|expire) BONDBREAKERWH GAPOWR speed 1 armor (\S+)',trace,re.M)
    start=[]
    for frame,action,armor in rows:
        if action=='apply':start.append(int(frame))
        else:assert abs(int(frame)-start.pop(0)-85)<=1
        assert abs(float(armor)-0.8**len(start))<0.0001
    assert not start and len(rows)>=4
    print('PASS',len(rows)//2,'Bond Breaker activations and expirations')

def verify_cyclops(trace):
    carrier=re.search(r'^harness-list h0p CYCL .*? @(\d+,\d+) ',trace,re.M)
    passenger=re.search(r'^harness-list h0p CYCL_1 .*? @(\d+,\d+) ',trace,re.M)
    assert carrier and passenger and carrier[1]==passenger[1]
    assert 'harness-order 150 fire CYCL MTNK: 1' in trace
    assert not re.search(r'^mo-effect f\d+ (apply|refresh) CYCLOPSBUFFWH MTNK ',trace,re.M)
    verify(trace,'CYCLOPSBUFFWH','CYCL','fire',2,30,refresh=True)
    print('PASS Cyclops with its support passenger buffed the carrier and left the enemy unaffected')

if __name__=='__main__':
    unit()
    if '--unit-only' in sys.argv:sys.exit(0)
    print(len(effects)-len(intrinsic),'warhead and',len(intrinsic),'intrinsic stat profiles')
    args=[a for a in sys.argv[1:] if a not in ('--extended','--cyclops-only')]
    binary=Path(args[0]).resolve() if args else app/'MacOS/MentalOmega'
    if '--cyclops-only' in sys.argv:
        verify_cyclops(skirmish(binary,cyclops))
        sys.exit(0)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        runs=[pool.submit(skirmish,binary,o) for o in (base,paint)]
        base_run,paint_run=[future.result() for future in runs]
    verify(base_run,'SIEGFRIEDWH','MTNK','speed',.5,60)
    verify(base_run,'NATBNKK','NATBNKK','armor',1.4,600)
    verify(paint_run,'BULLDOGPAINTERWH','MTNK','armor',.85,150,refresh=True)

    if '--extended' in sys.argv:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            runs=[pool.submit(skirmish,binary,o) for o in (slow,stack,cyclops)]
            slow_run,stack_run,cyclops_run=[future.result() for future in runs]
        verify(slow_run,'TIMEWARP1WH','MTNK','speed',.5,420,refresh=True)
        verify(slow_run,'TIMEWARP1WH','MTNK','fire',.5,420,refresh=True)
        verify_stack(stack_run)
        verify_cyclops(cyclops_run)
