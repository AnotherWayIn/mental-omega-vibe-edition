# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify an existing accelerated SROAD battle report without launching the game.

    python3 -B mo/vibe35/verify_display.py mo/vibe35/baseline.log

Use the output of the through-defeat comparison, not the display summary.
The first line locates the run directory with its config.json and run.log.
"""

import argparse
from bisect import bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'graphics19'))
import display


END = 1046
TARGET_MS = 1000 / 60
MIN_NS, MAX_NS = 13_000_000, 20_000_000


def ranges(values):
    """Compact long runs of missing or undelivered ticks without omitting any."""
    result = []
    for value in sorted(set(values)):
        if result and value == result[-1][1] + 1:
            result[-1][1] = value
        else:
            result.append([value, value])
    return ', '.join(str(a) if a == b else f'{a}–{b}' for a, b in result)


def worst_second(times):
    # For (start, start+1s] the count can fall only when a presentation
    # leaves on the left. Test all such boundaries, including exact ties.
    return min((bisect_right(times,t+1_000_000_000)-i-1
                for i,t in enumerate(times) if t+1_000_000_000<=times[-1]), default=None)


def verify_segment(name, start, stop, records, submissions, orphans, tolerance):
    # Take a contiguous slice. Filtering or sorting by tick could hide a repeat,
    # a rewind or an unlabelled draw. Include *all* final-tick presentations.
    first = next((i for i, r in enumerate(records) if r.frame >= start), len(records))
    last = len(records)
    if stop != END:
        last = next((i for i in range(first, last) if records[i].frame > stop), last)
    rows = records[first:last]
    expected = list(range(start, stop + 1))
    primary = [r.frame for r in rows if r.kind == 'present']
    count = Counter(primary)
    problems = []

    def flag(label, ticks):
        detail = ranges(ticks)
        if detail:
            problems.append(f'{label} {detail}')

    flag('missing primary ticks', set(expected) - count.keys())
    flag('duplicate primary ticks', (k for k, n in count.items() if n > 1))
    flag('unexpected primary ticks', count.keys() - set(expected))
    flag('non-increasing tick order at', (y for x, y in zip(primary, primary[1:]) if y <= x))
    flag('interpolated ticks', (r.frame for r in rows if r.kind != 'present'))
    for status in ('unmatched', 'missing', 'skipped'):
        flag(f'undelivered ticks ({status})', (r.frame for r in rows if r.status == status))

    # Exclude menu initialization before the preceding return, but catch extra
    # submissions right before the first tick or trailing the final primary.
    before = records[first - 1].line if first else 0
    after = rows[-1].line if rows and stop != END else sys.maxsize
    serials = [r.submit.serial for r in rows if r.submit]
    matched = set(serials)
    flag('unpaired Metal submissions', (s for s, line in submissions.items()
                                        if before < line <= after and s not in matched))
    flag('orphan Metal callbacks', (s for s in orphans if not serials or serials[0] <= s <= serials[-1]))
    flag('nonconsecutive serials after', (s for s, t in zip(serials, serials[1:]) if t != s + 1))

    # Keep the engine order. A zero timestamp, duplicate, reversal or missing
    # callback is a failure, never a reason to join adjacent good intervals.
    shown = sum(r.status == 'shown' for r in rows)
    gaps = [(a.frame, b.submit.shown - a.submit.shown) for a, b in zip(rows, rows[1:])
            if a.status == b.status == 'shown']
    slow = [tick for tick, delta in gaps if delta > MAX_NS]
    fast = [tick for tick, delta in gaps if delta < MIN_NS]
    if not tolerance:
        flag('over 20 ms after ticks', slow)
    elif slow:
        print('  Missed refreshes after ticks '+ranges(slow))
    flag('under 13 ms or reversed after ticks', fast)
    stats = 'incomplete or invalid timing'
    if primary == expected and shown == len(rows) == len(expected) and all(d > 0 for _, d in gaps):
        ms = [d / 1e6 for _, d in gaps]
        mean = sum(ms) / len(ms)
        stats = (f'{len(ms)} intervals, {1000 / mean:.3f} FPS, '
                 f'{min(ms):.3f}–{max(ms):.3f} ms, {len(slow)} slow, {len(fast)} short')
        floor=worst_second([r.submit.shown for r in rows])
        if floor is not None:
            stats += f', lowest full second {floor} frames'
        if tolerance and (not 54 <= 1000/mean <= 66 or floor is not None and floor<54):
            problems.append('Outside the 10% frame-rate tolerance')
        if not tolerance and abs(mean - TARGET_MS) > 0.1:
            problems.append(f'mean {mean:.3f} ms outside 60 Hz tolerance')
    else:
        problems.append('Incomplete or non-increasing display sequence')
    print(f'{"FAIL" if problems else "PASS"} {name} {start}–{stop}, '
          f'{shown} shown, {len(primary)} primary, {len(expected)} expected, {stats}')
    for issue in problems:
        print(f'  {issue}')
    return not problems


def check(report, app=None, tolerance=False):
    raw = display.locate(report)
    if raw == report or raw.name != 'run.log':
        raise ValueError('Expected an extended battle report pointing to a run directory')
    summary = report.read_text(errors='replace')
    meta = json.loads((raw.parent / 'config.json').read_text())
    build, digest = str(meta['build']), meta['sha256']
    if build not in ('34', '35', '36') or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Expected a build 34, 35 or 36 report with an executable hash')
    if f'Build {build} {digest} executable ' not in summary:
        raise ValueError('Report and recorded executable do not match')
    if app and hashlib.sha256((app / 'Contents/MacOS/MentalOmega').read_bytes()).hexdigest() != digest:
        raise ValueError('The selected application is different from the one tested')
    print(f'Build {build} {digest}')
    expected = {'RA2_NATIVE_SOAK_SPEED': '0', 'MO_WINDOW_PACE': '60', 'MO_MISSION_ID': 'SROAD',
                'MO_GRAPHICS': 'modern', 'MO_METAL_TIMING': '1', 'MO_PRESENT_TIMING': '1'}
    if meta.get('case') != 'battle' or any(meta['environment'].get(k) != v for k, v in expected.items()):
        raise ValueError('Expected a modern, windowed, speed-zero SROAD battle paced at 60 Hz')
    text = raw.read_text(errors='replace')
    lines = text.splitlines()
    issues = []
    if not re.search(r'^PASS speed 0 through defeat\b', summary, re.M):
        issues.append('No verified speed-zero simulation comparison')
    if re.findall(r'^soak-end (.*)$', text, re.M) != [f'SROAD.MAP lost at frame {END}']:
        issues.append(f'Expected a single SROAD defeat at tick {END}')
    if list(map(int, re.findall(r'^soak-digest (\d+) \w+', text, re.M))) != list(range(1, END + 1)):
        issues.append('Simulation digests missing, duplicated or out of order')
    if len(re.findall(r'^harness-spawn \S+ h\d+ @', text, re.M)) != 256:
        issues.append('Expected exactly 256 spawned units')
    windows = [s for s in lines if s.startswith('mo-window: ')]
    if not windows or any(not s.startswith('mo-window: windowed ') for s in windows):
        issues.append('Missing or non-windowed display state')
    if not windows or not re.search(r' 1152x720 .* density 2\.00$', windows[-1]):
        issues.append('Expected a 1152 x 720 point window at 2x density')
    if not any(s.startswith('mo-atlas: active ') for s in lines) or 'mo-pace: hardware clock on' not in lines:
        issues.append('Modern art or the 60 Hz swap interval did not activate')
    if build=='36' and 'mo-graphics: full shading, 8 halo samples, 3 shadow samples' not in lines:
        issues.append('Full-quality Metal shading did not activate')
    totals = [s for s in lines if s.startswith('mo-animation: totals ')]
    if totals != ['mo-animation: totals draws 75666 building 10410 variants 88 absent 0 failures 0']:
        issues.append('Incomplete animation coverage')
    records = display.parse(lines)
    submissions, callbacks = {}, set()
    for n, line in enumerate(lines, 1):
        event = display.RECORD.match(line)
        if event and event[1] == 'metal-submit':
            serial = int(event[2].split()[0])
            if serial in submissions:
                issues.append(f'Duplicate Metal submission {serial}')
            submissions[serial] = n
        elif event and event[1] == 'metal-shown':
            serial = int(event[2].split()[0])
            if serial in callbacks:
                issues.append(f'Duplicate Metal callback {serial}')
            callbacks.add(serial)
    orphans = callbacks - submissions.keys()
    if orphans:
        issues.append(f'Orphan Metal callbacks {ranges(orphans)}')
    for issue in issues:
        print(f'FAIL {issue}')
    print('10% tolerance, minimum 54 FPS per rolling second' if tolerance else 'Strict 60 Hz check')
    results = [verify_segment(name, start, end, records, submissions, orphans, tolerance)
               for name, start, end in [('spawn', 530, 540), ('battle', 530, END), ('full run', 1, END)]]
    return not issues and all(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path, nargs='?')
    parser.add_argument('--log', type=Path, help='Same as the positional extended battle report')
    parser.add_argument('--app', type=Path, help='Optionally verify the app executable against the report')
    parser.add_argument('--tolerance',action='store_true',help='Allow 10 percent variation, report long frames')
    args = parser.parse_args()
    if bool(args.report) == bool(args.log):
        parser.error('Supply one report as a positional argument or with --log')
    try:
        return 0 if check(args.report or args.log, args.app, args.tolerance) else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    sys.exit(main())
