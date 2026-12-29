# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise short-game defeat during changes of ownership inventory."""
from pathlib import Path
import os,re,subprocess,tempfile
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'
out=Path(tempfile.mkdtemp(dir=here,prefix='survival-'))
print(out,flush=True)
script=out/'play.script'
script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n600 quit\n')
orders='30 deploy AMCV; 120 spawn FMCV; 145 spawn NABNKRR; 170 kill GACNST; 250 list; 300 kill FMCV'
env=dict(os.environ,HOME=str(out),RA2_NATIVE_ORDERS=orders,SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',MO_SURVIVAL_LOG='1')
with (out/'run.log').open('w') as log:
    p=subprocess.run([app/'MacOS/MentalOmega','--data-dir',app/'Resources/Game','--write-dir='+str(out/'w'),'--input-script='+str(script),'--run-to=never','--run-seconds=40','--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=60)
s=(out/'run.log').read_text(errors='replace')
for line in s.splitlines():
    if line.startswith(('mo-survival','harness-order','harness-kill')): print(line)
assert 'signal ' not in s and 'unrecovered' not in s
assert 'mo-survival f90 base 0 building 1 defeated 0' in s
assert re.search('harness-list h[0-9]+p NABNKRR ',s)
assert re.search('harness-list h[0-9]+p FMCV ',s)
assert 'mo-survival f270 base 1 building 0 defeated 0' in s
assert re.search('mo-survival f3[0-9]+ base 0 building 0 defeated 1',s)
print('PASS construction yard, Foehn MCV and excluded bunker in Short Game')
