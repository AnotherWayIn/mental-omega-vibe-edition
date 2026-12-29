# SPDX-License-Identifier: GPL-3.0-or-later
"""Run four independent campaign starts using the packaged engine and data."""
from pathlib import Path
import os, re, subprocess, tempfile
from PIL import Image
from solo_app import selected_app
here=Path(__file__).resolve().parent
app=selected_app()/'Contents'
root=Path(tempfile.mkdtemp(dir=here,prefix='openings-'))
print(root,flush=True)
def run(item):
    key,scenario=item
    folder=root/key
    folder.mkdir()
    script=folder/'play.script'
    script.write_text('2102 quit\n')
    scratch=tempfile.TemporaryDirectory(dir=folder)
    shots=Path(scratch.name)/'shots'
    shots.mkdir()
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(folder),TMPDIR=str(folder),
             RA2_NATIVE_SETTINGS=str(folder/'settings'),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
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
    passed=(proc.returncode==0 and 'scenario: starting '+scenario+'.MAP' in output
            and all(f'harness-order {frame} rects: 1' in output for frame in (900,1400,2100))
            and 'signal ' not in output and 'unrecovered' not in output)
    print(scenario,'frames',n,'PASS' if passed else 'FAIL',flush=True)
    images=sorted(shots.glob('*.bmp'),key=lambda f:f.stat().st_mtime)
    if images:
        with Image.open(images[-1]) as last:
            last.save(folder/'last.png')
    scratch.cleanup()
    return passed
missions=[('all1','AREDDAWN'),('sov1','SBLEED'),('EPEACE','EPEACE'),('FNOBODY','FNOBODY')]
results=[run(item) for item in missions]
if not all(results):raise SystemExit(1)
