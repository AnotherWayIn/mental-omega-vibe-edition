# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the build 19 Retina workloads in a real Metal window.

Run from NativeRetail using ../.native-tools/bin/python -B -u mo/graphics19/windowed.py
with --app PATH and one of --compact, --crowd or --graphics performance as needed.
Add --paced for 60 Hz. The default measures uncapped throughput. The first output
line names a new isolated profile. Recheck that directory offline with --verify.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import subprocess
import sys
import tempfile
from threading import Timer
from types import SimpleNamespace
from time import monotonic_ns

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / 'vibe39'))
from diagnostics.window_helper import window_helper
from diagnostics.artwork import WORLD_RELEASES
sys.path.insert(0, str(HERE.parent / 'graphics14'))
import benchmark
import report
from report import check, interval, print_stats

OVERRIDES = ('MO_VEHICLE_DETAIL', 'MO_VEHICLE_BUDGET_MS', 'MO_VEHICLE_TIMING',
             'RA2_NATIVE_HD_STATS', 'RA2_NATIVE_HD_BUDGET_MS', 'RA2_NATIVE_HD_NO_CACHE')
TIMING_OVERRIDES = ('RA2_NATIVE_SOAK_SPEED', 'RA2_NATIVE_UNCAPPED', 'MO_WINDOW_PACE')
PRESENT = re.compile(r'^(?:\d+ )?mo-present (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$', re.M)
VOXEL = re.compile(r'mo-voxel: frame (\d+) mode (\w+) draws (\d+) work ([\d.]+) ms limited ([01]) next (\w+)')


def read(path):
    return json.loads(path.read_text())


RELEASE18 = HERE.parent / 'graphics18'
SHA18 = 'ac41487ed9b2e4f03f5cfdfd16d5ce3e3d73c9842df0b8b31986b801cb0dc09e'
MATCHES = dict(campaign='run-18-campaign-auto-57knq5zh', showcase='showcase-metal-qf__bjdp',
               battle='run-18-battle-60-n4hhqykj', sustained='run-18-battle-auto-ed_uo0z5')


def baseline(case):
    if case in MATCHES:
        return RELEASE18 / MATCHES[case]
    # The four optional uncapped/crowd test cases were last recorded in
    # build 17. No build 18 timings exist for those scripts or settings.
    pointer = HERE.parent / 'release080' / f'{case}-run.txt'
    return HERE.parent / 'graphics17' / Path(pointer.read_text().strip()).name


def crowd_fixture():
    # Replay the exact archived inputs. This also keeps the separate image
    # analysis dependency of the original voxel tool out of our benchmarks.
    config = read(baseline('crowd')/'config.json')
    orders = config['environment']['RA2_NATIVE_ORDERS']
    roster = re.findall(r'534 spawn (\S+) near HTNK ', orders)
    check(len(roster)==64, 'Expected the archived 64-vehicle input')
    return SimpleNamespace(SCRIPT=config['script'], ORDERS=orders, ROSTER=roster,
                           END=int(config['environment']['RA2_NATIVE_SOAK_END']))


CROWD_PHASES = dict(dense=(600,800), recovery=(850,1050))


def spawn_intervals(frames, between=(), *, title='Spawn'):
    """Report actual returns between the first primary submissions at ticks 530 and 540."""
    start, stop = (next((r[-1] for r in frames if r[0]==n),None) for n in (530,540))
    check(start is not None and stop is not None and stop>start, 'Missing spawn boundaries')
    rows = {tick: [] for tick in range(530,541)}
    primary = [r for r in frames if start<=r[-1]<=stop]
    events = [(r[-1],r[0],r) for r in primary]
    events.extend((t,f,None) for f,t in between if start<=t<=stop)
    previous = last_primary = None
    for t,f,r in sorted(events, key=lambda event:event[0]):
        check(f in rows and (previous is None or t>previous), 'Unexpected spawn return')
        record = dict(kind='primary' if r else 'between', ns=t,
                      interval_ms=None if previous is None else (t-previous)/1e6)
        if r:
            if last_primary is not None:
                record['primary_ms'] = (t-last_primary)/1e6
                record['pre_host_ms'] = (r[1]-last_primary)/1e6
            record['host_ms'] = (t-r[1])/1e6
            last_primary = t
        rows[f].append(record)
        previous = t
    print(title, 'returns in ms. The first primary at 530 starts the interval.')
    print(' tick   return      SDL gap   primary gap   before host   host total')
    for f,entries in rows.items():
        if not any(e['kind']=='primary' for e in entries):
            print(f'{f:5d}   missing primary label')
        for entry in entries:
            values = [f'{entry[k]:.3f}' if entry.get(k) is not None else '–'
                      for k in ('interval_ms','primary_ms','pre_host_ms','host_ms')]
            print(f"{f:5d}   {entry['kind']:8s} {values[0]:>9} {values[1]:>13} {values[2]:>13} {values[3]:>12}")
    return rows


def launch(args, *, battle=None, campaign=False):
    bundle = args.app.resolve(strict=True) / 'Contents'
    binary = bundle / 'MacOS/MentalOmega'
    build = str(plistlib.loads((bundle / 'Info.plist').read_bytes())['CFBundleVersion'])
    check(build in ('19','24','25','26','27','28','29','30','32','33','34','35','36','37','38',
                    '39','39.1','39.2','39.3',*WORLD_RELEASES), f'Expected benchmark build, found {build} in {bundle}')
    case = ('battle' if battle else 'campaign' if campaign else 'crowd' if args.crowd else
            'compact' if args.compact else args.graphics)
    normal = campaign or (battle and getattr(args, 'normal', False))
    pace = 'auto' if normal else '60' if args.paced else '0'
    stress = case in ('battle', 'crowd')
    path = Path(tempfile.mkdtemp(dir=HERE, prefix=f'run-{build}-{case}-{pace}-'))
    print(path, flush=True)
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    script = path / 'mission.script'
    workload = battle or (crowd_fixture() if case == 'crowd' else benchmark)
    script.write_text(workload.SCRIPT)
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(path), TMPDIR=str(path),
               RA2_NATIVE_SETTINGS=str(path/'settings'), RA2_NATIVE_NO_RELAUNCH='1',
               MO_MISSION_ID='SROAD', MO_DIFFICULTY='0', MO_WINDOW_STATS='1',
               MO_DISPLAY_MODE='compact' if case=='compact' else 'auto', MO_GRAPHICS=getattr(args, 'graphics', 'modern'),
               MO_PRESENT_TIMING='1', MO_PHASE_TIME='1', MO_METAL_TIMING='1', MO_FRAME_STATS='1', MO_WINDOW_PACE=pace, RA2_NATIVE_UNCAPPED='1',
               RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_IGNORE_FOCUS='1', SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SCRIPT_ONLY='1',
               RA2_NATIVE_WINDOW_SIZE=benchmark.WINDOW, RA2_NATIVE_USABLE_POINTS='1440x900',
               RA2_NATIVE_ORDERS=workload.ORDERS)
    if os.getenv('MO_LIGHT_STATS')=='1': env['MO_LIGHT_STATS']='1'
    if getattr(args, 'capture', False):
        # Timed reports must never include framebuffer readbacks.
        env.update(RA2_NATIVE_WINDOW_DUMP=str(path/'shot'), RA2_NATIVE_WINDOW_DUMP_MS='9999999',
                   RA2_NATIVE_WINDOW_DUMP_LOG='1')
        del env['MO_METAL_TIMING'], env['MO_PRESENT_TIMING']
    argv = [str(binary)]
    if stress:
        (path/'RA2MD.INI').write_text('[Video]\nScreenWidth=800\nScreenHeight=600\nAllowHiResModes=yes\n')
        env.update(RA2_NATIVE_SOAK='1', RA2_NATIVE_SOAK_END=str(workload.END))
        if battle:
            if args.dummy:
                env.update(SDL_VIDEO_DRIVER='dummy', MO_VEHICLE_DETAIL='standard')
            else:
                env['MO_VEHICLE_TIMING'] = '1'
            (path/'orders.txt').write_text(workload.ORDERS.replace('; ', '\n') + '\n')
        else:
            env['RA2_NATIVE_HD_STATS'] = '1'
        argv.extend(['--data-dir', str(bundle/'Resources/Game'), '--write-dir='+str(path)])
    else:
        env.update(RA2_NATIVE_SOAK='100', RA2_NATIVE_LOG_STDERR='1', RA2_NATIVE_FPS_LOG='1')
    # Mixer exercises the actual engine audio callback on SDL's silent device.
    # Capture only the device's frame counts and peak levels.
    mixer = getattr(args, 'mixer', False)
    if mixer:
        env['RA2_NATIVE_AUDIO_LOG']='1'
    argv.extend(['--input-script='+str(script), '--game-args='+('-CD.' if mixer else '-noaudio -CD.')])
    if stress:
        argv.extend(['--run-to=soak-end', '--run-seconds=200'])
    if normal:
        for key in TIMING_OVERRIDES:
            del env[key]
    else:
        env.update({k: os.environ[k] for k in OVERRIDES if k in os.environ})
    metadata = dict(sha256=digest, build=build, host=platform.platform(), case=case,
                    environment=env, argv=argv, script=workload.SCRIPT)
    (path/'config.json').write_text(json.dumps(metadata, indent=2))
    print('Build', build, digest, 'executable', binary, flush=True)
    print('Running', case, 'normal speed' if normal else 'paced 60 Hz' if args.paced else 'uncapped',
          *(f'{k}={env[k]}' for k in OVERRIDES if k in env), flush=True)
    if battle and os.getenv('MO_TEST_LAUNCH_SERVICES')=='1':
        # Match a double-click launch in the active desktop Space. The game
        # owns the Metal timestamps. Use its own private test profile and
        # write a separate stderr file for this opt-in foreground test.
        stderr=path/'run.log'
        stderr.touch()
        cmd=['/usr/bin/open','-n','-W','--stderr',str(stderr)]
        for key,value in env.items():
            cmd.extend(['--env',key+'='+str(value)])
        cmd.extend([str(bundle.parent),'--args',*argv[1:]])
        subprocess.run(cmd,check=True,cwd=path,timeout=240)
        check(hashlib.sha256(binary.read_bytes()).hexdigest()==digest,'Application changed during run')
        return path
    # Keep writes out of the timed loop. Game-loop timestamps use the same
    # unbuffered stderr reader as build 18. SDL times come from the app.
    lines = []
    request_focus = bool(battle and os.getenv('MO_TEST_SHOW_WINDOW') == '1')
    with window_helper(request_focus) as helper, subprocess.Popen(
            argv, cwd=path, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as game:
        timer = Timer(220, game.kill)
        timer.start()
        try:
            for line in game.stdout:
                lines.append((monotonic_ns(), line))
                if request_focus and line.startswith(b'mo-window: windowed'):
                    request_focus=False
                    subprocess.run([helper,'show',str(game.pid),binary],timeout=8)
                if battle and line.startswith(b'mo-present 539 ') and os.environ.get('MO_SAMPLE_BATTLE'):
                    subprocess.Popen(['/usr/bin/sample',str(game.pid),'5','2','-file',str(path/'sample.log')])
            code = game.wait()
        finally:
            timer.cancel()
    filename = 'run.log' if stress else 'timed.log'
    with (path/filename).open('wb') as output:
        for timestamp, line in lines:
            output.write(line if stress else str(timestamp).encode() + b' ' + line)
    check(code == 0, f'Exit {code}, inspect {path/filename}')
    check(hashlib.sha256(binary.read_bytes()).hexdigest() == digest, 'Application changed during run')
    return path


def check_crowd(text, previous, records):
    crowd = crowd_fixture()
    check(f'soak-end SROAD.MAP played at frame {crowd.END}' in text, 'Crowd workload did not finish')
    check('harness-order 805 select HTNK 6: 1' in text and 'harness-order 806 centermap: 1' in text,
          'Camera controls failed')
    spawns = re.findall(r'^harness-spawn (\S+) h\d+ @', text, re.M)
    check(Counter(spawns) == Counter(crowd.ROSTER), f'Wrong 64-vehicle roster ({len(spawns)} spawns)')
    reference = (previous/'run.log').read_text(errors='replace')
    digests = re.findall(r'^soak-digest (\d+) (\w+)', text, re.M)
    check(len(digests) == crowd.END and digests == re.findall(r'^soak-digest (\d+) (\w+)', reference, re.M),
          'Crowd simulation diverged from build 17')
    views = re.findall(r'^harness-view .*$', text, re.M)
    check(len(views) == 3 and views == re.findall(r'^harness-view .*$', reference, re.M),
          'Camera trace differs from build 17')
    samples = {phase: interval([row[-1] for row in records if a <= row[0] <= b])
               for phase, (a,b) in CROWD_PHASES.items()}
    print_stats('SDL return', samples)
    # Include the sudden mass spawn separately. This transition can cause
    # more than one SDL submission per simulation tick, especially at 534.
    burst = interval([r[-1] for r in records if 530 <= r[0] <= 550])
    print_stats('SDL return', {'spawn burst': burst})
    print('Matched 64 additional vehicles,', len(set(spawns)), 'types, three views and', len(digests), 'digests')
    frame = 0
    switches = []
    for line in text.splitlines():
        if line.startswith('soak-digest '):
            frame = int(line.split()[1])
        change = re.match(r'mo-vehicles: (crowded view|detail restored) at (\d+) vehicle draws',line)
        if change:
            switches.append((frame,change[1],int(change[2])))
    print('Vehicle detail switches (frame, event, draws)', switches)
    return dict(**samples, present=samples, burst=burst, switches=switches, spawn_ticks=spawn_intervals(records),
                views={s.split()[-1]: list(map(int,s.split()[1].split(','))) for s in views},
                digest_count=len(digests), vehicles=len(spawns))


def verify(path):
    path = path.resolve(strict=True)
    check(path.parent == HERE, 'Expected a run directory under graphics19')
    cfg = read(path/'config.json')
    check(str(cfg['build']) == '19', 'Expected build 19')
    case = cfg['case']
    dense, compact = case == 'crowd', case == 'compact'
    env = cfg['environment']
    preset = env['MO_GRAPHICS']
    paced = env['MO_WINDOW_PACE'] == '60'
    check(env['MO_WINDOW_PACE'] in ('0', '60') and env['RA2_NATIVE_UNCAPPED'] == '1', 'Unexpected throttle')
    text = (path/('run.log' if dense else 'timed.log')).read_text(errors='replace')
    previous = baseline(case)
    ref = read(previous/'config.json')
    old = read(previous/'summary.json')
    check(str(ref['build']) == '17' and old['sha256'] == ref['sha256'], 'Invalid build 17 reference')
    for key in ('MO_GRAPHICS', 'MO_DISPLAY_MODE', 'RA2_NATIVE_ORDERS', 'RA2_NATIVE_SOAK_SEED',
                'RA2_NATIVE_SOAK_SPEED', 'MO_DIFFICULTY', 'MO_MISSION_ID'):
        check(env[key] == ref['environment'][key], f'{key} differs from build 17')
    check(cfg['script'] == (previous/'mission.script').read_text() == (path/'mission.script').read_text(),
          'Input script differs from build 17')
    sections = CROWD_PHASES if dense else report.SECTIONS
    first = min(a for a,b in sections.values())
    before = text.partition(f'mo-present {first} ')[0]
    resolution, field = ('1152x720','984x688') if compact else ('1398x900','1230x868')
    check(f'mo-display: 1440x900 points, play {resolution}, sidebar 720 rows, {preset}' in text and
          'mo-graphics: Metal pipeline ready on metal' in before and 'Metal field '+field in before,
          'Unexpected battlefield or renderer')
    windows = re.findall(r'^(?:\d+ )?mo-window: (\w+) [-\d]+,[-\d]+ (\d+x\d+) usable .* density ([\d.]+)$',text,re.M)
    check(set(windows) == {('windowed','1152x720','2.00')}, 'Window size or density changed')
    check(not re.search(r'host: window dump|unrecovered|standard upload|falling back to standard|mismatched [1-9]|'
                        r'mo-atlas: .*?(?:unavailable|failed)|mo-art(?:17|18|19)?: |mo-world: origin |crash:|signal \d+', text),
          'Abnormal run, renderer fallback, mismatch or expensive diagnostics')
    if preset == 'modern':
        check('mo-atlas: active '+field in before, 'No live Modern HD atlas before timing')
    else:
        check('mo-atlas: active' not in text, 'Unexpected HD atlas in Performance')
    check(('mo-pace: 60 Hz' in before if paced else 'mo-pace: 60 Hz' not in text), 'Wrong window pacing')
    records = [tuple(map(int,row)) for row in PRESENT.findall(text)]
    durations = {}
    for phase, (a,b) in sections.items():
        rows = [p for p in records if a <= p[0] <= b]
        check([p[0] for p in rows] == list(range(a,b+1)), f'Incomplete or repeated SDL submissions in {phase}')
        check(all(list(p[1:]) == sorted(p[1:]) for p in rows), 'Unordered SDL timestamps')
        durations[phase] = [(q[-1]-p[-1])/1e6 for p,q in zip(rows, rows[1:])]
    print('Mode', case, '60 Hz paced' if paced else 'uncapped', 'against build 17', previous.name)
    if dense:
        current = check_crowd(text, previous, records)
    else:
        current = report.replay(path)
        check(current['fingerprint'] == old['fingerprint'], 'Camera trace or simulation diverged from build 17')
        print('Matched 12 simulation digests and all 711 camera samples against build 17')
    if paced:
        cadence = {phase: {f'over{n}': sum(x > n for x in times) for n in (18,20,25)}
                   for phase,times in durations.items()}
        print('SDL intervals over 18, 20 and 25 ms', cadence)
        current['cadence'] = cadence
    else:
        print('Uncapped SDL-return change from build 17')
        for phase in sections:
            now = current['present'][phase]
            then = old[phase] if dense else old['present'][phase]
            print(f'{phase:10s}', '  '.join(f'{k} {100*(now[k]/then[k]-1):+.1f}%'
                                          for k in ('fps','median','p95','p99')))
    if 'MO_VEHICLE_TIMING' in env and preset == 'modern':
        data = VOXEL.findall(text)
        detail = {}
        for phase,(a,b) in sections.items():
            sample = [d for d in data if a <= int(d[0]) <= b]
            check(sample, f'Missing vehicle timings for {phase}')
            detail[phase] = dict(modes=dict(Counter(d[1] for d in sample)), limited=sum(int(d[4]) for d in sample),
                                 work=report.stats([round(float(d[3])*1e6) for d in sample]))
            print('Voxel detail', phase, detail[phase]['modes'], 'limited', detail[phase]['limited'])
        print_stats('Voxel CPU ms', {phase: record['work'] for phase,record in detail.items()})
        current['vehicle_timing'] = detail
    current.update(build=cfg['build'], sha256=cfg['sha256'], case=case, preset=preset, paced=paced,
                   reference=previous.name, atlas=preset=='modern',
                   overrides={k: env[k] for k in OVERRIDES if k in env})
    (path/'summary.json').write_text(json.dumps(current, indent=2))
    print('PASS build 19', case, 'HD atlas active' if preset == 'modern' else 'HD atlas off', path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=benchmark.APP)
    parser.add_argument('--paced', action='store_true', help='Request 60 Hz window pacing')
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument('--verify', type=Path, help='Recheck an existing build 19 profile offline')
    cases.add_argument('--crowd', action='store_true', help='64 extra vehicles, followed by a pan away')
    cases.add_argument('--compact', action='store_true', help='720p gameplay inside the same Retina window')
    cases.add_argument('--graphics', choices=('modern', 'performance'), default='modern')
    options = parser.parse_args()
    verify(options.verify or launch(options))
