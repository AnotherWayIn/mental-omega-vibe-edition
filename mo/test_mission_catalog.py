# SPDX-License-Identifier: GPL-3.0-or-later
"""Smoke-test all 97 entries from a snapshot of the signed native app.

Use MO_TEST_APP to choose an installed bundle. Set MO_FRAMES to at least 120 to
select a longer run. The default uses one worker. Each
mission gets a separate process, home, write directory and log. Set MO_ONLY
to a comma-separated list of battle IDs to exercise a subset. This checks
initial load and progression only. It cannot establish campaign completion.
"""
from pathlib import Path
import concurrent.futures
import hashlib
import os
import plistlib
import re
import subprocess
import tempfile
import time
from solo_app import selected_app

here=Path(__file__).resolve().parent
if not __debug__:
    raise SystemExit('Run with assertions enabled')
bundle=selected_app()
if not (bundle/'Contents/MacOS/MentalOmega').is_file() or not (bundle/'Contents/Resources/Game/Missions.tsv').is_file():
    raise SystemExit('Choose the installed Vibe Edition bundle with MO_TEST_APP')
root=Path(tempfile.mkdtemp(dir=here,prefix='catalog-'))
started=time.monotonic()
frames=int(os.environ.get('MO_FRAMES','120'))
level=int(os.environ.get('MO_DIFFICULTY','1'))
if level not in range(3): raise ValueError('MO_DIFFICULTY must be 0, 1 or 2')
difficulty=['Easy','Normal','Hard'][level]
if frames<120: raise ValueError('MO_FRAMES must be at least 120')
limit=115+frames//5
checkpoints=sorted({30,120,frames})
print(root,flush=True)
# Pin the exact executable, SDL and data even if the app is repackaged mid-run.
scratch=tempfile.TemporaryDirectory(dir=root)
snapshot=Path(scratch.name)/bundle.name
subprocess.run(['cp','-cR',bundle,snapshot],check=True)
subprocess.run(['codesign','--verify','--deep','--strict',snapshot],check=True)
app=snapshot/'Contents'
game=app/'Resources/Game'
exe=app/'MacOS/MentalOmega'
info=plistlib.loads((app/'Info.plist').read_bytes())
print('Version',info['CFBundleShortVersionString'],'build',info['CFBundleVersion'],
      'SHA-256',hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
expected={}
section=''
for line in (game/'battlemd.ini').read_text('latin1').splitlines():
    line=line.partition(';')[0].strip()
    if line.startswith('['):
        section=line[1:].partition(']')[0].strip().lower()
    elif line.partition('=')[0].strip().lower()=='scenario':
        expected[section]=line.partition('=')[2].strip().upper()
entries=[s.split('\t',1) for s in (game/'Missions.tsv').read_text().splitlines()]
assert len(entries)==len(set(key.lower() for key,_ in entries))==97
assert all(re.fullmatch(r'[A-Za-z0-9_]+',key) for key,_ in entries)
if os.environ.get('MO_ONLY'):
    subset={key.strip().lower() for key in os.environ['MO_ONLY'].split(',')}
    entries=[row for row in entries if row[0].lower() in subset]
    if len(entries)!=len(subset):
        raise ValueError('Unknown entries: '+str(subset-{k.lower() for k,_ in entries}))
workers=max(1,min(int(os.environ.get('MO_WORKERS','1')),os.cpu_count() or 4))
print(f'{difficulty} difficulty, {frames} simulation frames, headless with audio and movies skipped,',workers,'workers',flush=True)
batch=os.environ.get('MO_TEST_RENDER_BATCH')=='1'
if batch:print('Headless video sampled every 12 frames, simulation runs every frame',flush=True)

def run(item):
    key,title=item
    scenario=expected.get(key.lower())
    if not scenario:return 'missing scenario mapping'
    folder=root/key
    folder.mkdir()
    script=folder/'play.script'
    script.write_text(f'{frames+2} quit\n')
    env={'PATH':'/usr/bin:/bin:/usr/sbin:/sbin','TMPDIR':str(folder),'MO_ACTION_LOG':'1'}
    if batch:env['MO_TEST_RENDER_BATCH']='1'
    env.update(HOME=str(folder),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
        RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SOAK='120',MO_SPREAD_LOG='1',RA2_NATIVE_UNCAPPED='1',
        RA2_NATIVE_ORDERS='; '.join(f'{frame} rects' for frame in checkpoints),MO_MISSION_ID=key,MO_DIFFICULTY=str(level))
    with (folder/'run.log').open('w') as log:
        try:
            p=subprocess.run([exe,'--data-dir',game,'--write-dir='+str(folder/'w'),
                '--input-script='+str(script),'--run-to=never',f'--run-seconds={limit}',
                '--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,
                stderr=subprocess.STDOUT,timeout=limit+18)
        except subprocess.TimeoutExpired:
            return f'timeout after {limit+18} seconds'
    s=(folder/'run.log').read_text(errors='replace')
    errors=[]
    if f'mo-level player {level} cpu {2-level}' not in s:
        errors.append('incorrect campaign difficulty')
    if 'mo-airburst' in s:
        errors.append('unresolved airburst weapon')
    found=re.findall(r'^scenario: starting (\S+)',s,re.M)
    if not found or found[0].upper()!=scenario:
        errors.append('expected '+scenario+' got '+str(found))
    for frame in checkpoints:
        if f'harness-order {frame} rects: 1' not in s: errors.append(f'missing frame {frame}')
    if p.returncode:errors.append('exit '+str(p.returncode))
    if 'host: quit requested' not in s or 'host: quitting' not in s:errors.append('no scripted exit')
    fault=re.search(r'^.*(?:signal \d+|unrecovered|assertion failed|fatal error).*$',s,re.M|re.I)
    if fault: errors.append(fault.group(0)[:140])
    return ', '.join(errors)

failed=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
    jobs={pool.submit(run,item):item for item in entries}
    for i,future in enumerate(concurrent.futures.as_completed(jobs),1):
        key,title=jobs[future]
        try:reason=future.result()
        except Exception as e:reason=repr(e)
        if reason:failed.append(key)
        print('FAIL' if reason else 'PASS',str(i).rjust(2),key,expected.get(key.lower()),title,reason,flush=True)
scratch.cleanup()
print('Summary',len(entries)-len(failed),'passed,',len(failed),'failed of',len(entries),'elapsed',round(time.monotonic()-started),'seconds')
if failed:
    print('Failed entries',', '.join(failed))
    raise SystemExit(1)
