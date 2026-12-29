# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the extended blast iterator. Pass an executable to replay the three campaign regressions."""
from pathlib import Path
import concurrent.futures
import os
import re
import subprocess
import sys
import tempfile
from mission_fixes import iterator

here=Path(__file__).resolve().parent
root=Path(tempfile.mkdtemp(dir=here,prefix='spread-check-'))
print(root,flush=True)
cpp=root/'spread.cpp'
cpp.write_text(r'''
#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <cstdio>
struct Cell { int X,Y; Cell(int x=0,int y=0):X(x),Y(y){} };
'''+iterator+r'''
int main() {
    int count=0;
    for (int radius : {10,11,12,18,127,200,225,255,512,766}) {
        MOWideSpread it;
        Cell c;
        int lastRing=10,lastY=0,lastX=0,expected=0,actual=0;
        for(int y=-radius;y<=radius;++y) for(int x=-radius;x<=radius;++x) {
            int r=std::max(abs(x),abs(y))+std::min(abs(x),abs(y))/2;
            expected+=(r>10 && r<=radius);
        }
        while(it.next(radius,c)) {
            int x=abs(c.X),y=abs(c.Y);
            int r=std::max(x,y)+std::min(x,y)/2;
            assert(r>10 && r<=radius);
            assert(r>lastRing || (r==lastRing && (c.Y>lastY || (c.Y==lastY && c.X>lastX))));
            lastRing=r; lastY=c.Y; lastX=c.X;
            ++actual;
        }
        assert(actual==expected);
        count+=actual;
    }
    printf("PASS %d extended offsets across ten radii, no gaps or repeats\n",count);
}
''')
subprocess.run(['clang++','-std=c++17','-O2',cpp,'-o',root/'spread'],check=True)
subprocess.run([root/'spread'],check=True)

if len(sys.argv)>1:
    binary=Path(sys.argv[1]).resolve()
    game=here.parents[1]/'Mental Omega Native.app/Contents/Resources/Game'
    def check(key):
        folder=root/key
        folder.mkdir()
        script=folder/'play.script'
        script.write_text('362 quit\n')
        env={k:v for k,v in os.environ.items() if not k.startswith(('RA2_','MO_','SDL_','WINE'))}
        env.update(HOME=str(folder),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
            RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
            RA2_NATIVE_ORDERS='30 rects; 120 rects; 360 rects',MO_MISSION_ID=key,MO_DIFFICULTY='2',
            MO_SPREAD_LOG='1')
        with (folder/'run.log').open('w') as log:
            p=subprocess.run([binary,'--data-dir',game,'--write-dir='+str(folder/'w'),
                '--input-script='+str(script),'--run-to=never','--run-seconds=84',
                '--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=105)
        s=(folder/'run.log').read_text(errors='replace')
        spreads=re.findall(r'^mo-spread f\d+ (\S+ radius \d+)',s,re.M)
        passed=(p.returncode==0 and 'scenario: starting '+key+'.MAP' in s and
            'harness-order 120 rects: 1' in s and 'harness-order 360 rects: 1' in s and
            'host: quitting' in s and 'unrecovered' not in s and 'signal ' not in s and bool(spreads))
        print('PASS' if passed else 'FAIL',key,'exit',p.returncode,'extended blasts',len(spreads),
            sorted(set(spreads)),'through frame 360' if passed else 'check run.log',flush=True)
        return passed
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        ok=list(pool.map(check,['EREALITY','EMIGDAL','FCAPSULE']))
    if not all(ok):raise SystemExit(1)
