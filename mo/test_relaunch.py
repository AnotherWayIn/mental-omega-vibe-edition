# SPDX-License-Identifier: GPL-3.0-or-later
"""Open saves through Single Player from a cold launch, using test profiles only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('solo', type=Path, help='Reports directory printed by test_solo.py')
cli.add_argument('--app', type=Path, default=here.parents[1]/'Mental Omega Native.app')
args = cli.parse_args()
contents = args.app.resolve()/'Contents'
exe = contents/'MacOS/MentalOmega'
root = Path(tempfile.mkdtemp(dir=here, prefix='relaunch-'))
print(root, flush=True)
print('Executable SHA-256', hashlib.sha256(exe.read_bytes()).hexdigest(), flush=True)

def location(report):
    path = Path((args.solo/(report+'.log')).read_text().splitlines()[0])
    assert path.resolve().parent == here
    return path

def launch(item):
    scenario, source = item
    profile = root/scenario
    profile.mkdir()
    shutil.copyfile(source, profile/source.name)
    script = profile/'play.script'
    script.write_text('s1+1000 click 720 220\ns2+1000 click 720 262\n'
                      's3+2000 click 300 137\ns3+2600 click @ctl=1039\n'
                      's4+3000 move 316 300\n')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(profile), TMPDIR=str(profile),
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_SCRIPT_AS_USER='1', RA2_NATIVE_DIALOG_LOG='1',
               RA2_NATIVE_STG_LOG='1', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_CRASH_TRACE='1',
               RA2_NATIVE_ORDERS='15 scenario; 20 list; 290 rects')
    log = profile/'run.log'
    with log.open('w') as out:
        p = subprocess.run([exe,'--data-dir',contents/'Resources/Game','--write-dir='+str(profile),
                            '--game-args=-noaudio -CD.', '--input-script='+str(script),
                            '--run-seconds=110','--run-to=frames','--frames=300'],
                           cwd='/',env=env,stdout=out,stderr=subprocess.STDOUT,timeout=130)
    trace = log.read_text(errors='replace')
    assert p.returncode == 0 and 'unrecovered' not in trace, log
    assert 'resume: loaded' not in trace and 'dialog shown #3 ' in trace, log
    assert re.search(r'^stg: open '+re.escape(source.name)+r' -> .* mode 20$',trace,re.M), log
    assert 'stg: load object ' in trace and 'harness-scenario '+scenario in trace, log
    assert 'harness-order 290 rects: 1' in trace and 'run-to: reached frames' in trace, log
    assert source.read_bytes() == (profile/source.name).read_bytes(), log
    print('PASS Single Player → Load Saved Game', scenario, source.name, '300 frames', flush=True)

manual, = (location('menu')/'w').glob('SAVE????.SAV')
cases = [('BLOODFEUDREDUX.YRM', manual),
         ('EPEACE.MAP', location('mission')/'w/EPEACE.MO401.sav'),
         ('SROAD.MAP', location('midmission')/'profile/WATCH.SAV')]
with ThreadPoolExecutor(max_workers=3) as workers:
    list(workers.map(launch, cases))
