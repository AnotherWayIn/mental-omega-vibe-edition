# SPDX-License-Identifier: GPL-3.0-or-later
"""Run an isolated Modern SROAD battle to defeat. Keep the window visible.

    export MO_TEST_SHOW_WINDOW=1
    python -B -u mo/vibe39/extended.py --reference "$build38" >mo/vibe39/reference.log 2>&1
    python -B -u mo/vibe39/extended.py "$build39" >mo/vibe39/battle.log 2>&1
    python -B -u mo/vibe39/extended.py --capture "$app" >mo/vibe39/screens.log 2>&1

The first line is the output directory. The capture pass never measures FPS.
Supply --baseline FILE to compare against a different build 38 report.
"""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import re
import sys
from types import SimpleNamespace
import run_clock
from diagnostics.artwork import WORLD_RELEASES, check_art, needs_art
from game_session import one_match

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'graphics19'))
import battle
import windowed
from windowed import check
windowed.OVERRIDES += ('MO_TRANSFER_TRACE', 'MO_SINGLE_USE_TRANSFER', 'MO_THREAD_COST', 'MO_SERIAL_PIXELS', 'MO_HUD_STATS', 'MO_FROZEN_DRAW')

CAPTURES = (320, 536, 760, 930)
BUILD = ('38', '39', '39.1', '39.2', '39.3', *WORLD_RELEASES)
# Preserve the exact build 36 workload, including the queued post-defeat order.
battle.END = 1160
battle.CHECKS = (534, 604, 674, 840, 1010, 1150)
battle.ORDERS = battle.commands()
battle.CHECKS = battle.CHECKS[:-1]


def workload(capture):
    lines = battle.SCRIPT.splitlines()
    if capture:
        lines.extend(f'{tick} dump' for tick in CAPTURES)
        lines.sort(key=lambda line: int(line.split()[0]))
    return SimpleNamespace(SCRIPT='\n'.join(lines)+'\n', END=battle.END, ORDERS=battle.ORDERS)


def inspect(folder, build, capture=False, digest=None, mixer=False):
    meta = json.loads((folder/'config.json').read_text())
    env = meta['environment']
    case = workload(capture)
    check(meta['case']=='battle' and meta['build']==build, 'Unexpected case or build')
    check(digest is None or meta['sha256']==digest, 'Executable changed')
    check(meta['script']==case.SCRIPT and env['RA2_NATIVE_ORDERS']==case.ORDERS, 'Changed controls or orders')
    expected = dict(RA2_NATIVE_SOAK_SPEED='0', MO_WINDOW_PACE='60', MO_MISSION_ID='SROAD',
                    MO_GRAPHICS='modern', RA2_NATIVE_SOAK_SEED='1', MO_DIFFICULTY='0',
                    RA2_NATIVE_SOAK_END=str(case.END), RA2_NATIVE_WINDOW_SIZE='1152x720')
    if not capture:
        expected.update(MO_METAL_TIMING='1', MO_PRESENT_TIMING='1')
    check(all(env.get(k)==v for k, v in expected.items()), 'Different battle setup')
    check(('RA2_NATIVE_WINDOW_DUMP' in env)==capture, 'Capture and timing runs cannot be combined')
    text = (folder/'run.log').read_text(errors='replace')
    if needs_art(text, executable=meta['argv'][0], build=build):
        check_art(text)
        print('PASS all four Modern artwork acknowledgements and live atlas for build',build)
    if mixer or env.get('RA2_NATIVE_AUDIO_LOG')=='1':
        check(env.get('SDL_AUDIO_DRIVER')=='dummy' and env.get('RA2_NATIVE_AUDIO_LOG')=='1' and
              '--game-args=-CD.' in meta['argv'], 'Audio mixing configuration changed')
        audio = re.findall(r'^audio: mixed (\d+) frames, ([1-9]\d*) of \d+ buffers playing, peak ([1-9]\d*)',text,re.M)
        check(len(audio)>1, 'Expected active audio during the battle')
        print('Mixer',len(audio),'active samples, peak',max(int(x[2]) for x in audio))
    error = re.search(r'unrecovered|standard upload|falling back to standard|mismatched [1-9]|mo-atlas: .*?(?:unavailable|failed)|crash:|signal \d+|unknown key|cannot read line', text)
    check(not error, f'Battle error {error}')
    ends = re.findall(r'^soak-end SROAD\.MAP lost at frame (\d+)$', text, re.M)
    check(len(ends)==1, f'Unexpected ending {ends}')
    end = int(ends[0])
    ticks = re.findall(r'^soak-digest (\d+) (\w+)', text, re.M)
    views = re.findall(r'^harness-view (-?\d+),(-?\d+) locked ([01]) zoom 1\.000 frame (\d+)$', text, re.M)
    check([int(k) for k,_ in ticks]==list(range(1,end+1)), 'Missing simulation digests')
    check([int(v[-1]) for v in views]==list(range(520,end+1)), 'Incomplete camera history')
    print('Build', build, 'defeat at', end, 'digests', len(ticks), 'camera samples', len(views))
    dumps = re.findall(r'^host: window dump (\d+)$', text, re.M)
    if capture:
        # The host automatically saves shot.0 at startup.
        check(list(map(int, dumps))==list(range(1+len(CAPTURES))), f'Unexpected capture count {dumps}')
        for i, frame in enumerate(CAPTURES, 1):
            bmp = folder / f'shot.{i}.bmp'
            check(bmp.stat().st_size>54, f'Empty capture {bmp}')
            print('Tick', frame, bmp)
    else:
        check(not dumps, 'Screenshot during timing run')
    return ticks, views, battle.combat(text)['checkpoints']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('--verify', type=Path, help='Read an existing run directory instead of launching')
    parser.add_argument('--baseline', type=Path, default=HERE/'reference.log')
    parser.add_argument('--capture', action='store_true')
    parser.add_argument('--reference', action='store_true', help='Record the build 38 reference')
    parser.add_argument('--mixer', action='store_true')
    args = parser.parse_args()
    contents = args.app.resolve(strict=True)/'Contents'
    build = str(plistlib.loads((contents/'Info.plist').read_bytes())['CFBundleVersion'])
    check(build in BUILD and (not args.reference or build=='38'), f'Unexpected build {build}')
    binary = contents/'MacOS/MentalOmega'
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    cfg = SimpleNamespace(app=args.app, normal=False, dummy=False, paced=True, capture=args.capture, mixer=args.mixer)
    folder = args.verify
    if not folder:
        initial = run_clock.start()
        with one_match():
            folder = windowed.launch(cfg, battle=workload(args.capture))
        run_clock.finish(folder, initial)
    if args.verify:
        print(folder.resolve())
        print('Build', build, digest, 'executable', binary)
    result = inspect(folder, build, args.capture, digest, args.mixer)
    if args.capture:
        print('PASS independent visual capture, no FPS measurements')
    elif args.reference:
        print('PASS speed 0 through defeat, build 38 reference')
    else:
        summary = args.baseline.read_text()
        baseline = Path(summary.splitlines()[0])
        check('PASS speed 0 through defeat, build 38 reference' in summary, 'Expected a timed build 38 reference')
        check(result==inspect(baseline,'38'), 'Simulation, camera or damage diverged from build 38')
        print('PASS speed 0 through defeat, matched build 38 simulation, camera and damage history')


if __name__=='__main__':
    main()
