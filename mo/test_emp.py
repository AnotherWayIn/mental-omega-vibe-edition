# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the generated duration logic and a real Dragonfly EMP in a skirmish."""
from pathlib import Path
import os,re,subprocess,sys,tempfile,concurrent.futures
from emp import counter, entries, targets, helpers, profiles, warheads

here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'
def check_counter():
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        compiler=Path(tmp)/'emp_test.cpp'
        exe=Path(tmp)/'emp_test'
        lookup=helpers.split('static bool MOEmpImmune')[0]
        lookup=lookup.replace('@PULSES@',',\n'.join(entries())).replace('@ROSTER@',',\n'.join(targets()))
        compiler.write_text('#include <cassert>\n#include <strings.h>\n#include <cstdio>\n#define stricmp strcasecmp\n'+counter+lookup+'''
int main(){
  int old,duration,cap,p;
  while(scanf("%d %d %d %d",&old,&duration,&cap,&p)==4)
    printf("%d\\n",MOEmpCounter(old,duration,cap,p));
''' + ''.join('  assert(MOEmpProfile("%s"));\n'%k.lower() for k in profiles)
         + ''.join('  assert(MOEmpLookup("%s")->duration==%s);\n'%(k.lower(),v['emp.duration']) for k,v in warheads.items())+'}\n')
        subprocess.run(['clang++','-std=c++17',compiler,'-o',exe],check=True)
        cases=[]
        expected=[]
        pairs={(int(row['emp.duration']),int(row.get('emp.cap','-1'))) for row in warheads.values()}
        pairs.update([(10,20),(10,0),(10,-1),(-10,20),(-10,0),(-10,-1),(0,0)])
        for amt,cap in sorted(pairs):
            for old in (0,1,5,7,10,15,20,25,50,60,300,7200,2147483647):
                for p in (25,50,100):
                    if amt>0:
                        scaled=amt*p//100
                        value=max(old,scaled if cap<0 else min(cap or 2147483647,old+scaled))
                    elif amt<0:
                        value=max(0,min(cap if cap>=0 else old,old+amt))
                    else:value=old
                    cases.append(f'{old} {amt} {cap} {p}\n')
                    expected.append(value)
        result=subprocess.check_output([exe],text=True,input=''.join(cases))
        assert list(map(int,result.split()))==expected
        print('PASS',len(cases),'duration cases,',len(warheads),'warheads,',len(profiles),'target configurations',flush=True)

def skirmish(binary,orders):
    out=Path(tempfile.mkdtemp(dir=here,prefix='emp-'))
    print(out,flush=True)
    script=out/'play.script'
    script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n500 quit\n')
    env=dict(os.environ,HOME=str(out),RA2_NATIVE_ORDERS=orders,MO_EMP_LOG='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
             RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1')
    with (out/'run.log').open('w') as log:
        subprocess.run([binary,'--data-dir',app/'Resources/Game','--write-dir='+str(out/'w'),'--input-script='+str(script),
                        '--run-to=never','--run-seconds=55','--game-args=-noaudio -CD.'],
                       env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=80)
    trace=(out/'run.log').read_text(errors='replace')
    for line in trace.splitlines():
        if line.startswith(('mo-emp ','harness-order ')):print(line)
    assert 'harness-order 480 rects: 1' in trace and 'signal ' not in trace and 'unrecovered' not in trace
    return trace

orders='30 deploy AMCV; 105 spawn EDRN; 125 spawn MTNK near EDRN 3 0; 150 fire EDRN MTNK; 250 kill EDRN; 480 rects'
pulse='30 deploy AMCV; 105 spawn CBRIS; 125 spawn MTNK near CBRIS 4 0; 127 spawn CTNK near MTNK 0 1; 129 spawn TRIKE near MTNK 1 0; 131 spawn AIHOWI near MTNK 1 1; 150 fire CBRIS MTNK; 250 kill CBRIS; 480 rects'

def verify(trace,area):
    hits=list(map(int,re.findall(r'mo-emp f(\d+) EMPBEAMWH MTNK \d+ -> 120',trace)))
    end=re.search(r'mo-emp recovered f(\d+) MTNK',trace)
    assert hits and end and int(end[1])-hits[-1] in (119,120)
    print('PASS Dragonfly EMP and timer recovery after',len(hits),'hits')

    assert re.search(r'mo-emp f\d+ EMPBEAMWH MTNK [1-9]\d* -> 120',trace)
    assert 'harness-order 131 spawn AIHOWI near MTNK 1 1: 1' in area
    assert 'SEITAADEMPWH AIHOWI' not in area
    frames=set()
    for target,duration in [('MTNK',300),('CTNK',150),('TRIKE',75)]:
        first=re.search(r'mo-emp f(\d+) SEITAADEMPWH '+target+' 0 -> '+str(duration),area)
        end=re.search(r'mo-emp recovered f(\d+) '+target,area)
        assert first and end and int(end[1])-int(first[1]) in (duration-1,duration),target
        frames.add(first[1])
    assert len(frames)==1
    print('PASS area EMP at full, half and quarter duration and explicit immunity')

if __name__=='__main__':
    check_counter()
    if '--unit-only' in sys.argv:sys.exit(0)
    binary=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        runs=[pool.submit(skirmish,binary,o) for o in (orders,pulse)]
        verify(*(f.result() for f in runs))
