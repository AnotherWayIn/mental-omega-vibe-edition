# SPDX-License-Identifier: GPL-3.0-or-later
"""Load an existing Juggernaut save with the placement cursor active."""
from pathlib import Path
import hashlib,os,re,subprocess,sys,tempfile,shutil
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'
exe=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
original=Path(sys.argv[2]) if len(sys.argv)>2 else here/'gardener-tests/fort/probe-yif9hses/w/BASE.SAV'
folder=Path(tempfile.mkdtemp(dir=here,prefix='placement-'))
print(folder,flush=True)
print('Executable SHA-256',hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
print('Checkpoint SHA-256',hashlib.sha256(original.read_bytes()).hexdigest(),flush=True)
(folder/'w').mkdir()
shutil.copyfile(original,folder/'w/RD.SAV')
script=folder/'play.script'
script.write_text('1 move 314 300\n40 move 212 124\n65 move 305 167\n140 move 190 248\n')
def run(file):
    log=folder/(file+'.log')
    env=dict(HOME=str(folder),TMPDIR=str(folder),PATH='/usr/bin:/bin:/usr/sbin:/sbin',
        RA2_NATIVE_SOAK='5',RA2_NATIVE_SOAK_END='8350',RA2_NATIVE_SOAK_SPEED='0',
        RA2_NATIVE_ORDERS='+30 locals 0 1 2 3 4 5',RA2_NATIVE_UNCAPPED='1',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
        MO_SAVE_LOG='1',MO_FOUNDATION_LOG='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy')
    if file=='RD.SAV': env['RA2_NATIVE_SAVE_AT']='200,SECOND.SAV'
    cmd=[exe,'--data-dir',app/'Resources/Game','--write-dir='+str(folder/'w'),
         '--input-script='+str(script),'--run-to=soak-end','--run-seconds=200',
         '--game-args=-noaudio -CD.','--load-save='+file]
    with log.open('w') as out:
        subprocess.run(cmd,env=env,cwd='/',stdout=out,stderr=subprocess.STDOUT,timeout=240,check=True)
    t=log.read_text(errors='replace')
    assert 'resume: loaded '+file in t and 'soak-end SJUGGER.MAP played at frame 8350' in t
    assert not re.search('unmatched id|unrecovered|signal [0-9]',t)
    assert 'mo-foundation load ' not in t, 'legacy save changed occupied cells'
    print(*[l for l in t.splitlines() if l.startswith(('mo-save restored','harness-locals ','soak-end '))],sep='\n',flush=True)
    return t
one=run('RD.SAV')
assert 'mo-save restored placement cursor' in one or 'mo-save restored pending foundation' in one
two=run('SECOND.SAV')
assert 'mo-save restored placement cursor' in two or 'mo-save restored pending foundation' in two
print('PASS moved the placement cursor after two fresh Juggernaut loads and a new save')
