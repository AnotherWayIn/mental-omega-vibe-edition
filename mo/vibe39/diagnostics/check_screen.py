# SPDX-License-Identifier: GPL-3.0-or-later
"""Report display readiness and timer delays before a local Mac test."""
import argparse
import ctypes
import plistlib
from statistics import median
import subprocess
import sys
import time


def locked(info):
    root = info[0] if isinstance(info, list) and info else info
    users = root.get("IOConsoleUsers", []) if isinstance(root, dict) else []
    return any(person.get("kCGSSessionOnConsoleKey")
               and person.get("CGSSessionScreenIsLocked") for person in users)


def session_locked():
    try:
        raw = subprocess.check_output(
            ["/usr/sbin/ioreg", "-n", "Root", "-d1", "-a"],
            timeout=5, stderr=subprocess.DEVNULL)
        is_locked = locked(plistlib.loads(raw))
    except (subprocess.SubprocessError, OSError, plistlib.InvalidFileException, ValueError):
        # A missing status is inconclusive. Metal presentation times remain
        # mandatory for any successful display run.
        return None
    return is_locked


def display_asleep():
    if sys.platform != "darwin":
        return None
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        displays = (ctypes.c_uint32 * 32)()
        count = ctypes.c_uint32()
        if cg.CGGetOnlineDisplayList(len(displays), displays, ctypes.byref(count)) or not count.value:
            return None
        return all(cg.CGDisplayIsAsleep(display) for display in displays[:count.value])
    except (AttributeError, OSError):
        return None


def wake_times(count=24):
    values = []
    for _ in range(count):
        before = time.monotonic_ns()
        time.sleep(.001)
        values.append((time.monotonic_ns() - before) / 1e6)
    return values


def timer_warning(values):
    # A warning adds context. Never skip a slow run or change its FPS target.
    return median(values) > 5 or sum(ms > 1000 / 60 for ms in values) >= 3


def check(*, headless=False, report=False):
    if not headless and session_locked():
        print("The Mac is locked. Unlock it before measuring displayed FPS. "
              "No game was started.", file=sys.stderr)
        return 2
    if not headless and display_asleep():
        print("All displays are asleep. Wake a display before measuring FPS. "
              "No game was started.", file=sys.stderr)
        return 2
    values = wake_times()
    slow = timer_warning(values)
    if report or slow:
        print(f"System timing before launch · 1 ms requested · median {median(values):.2f} ms"
              f" · longest {max(values):.2f} ms")
    if slow:
        print("System timers are running late. This can slow gameplay and distort frame timing. "
              "Repeat the measurement when the Mac is less busy.", file=sys.stderr)
    if report:
        print("No game was started. A windowed run needs an unlocked desktop and a visible game window."
              " Only Metal presentation times confirm that frames were shown.")
    return 0


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--headless', action='store_true')
    cli.add_argument('--report', action='store_true')
    args = cli.parse_args()
    sys.exit(check(headless=args.headless, report=args.report))
