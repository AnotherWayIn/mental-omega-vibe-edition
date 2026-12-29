# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled tests only. These use the harness grant/placement fixtures.
The three campaign completion runs must always be separate from these tests.
"""
from pathlib import Path
import os, re, sys, subprocess, tempfile, hashlib
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app/Contents'
exe=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else app/'MacOS/MentalOmega'
folder=Path(tempfile.mkdtemp(dir=here,prefix='powers05-'))
print(folder,flush=True)
print(hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
def play(name,orders,last=625,resume=False,game=app/'Resources/Game',inputs=None):
    f=folder/name
    f.mkdir(exist_ok=True)
    script=f/'play.script'
    script.write_text(inputs or '1 move 316 300\n')
    env=dict(MO_TEST_RENDER_BATCH='1',PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(f), TMPDIR=str(f),
        RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='25', RA2_NATIVE_MOVIE_SKIP='1',
        RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SOAK_END=str(last),
        RA2_NATIVE_UNCAPPED='1', MO_DIFFICULTY='0',MO_ACTION_LOG='1',MO_SEEK_LOG='1',MO_CREW_LOG='1',
        MO_REPAIR_LOG='1',MO_DELIVERY_LOG='1',MO_SPREAD_LOG='1',MO_EVENT_LOG='1', MO_EMP_LOG='1', MO_EFFECT_LOG='1',
        RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_ORDERS='; '.join(orders),
        RA2_NATIVE_CRASH_TRACE='1', SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    if inputs:
        env['MO_ICON_LOG']='1'
        env.pop('MO_TEST_RENDER_BATCH',None)
    cmd = [exe,'--data-dir',game,'--write-dir='+str(f/'w'),
        '--input-script='+str(script),'--run-to=soak-end','--run-seconds=155','--game-args=-noaudio -CD.']
    if not resume:
        env.update(MO_MISSION_ID=name)
        if name=='SJUGGER': env['RA2_NATIVE_SAVE_AT']='150,BLAST.SAV'
    else:cmd.append('--load-save=BLAST.SAV')
    path=f/('reload.log' if resume else 'run.log')
    with path.open('w') as out:
        p=subprocess.run(cmd,env=env,cwd='/',stdout=out,stderr=subprocess.STDOUT,timeout=200)
    trace=path.read_text(errors='replace')
    for l in trace.splitlines():
        if l.startswith(('mo-power ','mo-blast ','mo-event 75','mo-pulse ','mo-seeker ','mo-drain ','mo-airlift','harness-super','mo-launch','harness-order','mo-crew ')):
            print(l[:142],flush=True)
    assert p.returncode==0 and 'signal ' not in trace and 'unrecovered' not in trace and 'soak-end ' in trace,path
    return trace

if __name__=='__main__':
    orders=['100 super KineticBarrierSpecial home','130 super CryoshotSpecial home','205 super WonderDrugsSpecial home',
            '230 super HijackersSpecial home 2 2','255 spawn GAWEAP','260 spawn NADRON','300 super CraneSpecial home',
            '360 super HunterSeekerSpecial home','515 units SUNB','550 units HIJACKER','602 rects','625 super GoldenWindSpecial home',
            '705 super BlasticadeSpecial home','815 units SUNB','835 units HIJACKER',
            '1070 units SUNB','1170 units HIJACKER','1220 units SUNB','1300 units HIJACKER',
            '1450 units SUNB','2050 units SUNB','2080 units HIJACKER','2510 rects']
    t=play('SJUGGER',orders,2550)
    assert 'mo-blast f100 KineticBarrierSpecial KineticBarrierWH' in t
    assert 'mo-power f130 CryoshotSpecial' in t and 'wait 45' in t
    assert 'mo-blast f205 WonderDrugsSpecial WonderWH' in t
    first=re.search(r'^mo-blast f(\d+) CryoshotSpecial CryoshotSuperWH .*$',t,re.M)
    assert first and int(first[1])==175, first
    assert 'mo-effect f100 apply KINETICBARRIERWH E2 speed 1 armor 1.5' in t
    assert 'mo-effect f175 apply CRYOSHOTSUPERWH E2 speed 0' in t
    assert 'mo-launch 75 f130 CryoshotSpecial id103' in t
    assert 'mo-pulse f120 CraneSpecial CAEXPS CraneWeaponWH' in t
    assert 'mo-airlift f230 HijackersSpecial planes 1' in t
    dropped = re.findall(r'^harness-units HIJACKER @(\d+,\d+) .* limbo 0 ',t,re.M)
    assert len(set(dropped)) >= 3
    assert 'mo-seeker f360 HunterSeekerSpecial SUNB from GAWEAP' in t
    assert re.search(r'mo-seeker hit f\d+ SUNB ',t)
    for name,start,duration in [('GoldenWindSpecial',625,900),('BlasticadeSpecial',705,1800)]:
        assert f'mo-drain f{start} {name} start {duration}' in t
        assert f'mo-drain f{start+duration} {name} end' in t
    print('PASS seeker hit, airlift landed, pulse and both defense timers')
    t2=play('SJUGGER',['210 rects'],230,True)
    assert 'resume: loaded BLAST.SAV' in t2 and first[0] in t2
    print('PASS support warheads and delayed impact across reload')
