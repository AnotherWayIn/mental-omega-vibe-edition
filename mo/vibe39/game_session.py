# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the Mac test launchers to a single match. The installed app never imports this."""
from contextlib import contextmanager
import fcntl
from pathlib import Path
import signal


LOCK = Path(__file__).resolve().with_name('.test-match.lock')


def _cancel(signum, _frame):
    # Let the driver's finally blocks close its own client processes.
    raise SystemExit(128 + signum)


@contextmanager
def one_match(path=LOCK):
    # Don't queue a window for later. An interrupted test or a crash
    # releases the advisory lock when its file descriptor closes.
    with path.open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another Vibe Edition test is running. No game started.') from None
        previous = signal.signal(signal.SIGTERM, _cancel)
        try:
            yield
        finally:
            signal.signal(signal.SIGTERM, previous)
