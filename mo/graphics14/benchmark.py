# SPDX-License-Identifier: GPL-3.0-or-later
"""Time native SROAD in a real Metal window. No screen reads or user game profile."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import plistlib
import subprocess
import tempfile
from threading import Timer
from time import monotonic_ns
from report import compare, replay

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2] / 'Mental Omega Native.app'
BASELINE = 'c2260e765c42765af6fbe4dba2df07771297451e7057ada697a4dcd7d184e94b'
WINDOW = '1152x720'
ORDERS = ('+520/1 view; 982 select HTNK 0; 985 centermap; 995 where HTNK; '
          '+1000/50 spawn GHTNK enemy near HTNK 4 0; +1001/50 fire HTNK GHTNK; '
          '+1002/12 units GHTNK; 1100 where HTNK; 1200 where HTNK')
SCRIPT = ('2 move 321 230\n' +
          ''.join(f'{i} wheel {dx} {dy} 321 230\n'
                  for i in range(740, 980)
                  for dx, dy in [((-0.6, 0.2), (0.6, -0.2))[(i - 740) // 30 % 2]]) +
          '1260 quit\n')


def run(args):
    bundle = args.app.resolve(strict=True) / 'Contents'
    exe = bundle / 'MacOS/MentalOmega'
    build = plistlib.loads((bundle / 'Info.plist').read_bytes())['CFBundleVersion']
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    if args.baseline and digest != BASELINE:
        raise RuntimeError('Installed binary does not match build 13')
    mode = 'dummy' if args.dummy else 'run'
    path = Path(tempfile.mkdtemp(prefix=f'{mode}-{build}-{args.graphics}-', dir=HERE))
    print(path, flush=True)
    print('Build', build, digest, flush=True)
    script = path / 'mission.script'
    script.write_text(SCRIPT)
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(path), TMPDIR=str(path),
               RA2_NATIVE_SETTINGS=str(path/'settings'), RA2_NATIVE_NO_RELAUNCH='1',
               MO_MISSION_ID='SROAD', MO_DIFFICULTY='0', MO_WINDOW_STATS='1',
               MO_DISPLAY_MODE=getattr(args,'display','auto'), MO_GRAPHICS=args.graphics, MO_PRESENT_TIMING='1',
               RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_LOG_STDERR='1', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='100', RA2_NATIVE_SOAK_SEED='1',
               RA2_NATIVE_SCRIPT_ONLY='1', RA2_NATIVE_UNCAPPED='1', SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_WINDOW_SIZE=WINDOW, RA2_NATIVE_USABLE_POINTS='1440x900',
               RA2_NATIVE_FPS_LOG='1', RA2_NATIVE_ORDERS=ORDERS)
    if args.hd_stats:
        env['RA2_NATIVE_HD_STATS'] = '1'
    if args.dummy:
        env['SDL_VIDEO_DRIVER'] = 'dummy'
    argv = [str(exe), '--input-script='+str(script), '--game-args=-noaudio -CD.']
    metadata = dict(sha256=digest, build=build, host=platform.platform(),
                    environment=env, argv=argv, script=SCRIPT)
    (path / 'config.json').write_text(json.dumps(metadata, indent=2))
    # macOS stderr is unbuffered. Timestamp immediately on pipe delivery,
    # retaining logs in memory until the child exits to avoid disk stalls.
    lines = []
    with subprocess.Popen(argv, cwd=path, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as game:
        timeout = Timer(180, game.kill)
        timeout.start()
        try:
            for text in game.stdout:
                lines.append((monotonic_ns(), text))
            code = game.wait()
        finally:
            timeout.cancel()
    with (path / 'timed.log').open('wb') as stream:
        stream.writelines(str(t).encode() + b' ' + line for t, line in lines)
    if code:
        raise RuntimeError(f'Exit {code}, inspect {path}/timed.log')
    if hashlib.sha256(exe.read_bytes()).hexdigest() != digest:
        raise RuntimeError('Application replaced during benchmark')
    current = replay(path)
    if args.compare:
        compare(current, replay(args.compare))
    print('Completed', path)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--app', type=Path, default=APP)
    p.add_argument('--graphics', choices=['modern', 'performance'], default='modern')
    p.add_argument('--baseline', action='store_true')
    p.add_argument('--dummy', action='store_true', help='Replay checks only, no GUI timing')
    p.add_argument('--hd-stats', action='store_true', help='Include CPU voxel diagnostics')
    p.add_argument('--compare', type=Path, help='Compare against a prior run directory')
    options = p.parse_args()
    if options.dummy and options.compare:
        p.error('Dummy runs are excluded from timing comparisons')
    run(options)
