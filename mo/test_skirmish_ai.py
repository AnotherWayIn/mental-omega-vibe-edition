# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the normal menu, starting units and computer opponent on an unmodified skirmish."""
import os,re,subprocess,sys,tempfile
from pathlib import Path
from solo_app import selected_app, verify_inputs
here=Path(__file__).resolve().parent
root=Path(tempfile.mkdtemp(prefix='ai-match-',dir=here))
print(root,flush=True)
app=selected_app()/'Contents'
binary=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
verify_inputs(binary, app/'Resources/Game')
script=root/'start.script'
script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n7800 quit\n')
# Use existing infantry. Don't add units or force a win or loss.
env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(root),TMPDIR=str(root),
         RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SOAK='300',MO_SURVIVAL_LOG='1',
         RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
         RA2_NATIVE_ORDERS='30 deploy AMCV; 40 hunt; 110 list; 1400 list; 3100 list; 5100 list; 7500 list',
         SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy')
with (root/'run.log').open('w') as log:
    p=subprocess.run([binary,'--data-dir',app/'Resources/Game','--write-dir='+str(root/'w'),
        '--input-script='+str(script),'--run-to=never','--run-seconds=250','--game-args=-noaudio -CD.'],
        cwd='/',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=285)
s=(root/'run.log').read_text(errors='replace')
summaries=[]
for group in s.split('harness-order '):
    results=re.findall(r'^harness-list h1 (\S+) r6 s\d+ @(\d+),(\d+)',group,re.M)
    if results:
        names=[v for v,x,y in results if int(x)>4 and int(y)>4]
        summaries.append(names)
        print('Computer buildings on map',len(names),', '.join(sorted(set(names))))
print('Process exit',p.returncode)
print('\n'.join(l for l in s.splitlines() if l.startswith(('harness-order','run-to: target','soak-house','scenario: starting','host: quitting')))[-1100:])
assert p.returncode==0 and 'signal ' not in s and 'unrecovered' not in s and 'harness-order 30 deploy AMCV: 1' in s
assert 'harness-order 3100 list: ' in s and any(len(a)>=3 for a in summaries)
print('PASS AI expanded its base from its own starting units during a skirmish')
