# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate timeline alignment against both local game logs, without copying raw text."""
import csv
from fractions import Fraction
import json
from pathlib import Path

from lan_report import counters, render, PLACE, HERE


def adjacent(rows):
    return [(a, b[0]) for a, b in zip([0] + [r[0] for r in rows], rows)]


def align(first, second):
    # Independent reference. Compare all interval pairs using exact tick
    # counts, rather than the browser's forward scan and floating point.
    result = []
    used = set()
    for a0, a1 in adjacent(first):
        candidates = []
        for b0, b1 in adjacent(second):
            length = max(a1 - a0, b1 - b0)
            overlap = min(a1, b1) - max(a0, b0)
            if 2 * overlap >= length and b1 not in used:
                candidates.append((Fraction(overlap, length), -b1))
        tick = -max(candidates)[1] if candidates else None
        if tick is not None:
            used.add(tick)
        result.append(tick)
    return result


def fixture(log):
    root = Path(log.read_text().splitlines()[0])
    recordings = []
    for name in ['Alpha', 'Bravo']:
        with (root/name/'run.log').open('rb') as raw:
            game, = counters(raw)
        recordings.append(game)
    pair = [render([game]).split(PLACE)[1].split('</script>')[0] for game in recordings]
    return [*pair, align(recordings[0][1], recordings[1][1])]


if __name__ == '__main__':
    with (HERE.parent/'lan-attempts.tsv').open() as table:
        rows = [fixture(HERE.parent/item['Report']) for item in csv.DictReader(table, delimiter='\t')]
    assert len(rows) >= 15
    (HERE/'comparison-fixtures.json').write_text(json.dumps(rows, separators=(',', ':')))
    print(len(rows), 'games', sum(len(r[2]) for r in rows), 'host intervals',
          sum(bool(t) for r in rows for t in r[2]), 'matched with peer')
