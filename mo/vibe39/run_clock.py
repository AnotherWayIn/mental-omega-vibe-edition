# SPDX-License-Identifier: GPL-3.0-or-later
"""Record elapsed times for local tests, with no polling during gameplay.

On macOS a monotonic clock can pause across system sleep. A wall clock
correction also invalidates a claim of uninterrupted performance. Retain
the gameplay evidence in either case. Older runs have no clock file.
"""
import json
import time

FILE = 'elapsed.json'
LIMIT_NS = 1_000_000_000
INTERRUPTED = 'interrupted timing across test run'


def start():
    return time.monotonic_ns(), time.time_ns()


def finish(folder, initial):
    end = start()
    active, wall = (b-a for a,b in zip(initial, end))
    with (folder/FILE).open('x') as file:
        json.dump({'monotonic_ns':active, 'wall_ns':wall}, file)


def read(folder):
    filename = folder/FILE
    if not filename.exists():
        return None
    measurements = json.loads(filename.read_text())
    if (not isinstance(measurements,dict) or set(measurements) != {'monotonic_ns','wall_ns'}
            or any(type(v) is not int for v in measurements.values())
            or measurements['monotonic_ns'] <= 0):
        raise ValueError('Invalid elapsed clock values')
    return measurements['monotonic_ns'], measurements['wall_ns']


def uninterrupted(folder):
    values = read(folder)
    if values is None:
        print('No second clock recorded for this earlier run.')
        return True
    active,wall = values
    print(f'Elapsed time including setup · monotonic {active/1e9:.3f} s · wall {wall/1e9:.3f} s')
    if wall <= 0 or abs(wall-active) >= LIMIT_NS:
        print('The two clocks disagree. Keep the gameplay results and repeat the timing test while the Mac stays awake.')
        return False
    return True
