# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect a completed, unforced pair.py LAN run without launching a client.

From NativeRetail, use ../.native-tools/bin/python3 -B followed by
  mo/vibe39/diagnostics/fresh_pair.py REPORT 60 2860 --map 2 --sweep --mixer
  mo/vibe39/diagnostics/fresh_pair.py REPORT 20 2440 --map 4 --mixer

Use the original --buffer-trace, --visible, --level 3 match reports. Do
not supply --vsync to pair.py. verify_pair.py remains the vsync-on test.
"""
import argparse
from bisect import bisect_right
from collections import Counter
from configparser import ConfigParser, Error as ConfigError
from contextlib import redirect_stdout
from hashlib import file_digest, sha256
from io import StringIO
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
VIBE = HERE.parent
sys.path[:0] = [str(VIBE), str(HERE)]
import pair
import verify_pair
from diagnostics.artwork import PORT, check_art
from diagnostics.check_sweep import check as check_sweep

PEERS = ('Alpha', 'Bravo')
SECOND = 10**9
# Existing input.script digests from fast162, scroll183 and paired183. The
# non-mixer start click is at d3+36000 instead of d3+62000. Hash the original
# bytes directly for all scripts, including chat, camera and placement.
SCRIPTS = {
    # (rate, sweep, mixer)
    (60, False, True): '30e76087f7ca23b444021d3892e06c6823008e2b3dbc214bd589b784b336c748',
    (60, True, True): 'cfe8722b9930d6551f605f7b03c54e824d48fbc582e68349710c6dde8631a88f',
    (20, False, True): '7a13b3b83d925eaa5ab1e1c11147ba7ab622c477a749ca7d8cc47bdb8afd9e1c',
    (60, False, False): '6c6ec26de73dad75a027bb6217fd4d09a0de10d867c99a396763ba8fb1fd8484',
    (60, True, False): '1dde8023f1bc787895a9df7c1d3c955d3f5d722a28e05cd2594e2ab1fcf444d0',
    (20, False, False): '45d148bf54b61d75a7ce5d17f94e54b6d7eb054c9674a23ddd6c5e815fb3f5b6',
    'Bravo': '5ef682e6262dbddd36838748721df7f79db46cd03bdca75c330897bacf0ed469',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def one(regex, text, label):
    rows = re.findall(regex, text, re.M)
    require(len(rows) == 1, f'{label} expected one record, got {len(rows)}')
    return rows[0]


def fingerprint(path):
    require(path.is_relative_to(VIBE) and path.resolve(strict=True) == path and path.is_file(),
            f'Expected an original, local regular file for {path.name}')
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def executable(report, name, stage=None):
    raw, digest = one(rf'^{name} exe (.+) sha256 ([a-f0-9]{{64}})$', report, name+' executable')
    exe = Path(raw)
    folder = exe.parents[4]
    build = folder.relative_to(VIBE).as_posix()
    expected = 'private' if name == 'Alpha' else 'public'
    require(re.fullmatch(r'(?:patch/trial394-)?dev[1-9]\d*', build) and
            exe == folder/expected/'Mental Omega Vibe Edition.app/Contents/MacOS/MentalOmega'
            and (stage is None or stage == build), name+' unexpected source stage or edition')
    if name == 'Alpha':
        require(one(r'^sha256 ([a-f0-9]{64})$', report, 'source hash') == digest,
                'Alpha source hash differs from report header')
    return exe, digest, build


def unique_env(items):
    data = dict(items)
    require(len(data) == len(items), 'Duplicate environment key')
    return data


def environment(env, folder, args):
    host = folder.name == 'Alpha'
    require(not any('VSYNC' in k.upper() or 'ENHANCEMENT' in k.upper() for k in env),
            f'{folder.name} has a sync or enhancement override. Use verify_pair.py for forced runs')
    expected = dict(HOME=str(folder), TMPDIR=str(folder), RA2_NATIVE_SETTINGS=str(folder/'settings'),
                    RA2_NATIVE_TEST_LAN_LOOPBACK='1', RA2_NATIVE_CRC_LOG='1', RA2_NATIVE_NET_LOG='1',
                    RA2_NATIVE_SCRIPT_AS_USER='1', RA2_NATIVE_FOCUS_PAUSE='1', RA2_NATIVE_IGNORE_FOCUS='1',
                    RA2_NATIVE_ORDERS=pair.actions(host)+('; +1690/15 view' if host and args.sweep else ''),
                    MO_LAN_TIMING='1', MO_PRESENT_TIMING='1', MO_PHASE_TIME='1', MO_GRAPHICS='modern',
                    MO_ERA_LOG='1', SDL_AUDIO_DRIVER='dummy')
    if host:
        expected.update(MO_METAL_TIMING='1', MO_WINDOW_STATS='1', MO_DISPLAY_MODE='auto',
                        RA2_NATIVE_WINDOW_SIZE='1152x720', RA2_NATIVE_USABLE_POINTS='1440x900')
        require('SDL_VIDEO_DRIVER' not in env, 'Alpha must have a real display')
    else:
        expected['SDL_VIDEO_DRIVER'] = 'dummy'
    if args.mixer:
        expected['RA2_NATIVE_AUDIO_LOG'] = '1'
    else:
        require('RA2_NATIVE_AUDIO_LOG' not in env, 'Use --mixer for this recording')
    wrong = [k for k, v in expected.items() if env.get(k) != v]
    require(not wrong, f'{folder.name} inconsistent launch settings {wrong}')
    require(not (folder/'settings').exists() and not (folder/'settings').is_symlink(),
            f'{folder.name} had a persistent settings file')
    port = int(env['RA2_NATIVE_IPX_PORT'])
    require(27000 <= port <= 65527, 'Invalid test LAN port')
    return port


def sync_line(text, name):
    rows = re.findall(r'^enhancements: (?:accepted )?vsync.*$', text, re.M)
    require(len(rows) == 1, name+' missing, repeated or changed vsync setting')
    match = re.fullmatch(r'enhancements: vsync (on|off), scaling sharp, (.+)', rows[0])
    require(match and (name != 'Alpha' or match[2].endswith(', hd vehicles 2')),
            name+' invalid vsync or vehicle detail line')
    print(f'{name} unforced {rows[0]}')
    return match[1]


def graphics(text):
    windows = re.findall(r'^mo-window: (.*)$', text, re.M)
    require(windows and all(re.fullmatch(r'windowed .* 1152x720 .* density 2\.00', w) for w in windows),
            'Alpha left the 1152x720 Retina window')
    require(not re.search(r'^(?:host: fullscreen\b|mo-network: display covered frame )', text, re.M),
            'Alpha entered fullscreen or was covered')
    require(set(re.findall(r'^mo-graphics: (.*shading.*)$', text, re.M)) ==
            {'full shading, 8 halo samples, 3 shadow samples'}, 'Alpha missing full shading')
    require('mo-graphics: Metal pipeline ready on metal' in text and
            'mo-display: 1440x900 points, play 1398x900, sidebar 720 rows, modern' in text and
            'mo-atlas: active 1230x868' in text, 'Alpha missing Modern field or Metal pipeline')
    check_art(text)


def metadata(folder, text, exe, args):
    name = folder.name
    host = name == 'Alpha'
    require(PORT.findall(text) == [str(exe.parent.parent)], name+' game data does not match executable')
    require(one(r'^run-to: writes go to (.+)$', text, name+' writes') == str(folder/'w') and
            one(r'^input-script: \d+ events from (.+)$', text, name+' inputs') == str(folder/'launch.fifo'),
            name+' trace from a different run')
    script = (folder/'input.script').read_bytes()
    key = (args.rate, args.sweep, args.mixer) if host else 'Bravo'
    require(sha256(script).hexdigest() == SCRIPTS[key],
            name+' unexpected input script. Check --sweep and --mixer')
    speed, scenario = (0, 'lostalley') if args.rate == 60 else (3, 'borderorder')
    ini = ConfigParser(interpolation=None)
    ini.read_string((folder/'w/RA2MD.INI').read_text(encoding='latin-1'))
    require([ini.getint('LAN', k) for k in ('GameMode', 'GameSpeed', 'ScenIndex', 'TechLevel')] ==
            [1, speed, args.map, 3 if host else 10], name+' wrong saved LAN settings')
    require(one(r'^scenario: starting (.+)$', text, name+' map') == scenario+'.yrm' and
            one(r'^mo-era: match (.+)$', text, name+' level') == '3 mission 0' and
            re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)', text, re.M) ==
            [(str(i), str(int(i < 2)), '3') for i in range(4)], name+' wrong match or player roster')
    require(one(r'^mo-lan: frame 0 (.+)$', text, name+' speed') == f'speed {speed} target {args.rate} ticks/s'
            and set(re.findall(r'^mo-(?:lan: frame|network: tick) \d+ .*?target (\d+)', text, re.M)) ==
            {str(args.rate)}, name+' wrong negotiated rate')
    require('mo-network: match activity began' in text and 'host: quitting' in text and
            not re.search(r'crash:|mo-sync: state mismatch|unrecovered|signal \d+', text),
            name+' failed, interrupted or incomplete game')
    require(re.findall(r'^harness-order (\d+) go -?\d+ -?\d+: [1-9]\d*$', text, re.M) ==
            ['380', '760', '1480', '1690', '1790', '1960'], name+' incomplete group orders')
    if host:
        graphics(text)
    else:
        require('focus lost: network simulation continues' in text and 'mo-metal-submit ' not in text,
                'Bravo focus or dummy video check failed')
    if args.mixer:
        mixes = re.findall(r'^audio: mixed \d+ frames, [1-9]\d* of \d+ buffers playing, peak ([1-9]\d*)', text, re.M)
        require(len(mixes) > 1, name+' missing active mixer')
        print(name, 'active mixer samples', len(mixes), 'peak', max(map(int, mixes)))
    role, send, lead = one(r'^mo-network: (host|guest) start send (\d+) ahead (\d+)$', text, name+' negotiation')
    require(role == ('host' if host else 'guest') and int(send) > 0 and int(lead) > 0, name+' wrong LAN role')
    return send, lead


def pace(label, rows, target, failures, *, floor=True):
    times = [t for _, t in rows]
    if (len(times) < 2 or times[0] <= 0 or times[-1]-times[0] < SECOND or
            any(b <= a for a, b in zip(times, times[1:]))):
        failures.append(label+' invalid, short or unordered timing series')
        return
    mean = (len(times)-1)*SECOND/(times[-1]-times[0])
    low, where = min((bisect_right(times, t+SECOND)-i-1, rows[i][0])
                     for i, t in enumerate(times) if t+SECOND <= times[-1])
    gap, after = max((b-a, rows[i][0]) for i, (a, b) in enumerate(zip(times, times[1:])))
    print(f'{label} {mean:.3f}/s, lowest second {low} after tick {where}, max {gap/1e6:.3f} ms after {after}')
    if not .9*target <= mean <= 1.1*target or (floor and low < .9*target):
        failures.append(f'{label} outside target {target}/s, mean {mean:.3f}, low {low} after {where}')


def simulation(name, profile, text, args, failures):
    frames = args.frames
    rows = [(tick, stamp) for tick, stamp in profile.steps if 1 <= tick < frames]
    have = {tick for tick, _ in rows}
    missing = sorted(set(range(1, frames))-have)
    print(f'{name} starts {len(rows)}, unique ticks {len(have)}/{frames-1}, '
          f'missing {len(missing)} {missing[:8]}, repeated {len(rows)-len(have)}, '
          f'CRC ticks {len(profile.crcs)}, parse errors {profile.errors}')
    tail = len(profile.crcs)-frames
    leads = re.findall(r'^mo-network: tick \d+ send \d+ ahead (\d+) target \d+', text, re.M)
    if (profile.errors or list(profile.crcs) != list(range(len(profile.crcs))) or
            any(len(t) != 1 for t in profile.crcs.values()) or not leads or
            not 0 <= tail <= (int(leads[-1]) if name == 'Bravo' else 0)):
        failures.append(name+' invalid CRC continuity, tail or timing rows')
    if [i for i, _ in rows] != list(range(1, frames)):
        failures.append(name+' incomplete, repeated or out-of-order simulation steps')
        return
    orders = [(int(i), int(t)) for i, t in re.findall(r'^mo-step (\d+) orders (\d+)$', text, re.M)
              if 1 <= int(i) < frames]
    if len(rows) != len(orders) or any(i != j or not 0 < t <= start
                                     for (i, t), (j, start) in zip(orders, rows)):
        failures.append(name+' missing or invalid order timestamps')
    else:
        pace(name+' orders', orders, args.rate, failures)
    pace(name+' simulation', rows, args.rate, failures)
    for lo, hi in ((45, 235), (300, 500), (600, 1050), (1180, 1330), (1380, frames-1)):
        pace(f'{name} {lo}–{hi}', rows[lo-1:hi], args.rate, failures, floor=False)
    if args.sweep:
        for lo, hi in ((1720, 2320), (2320, 2500)):
            pace(f'{name} sweep {lo}–{hi}', rows[lo-1:hi], args.rate, failures)


def display(profile, args, failures):
    # Keep precisely verify_pair's inclusive coverage window. Reject every lost
    # presentation, even if the remaining distinct timestamps look smooth.
    last = args.frames-5
    rows = [(i, k) for i, k in profile.returns if 1 <= i <= last]
    counts = Counter()
    shown = []
    first = []
    for tick, serial in rows:
        stamps = profile.callbacks.get(serial, ())
        if not serial or serial < 0:
            issue = 'unpaired'
        elif len(stamps) != 1:
            issue = 'duplicate' if stamps else 'missing'
        elif stamps[0] <= 0:
            issue = 'nonpositive'
        else:
            shown.append((tick, stamps[0]))
            continue
        counts[issue] += 1
        if len(first) < 6:
            first.append((tick, serial, issue))
    distinct = len({stamp for _, stamp in shown})
    ticks = {i for i, _ in shown}
    absent = sorted(set(range(1, last+1))-ticks)
    print(f'Alpha Metal ticks 1–{last}, SDL returns {len(rows)}, return ticks {len(set(i for i,_ in rows))}, '
          f'positive callbacks {len(shown)}, unique times {distinct}, displayed ticks {len(ticks)}/{last}, '
          f'unshown ticks {len(absent)} {absent[:8]}, invalid {dict(counts)} {first}')
    breaks = [(i, k, j, n) for (i, k), (j, n) in zip(rows, rows[1:])
              if j < i or (k and n and n != k+1)]
    reversed_times = [i for (_, t), (i, u) in zip(shown, shown[1:]) if u <= t]
    if breaks or reversed_times:
        failures.append(f'Alpha serial/tick breaks {len(breaks)} {breaks[:3]}, '
                        f'non-increasing display times {len(reversed_times)} {reversed_times[:5]}')
    if counts or distinct != len(shown) or absent:
        failures.append(f'Alpha incomplete display, invalid {dict(counts)}, {len(absent)} uncovered ticks')
    try:
        verify_pair.coverage(profile, 1, last, args.rate)
    except AssertionError as exc:
        failures.append(f'Alpha continuity failed: {exc}')
    pace('Alpha displayed FPS', shown, 60, failures)
    if args.sweep:
        for lo, hi in ((1720, 2320), (2320, 2500)):
            pace(f'Alpha sweep display {lo}–{hi-1}', [p for p in shown if lo <= p[0] < hi], 60, failures)


def run(args):
    require(__debug__, 'Run with Python assertions enabled')
    require((args.rate, args.frames, args.map) in ((60, 2860, 2), (20, 2440, 4)) and
            (not args.sweep or args.rate == 60), 'Expected 60 2860 --map 2 or 20 2440 --map 4')
    path = args.report.absolute()
    records = {path: fingerprint(path)}
    report = path.read_text()
    root = Path(report.splitlines()[0])
    require(root.parent == VIBE/'repro' and re.fullmatch(r'run-[a-z0-9_]{8}', root.name) and
            'Traceback' not in report and report.count('Test application activation accepted') == 1,
            'Expected a local visible pair.py report')
    files = {}
    for name in PEERS:
        folder = root/name
        for item in ('env.json', 'input.script', 'run.log', 'w/RA2MD.INI'):
            records[folder/item] = fingerprint(folder/item)
        exe, digest, stage = executable(report, name, args.stage)
        records[exe] = fingerprint(exe)
        env = json.loads((folder/'env.json').read_text(), object_pairs_hook=unique_env)
        port = environment(env, folder, args)
        files[name] = exe, digest, stage, port
    require(files['Alpha'][2:] == files['Bravo'][2:], 'Peers differ in source stage or loopback port')
    failures, profiles, settings = [], [], []
    for name in PEERS:
        exe, digest, stage, _ = files[name]
        folder = root/name
        log = folder/'run.log'
        with exe.open('rb') as stream:
            require(file_digest(stream, 'sha256').hexdigest() == digest, name+' executable changed')
        print(name, stage, 'verified SHA-256', digest)
        sizes = re.findall(rf'^{name} trace bytes saved after play (\d+)$', report, re.M)
        if sizes != [str(records[log][2])]:
            failures.append(name+' missing or changed buffered trace length')
        text = log.read_text(errors='replace')
        try:
            sync_line(text, name)
        except ValueError as exc:
            failures.append(str(exc))
        profile = verify_pair.Profile(log)
        profiles.append(profile)
        simulation(name, profile, text, args, failures)
        if name == 'Alpha':
            display(profile, args, failures)
        try:
            settings.append(metadata(folder, text, exe, args))
        except (ConfigError, ValueError, KeyError) as exc:
            failures.append(str(exc))
    if len(settings) != 2 or settings[0] != settings[1]:
        failures.append('Shared start metadata incomplete or inconsistent')
    mismatches = [i for i in range(args.frames) if profiles[0].crcs.get(i) != profiles[1].crcs.get(i)]
    print('Peer CRC differences', len(mismatches), mismatches[:8])
    if mismatches:
        failures.append('Different simulation checksums')
    replay = StringIO()
    try:
        with redirect_stdout(replay):
            pair.verify(root, args.frames, args.map)
        require(report.count(replay.getvalue()) == 1 and
                all(report.count(f'PASS {name} technology level 3 players 4') == 1 for name in PEERS),
                'Pair action, CRC or level summary differs from report')
        print(replay.getvalue(), end='')
    except (ValueError, RuntimeError) as exc:
        failures.append(str(exc))
    if args.sweep:
        try:
            check_sweep(path)
        except (AssertionError, ValueError, IndexError, KeyError, TypeError) as exc:
            failures.append('Sweep route, camera, fresh draw or timing failed: '+str(exc))
    require(all(fingerprint(p) == snapshot for p, snapshot in records.items()), 'Input changed while reading')
    require(not failures, '\n'.join(failures))
    print('PASS unforced loopback LAN timing, simulation, gameplay and visible host display')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('report', type=Path)
    parser.add_argument('rate', type=int)
    parser.add_argument('frames', type=int)
    parser.add_argument('--map', type=int, default=4, choices=(2, 4))
    parser.add_argument('--mixer', action='store_true')
    parser.add_argument('--sweep', action='store_true')
    parser.add_argument('--stage', help='Require this exact trial folder relative to vibe39')
    parser.add_argument('--check-coverage', action='store_true', help='Full coverage is always required')
    try:
        run(parser.parse_args())
    except (ValueError, OSError, RuntimeError, AssertionError, KeyError, IndexError, TypeError, OverflowError) as exc:
        raise SystemExit('FAIL '+str(exc)) from None
