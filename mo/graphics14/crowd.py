# SPDX-License-Identifier: GPL-3.0-or-later
"""Time 200 windowed game intervals with 64 extra vehicles, without screenshot pauses."""
from pathlib import Path
import hashlib
import json
import re
import sys
import tempfile
import subprocess
from report import interval, print_stats, check
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'vox14'))
from compare import CROWD, DEFAULT

app=DEFAULT.resolve()/'Contents'
exe=app/'MacOS/MentalOmega'
base=Path(tempfile.mkdtemp(dir=HERE,prefix='dense-'))
mode='performance' if '--performance' in sys.argv else 'modern'
(base/'RA2MD.INI').write_text('[Video]\nScreenWidth=800\nScreenHeight=600\nAllowHiResModes=yes\n')
print(base)
print('Executable SHA-256',hashlib.sha256(exe.read_bytes()).hexdigest())
orders='530 select HTNK 0; 531 centermap; '+''.join(
    f'534 spawn {unit} near HTNK {i%8*2-6} {i//8*2-9}; ' for i,unit in enumerate(CROWD))
script=base/'mission.script'
script.write_text('2 move 324 200\n551 move 217 483\n')
env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(base), TMPDIR=str(base),
         RA2_NATIVE_SETTINGS=str(base/'settings'), SDL_AUDIO_DRIVER='dummy',
         RA2_NATIVE_NO_RELAUNCH='1', RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='1',
         RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_SOAK_END='815', RA2_NATIVE_UNCAPPED='1',
         RA2_NATIVE_IGNORE_FOCUS='1', MO_MISSION_ID='SROAD', MO_DIFFICULTY='0',
         RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SCRIPT_ONLY='1', RA2_NATIVE_ORDERS=orders,
         RA2_NATIVE_WINDOW_SIZE='1152x720', RA2_NATIVE_USABLE_POINTS='1440x900',
         RA2_NATIVE_HD_STATS='1', MO_DISPLAY_MODE='auto', MO_WINDOW_STATS='1',
         MO_PRESENT_TIMING='1',MO_GRAPHICS=mode)
cmd=[exe,'--data-dir',app/'Resources/Game','--write-dir='+str(base),
     '--input-script='+str(script),'--game-args=-noaudio -CD.', '--run-to=soak-end','--run-seconds=200']
with (base/'run.log').open('w') as log:
    subprocess.run(cmd,cwd=base,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=220,check=True)
trace=(base/'run.log').read_text(errors='replace')
spawns=re.findall(r'^harness-spawn (\S+) h\d+ @',trace,re.M)
check(len(spawns)==64 and len(set(spawns))>=50,'Incomplete crowd')
check('soak-end SROAD.MAP played at frame 815' in trace and 'Metal field 1230x868' in trace and
      'mo-graphics: Metal pipeline ready' in trace and '1152x720' in trace, 'Unexpected display')
check(('hd-vehicles: at 2x' in trace)==(mode=='modern') and not re.search(r'mismatched [1-9]',trace),'HD vehicle pixel stamps')
records={int(k):int(v) for k,v in re.findall(r'^mo-present (\d+) \d+ \d+ \d+ \d+ (\d+)$',trace,re.M)}
stats=interval([records[i] for i in range(600,801)])
print('PASS',mode,'extra vehicles',len(spawns),'types',len(set(spawns)))
print_stats('SDL return',dict(dense=stats))
(base/'summary.json').write_text(json.dumps(stats,indent=2))
