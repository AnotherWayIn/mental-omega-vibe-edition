# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare native HD vehicle replay with and without the subpixel cache.

From NativeRetail use ../.native-tools/bin/python -B mo/vox14/compare.py
with --app or --exe. The default uses SDL dummy video. --gui opens Metal.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import tempfile

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parents[2] / 'Mental Omega Native.app'
CROWD = ('AHMV MTNK KTNK ETNK FV AMC ROBO MGTK HOWI ABRM SREF CHRTNK BLZZ BFRT CHRP '
         'SCAR HARV JTNK CTNK HTK BOREK BGGY DTRUCK V3 TTNK WOLF APOC EMPR SENT '
         'RAVA CNTR MWF SDRN SYCKLE ARMA QUAD LTNK STNK QTNK YTNK STING TRIKE '
         'DRIL MARA TELE COYO SCAV PLAG DEVO MIND MAMM SUV JEEP CAR COPCAR BUS '
         'KTNK HTK FV BOREK MTNK APOC CTNK HOWI').split()


def check(value, message):
    if not value:
        raise RuntimeError(message)


def replay(args, folder, cached, frames):
    folder.mkdir()
    profile = folder / 'w'
    profile.mkdir()
    (profile / 'RA2MD.INI').write_text('[Video]\nScreenWidth=800\nScreenHeight=600\nAllowHiResModes=yes\n')
    bundle = args.app.resolve(strict=True) / 'Contents'
    exe = args.exe.resolve(strict=True) if args.exe else bundle / 'MacOS/MentalOmega'
    script = folder / 'play.script'
    resize = '' if args.gui else '540 window 1152 720\n'
    script.write_text('2 move 324 200\n' + resize +
                      '561 move @HTNK\n570 click @HTNK\n'
                      '580 move @=103,108\n590 click @=103,108\n'
                      '628 move @cameo=SHK\n640 click @cameo=SHK\n661 move 123 341\n' +
                      ''.join(f'{frame} dump\n' for frame in frames))
    stop = frames[-1] + 8
    orders = ('530 view; 551 where HTNK; 580 groups HTNK; 595 orders HTNK; '
              '625 where HTNK; 735 where HTNK; 755 orders HTNK; '
              '800 select NAHAND 0; 801 centermap; 840 select HTNK 4')
    if args.crowd:
        spawns = ''.join(f'534 spawn {unit} near HTNK {i%8*2-6} {i//8*2-9}; '
                         for i, unit in enumerate(CROWD))
        orders = '530 select HTNK 0; 531 centermap; ' + spawns + '560 list; 685 list'
        script.write_text('2 move 324 200\n' + resize + '551 move 217 483\n' +
                          ''.join(f'{frame} dump\n' for frame in frames))
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
               RA2_NATIVE_SETTINGS=str(folder / 'settings'), SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_NO_RELAUNCH='1', RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='1',
               RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_SOAK_END=str(stop), RA2_NATIVE_UNCAPPED='1',
               RA2_NATIVE_IGNORE_FOCUS='1', MO_MISSION_ID='SROAD', MO_DIFFICULTY='0',
               RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SCRIPT_ONLY='1', RA2_NATIVE_ORDERS=orders,
               RA2_NATIVE_WINDOW_DUMP=str(folder / 'shot'), RA2_NATIVE_WINDOW_DUMP_MS='9999999',
               RA2_NATIVE_WINDOW_SIZE='1152x720', RA2_NATIVE_USABLE_POINTS='1440x900',
               RA2_NATIVE_HD_STATS='1', RA2_NATIVE_HD_COMPARE='1', RA2_NATIVE_HD_BUDGET_MS='0',
               RA2_NATIVE_ENHANCEMENTS=f'hdvehicles={args.scale}', MO_DISPLAY_MODE='auto',
               MO_GRAPHICS='modern')
    if not args.gui:
        env['SDL_VIDEO_DRIVER'] = 'dummy'
    if not cached:
        env['RA2_NATIVE_HD_NO_CACHE'] = '1'
    cmd = [exe, '--data-dir', bundle / 'Resources/Game', '--write-dir=' + str(profile),
           '--input-script=' + str(script), '--game-args=-noaudio -CD.', '--run-to=soak-end',
           '--run-seconds=210']
    meta = dict(binary=hashlib.sha256(exe.read_bytes()).hexdigest(), frames=frames,
                env=env, cmd=list(map(str, cmd)))
    (folder / 'config.json').write_text(json.dumps(meta, indent=2))
    print('Running', folder, meta['binary'], flush=True)
    log = folder / 'run.log'
    with log.open('w') as stream:
        subprocess.run(cmd, env=env, cwd='/', stdout=stream, stderr=subprocess.STDOUT, timeout=230,
                       check=True)
    trace = log.read_text(errors='replace')
    check(f'soak-end SROAD.MAP played at frame {stop}' in trace, 'Missing final frame')
    check('no point for @' not in trace, 'Scripted click missed its target')
    if args.crowd:
        spawned = re.findall(r'^harness-spawn (\S+) h\d+ @', trace, re.M)
        print('Added vehicles', len(spawned), 'distinct types', len(set(spawned)))
        check(len(set(spawned)) >= 50, 'Incomplete high-density scene')
    if args.gui:
        check('mo-graphics: Metal pipeline ready' in trace, 'Metal renderer did not start')
    check(f'hd-vehicles: at {args.scale}x' in trace, 'Requested voxel scale missing')
    check(not re.search(r'mismatched [1-9]', trace), 'Mismatched 1x stamps')
    cache = re.findall(r'pass cache hits (\d+) misses (\d+)', trace)
    check(cache and (int(cache[-1][0]) > 0) == cached, 'Unexpected cache state')
    reports = re.findall(r'work ([.\d]+) ms a picture;.*passes ([.\d]+), blits ([.\d]+)', trace)
    medians = [statistics.median(map(float, group)) for group in zip(*reports)]
    print('Cache hits and misses', cache[-1], 'Median reported HD, pass and blit ms', medians, flush=True)
    states = re.findall(r'^soak-digest (\d+) (.*)$', trace, re.M)
    check([int(frame) for frame, _ in states] == list(range(1, stop + 1)), 'Missing simulation frames')
    return states, meta['binary']


def read(path):
    with Image.open(path) as image:
        return image.convert('RGB')


def different(a, b):
    red, green, blue = ImageChops.difference(a, b).split()
    return ImageChops.lighter(red, ImageChops.lighter(green, blue)).point(lambda x: 255 if x else 0)


def compare(path, frames):
    for n, frame in enumerate(frames, 1):
        full, plain = [], []
        for mode in ('fresh', 'cached'):
            full.append(read(path / mode / f'shot.{n}.bmp'))
            plain.append(read(path / mode / f'shot.{n}.1x.bmp'))
        check(len({im.size for im in full + plain}) == 1, 'Window size changed')
        # SROAD plays timed animation even in the dummy renderer. Record differences
        # in 1x input separately. Require exact equality at every unchanged pixel.
        base = different(*plain)
        changed = different(*full)
        stable = ImageChops.subtract(different(full[0], plain[0]), base)
        disjoint = ImageChops.subtract(changed, base)
        drift = base.histogram()[255]
        visible = stable.histogram()[255]
        print(f'Frame {frame}, {full[0].size}, changed 1x inputs {drift}, changed final pixels '
              f'{changed.histogram()[255]}, comparable visible HD pixels {visible}, '
              f'unexplained differences {disjoint.histogram()[255]}')
        check(drift * 20 < full[0].width * full[0].height, 'More than 5% base drift')
        check(visible > 100, 'Insufficient comparable HD pixels')
        check(not disjoint.getbbox(), 'HD output differs on unchanged input')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=DEFAULT)
    parser.add_argument('--exe', type=Path)
    parser.add_argument('--scale', type=int, choices=[2, 3], default=2)
    parser.add_argument('--gui', action='store_true')
    parser.add_argument('--short', action='store_true', help='Stop once the tank is moving')
    parser.add_argument('--crowd', action='store_true', help='Add a dense mixed vehicle formation')
    args = parser.parse_args()
    frames = [564, 612] if args.short else [564, 612, 712, 924]
    if args.crowd:
        frames = [562, 602, 704, 817]
    path = Path(tempfile.mkdtemp(dir=HERE, prefix=f'pair-{args.scale}x-'))
    print(path, flush=True)
    fresh = replay(args, path / 'fresh', False, frames)
    cached = replay(args, path / 'cached', True, frames)
    check(fresh == cached, 'Simulation or executable changed')
    compare(path, frames)
    print('PASS', len(fresh[0]), 'identical simulation frames and', len(frames),
          'screenshots with matching HD pixels on unchanged backgrounds')
