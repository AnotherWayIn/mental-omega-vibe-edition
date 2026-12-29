# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise all local payload types on an island map with the game input harness."""
import os,sys,subprocess,tempfile,re
from pathlib import Path
from payload import payloads
here=Path(__file__).resolve().parent
out=Path(tempfile.mkdtemp(dir=here,prefix='crew-'))
print(out,flush=True)
game=out/'Game'
game.mkdir()
app=here.parents[1]/'Mental Omega Native.app/Contents'
source=app/'Resources/Game'
binary=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
for f in source.iterdir():
    if f.suffix!='.yrm' or f.name=='duelingislands.yrm':os.link(f,game/f.name)
script=out/'play.script'
script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n610 quit\n')
orders=['30 deploy AMCV']
for i,k in enumerate(payloads):
    orders.append('%d spawn %s'%(130+i*10,k))
for i,k in enumerate(payloads):
    op={'NABNKRR':'occupants','YAPOWRB':'absorb'}.get(k,'weapon')
    orders.append('%d %s %s'%(250+i,op,k))
orders+=['360 list','600 rects']
env=dict(os.environ,RA2_NATIVE_ORDERS='; '.join(orders),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',MO_DUMP_MAPS='1',MO_DUMP_ARMOR='1')
with (out/'run.log').open('w') as log:
    p=subprocess.run([binary,'--data-dir',game,'--write-dir='+str(out/'w'),'--input-script='+str(script),'--run-to=never','--run-seconds=55','--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=70)
s=(out/'run.log').read_text(errors='replace')
ok=True
for k,items in payloads.items():
    count=sum(n for name,n in items)
    pattern={'NABNKRR':'harness-occupants NABNKRR h[0-9]+ 2p','YAPOWRB':'harness-absorb YAPOWRB cargo 5'}.get(k,'harness-weapon '+k+' .* cargo '+str(count)+' ')
    found=bool(re.search(pattern,s))
    for name,n in items:
        if len(re.findall('harness-list h[0-9]+p '+name+' ',s))<n:found=False
    print('PASS' if found else 'FAIL',k,items,flush=True)
    ok &= found
if not ok or 'harness-order 600 rects: 1' not in s or 'signal ' in s:sys.exit(1)
