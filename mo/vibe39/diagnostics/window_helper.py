# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the AppKit test helper before launching a visible workload."""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile


@contextmanager
def window_helper(enabled=True):
    if not enabled:
        yield None
        return
    source = Path(__file__).resolve().with_name('hide.mm')
    with tempfile.TemporaryDirectory(prefix='vibe-window-') as folder:
        executable = Path(folder) / 'window-helper'
        subprocess.run(['/usr/bin/clang++', '-std=c++17', '-fobjc-arc', '-framework', 'AppKit',
                        source, '-o', executable], check=True)
        yield executable
