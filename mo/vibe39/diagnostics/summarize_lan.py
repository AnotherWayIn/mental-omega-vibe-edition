# SPDX-License-Identifier: GPL-3.0-or-later
"""Account for full, early and slow 39.1 eight-player games in one table.

This is an inventory, not a replacement for check_series.py. Only the latter
certifies that an entire set of nine runs met every duration and speed target.
"""
import argparse
from contextlib import redirect_stdout
import csv
from io import StringIO
from pathlib import Path
import re
import sys

import check_armies
from check_series import YEARS, check_environment, check_samples, clock_gap
import large_lan
import run_clock
from verify_pair import pace


def read(report):
    lines = report.read_text().splitlines()
    folder = Path(lines[0])
    check_environment(folder)
    rows = [(folder/name/'run.log').read_text(errors='replace') for name in large_lan.PLAYERS]
    host, guest = rows
    assert not any('mo-metal-submit ' in row for row in rows), 'Keep display and headless runs separate'
    level, = map(int, re.findall(r'^mo-era: match (\d+) mission 0', host, re.M))
    assert 2 <= level <= 10
    sequences = [re.findall(r'^crc (\d+) ([\da-fA-F]+)$', log, re.M) for log in rows]
    n = len(sequences[0])
    assert 5001 <= n <= 10000, (report.name, n)
    assert sequences[0] == sequences[1][:n]
    for seq in sequences:
        assert all(int(tick) == pos for pos, (tick, _) in enumerate(seq))
    ending = None
    if n < 10000:
        # The original 1945 run was stopped when the score screen was first
        # encountered. All later defeats must show the complete return.
        ending = 'score' if report.name == 'naval391.log' else 'return'
        assert len(sequences[1]) == n
    else:
        limits = [int(v) for v in re.findall(r'^mo-network: tick \d+ send \d+ ahead (\d+) target \d+', guest, re.M)]
        assert limits and len(sequences[1]) - n <= limits[-1]
    buffered = [f'{p} trace bytes saved after play' for p in large_lan.PLAYERS]
    writing = 'buffered' if any(line.startswith(tuple(buffered)) for line in lines) else 'direct'
    if writing == 'buffered':
        for p, prefix in zip(large_lan.PLAYERS, buffered):
            assert f"{prefix} {(folder/p/'run.log').stat().st_size}" in lines

    # Log speed, time continuity and additional GI purchases separately.
    # This table records failures. The series validator still rejects them.
    result = 'met'
    plan = large_lan.opening(folder)
    rejected = set()
    with redirect_stdout(StringIO()):
        try:
            large_lan.check(folder, 10000, 60, False, True, level, score=ending)
        except SystemExit as exc:
            reason = str(exc)
            if not reason.startswith('FAIL '):
                raise
            for detail in reason[5:].split(' / '):
                if detail == run_clock.INTERRUPTED:
                    # Wall-clock continuity is reported in its own column.
                    continue
                if issue:=re.fullmatch(r'(Alpha|Bravo) additional infantry production incomplete',detail):
                    assert plan!='original'
                    rejected.add(issue[1])
                    continue
                if not re.fullmatch(r'(Alpha|Bravo) (unexpected negotiated tick target|ticks/s '
                                    r'(overall|late|contact) below pacing requirement)', detail):
                    raise
                result = 'missed'
        check_armies.check(report, level, n)
    rosters = [i for i, _ in large_lan.snapshots(host) if i < n]
    check_samples(rosters, n)
    rates = [pace([int(t) for i, t in re.findall(r'^mo-step (\d+) start (\d+)$', log, re.M)
                   if 1 <= int(i) < n]) for log in rows]
    targets = [re.findall(r'^mo-lan: frame \d+ speed \d+ target (\d+) ticks/s', log, re.M) for log in rows]
    assert targets[0] and targets[0] == targets[1]
    gap = clock_gap(report,folder)
    counts = []
    if plan!='original':
        for name,log in zip(large_lan.PLAYERS,rows):
            deliveries = [int(t) for t in re.findall(r'^mo-eva f(\d+) produced E1 ',log,re.M) if int(t)>2050]
            counts.append(str(len(deliveries)))
            if name not in rejected:
                assert len(deliveries)==24
    purchases = ('failed' if rejected else 'met') if counts else 'not-requested'
    return [YEARS[level-2], level, report.name, writing, ending or 'full', result, n, len(rosters),
            *(f'{mean:.3f}' for mean, _, _ in rates), min(low for _, low, _ in rates),
            f'{max(duration for _, _, duration in rates):.2f}', '/'.join(targets[0]),
            'unmeasured' if gap is None else f'{gap:.2f}', plan,purchases,'/'.join(counts) or '-']


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reports', nargs='+', type=Path)
    args = parser.parse_args()
    seen = set()
    results = []
    for report in args.reports:
        root = Path(report.read_text().splitlines()[0]).resolve(strict=True)
        if root in seen:
            parser.error(f'Duplicate run {report.name}')
        seen.add(root)
        results.append(read(report))
    table = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    table.writerow('Era Cap Report Trace Finish SpeedTarget MatchedTicks MatchedRosters HostRate '
                   'GuestRate LowestSecond LongestMS TargetChanges ClockGapSeconds Opening '
                   'ExtraOrders ExtraGIsHostGuest'.split())
    table.writerows(results)
