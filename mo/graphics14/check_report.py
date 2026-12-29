# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the optional SDL timing parser without opening a window or publishing fake measurements."""
import argparse
import contextlib
import io
from pathlib import Path
import tempfile

from report import replay


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path, help='Any verified live game run')
    args = p.parse_args()
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
        path = Path(temp)
        original = (args.run / 'timed.log').read_text()
        # This synthetic fixture has 1 ms layout, 2 ms HD, 3 ms draw, 4 ms present.
        rows = [line for line in original.splitlines() if ' mo-present ' not in line]
        for frame in range(540, 1251):
            ns = 16_000_000 * frame + (40_000_000 if frame >= 800 else 0)
            stamps = ' '.join(str(ns + offset*1_000_000) for offset in (0,1,3,6,10))
            rows.append(f'{ns} mo-present {frame} {stamps}')
        (path / 'timed.log').write_text('\n'.join(rows)+'\n')
        (path / 'config.json').write_bytes((args.run / 'config.json').read_bytes())
        with contextlib.redirect_stdout(io.StringIO()):
            result = replay(path)
        if result['present_stalls'] != [(799, 56.0)] or result['presented_frames'] != 711:
            raise ValueError(result['present_stalls'])
        if [s['median'] for s in result['stages'].values()] != [1,2,3,4,10]:
            raise ValueError(result['stages'])
        s = result['present']['overall']
        if s['n'] != 710 or s['median'] != 16 or s['worst'] != 56:
            raise ValueError(s)
        print('PASS timing parser fixture validates stages, intervals and stalls')
