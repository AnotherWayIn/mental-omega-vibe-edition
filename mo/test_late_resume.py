# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the Digital Demon checkpoint with a retired unit waypoint."""
from pathlib import Path
import hashlib,os,re,subprocess,sys,tempfile,shutil
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'
exe=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
original=Path(sys.argv[2]) if len(sys.argv)>2 else here/'demon05/run-s9hi0inw/w/RD.SAV'
folder=Path(tempfile.mkdtemp(dir=here,prefix='late-resume-'))
print(folder,flush=True)
print('Executable SHA-256',hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
print('Checkpoint SHA-256',hashlib.sha256(original.read_bytes()).hexdigest(),flush=True)
(folder/'w').mkdir()
shutil.copyfile(original,folder/'w/RD.SAV')
script=folder/'play.script'
script.write_text('1 move 316 300\n')
def run(file):
    log=folder/(file+'.log')
    env=dict(HOME=str(folder),TMPDIR=str(folder),PATH='/usr/bin:/bin:/usr/sbin:/sbin',
        RA2_NATIVE_SOAK='5',RA2_NATIVE_SOAK_END='35250',RA2_NATIVE_SOAK_SPEED='0',
        RA2_NATIVE_ORDERS='+30 locals 0 1 2 3 4 5',RA2_NATIVE_UNCAPPED='1',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
        MO_TEST_RENDER_BATCH='1',MO_SAVE_LOG='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy')
    if file=='RD.SAV': env['RA2_NATIVE_SAVE_AT']='200,SECOND.SAV'
    cmd=[exe,'--data-dir',app/'Resources/Game','--write-dir='+str(folder/'w'),
         '--input-script='+str(script),'--run-to=soak-end','--run-seconds=200',
         '--game-args=-noaudio -CD.','--load-save='+file]
    with log.open('w') as out:
        subprocess.run(cmd,env=env,cwd='/',stdout=out,stderr=subprocess.STDOUT,timeout=240,check=True)
    t=log.read_text(errors='replace')
    assert 'resume: loaded '+file in t and 'soak-end ADEMON.MAP played at frame 35250' in t
    assert not re.search('unmatched id|unrecovered|signal [0-9]',t)
    print(*[l for l in t.splitlines() if l.startswith(('mo-save expired','harness-locals ','soak-end '))],sep='\n',flush=True)
    return t
one=run('RD.SAV')
assert one.count('mo-save expired unit destination')==1
two=run('SECOND.SAV')
assert 'mo-save expired unit destination' not in two
print('PASS Digital Demon checkpoint, continued play, second save and fresh restart through frame 35250')
