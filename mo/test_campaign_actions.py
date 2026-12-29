# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise campaign-only actions in disposable copies of two supplied maps.

The small trigger edits schedule the test at the start. They never touch
the staged, bundled or source missions. The unit types and scripts are
those of the original missions.
"""
from pathlib import Path
import os,re,subprocess,tempfile,sys
from solo_app import selected_app, verify_inputs, mission_data, write_test_map

here=Path(__file__).resolve().parent
app=selected_app()/'Contents'
folder=Path(tempfile.mkdtemp(dir=here,prefix='action-check-'))
print(folder,flush=True)
binary=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
source=app/'Resources/Game'
verify_inputs(binary, source)
scratch=tempfile.TemporaryDirectory(dir=folder)
game=Path(scratch.name)/'Game'
subprocess.run(['/bin/cp','-cR',source,game],check=True)

def play(key,blob,difficulty,frames,orders=''):
    m=folder/key
    m.mkdir()
    write_test_map(game, key+'.map', blob)
    script=m/'play.script'
    script.write_text(f'{frames+2} quit\n')
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(m),TMPDIR=str(m),
        RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SOAK='100',RA2_NATIVE_MOVIE_SKIP='1',
        MO_ACTION_LOG='1',MO_SPREAD_LOG='1',MO_MISSION_ID=key,MO_DIFFICULTY=str(difficulty),
        RA2_NATIVE_ORDERS=orders+f'{frames} rects',RA2_NATIVE_IGNORE_FOCUS='1',
        RA2_NATIVE_CRASH_TRACE='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy')
    with (m/'run.log').open('w') as log:
        proc=subprocess.run([binary,'--data-dir',game,'--write-dir='+str(m/'w'),
            '--input-script='+str(script),'--run-to=never','--run-seconds=140',
            '--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=180)
    s=(m/'run.log').read_text(errors='replace')
    for line in s.splitlines():
        if line.startswith(('mo-action','mo-driver','mo-team','mo-airburst','harness-order','mo-child TP_')):
            print(line,flush=True)
    assert proc.returncode==0 and 'unrecovered' not in s and 'signal ' not in s
    assert f'mo-level player {difficulty} cpu {2-difficulty}' in s
    assert f'harness-order {frames} rects: 1' in s and 'host: quitting' in s
    return s

if len(sys.argv)<3 or sys.argv[2]=='tools':
    src=mission_data(source, 'AEAGLESFLY.MAP')
    old=b'01000361=1,147,0,13,0,0,0,0,A'
    assert src.count(old)==1
    # Leave the native, originally tagged driver action in place.
    new=old.replace(b'=1,',b'=7,')+b',146,11,1,0,0,0,0,250,146,11,1,0,0,0,0,-400'
    new+=b',148,0,-1,0,0,0,0,A,148,0,3,0,0,0,0,A,148,0,1,0,0,0,0,A,148,0,0,0,0,0,0,A'
    s=play('AEAGLESFLY',src.replace(old,new),0,230)
    assert 'mo-action 146 h1 add 250 total 250' in s and 'mo-action 146 h1 add -400 total -150' in s
    assert sorted(re.findall(r'^mo-driver AEAGLESFLY.MAP (\S+) -> house 13$',s,re.M))==['ABRM']*3+['CMIN']*2
    assert re.findall(r'^mo-action 148 voice (-?\d+)$',s,re.M)[:4]==['-1','3','1','0']
    print('PASS Easy controlled actions, signed auxiliary power, five tagged vehicles and EVA mute / switch',flush=True)
if len(sys.argv)<3 or sys.argv[2]=='convert':
    src=mission_data(source, 'EREALITY.MAP')
    old=b'01004901=3,37,0,74,37,0,75,60,2,1,LIBRA1'
    enable=b'01004901=UnitedStates,<none>,[Crate] Statue Sight 1,1,1,1,1,0'
    assert src.count(old)==src.count(enable)==1
    src=src.replace(old,b'01004901=1,13,0,0').replace(enable,enable.replace(b',1,1,1,1,0',b',0,1,1,1,0'))
    # Spawn the original team directly for this test. The normal trigger waits
    # for a recruit later in the mission, after the introduction.
    marker=b'01004901=4,4,1,01004898'
    assert src.count(marker)==1
    src=src.replace(marker,b'01004901=4,80,1,01004898')
    s=play('EREALITY',src,2,120,'10 units LIBRA1; 15 teams Libra; 28 units LIBRA6; 50 units LIBRA6; ')
    assert 'mo-team 68 LIBRA1 -> LIBRA6' in s
    assert 'harness-units LIBRA6 @' in s
    for suffix in 'BCD':
        assert f'mo-child TP_PsionicsLV1{suffix}Aura projectile WOCP' in s
    assert 'mo-airburst' not in s
    print('PASS Hard controlled team conversion and no invalid airburst children',flush=True)
scratch.cleanup()
