# SPDX-License-Identifier: GPL-3.0-or-later
"""Sample system timing during one isolated LAN test, independently of the two games.

No per-process or screen data is collected. A delayed wake-up indicates a delay
in this observer. Its timing alone cannot identify why either game slowed down.
"""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time


def memory_pressure():
    value = ctypes.c_int()
    size = ctypes.c_size_t(ctypes.sizeof(value))
    sysctl = getattr(ctypes.CDLL(None), 'sysctlbyname', None)
    if sysctl and sysctl(b'kern.memorystatus_vm_pressure_level', ctypes.byref(value),
                         ctypes.byref(size), None, 0) == 0:
        return value.value
    return -1


def observe(command, report):
    step = .040
    start = time.monotonic()
    # On macOS the monotonic timer can stop while the computer sleeps.
    # Store elapsed wall time too, with no local date or time zone.
    wall = time.time()
    last = start
    samples = []
    with report.open('x', encoding='utf8') as log, subprocess.Popen(command) as proc:
        print('Elapsed_s\tPressure\tLoad1\tSamples\tMedian_late_ms\tMax_late_ms\tOver_10ms\tWall_elapsed_s', file=log)
        try:
            while True:
                before = time.monotonic()
                time.sleep(step)
                now = time.monotonic()
                samples.append(max(0, (now - before - step) * 1000))
                done = proc.poll() is not None
                if now - last >= 10 or done:
                    samples.sort()
                    print(f'{now-start:.2f}', memory_pressure(), f'{os.getloadavg()[0]:.2f}',
                          len(samples), f'{samples[len(samples)//2]:.3f}', f'{samples[-1]:.3f}',
                          sum(t > 10 for t in samples), f'{time.time()-wall:.2f}',
                          sep='\t', file=log, flush=True)
                    last = now
                    samples.clear()
                if done:
                    return proc.returncode
        except BaseException:
            if proc.poll() is None:
                proc.terminate()
            raise


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('report', type=Path)
    cli.add_argument('--level', type=int, choices=range(2, 11), required=True)
    cli.add_argument('--visible', action='store_true')
    orders = cli.add_mutually_exclusive_group()
    orders.add_argument('--defend', action='store_true')
    orders.add_argument('--handoff', action='store_true')
    args = cli.parse_args()
    game = Path(__file__).resolve().parents[1] / 'Check Windowed FPS.command'
    cmd = [game, '--lan' if args.visible else '--lan-sim', '--level', str(args.level)]
    if args.defend:
        cmd.append('--defend')
    if args.handoff:
        cmd.append('--handoff')
    sys.exit(observe(cmd, args.report))
