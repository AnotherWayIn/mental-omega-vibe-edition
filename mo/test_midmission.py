# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare live objective timing across an in-progress Road to Nowhere save."""
from pathlib import Path
import os, re, subprocess, sys, tempfile
from test_objectives import commands, sidebar
from solo_app import selected_app, verify_inputs

here = Path(__file__).resolve().parent
app = selected_app()/'Contents'
exe = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
root = Path(tempfile.mkdtemp(prefix="resume-SROAD-", dir=here))
print(root, flush=True)
verify_inputs(exe, app/'Resources/Game')
profile = root/'profile'
profile.mkdir()

def run(resume):
    name = 'after' if resume else 'before'
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(root), TMPDIR=str(root),
        RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='1', RA2_NATIVE_MOVIE_SKIP='1',
        RA2_NATIVE_SOAK_DUMP='1901',MO_SAVE_LOG='1',MO_FOUNDATION_LOG='1',
        RA2_NATIVE_SOAK_END='3100', RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_CRASH_TRACE='1',
        RA2_NATIVE_IGNORE_FOCUS='1', SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    script = root/(name+'.script')
    script.write_text('1 move 316 300\n' if resume else sidebar())
    cmd = [exe, '--data-dir', app/'Resources/Game', '--write-dir='+str(profile),
        '--input-script='+str(script), '--game-args=-noaudio -CD.', '--run-to=soak-end',
        '--run-seconds=240']
    orders = ['+2100 units ICBM','+3050 units ICBM']
    if resume:
        cmd.append('--load-save=WATCH.SAV')
    else:
        orders = [s for s in commands() if int(s.split()[0])<1900] + orders
        env.update(MO_MISSION_ID='SROAD',MO_DIFFICULTY='0', RA2_NATIVE_SOAK_SEED='1',
                   RA2_NATIVE_SAVE_AT='1900,WATCH.SAV')
    env.update(RA2_NATIVE_ORDERS='; '.join(orders))
    path = root/(name+'.log')
    with path.open('w') as out:
        p = subprocess.run(cmd,env=env,cwd='/',stdout=out,stderr=subprocess.STDOUT,timeout=270)
    s = path.read_text(errors='replace')
    assert p.returncode == 0 and 'unrecovered' not in s and 'force-end:' not in s
    assert 'soak-end SROAD.MAP' in s and 'at frame 3100' in s
    assert ('resume: loaded WATCH.SAV' if resume else 'harness-save: frame 1900: saved WATCH.SAV') in s
    return s

before, after = run(False), run(True)
saved=re.findall(r'mo-save routes saved (\d+ cells \d+ edges)',before)
restored=re.findall(r'mo-save routes loaded (\d+ cells \d+ edges)',after)
assert saved and restored==saved[-1:]
print('PASS restored map routes',restored[0])
built=set(re.findall(r'^mo-foundation art (.*)$',before,re.M))
rebuilt=set(re.findall(r'^mo-foundation load (.*)$',after,re.M))
assert built==rebuilt and len(built)>=76
assert {'NANRCT 4x4 cells14 exits20','CAPALACE04 8x15 cells120 exits50'}<=rebuilt
print('PASS',len(rebuilt),'custom building footprints and outlines across reload')
def events(s):
    return [(int(f),key) for f,key in re.findall(r'^soak-trigger (\d+) gone (\d+)',s,re.M)
            if 1900<int(f)<3100]
def launchers(s):
    return re.findall(r'^harness-units ICBM (@\d+,\d+) .*? s(\d+) ',s,re.M)
def economies(s):
    return [(int(f),int(c)) for f,c in re.findall(r'^soak-digest (\d+) .*? credits (\d+) ',s,re.M)
            if int(f) in (2000,2100,2200)]
def state(s):
    return re.findall(r'^soak-digest 1901 \w+ (technos .*?)$',s,re.M)
errors=[]
for title,check in [('first resumed frame',state),('trigger activations',events),('objective positions and health',launchers),
                    ('credits during production',economies)]:
    x,y = check(before),check(after)
    print(title, x, y,flush=True)
    if not x or x!=y: errors.append(title)
assert not errors,errors
assert len(events(after))>=5 and len(launchers(after))==4
def digests(trace):
    return {int(k):v for k,v in re.findall(r'^soak-digest (\d+) (.*)$',trace,re.M)
            if 1900<int(k)<=3100}
live,loaded=digests(before),digests(after)
assert sorted(live)==sorted(loaded)==list(range(1901,3101))
for frame in sorted(live):
    assert live[frame]==loaded[frame],(frame,live[frame],loaded[frame])
print('PASS 1200 identical simulation digests including random state, credits, object counts and IDs')
print('PASS saved Road to Nowhere at frame 1900, resumed in a new process and matched five timed events through frame 3100')
