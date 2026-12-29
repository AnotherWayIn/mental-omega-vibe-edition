# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure confirmed Metal display intervals from a release log, profile or raw trace.

    python -B mo/graphics19/display.py mo/release100/normal.log

The log must include MO_METAL_TIMING and MO_PRESENT_TIMING. The harness clock,
SDL return times and callback arrival order are never used for display FPS.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import re
from statistics import median, quantiles


@dataclass
class Submit:
    serial: int
    ticks: int
    host: int
    line: int
    shown: int | None = None
    callback: int | None = None


@dataclass
class Return:
    frame: int
    kind: str
    line: int
    submit: Submit | None

    @property
    def status(self):
        if self.submit is None:
            return 'unmatched'
        if self.submit.shown is None:
            return 'missing'
        return 'shown' if self.submit.shown > 0 else 'skipped'

    def ref(self):
        s = self.submit
        where = f'{self.frame}/{self.kind} L{self.line}'
        if s is None:
            return where + ' no matching submission'
        return (f'{where} #{s.serial} submit L{s.line} callback '
                f'{("L"+str(s.callback)) if s.callback else "-"} {self.status} '
                f'{s.shown if s.shown is not None else "-"}')


def locate(path):
    if path.is_file() and path.name not in ('run.log', 'timed.log'):
        with path.open(errors='replace') as stream:
            first = stream.readline().strip()
        # Release reports start with the profile directory, often with spaces.
        if first and len(first.encode()) < 1024 and '/' in first:
            candidate = Path(first).expanduser()
            for directory in (candidate, path.parent / candidate):
                if directory.is_dir():
                    path = directory
                    break
    if path.is_dir():
        logs = [path / name for name in ('run.log', 'timed.log') if (path / name).is_file()]
        if len(logs) != 1:
            raise ValueError(f'Expected one run.log or timed.log in {path}')
        path = logs[0]
    return path


RECORD = re.compile(r'^(?:\d+ )?mo-(metal-submit|metal-shown|present|between) (.*)$')
FIELDS = {'metal-submit': 3, 'metal-shown': 2, 'present': 6, 'between': 2}


def parse(lines):
    submissions, callbacks, pending, returns = {}, {}, [], []
    previous = -1
    for number, line in enumerate(lines, 1):
        match = RECORD.match(line.rstrip())
        if not match:
            continue
        kind, payload = match.groups()
        fields = payload.split()
        if len(fields) != FIELDS[kind] or not all(v.isdecimal() for v in fields):
            raise ValueError(f'Malformed {kind} record at L{number}')
        key, *times = map(int, fields)
        if kind == 'metal-submit':
            if key in submissions:
                raise ValueError(f'Duplicate submission #{key} at L{number}')
            submissions[key] = Submit(key, *times, number)
            pending.append(submissions[key])
        elif kind == 'metal-shown':
            if key in callbacks:
                raise ValueError(f'Duplicate callback #{key} at L{number}')
            callbacks[key] = times[0], number
        else:
            # A submit is synchronous inside RenderPresent. A primary logs t3
            # immediately before the final wait and present, after any midpoints.
            # Midpoints only log their return, so bound by the previous return.
            end = times[-1]
            if end < previous or times != sorted(times):
                raise ValueError(f'Nonmonotonic SDL clock at L{number}')
            start = max(previous, times[-2]) if kind == 'present' else previous
            candidates = [s for s in pending if start <= s.ticks <= end]
            # Never shift later pairings by guessing across an ambiguous call.
            returns.append(Return(key, kind, number, candidates[0] if len(candidates) == 1 else None))
            pending.clear()
            previous = end
    if not returns or not submissions:
        raise ValueError('Missing SDL or Metal records. Enable MO_PRESENT_TIMING=1 and MO_METAL_TIMING=1')
    for serial, s in submissions.items():
        if serial in callbacks:
            s.shown, s.callback = callbacks[serial]
    loose = submissions.keys() - {r.submit.serial for r in returns if r.submit}
    orphan = callbacks.keys() - submissions.keys()
    print(f'Whole trace {len(returns)} SDL returns, {len(submissions)} submissions, '
          f'{len(callbacks)} callbacks, {len(loose)} unpaired submissions, {len(orphan)} orphan callbacks')
    for key in sorted(loose)[:5]:
        print(f'  Unpaired submission #{key} L{submissions[key].line}')
    for key in sorted(orphan)[:5]:
        print(f'  Orphan callback #{key} L{callbacks[key][1]}')
    return returns


def sections(path, returns):
    config = path.parent / 'config.json'
    meta = json.loads(config.read_text()) if config.exists() else {}
    case = meta.get('case')
    if case == 'campaign' or (not case and path.name == 'timed.log'):
        return dict(steady=(540, 740), scroll=(740, 980), combat=(1000, 1250),
                    campaign=(540, 1250))
    end = int(meta.get('environment', {}).get('RA2_NATIVE_SOAK_END', 0))
    long_run = (end or max(r.frame for r in returns)) > 680
    return dict(spawn=(530, 540), battle=(530, 1040 if long_run else 670))


def report(name, a, b, returns, details=False):
    # Use the same first-primary to first-primary bounds as the SDL reports.
    # A skipped endpoint is still an attempt. Never replace it with a later
    # primary of the same tick, nor count a midpoint preceding the start.
    first = {}
    for i, r in enumerate(returns):
        if r.kind == 'present':
            first.setdefault(r.frame, i)
    if a not in first or b not in first or first[b] <= first[a]:
        raise ValueError(f'{name} requires primary boundaries at ticks {a} and {b}')
    rows = returns[first[a]:first[b]+1]
    counts = Counter(r.status for r in rows)
    missing = sorted(set(range(a, b+1)) - first.keys())
    shown = [r for r in rows if r.status == 'shown']
    # One distinct host presentation instant counts once. Keep duplicate
    # callbacks and inversions visible rather than counting zero-length gaps.
    unique = {}
    for r in shown:
        unique.setdefault(r.submit.shown, r)
    ordered = sorted(unique)
    gaps = [(y-x, unique[x], unique[y]) for x, y in zip(ordered, ordered[1:])]
    inversions = sum(x.submit.shown > y.submit.shown for x, y in zip(shown, shown[1:]))
    print(f'\n{name} {a}..{b} L{rows[0].line}–L{rows[-1].line}  {len(rows)} SDL returns, '
          f'{counts["unmatched"]} unmatched, {counts["missing"]} missing callbacks, '
          f'{counts["skipped"]} skipped, {counts["shown"]} shown')
    primary = sum(r.kind == 'present' for r in shown)
    print(f'  Shown {primary} primary + {len(shown)-primary} interpolated, {len(unique)} distinct, '
          f'{len(shown)-len(unique)} equal timestamps, {inversions} reversals')
    if missing:
        print('  Missing primary labels', missing)
    if gaps:
        ns = [v for v, _, _ in gaps]
        span = ordered[-1] - ordered[0]
        p95 = quantiles(ns, n=100, method='inclusive')[94] if len(ns) > 1 else ns[0]
        partial = (counts['unmatched'] or counts['missing'] or
                   rows[0].status != 'shown' or rows[-1].status != 'shown')
        print(f'  {"Partial " if partial else ""}{len(ns)} display intervals across {span/1e6:.3f} ms, '
              f'{len(ns)*1e9/span:.3f} FPS, median {median(ns)/1e6:.3f} ms, '
              f'p95 {p95/1e6:.3f} ms, worst {max(ns)/1e6:.3f} ms, '
              f'{sum(t*3 > 100000000 for t in ns)} over 33⅓ ms')
        worst, left, right = max(gaps, key=lambda g: g[0])
        print(f'  Longest gap {worst/1e6:.3f} ms from {left.ref()} to {right.ref()}')
    else:
        print('  Insufficient distinct confirmed presentations to calculate FPS')
    previous = None
    for r in rows:
        stamp = r.submit.shown if r.status == 'shown' else None
        if details or name == 'spawn' or not stamp:
            delta = f'{(stamp-previous)/1e6:9.3f} ms' if stamp and previous else '         —  '
            print(f'  {delta}  {r.ref()}')
        if stamp:
            previous = stamp


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('--details', action='store_true', help='Show every submission and callback line')
    args = parser.parse_args()
    try:
        raw = locate(args.path)
        print('Raw trace', raw)
        with raw.open(errors='replace') as source:
            records = parse(source)
        for phase, (start, stop) in sections(raw, records).items():
            report(phase, start, stop, records, args.details)
    except (OSError, ValueError) as error:
        parser.error(str(error))
