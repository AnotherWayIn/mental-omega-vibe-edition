# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a private copy of Peacekeeper to test the inclusive boundary of event 82."""
from pathlib import Path
import os, re, subprocess, tempfile
from content import data
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'
out=Path(tempfile.mkdtemp(dir=here,prefix='boundary-'))
print(out,flush=True)
game=out/'Game'
game.mkdir()
for f in (app/'Resources/Game').iterdir():
    if f.suffix!='.yrm':os.link(f,game/f.name)
source=data('epeace.map')
trigger=b'01000091=3,82,2,0,YURI,13,0,5,82,2,0,YURIPR'
assert source.count(trigger)==1
with (game/'epeace.map').open('xb') as f:
    f.write(source.replace(trigger,trigger.replace(b'0,YURIPR',b'1,YURIPR')))
env=dict(os.environ,HOME=str(out),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',MO_EVENT_LOG='1',MO_MISSION_ID='EPEACE',MO_DIFFICULTY='2',RA2_NATIVE_ORDERS='1300 rects; 1700 rects')
with (out/'run.log').open('w') as log:
    subprocess.run([app/'MacOS/MentalOmega','--data-dir',game,'--write-dir='+str(out/'w'),'--run-to=never','--run-seconds=84','--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=110)
s=(out/'run.log').read_text(errors='replace')
assert re.search('mo-event 82 f[0-9]+ YURIPR h6 count 1 target 1',s)
assert 'harness-order 1300 rects' in s and 'harness-order 1700 rects' not in s
assert 'signal ' not in s and 'unrecovered' not in s
frames=re.findall(r'frames run (\d+)',s)
assert frames and int(frames[-1])==1399, frames
print('PASS test-only threshold of one triggers loss with one YURIPR at frame',frames[-1])
