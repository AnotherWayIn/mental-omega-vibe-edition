# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay an active firefight in another process with no orders between save and comparison."""
import argparse, hashlib, re, shutil, subprocess, tempfile
from pathlib import Path
here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app/Contents'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--binary', type=Path, default=app/'MacOS/MentalOmega')
parser.add_argument('--source', type=Path, default=here/'jugger05-z_wmi6qa/w/JUGGER.SAV')
parser.add_argument('--start', type=int, default=28800)
parser.add_argument('--offset', type=int, default=20)
parser.add_argument('--frames', type=int, default=160)
args = parser.parse_args()
if not __debug__ or args.offset < 1 or args.frames < 1: raise ValueError('Enable assertions and use positive frame counts')
exe = args.binary.resolve()
point = args.start + args.offset
stop = point + args.frames
folder = Path(tempfile.mkdtemp(dir=here, prefix='combat-resume-'))
print(folder,flush=True)
for artifact in (exe, args.source):
    print(artifact.name, 'SHA-256',hashlib.sha256(artifact.read_bytes()).hexdigest(),flush=True)

def run(resumed):
    name = 'after' if resumed else 'before'
    dest = folder/name
    profile = dest/'w'
    profile.mkdir(parents=True)
    source = folder/'before/w/BATTLE.SAV' if resumed else args.source
    shutil.copyfile(source, profile/'INPUT.SAV')
    script = dest/'play.script'
    script.write_text('1 move 316 300\n')
    env=dict(HOME=str(dest),TMPDIR=str(dest),PATH='/usr/bin:/bin:/usr/sbin:/sbin',
        RA2_NATIVE_SOAK='1',RA2_NATIVE_SOAK_END=str(stop),RA2_NATIVE_SOAK_SPEED='0',
        RA2_NATIVE_SOAK_DUMP=f'{point+1}-{point+3}',RA2_NATIVE_UNCAPPED='1',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
        MO_TEST_RENDER_BATCH='1',MO_SAVE_LOG='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy')
    if not resumed: env['RA2_NATIVE_SAVE_AT']=str(args.offset)+',BATTLE.SAV'
    cmd=[exe,'--data-dir',app/'Resources/Game','--write-dir='+str(profile),
         '--input-script='+str(script),'--run-to=soak-end','--run-seconds=240',
         '--game-args=-noaudio -CD.','--load-save=INPUT.SAV']
    log=folder/(name+'.log')
    with log.open('w') as out:
        subprocess.run(cmd,env=env,cwd='/',stdout=out,stderr=subprocess.STDOUT,timeout=265,check=True)
    t=log.read_text(errors='replace')
    assert 'resume: loaded INPUT.SAV' in t and f'played at frame {stop}' in t
    assert not re.search(r'unmatched id|unrecovered|signal [0-9]|force-end:',t)
    if not resumed: assert f'harness-save: frame {args.offset}: saved BATTLE.SAV' in t
    recorded = re.findall(r'^mo-save ore (saved|loaded) (\d+) cells (\d+) entries$',t,re.M)
    assert recorded and recorded[-1][0]==('loaded' if resumed else 'saved'), recorded
    assert int(recorded[-1][2])>0
    return {int(f):s for f,s in re.findall('^soak-digest ([0-9]+) (.*)$', t, re.M)},recorded[-1][1:]

before, saved = run(False)
after, loaded = run(True)
assert saved==loaded, (saved,loaded)
print('PASS restored ore state for', loaded[0], 'cells and', loaded[1], 'queue entries')
print('Before and after ranges', [(min(x),max(x)) for x in (before,after)])
for key,pattern in [('state',r'^.*$'),('rng',r'rng (\w+)'),('uid',r'uid (\d+)'),('economy',r'credits (\d+)'),('counts',r'technos (\d+ player \d+)')]:
    diff = [f for f in range(point+1,stop+1) if re.search(pattern,before[f])[0]!=re.search(pattern,after[f])[0]]
    print(key, len(diff), 'different', 'first at '+str(diff[0]) if diff else '')
    if diff and key=='state': print(before[diff[0]],after[diff[0]],sep='\n')
assert all(before[i]==after[i] for i in range(point+1,stop+1)), 'Different simulation digests following combat reload'
print('PASS', args.frames, 'matching consecutive combat digests')
