# SPDX-License-Identifier: GPL-3.0-or-later
"""Static and optional executable checks for off-map delivery and finite shots.

Run without arguments to verify the installed source patches using Clang
syntax checks. Pass a native executable to also run a disposable SHAND map.
"""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

from solo_app import selected_app, verify_inputs, mission_data, write_test_map
import superweapons

here = Path(__file__).resolve().parent
root = here.parent


def check_source():
    sys.path.insert(0, str(root/'yr/tools'))
    import yr_units
    rows = []
    def collect(file, old, new, why):
        rows.append(dict(file=file, old=old, new=new, why=why, hits=0, rx=re.compile(re.escape(old))))
    superweapons.integrate(collect)
    import powers, cannon, seeker, airlift, delivery, airburst
    for module in (powers, airlift, cannon, seeker, delivery, airburst):
        module.integrate(collect)
    # Each layer builds on earlier patches. Preserve the actual generator order.
    fixes = yr_units.load_fixups()
    installed = {(r['file'], r.get('old'), r.get('new')): r for r in fixes}
    rows = [installed[r['file'], r['old'], r['new']] for r in rows]
    commands = json.loads((root/'build/mac/compile_commands.json').read_text())
    for file in dict.fromkeys(row['file'] for row in rows):
        original = yr_units.read(root/'vendor/ra2-decomp'/file.replace('hdr/', 'include/'))
        modified = yr_units.native_units.port(yr_units.apply_fixups(file, original, fixes))
        if not file.endswith('.cpp'):
            assert 'MO_SW_INDEX_MAX' in modified
            continue
        entry = next(cmd for cmd in commands if cmd['file'].endswith('/gen-yr/units/'+Path(file).name))
        prefix = str(Path(entry['directory']).parents[1])
        args = [a.replace(prefix, str(root)) for a in shlex.split(entry['command'])]
        subprocess.run(args[:args.index('-o')]+['-fsyntax-only', '-x', 'c++', '-'],
                       input=modified.encode('latin1'), cwd=root/'build/mac', check=True)
        print('PASS syntax', file, flush=True)
    for row in rows:
        assert row['hits']>0, (row['file'],row['old'])


def shand_fixture(source):
    # Keep the original delivery definitions, roster and launch trigger.
    # The mission starts with three blocking markers on the map. Give the
    # player one shot on a starting marker instead of waiting for the yard.
    shand = mission_data(source, 'SHAND.MAP').decode('latin1')
    rules = (source/'rulesmd.ini').read_text('latin1')
    assert 'SuperWeapons=Team3Special,Team1Special,Team2Special,' in shand
    for idx, shots in [(80,12),(81,6),(82,15)]:
        name = 'Team%dSpecial' % (idx-79)
        assert f'{idx}={name}' in rules
        assert f'[{name}]\nType=UnitDelivery\nAction=Custom' in rules
        body = shand.split('['+name+']\n')[1].split('\n[')[0]
        assert f'SW.Shots={shots}\n' in body and 'Deliver.Types=NADROP\n' in body
        assert len(re.findall(rf'(?m)^\w+=1,75,0,{idx}$',shand))==shots
    assert 'SuperWeapon=KnightfallSpawn\n' in shand
    assert 'DropPod.Types=SHOCK,DESOR,CYBO' in shand
    assert '01003169=1,75,0,80\n' in shand
    assert '01003193=3,146,11,24,0,0,0,0,5,' in shand
    assert shand.count('[DROPM]\n') == 1
    shand = shand.replace('[DROPM]\n','[DROPM]\nSuperWeapons=Team1Special\n')
    head, body = shand.split('[Team1Special]\n')
    body, tail = body.split('\n[',1)
    body = body.replace('SW.NegBuildings=DROPM','SW.NegBuildings=none')
    body = body.replace('SW.Shots=12','SW.Shots=1')
    print('PASS SHAND roster, original power IDs, 33 launch events and PodCount action', flush=True)
    return (head+'[Team1Special]\n'+body+'\n['+tail).encode('latin1')


def play(binary, source, blob):
    verify_inputs(binary, source)
    tmp = Path(tempfile.mkdtemp(dir=here,prefix='super-check-'))
    print(tmp,flush=True)
    scratch = tempfile.TemporaryDirectory(dir=tmp)
    game = Path(scratch.name)/'Game'
    subprocess.run(['/bin/cp','-cR',source,game],check=True)
    write_test_map(game, 'SHAND.MAP', blob)
    script = tmp/'play.script'
    script.write_text('162 quit\n')
    # The harness calls Grant(true) and Forced_Charge itself. Prove a
    # building already granted this power before the first order, then
    # test rejection on the occupied origin and after the first delivery.
    # Starting markers are tucked outside the playable rectangle. Moving
    # 14 cells east reaches its interior within the 22-cell firing radius.
    orders = ['30 rects','35 super Team1Special home','45 super Team1Special home 14 0',
              '60 super Team1Special home 14 3','75 super Team1Special home 15 -3',
              '90 super Team1Special home 18 -2','100 super Team1Special home 17 -5',
              '125 units SHOCK','128 units CYBO','131 units DESOR','160 rects']
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(tmp),TMPDIR=str(tmp),
               RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SOAK='120',RA2_NATIVE_MOVIE_SKIP='1',
               MO_ACTION_LOG='1',MO_EVENT_LOG='1',MO_MISSION_ID='SHAND',MO_DIFFICULTY='1',
               RA2_NATIVE_ORDERS='; '.join(orders),RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_CRASH_TRACE='1',SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy')
    with (tmp/'run.log').open('w') as log:
        p = subprocess.run([binary,'--data-dir',game,'--write-dir='+str(tmp/'w'),
                            '--input-script='+str(script),'--run-to=never','--run-seconds=90',
                            '--game-args=-noaudio -CD.'],env=env,cwd='/',stdout=log,
                           stderr=subprocess.STDOUT,timeout=120)
    scratch.cleanup()
    trace = (tmp/'run.log').read_text(errors='replace')
    for line in trace.splitlines():
        if line.startswith(('mo-grant Team1','mo-delivery Team1','mo-launch 75','harness-super',
                            'mo-action 146 h24','harness-order')):
            print(line,flush=True)
    assert p.returncode==0 and 'signal ' not in trace and 'unrecovered' not in trace
    assert 'harness-order 160 rects: 1' in trace and 'host: quitting' in trace
    grant = 'mo-grant Team1Special h3 once 0 ready 1 suspended 0'
    assert grant in trace and trace.index(grant)<trace.index('harness-order 30 rects')
    launches = re.findall(r'mo-launch 75 f(\d+) Team1Special id80 h3 ',trace)
    assert len(launches)==1 and 35<int(launches[0])<100, launches
    assert f'mo-arrival f{int(launches[0])+20} Team1Special' in trace
    delivered = re.findall(r'mo-delivery Team1Special h3 .* placed (\d+) used 1 limit 1',trace)
    assert len(delivered)==1 and 8<=int(delivered[0])<=12, delivered
    descended = re.findall(r'^mo-pod f(\d+) (\w+) descent (\d+,\d+) height ([1-9]\d*)$',trace,re.M)
    landed = re.findall(r'^mo-pod f(\d+) (\w+) landed (\d+,\d+) height 0$',trace,re.M)
    assert len(descended)==int(delivered[0])==len(landed)
    assert {(u,c) for f,u,c,z in descended}=={(u,c) for f,u,c in landed}
    assert len({c for _,_,c in landed})==len(landed)
    assert min(int(f) for f,_,_ in landed)>max(int(f) for f,_,_,_ in descended)
    print('PASS',len(landed),'distinct native pod trajectories reached their assigned ground cells')
    assert 'mo-action 146 h24 add 5 total ' in trace.split('mo-launch 75 f'+launches[0])[1]
    print('PASS starting plural grant, occupied target rejection, one deployment, event 75, PodCount and shot limit')


if __name__=='__main__':
    source = selected_app()/'Contents/Resources/Game'
    fixture = shand_fixture(source)
    if '--no-syntax' not in sys.argv:
        check_source()
    if len(sys.argv)>1 and not sys.argv[1].startswith('--'):
        play(Path(sys.argv[1]).resolve(), source, fixture)
