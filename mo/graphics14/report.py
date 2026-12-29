# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a native replay and compare harness game-frame intervals with another build."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import fmean, median, quantiles

SECTIONS = dict(steady=(540, 740), scroll=(740, 980), combat=(1000, 1250), overall=(540, 1250))
VIEW = re.compile(r'^(\d+) harness-view (-?\d+),(-?\d+) locked 0 zoom 1\.000 frame (\d+)$', re.M)
PRESENT = re.compile(r'^\d+ mo-present (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$', re.M)
WINDOW = re.compile(r'^\d+ mo-window: (\w+) [-\d]+,[-\d]+ (\d+x\d+) usable .* density ([\d.]+)$', re.M)


def check(condition, what):
    if not condition:
        raise ValueError(what)


def stats(ns):
    ms = [v / 1e6 for v in ns]
    q = quantiles(ms, n=100, method='inclusive')
    return dict(n=len(ms), mean=fmean(ms), median=median(ms), p95=q[94], p99=q[98],
                worst=max(ms), over33=sum(v > 100/3 for v in ms), over50=sum(v > 50 for v in ms),
                over100=sum(v > 100 for v in ms))


def interval(series):
    check(len(series) > 2 and all(b > a for a, b in zip(series, series[1:])),
          'Not enough monotonically timed samples')
    result = stats([b-a for a,b in zip(series, series[1:])])
    result['fps'] = 1000 / result['mean']
    return result


def print_stats(title, groups):
    print(f'{title:14s}  count     fps  mean ms  median   p95   p99  worst  >33⅓  >50  >100')
    for name, s in groups.items():
        rate = f"{s['fps']:7.2f}" if 'fps' in s else '       '
        print(f"{name:14s} {s['n']:6} {rate} {s['mean']:8.2f} {s['median']:7.2f} {s['p95']:5.2f} "
              f"{s['p99']:5.2f} {s['worst']:6.2f} {s['over33']:5} {s['over50']:4} {s['over100']:5}")


def replay(path):
    metadata = json.loads((path / 'config.json').read_text())
    env = metadata['environment']
    text = (path / 'timed.log').read_text(errors='replace')
    check('host: quitting' in text, 'Game did not quit normally')
    check(not re.search(r'(unrecovered|signal \d+|host: window dump|crash:|unknown key|cannot read line)', text),
          'Abnormal quit, frame dump or script error')
    check('scenario: starting SROAD.MAP' in text, 'Unexpected map')
    check('hd vehicles ' + ('2' if env['MO_GRAPHICS'] == 'modern' else 'off') in text,
          'HD vehicles differ from preset')
    dummy = env.get('SDL_VIDEO_DRIVER') == 'dummy'
    if not dummy:
        check('mo-graphics: Metal pipeline ready on metal' in text,
              'Real Metal pipeline required for performance measurement')
        check('standard upload' not in text and 'falling back to standard presentation' not in text,
              'Metal rendering fell back during benchmark')
        windows = WINDOW.findall(text)
        check(windows and set(windows) == {('windowed', '1152x720', '2.00')}, f'Window/density changed {windows}')
    compact = env.get('MO_DISPLAY_MODE') == 'compact'
    resolution = '1152x720' if compact else '1398x900'
    check(f'mo-display: 1440x900 points, play {resolution}, sidebar 720 rows' in text, 'Unexpected play resolution')
    records = VIEW.findall(text)
    view = {int(f): (int(t),int(x),int(y)) for t,x,y,f in records}
    first, last = SECTIONS['overall']
    check(len(view) == len(records) and all(n in view for n in range(first, last+1)),
          'Missing, locked or repeated game frames')
    changes = {phase: sum(view[i][1:] != view[i+1][1:] for i in range(a,b))
               for phase,(a,b) in SECTIONS.items()}
    check(changes['steady'] == 0 and changes['scroll'] >= 235, f'Expected steady view then scroll, got {changes}')
    center = '492,344' if compact else '615,434'
    check('harness-where HTNK px'+center in text, 'Battle outside center of view')
    enemy = re.findall(r'harness-fire HTNK &\S+ -> GHTNK h\d+ &(\S+)', text)
    check(len(enemy) >= 5, 'Scripted tank attack did not run')
    hp = [int(h) for h in re.findall(r'harness-units GHTNK .* s(\d+) &' + re.escape(enemy[0]) + r'$', text, re.M)]
    check(hp and min(hp) < hp[0], 'No enemy damage')
    digests = re.findall(r'soak-digest (\d+) (\w+)', text)
    check([int(frame) for frame,_ in digests] == list(range(100,1201,100)), 'Missing simulation digests')
    print(f"Build {metadata['build']} {metadata['sha256']} {env['MO_GRAPHICS']}")
    display = 'dummy replay' if dummy else 'Metal 2304x1440'
    print(f"Verified {display}, {changes['scroll']} scroll steps, target health {hp[0]} to {min(hp)}")
    if dummy:
        return None
    frames = {phase: interval([view[i][0] for i in range(a,b+1)]) for phase,(a,b) in SECTIONS.items()}
    stalls = [(i, round((view[i+1][0]-view[i][0])/1e6, 2)) for i in range(first,last)
              if view[i+1][0]-view[i][0] > 50_000_000]
    print_stats('game loop', frames)
    print('>50 ms at frame, ms:', stalls or 'none')
    trace = [view[i][1:] for i in range(first, last+1)]
    identity = dict(digests=digests, camera=trace, script=metadata['script'], orders=env['RA2_NATIVE_ORDERS'])
    stats_out = dict(sha256=metadata['sha256'], build=metadata['build'], preset=env['MO_GRAPHICS'],
                     fingerprint=hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
                     digests=digests, game=frames, stalls=stalls)
    presents = [[int(n) for n in row] for row in PRESENT.findall(text)]
    check(presents or ('mo-present ' not in text and str(metadata['build']) == '13'),
          'Missing or unrecognized mo-present timing format')
    if presents:
        measured = [p for p in presents if first <= p[0] <= last]
        check(len(measured) > 1 and all(p[1:] == sorted(p[1:]) for p in measured), 'Invalid present timing')
        present = {phase: interval([p[-1] for p in measured if a <= p[0] <= b])
                   for phase,(a,b) in SECTIONS.items()}
        parts = {name: stats([p[n+1]-p[n] for p in measured]) for n,name in
                 enumerate(['scene+upload','HD overlay','draw submit','present call'], start=1)}
        parts['host total'] = stats([p[-1]-p[1] for p in measured])
        print_stats('SDL return', present)
        print_stats('CPU sections', parts)
        timed_frames = len({p[0] for p in measured})
        gaps = [(p[0],round((q[-1]-p[-1])/1e6, 2)) for p,q in zip(measured, measured[1:])
                if q[-1]-p[-1] > 50_000_000]
        print(f"SDL submission records {len(measured)} for {timed_frames} of {last+1-first} game frames")
        print('SDL intervals over 50 ms at frame, ms:', gaps or 'none')
        stats_out.update(present=present, stages=parts, present_stalls=gaps, presented_frames=timed_frames)
    (path / 'summary.json').write_text(json.dumps(stats_out,indent=2))
    return stats_out


def compare(new, old):
    check(new and old, 'Dummy runs are excluded from timing comparisons')
    check(new['fingerprint'] == old['fingerprint'], 'Incompatible camera, script, orders or simulation digests')
    print(f"Matched script, simulation and view trace against {old['build']} {old['preset']}")
    for phase, timing in new['game'].items():
        previous = old['game'][phase]
        pairs = '  '.join(f"{key} {100*(timing[key]/previous[key] - 1):+.1f}%"
                           for key in ('fps','median','p95','p99'))
        print(f'{phase:10s} {pairs}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--compare', type=Path, help='Path to an earlier run directory')
    args = parser.parse_args()
    earlier = replay(args.compare) if args.compare else None
    measured = replay(args.run)
    if args.compare:
        compare(measured, earlier)
