# SPDX-License-Identifier: GPL-3.0-or-later
"""Describe timing outliers, including attempts the pass checks rejected.

This is diagnostic output only. Presentation and pacing acceptance still
come from verify_pair.py and large_lan.py. Never bridge a hidden period
when certifying a match. Here the gap across it is deliberately visible.
"""
import argparse
from collections import Counter
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_pair import Profile, pace


def intervals(samples, minimum_ms):
    return [(i, j, (b - a) / 1e6) for (i, a), (j, b) in zip(samples, samples[1:])
            if b - a >= minimum_ms * 1e6]


def timings(name, samples):
    stamps = [t for _, t in samples]
    if len(stamps) < 2 or stamps[-1] - stamps[0] < 10**9:
        print(name, 'too few observations')
        return
    if not all(a < b for a, b in zip(stamps, stamps[1:])):
        print(name, 'non-monotonic observations')
        return
    rate, slow, worst = pace(stamps)
    print(name, f'{len(stamps)} samples, {rate:.3f}/s, low {slow}, longest {worst:.2f} ms')
    gaps = intervals(samples, 80)
    print('  intervals of 80 ms or more', len(gaps),
          ', '.join(f'{i} to {j} ({duration:.1f} ms)' for i, j, duration in gaps[:10]))


def describe(report, origin):
    body = report.read_text(errors='replace')
    directory = Path(body.splitlines()[0])
    marks = [(int(k), float(s)) for k, s in re.findall(r'^frame (\d+) time ([\d.]+)$', body, re.M)]
    print(report.name)
    for who in ('Alpha', 'Bravo'):
        log = directory / who / 'run.log'
        raw = log.read_bytes()
        if f'{who} trace bytes saved after play {len(raw)}' not in body.splitlines():
            raise ValueError(f'{report.name} has no complete buffered {who} log')
        lines = raw.decode(errors='replace')
        profile = Profile(log)
        steps = [(i, t) for i, t in profile.steps if i >= 1]
        timings(who, steps)
        if who != 'Alpha':
            continue
        # Only the host supplies progress samples. Several clients may
        # stall at distinct ticks while sharing a single machine.
        starts = dict(steps)
        offsets = [elapsed - starts[tick] / 1e9 for tick, elapsed in marks if tick in starts]
        if offsets and hasattr(report.stat(), 'st_birthtime'):
            offset = median(offsets) + report.stat().st_birthtime - origin
            outliers = [round(offset + starts[tick] / 1e9, 2)
                        for tick, _, _ in intervals(steps, 150)]
            print('  estimated starts of gaps over 150 ms in seconds from first report', outliers)
        if not profile.submits and not profile.callbacks:
            print('  no Metal measurements')
            continue
        print('  window state', re.findall(r'^mo-network: display (\S+) frame (\d+)$', lines, re.M))
        shown = []
        issues = Counter()
        for tick, key in profile.returns:
            if not 1 <= tick < steps[-1][0] - 3:
                continue
            if not key or len(profile.callbacks.get(key, ())) != 1:
                issues['unmatched'] += 1
            elif profile.callbacks[key][0] <= 0:
                issues['not shown'] += 1
            else:
                shown.append((tick, profile.callbacks[key][0]))
        print('  presentation issues', dict(issues))
        timings('  displayed Metal frames', shown)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    files = parser.parse_args().reports
    origin = min(getattr(p.stat(), 'st_birthtime', 0.) for p in files)
    for path in files:
        describe(path, origin)
