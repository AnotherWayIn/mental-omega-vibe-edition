# SPDX-License-Identifier: GPL-3.0-or-later
"""Check how each benchmark handles clock interruptions. No game launches.

Use recorded gameplay and presentation logs unchanged. Only the independent
elapsed time readings are synthetic, including one with a 60-second gap.
"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from large_lan import HERE, check
import run_clock
import verify_display
import waves


def folder(name):
    return Path((HERE/name).read_text().splitlines()[0])


def exercise():
    app = HERE/'patch/previous39/public/Mental Omega Vibe Edition.app'
    cases = [
        ('256 units', lambda: verify_display.verify(folder('public-visible.log')/'run.log', True)),
        ('six waves', lambda: waves.inspect(folder('waves-public.log'), app, None)),
        ('eight players', lambda: check(folder('low391buffer.log'), 10000, 60, False, True, 2)),
    ]
    for name, replay in cases:
        with redirect_stdout(StringIO()), patch.object(run_clock,'read',return_value=(200_000_000_000,200_007_000_000)):
            result = replay()
            assert result is not False, name
        with redirect_stdout(StringIO()), patch.object(run_clock,'read',return_value=(200_000_000_000,260_000_000_000)):
            try:
                replay()
            except (ValueError,SystemExit) as error:
                assert str(error) in (run_clock.INTERRUPTED,'FAIL '+run_clock.INTERRUPTED), error
            else:
                raise AssertionError(f'Interrupted timing accepted in {name}')
        print('PASS',name,'· replay with 7 ms clock difference accepted, 60 s interruption rejected')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions enabled')
    exercise()
