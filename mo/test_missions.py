# SPDX-License-Identifier: GPL-3.0-or-later
"""Run four independent campaign starts using the packaged engine and data."""
from pathlib import Path
import os, re, subprocess, tempfile, concurrent.futures
from PIL import Image
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app'/'Contents'
root=Path(tempfile.mkdtemp(dir=here,prefix='openings-'))
print(root,flush=True)
def run(item):
    key,scenario=item
    folder=root/key
    folder.mkdir()
    script=folder/'play.script'
    script.write_text('2102 quit\n')
    shots=folder/'shots'
    shots.mkdir()
    env=dict(os.environ,HOME=str(folder),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
             RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
             RA2_NATIVE_WINDOW_DUMP=str(shots/'win'),RA2_NATIVE_WINDOW_DUMP_MS='4500',
             RA2_NATIVE_ORDERS='900 rects; 1400 rects; 2100 rects', MO_MISSION_ID=key, MO_DIFFICULTY='2')
    with (folder/'run.log').open('w') as log:
        proc=subprocess.run([app/'MacOS/MentalOmega','--data-dir',app/'Resources/Game',
            '--write-dir='+str(folder/'w'),'--input-script='+str(script),
            '--run-to=never','--run-seconds=110','--game-args=-noaudio -CD.'],
            env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=140)
    output=(folder/'run.log').read_text(errors='replace')
    frames=re.findall(r'frames run (\d+)',output)
    n=max([int(x) for x in frames+re.findall(r'^harness-order (\d+) rects:',output,re.M)],default=0)
    passed=('scenario: starting '+scenario+'.MAP' in output and n>=2100 and 'signal ' not in output and 'unrecovered' not in output)
    print(scenario,'frames',n,'PASS' if passed else 'FAIL',flush=True)
    images=sorted(shots.glob('*.bmp'),key=lambda f:f.stat().st_mtime)
    if images:
        Image.open(images[-1]).save(folder/'last.png')
    return passed
missions=[('all1','AREDDAWN'),('sov1','SBLEED'),('EPEACE','EPEACE'),('FNOBODY','FNOBODY')]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    results=list(pool.map(run,missions))
if not all(results):raise SystemExit(1)
