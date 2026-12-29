# SPDX-License-Identifier: GPL-3.0-or-later
"""Create a local, standalone view of only the LAN counters in a game log.

The result is a local diagnostic. It is separate from the app and public ZIP.
"""
import argparse
from pathlib import Path
import re
import statistics

HERE = Path(__file__).resolve().parent
PAGE = HERE / 'lan_viewer.html'
OUTPUT = HERE.parent / 'LAN Match Report.html'
PLACE = '<script type="text/plain" id="snapshot">'
START = re.compile(rb'mo-lan: frame 0 speed ([0-9]{1,2}) target ([0-9]{1,2}) ticks/s')
SAMPLE = re.compile(
    rb'mo-lan: frame ([0-9]{1,10}) target ([0-9]{1,2}) actual ([0-9]{1,8}\.[0-9]{2}) ticks/s, '
    rb'max work ([0-9]{1,10}\.[0-9]{2}) ms, max queue ([0-9]{1,10}\.[0-9]{2}) ms, '
    rb'late ([0-9]{1,10}), extra draws ([0-9]{1,10})')
MISMATCH = re.compile(rb'mo-sync: state mismatch reported at ([0-9]{1,10}),')


def counters(stream):
    """Construct a new record from numeric fields only. Do not copy arbitrary log text."""
    records = []
    match = None
    for data in stream:
        if len(data) > 215:
            continue
        line = data.rstrip(b'\r\n')
        start = START.fullmatch(line)
        if start:
            match = [tuple(map(int, start.groups())), [], None]
            records.append(match)
            continue
        if match is None:
            continue
        row = SAMPLE.fullmatch(line)
        if row:
            tick, target, speed, work, queue, late, draws = row.groups()
            if not 1 <= int(target) <= 60 or int(tick) <= (match[1][-1][0] if match[1] else 0):
                continue
            match[1].append((int(tick), int(target), float(speed), float(work), float(queue),
                             int(late), int(draws)))
        elif error := MISMATCH.match(line):
            match[2] = int(error[1])
    return [game for game in records if game[1]]


def render(records):
    template = PAGE.read_text(encoding='utf8')
    if template.count(PLACE + '</script>') != 1:
        raise ValueError('Missing snapshot slot')
    lines = []
    for start, rows, error in records:
        lines.append('mo-lan: frame 0 speed %d target %d ticks/s' % start)
        for row in rows:
            lines.append(('mo-lan: frame %d target %d actual %.2f ticks/s, max work %.2f ms, '
                          'max queue %.2f ms, late %d, extra draws %d') % row)
        if error is not None:
            lines.append('mo-sync: state mismatch reported at %d,' % error)
    text = '\n'.join(lines)
    if counters(text.encode('ascii').splitlines()) != records:
        raise ValueError('Timing round trip failed')
    return template.replace(PLACE, PLACE + text)


def read_latest(public=False):
    folder = Path.home()/'Library/Logs'/('Mental Omega Native Public' if public else 'Mental Omega Native')
    for name in ('ra2-native.log', 'ra2-native.previous.log'):
        source = folder/name
        if source.is_file() and not source.is_symlink():
            with source.open('rb') as stream:
                games = counters(stream)
            if games:
                return games
    return []


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    where = parser.add_mutually_exclusive_group()
    where.add_argument('--public', action='store_true', help='Read the local public app profile')
    where.add_argument('--log', type=Path, help='Read a specific local diagnostic file')
    parser.add_argument('--check', action='store_true', help='Verify the existing report without writing')
    args = parser.parse_args()
    if args.log:
        with args.log.open('rb') as stream:
            games = counters(stream)
    else:
        games = read_latest(args.public)
    if not games:
        raise SystemExit('No complete match intervals found. No file was changed.')
    page = render(games)
    if args.check:
        if OUTPUT.read_text(encoding='utf8') != page:
            raise SystemExit('The local report differs from this game log or the template.')
    else:
        OUTPUT.write_text(page, encoding='utf8')
    latest = games[-1][1]
    print('LAN games', len(games), 'latest intervals', len(latest), 'ending tick', latest[-1][0])
    print('Mean rate %.3f, slowest %.2f, %d below 90%%, max queue %.2f ms, max work %.2f ms' %
          (statistics.mean(s[2] for s in latest), min(s[2] for s in latest),
           sum(s[2] < s[1]*.9 - .00001 for s in latest), max(s[4] for s in latest),
           max(s[3] for s in latest)))
    print('PASS reconstructed local snapshot using numeric counters only')
