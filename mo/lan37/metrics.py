# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure pair.py traces, including live or incomplete runs.

  python -B mo/lan37/metrics.py mo/lan37/base.log
  python -B mo/lan37/metrics.py mo/lan37/base.log 45:235 300: 600:1050

Range A:B uses step A through B to time B-A simulation intervals. Rendering
samples tagged A <= frame < B belong to that interval. All returns are counted,
including extra redraws within a tick, skipped drawables and missing callbacks.
Positive Metal timestamps are reported as distinct presentations per second.
With vsync disabled the Metal rate can exceed the physical display refresh.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path
import re


DEFAULT = [(45, 235), (300, 500), (600, 1050), (1180, 1330), (1380, None)]
ROW = re.compile(r'^(?:\d+ )?(mo-step|mo-metal-submit|mo-metal-shown|mo-present|mo-between|crc) (.*)$')


class Profile:
    def __init__(self, path):
        self.steps, self.returns, self.submits = [], [], []
        self.crcs, self.callbacks = defaultdict(list), defaultdict(list)
        self.draws = Counter()
        self.errors = 0
        self.path = path
        pending = []
        previous = -1
        if not path.is_file():
            return
        with path.open(errors='replace') as stream:
            for line in stream:
                m = ROW.match(line)
                if not m:
                    continue
                kind, payload = m.groups()
                fields = payload.split()
                try:
                    n = int(fields[0])
                    if kind == 'crc':
                        if len(fields) != 2 or not re.fullmatch('[a-fA-F0-9]{8}', fields[1]):
                            raise ValueError
                        self.crcs[n].append(fields[1].lower())
                    elif kind == 'mo-step':
                        _, phase, stamp = fields
                        if phase == 'start':
                            self.steps.append((n, int(stamp)))
                        elif phase == 'drawn':
                            self.draws[n] += 1
                    elif kind == 'mo-metal-submit':
                        _, stamp, _ = map(int, fields)
                        self.submits.append(n)
                        pending.append((n, stamp))
                    elif kind == 'mo-metal-shown':
                        _, shown = map(int, fields)
                        self.callbacks[n].append(shown)
                    else:
                        times = list(map(int, fields[1:]))
                        if len(times) != (5 if kind == 'mo-present' else 1):
                            raise ValueError
                        # The Metal submit happens synchronously during SDL present.
                        begin = max(previous, times[-2]) if kind == 'mo-present' else previous
                        serials = [k for k, t in pending if begin <= t <= times[-1]]
                        self.returns.append((n, serials[0] if len(serials) == 1 else None))
                        pending.clear()
                        previous = times[-1]
                except (ValueError, IndexError):
                    self.errors += 1

    def describe(self, ranges):
        calls = sum(map(len, self.callbacks.values()))
        unmatched = len(self.submits) - sum(k is not None for _, k in self.returns)
        print(f'\n{self.path.parent.name}: {len(self.steps)} starts, {len(self.crcs)} CRC ticks, '
              f'{sum(map(len, self.crcs.values()))-len(self.crcs)} duplicate CRCs, '
              f'{len(self.returns)} SDL returns, {len(self.submits)} Metal submits '
              f'({unmatched} unpaired), {calls} callbacks ({calls-len(self.callbacks)} duplicate, '
              f'{len(self.callbacks.keys() - set(self.submits))} orphan), {self.errors} malformed')
        if len(self.steps) < 2:
            print('  Waiting for simulation timestamps')
            return
        for lo, hi in ranges or [(self.steps[0][0], None)] + DEFAULT:
            end = self.steps[-1][0] if hi is None else hi
            steps = [(n, t) for n, t in self.steps if lo <= n <= end]
            if len(steps) < 2:
                if ranges:
                    print(f'  {lo}:{hi or ""} insufficient timestamps')
                continue
            a, start = steps[0]
            b, stop = steps[-1]
            dt = (stop - start) / 1e9
            if dt <= 0 or b <= a:
                print(f'  {a}:{b} invalid boundaries')
                continue
            gaps = [(t1-t0, i) for (i, t0), (_, t1) in zip(steps, steps[1:])]
            gap, tick = max(gaps)
            discontinuities = sum(j != i+1 or v <= t for (i, t), (j, v) in zip(steps, steps[1:]))
            rows = [(i, k) for i, k in self.returns if a <= i < b]
            draws = sum(v for i, v in self.draws.items() if a <= i < b)
            print(f'  {a}:{b} ({dt:.3f}s) {(b-a)/dt:.3f} ticks/s, worst {gap/1e6:.2f} ms '
                  f'after {tick}, breaks {discontinuities}, drawn {draws}, SDL {len(rows)} '
                  f'({len(rows)/dt:.2f}/s)')
            if not self.submits and not self.callbacks:
                print('    no Metal data')
                continue
            shown = []
            skipped = missing = ambiguous = 0
            for i, k in rows:
                if k is None or len(self.callbacks.get(k, ())) > 1:
                    ambiguous += 1
                elif not self.callbacks.get(k):
                    missing += 1
                elif self.callbacks[k][0] <= 0:
                    skipped += 1
                else:
                    shown.append((self.callbacks[k][0], i))
            unique = {instant for instant, _ in shown}
            reversed_count = sum(v < t for (t, _), (v, _) in zip(shown, shown[1:]))
            print(f'    Metal {len(shown)} shown, {skipped} skipped, {missing} missing, '
                  f'{ambiguous} unmatched, {len(shown)-len(unique)} duplicate timestamps, '
                  f'{reversed_count} reversed, {len(unique)/dt:.2f} shown/s over segment')
            if len(unique) >= 2:
                ordered = sorted(shown)
                span = (ordered[-1][0] - ordered[0][0]) / 1e9
                longest, where = max((y-x, i) for (x, i), (y, _) in zip(ordered, ordered[1:]))
                times = sorted(unique)
                floor = min((bisect_right(times, t+10**9)-i-1 for i, t in enumerate(times)
                             if t+10**9 <= times[-1]), default=None)
                print(f'    {(len(unique)-1)/span:.3f} Metal FPS first to last shown, '
                      f'worst {longest/1e6:.2f} ms after {where}, lowest complete shown second {floor}')


def interval(arg):
    match = re.fullmatch(r'(\d+)(?::|\.\.|-)(\d*)', arg)
    if not match or match[2] and int(match[2]) <= int(match[1]):
        raise argparse.ArgumentTypeError('use START:END or START:')
    return int(match[1]), int(match[2]) if match[2] else None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('report', type=Path)
    p.add_argument('ranges', type=interval, nargs='*')
    args = p.parse_args()
    folder = args.report
    if folder.is_file():
        with folder.open(errors='replace') as stream:
            first = stream.readline().strip()
        if not first or len(first) > 1024 or '\x00' in first:
            print('No run directory in report yet')
            return
        path = Path(first).expanduser()
        folder = path if path.is_dir() else folder.parent / path
    if not folder.is_dir():
        print('Run directory unavailable')
        return
    profiles = [Profile(folder / name / 'run.log') for name in ('Alpha', 'Bravo')]
    left, right = (profile.crcs for profile in profiles)
    common = left.keys() & right.keys()
    unequal = sorted(i for i in common if left[i] != right[i])
    span = f'{min(common)}..{max(common)}' if common else 'none'
    holes = max(common)-min(common)+1-len(common) if common else 0
    print(f'CRCs {len(common)} shared ({span}), {holes} gaps, {len(left)-len(common)} Alpha only, '
          f'{len(right)-len(common)} Bravo only, {len(unequal)} differences, first {unequal[:1] or "none"}')
    for profile in profiles:
        profile.describe(args.ranges)


if __name__ == '__main__':
    main()
