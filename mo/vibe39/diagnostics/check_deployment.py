# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the first construction yard in the accelerated Lost Alley LAN test.

The harness deploys on tick 30 and locates the completed yard at 90. In this
scenario the first sidebar update appeared at 63. Report actual presentation
intervals for both the complete transition and that narrower window. This
does not replace verify_pair.py's full-match checks.
"""
import argparse
from pathlib import Path

from network_draws import Trace


def check(report):
    raw = report.read_text()
    root = Path(raw.splitlines()[0])
    path = root / 'Alpha/run.log'
    text = path.read_text(errors='replace')
    for event in ('scenario: starting lostalley.yrm', 'mo-lan: frame 0 speed 0 target 60 ticks/s',
                  'harness-order 30 deploy AMCV: 1', 'harness-order 90 where GACNST: 1'):
        if event not in text:
            raise ValueError(f'{report.name} missing {event}')
    if 'PASS LAN, chat, AI, group orders and matching CRCs' not in raw.splitlines():
        raise ValueError(f'{report.name} incomplete match')
    frames = [p for p in Trace(path).present if 29 <= p.tick <= 90]
    if [p.tick for p in frames] != list(range(29,91)) or any(
            not p.shown or p.shown < 0 or p.between or not p.scene or p.scene[0] != p.tick
            for p in frames):
        raise ValueError(f'{report.name} missing, repeated or stale deployment frames')
    gaps = {b.tick:(b.shown-a.shown)/1_000_000 for a,b in zip(frames,frames[1:])}
    if min(gaps.values()) <= 0:
        raise ValueError(f'{report.name} invalid presentation order')
    print(report.name)
    for lo,hi in [(30,90),(60,68)]:
        durations = [gaps[t] for t in range(lo,hi+1)]
        print(f'  ticks {lo}–{hi}, {len(durations)} intervals, '
              f'{min(durations):.3f}–{max(durations):.3f} ms, '
              f'{sum(d >= 25 for d in durations)} intervals of at least 1.5 refreshes')
    return max(gaps[t] for t in range(60,69)) < 25


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    parser.add_argument('--require-smooth', action='store_true',
                        help='Reject any 25 ms or longer interval around the first sidebar update')
    args = parser.parse_args()
    checks = [check(report) for report in args.reports]
    if args.require_smooth and not all(checks):
        raise SystemExit('A first sidebar update missed its refresh')
