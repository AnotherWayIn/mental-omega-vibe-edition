# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture a directed SROAD unit showcase in an isolated profile.

Use --app PATH for Metal, --dummy for a headless order check, or --verify RUN
to inspect a saved result without launching. Spawning, being in the camera
and issuing an order are distinct from an observed animation.
"""
from collections import Counter, defaultdict
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import plistlib
import sys
sys.dont_write_bytecode = True
from windowed import SHA18, baseline, check, read

HERE = Path(__file__).resolve().parent
ROSTERS = {
    'infantry': 'AMEDIC IVAN BRUTE INIT YURIPR HARP TANY MORALES VIRUS CYBO KRUKOV '
                'JUMPJET LUNR LIBRA RIOT BANE COVE KNIGHT DUNE SPY SYNC WASP '
                'SLAV CIV1 DOG ADOG GBEAR MOTOR CHITZ E1 GGI DESOR',
    'SHP vehicles': 'DLPH SQD DRON FDRON DRON2 CYCL MEGA MAGNET ICE1 ROADR ROADR2',
    'VXL vehicles': 'MAMM SHAD WOLF ZEP CNTR',
    'aircraft': 'ORCA STORM BEAG FOX',
}
SAMPLES = (553, 578, 606, 630, 660, 699)
END = 711
ACTIONS = ('Ready Guard Prone Walk FireUp Down Crawl Up FireProne Idle1 Idle2 '
           'Die1 Die2 Die3 Die4 Die5 Tread Swim WetIdle1 WetIdle2 WetDie1 WetDie2 WetAttack '
           'Hover Fly Tumble FireFly Deploy Deployed DeployedFire DeployedIdle Undeploy Cheer '
           'Paradrop AirDeathStart AirDeathFalling AirDeathFinish Panic Shovel Carry '
           'SecondaryFire SecondaryProne').split()


def commands():
    orders = ['530 select HTNK 0', '531 centermap', '538 view']
    units = ' '.join(ROSTERS.values()).split()
    for i, unit in enumerate(units):
        orders.append(f'542 spawn {unit} near HTNK {2*(i%8)-7} {2*(i//8)-6}')
    orders += [f'551 where {unit}' for unit in units]
    orders += ['554 list', '558 deploy E1', '558 deploy GGI']
    for i, unit in enumerate('AMEDIC HARP IVAN BRUTE INIT TANY CYBO DOG GBEAR MOTOR WASP '
                             'JUMPJET LUNR KNIGHT DUNE DRON FDRON ROADR SHAD WOLF'.split()):
        orders.append(f'560 move {unit} {3 if i%2 else -3} 4')
    orders += ['599 spawn GAPOWR enemy near HTNK 6 -5', '600 spawn MTNK enemy near HTNK 5 -3',
               '601 spawn E2 enemy near HTNK 6 -2', '603 deploy FDRON']
    for unit in 'HARP MORALES BRUTE VIRUS IVAN JUMPJET CYCL MEGA MAMM ORCA BEAG'.split():
        orders.append(f'610 fire {unit} GAPOWR')
    orders += ['632 deploy GGI', '648 hunt', '674 select DLPH 0', '675 centermap',
               '685 where DLPH', '685 where SQD', '686 view', '702 list']
    return '; '.join(orders)


def capture(app, dummy):
    contents = app.resolve(strict=True) / 'Contents'
    exe = contents / 'MacOS/MentalOmega'
    build = str(plistlib.loads((contents/'Info.plist').read_bytes())['CFBundleVersion'])
    check(build=='19', f'Expected build 19, found {build}')
    run = Path(tempfile.mkdtemp(prefix='showcase-dummy-' if dummy else 'showcase-metal-', dir=HERE))
    print(run, flush=True)
    profile = run / 'profile'
    profile.mkdir()
    (profile / 'RA2MD.INI').write_text('[Video]\nScreenWidth=800\nScreenHeight=600\nAllowHiResModes=yes\n')
    script = run / 'showcase.script'
    script.write_text('2 move 300 260\n' + ('540 window 1440 900\n' if dummy else '') +
                      '548 move 150 730\n' + ''.join(f'{f} dump\n' for f in SAMPLES))
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(run), TMPDIR=str(run),
               RA2_NATIVE_SETTINGS=str(run / 'settings'), SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='1', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_END=str(END), RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_CRASH_TRACE='1',
               RA2_NATIVE_IGNORE_FOCUS='1', MO_MISSION_ID='SROAD', MO_DIFFICULTY='0',
               RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SCRIPT_ONLY='1', RA2_NATIVE_ORDERS=commands(),
               RA2_NATIVE_WINDOW_DUMP=str(run / 'shot'), RA2_NATIVE_WINDOW_DUMP_MS='9999999',
               RA2_NATIVE_WINDOW_SIZE='1440x900', RA2_NATIVE_USABLE_POINTS='1440x900',
               MO_GRAPHICS='modern', MO_DISPLAY_MODE='auto', RA2_NATIVE_HD_STATS='1',
               MO_WORLD_STATS='1', MO_POSE_STATS='1', MO_FRAME_STATS='1')
    if dummy:
        env.update(SDL_VIDEO_DRIVER='dummy', MO_VEHICLE_DETAIL='standard')
    cmd = [str(exe), '--data-dir', str(contents / 'Resources/Game'), '--write-dir='+str(profile),
           '--input-script='+str(script), '--game-args=-noaudio -CD.', '--run-to=soak-end', '--run-seconds=210']
    record = dict(build=build, sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), env=env, cmd=cmd,
                  samples=SAMPLES, stop=END, rosters=ROSTERS)
    manifest = run / 'run.json'
    manifest.write_text(json.dumps(record, indent=2))
    with (run / 'run.log').open('w') as log:
        result = subprocess.run(cmd, env=env, cwd='/', stdout=log, stderr=subprocess.STDOUT, timeout=240)
    check(hashlib.sha256(exe.read_bytes()).hexdigest()==record['sha256'], 'App changed during capture')
    record['exit_code'] = result.returncode
    manifest.write_text(json.dumps(record, indent=2))
    return run


def report_art(log, intended):
    poses = defaultdict(lambda: defaultdict(set))
    models = defaultdict(set)
    peaks = Counter()
    for name, action, stage in re.findall(r'^mo-pose: (\S+) action (\d+) facing -?\d+ stage (\d+)', log, re.M):
        if name in intended:
            poses[int(action)][name].add(stage)
    for action, units in sorted(poses.items()):
        label = ACTIONS[action] if action < len(ACTIONS) else str(action)
        print('Pose', label, '(distinct stages)', *(f'{unit}/{len(stages)}' for unit, stages in sorted(units.items())))
    for name, tag in re.findall(r'^mo-model: (\S+) tag (\d+)', log, re.M):
        if name in intended:
            models[int(tag)].add(name)
    for tag, ids in sorted(models.items()):
        print('Model callbacks', tag, *sorted(ids))
    for row in re.findall(r'^mo-art1[789]: (.*)', log, re.M):
        for field, value in re.findall(r'(\w+) (\d+)', row):
            peaks[field] = max(peaks[field], int(value))
    if peaks:
        print('Peak visible pixels across the scene', dict(peaks))
    return poses and models and all(peaks[k] for k in ('vehicles','shp','aircraft','infantry'))


def verify(run):
    run = run.resolve(strict=True)
    check(run.parent==HERE, 'Expected a showcase profile under graphics19')
    record = json.loads((run / 'run.json').read_text())
    check(str(record.get('build'))=='19' and record['samples']==list(SAMPLES) and record['stop']==END,
          'Unexpected showcase version or capture list')
    dummy = record['env'].get('SDL_VIDEO_DRIVER') == 'dummy'
    log = (run / 'run.log').read_text(errors='replace')
    spawned = dict(re.findall(r'^harness-spawn (\w+) h\d+ @-?\d+,-?\d+ &(\S+)', log, re.M))
    initial, _, later = log.partition('harness-order 554 list:')
    visible = set(re.findall(r'^harness-where (\w+) px-?\d+,-?\d+ &(\S+)', initial, re.M))
    print('Executable', record['sha256'])
    for label, roster in record['rosters'].items():
        ids = roster.split()
        ok = [i for i in ids if i in spawned]
        seen = [i for i in ok if (i, spawned[i]) in visible]
        print(f'{label} spawned {len(ok)}/{len(ids)}, on camera at 551 {len(seen)}:', *ok)
        if missing := [i for i in ids if i not in spawned]:
            print('  Not spawned:', *missing)
        if off := [i for i in ok if i not in seen]:
            print('  Spawned but unconfirmed in view:', *off)
    print('Accepted orders', dict(Counter(re.findall(r'^harness-(fire|deploy|move) ', log, re.M))))
    for name, pos, address in re.findall(r'^harness-where (DLPH|SQD) (px-?\d+,-?\d+) &(\S+)', later, re.M):
        if spawned.get(name) == address:
            print('Water view at 685', name, pos)
    artwork = report_art(log, set(' '.join(record['rosters'].values()).split()))
    if record.get('exit_code') != 0 or 'unrecovered' in log or 'force-end:' in log:
        raise ValueError('Unexpected termination. See '+str(run / 'run.log'))
    stop = record['stop']
    if (f'soak-end SROAD.MAP played at frame {stop}' not in log or
            list(map(int, re.findall(r'^soak-digest (\d+) ', log, re.M))) != list(range(1, stop+1))):
        raise ValueError('Incomplete simulation trace')
    if not dummy and ('Metal pipeline ready' not in log or 'Metal field' not in log or not artwork):
        raise ValueError('Missing Metal battlefield or artwork diagnostics')
    if not dummy:
        ref = baseline('showcase')
        reference = read(ref/'run.json')
        check(reference['sha256']==SHA18 and reference['exit_code']==0, 'Invalid build 18 showcase')
        check((ref/'showcase.script').read_text()==(run/'showcase.script').read_text() and
              reference['env']['RA2_NATIVE_ORDERS']==record['env']['RA2_NATIVE_ORDERS']==commands(),
              'Showcase input differs from build 18')
        old = (ref/'run.log').read_text(errors='replace')
        for pattern, count, name in ((r'^soak-digest (\d+) (\w+)', END, 'simulation digests'),
                                     (r'^harness-view .*$', 2, 'camera samples')):
            expected = re.findall(pattern,old,re.M)
            check(len(expected)==count and re.findall(pattern,log,re.M)==expected,
                  f'Build 18 showcase differs in {name}')
            print('Matched all',count,name,'against',ref.name)
    for label, ids in record['rosters'].items():
        if not any(i in spawned for i in ids.split()):
            raise ValueError('No successful spawns for '+label)
    for index, frame in enumerate(record['samples'], 1):
        shot = run / f'shot.{index}.bmp'
        if shot.stat().st_size < 10000:
            raise ValueError('Incomplete capture '+str(shot))
        png = run / f'frame-{frame}.png'
        if not dummy and not png.exists():
            subprocess.run(['/usr/bin/sips','-s','format','png',shot,'--out',png],
                           stdout=subprocess.DEVNULL, check=True)
    print('PASS', stop, 'simulation frames,', len(record['samples']), 'captures,',
          'dummy only' if dummy else 'Metal', run)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=HERE.parents[2] / 'Mental Omega Native.app')
    parser.add_argument('--dummy', action='store_true')
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    verify(args.verify or capture(args.app, args.dummy))
