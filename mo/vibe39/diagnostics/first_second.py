# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the first real second of play and the one following native Unhide.

The continuous-frame tests start at the first positive presentation. Here we
also count the time spent waiting for that picture. Read completed runs only.
"""
from bisect import bisect_left
from contextlib import redirect_stdout
from io import StringIO
import re
import sys

sys.dont_write_bytecode = True
import automatic_lan as lan
from fresh_pair import SECOND, fingerprint, one, require


def count(times, start):
    """Unique, increasing display times within a half-open one-second window."""
    return bisect_left(times, start + SECOND) - bisect_left(times, start)


def first_second(title, start, times, offsets, anchor):
    require(times and all(b > a > 0 for a, b in zip(times, times[1:])),
            title+' missing or repeated presentation')
    require(min(offsets) <= anchor <= max(offsets), 'missing clock anchor')
    require(times[0] >= start + max(offsets) and times[-1] >= start + max(offsets) + SECOND,
            title+' incomplete measurement')
    # The simultaneous SDL and Metal samples have a small measurement
    # uncertainty. Require the count to hold across the entire observed range.
    end = start + anchor
    n = count(times, end)
    low, high = (count(times, start + value) for value in (min(offsets), max(offsets)))
    require(low == high == n, title+' ambiguous first second')
    print(f'{title}  {n} displayed, first picture {(times[0]-end)/1e6:.3f} ms')
    require(n >= 54, title+' below the 54-frame floor')
    return n


def check(case):
    # Require the independent build, gameplay, clock and continuity checks.
    # AppKit permits a small number of explicit zero replies only at Hide.
    with redirect_stdout(StringIO()):
        root = lan.audit(case, edges=(case == 'hide'))
    path = root/'Alpha/run.log'
    record = fingerprint(path)
    profile = lan.verify_pair.Profile(path)
    text = path.read_text(errors='replace')
    origin = {int(i): (int(t), int(host)) for i,t,host in
              re.findall(r'^mo-metal-submit (\d+) (\d+) (\d+)$', text, re.M)}
    require(list(origin) == profile.submits == list(range(1,len(origin)+1)), 'submit order')
    require(not profile.errors and set(profile.callbacks) <= origin.keys() and
            all(len(r) == 1 and r[0] >= 0 for r in profile.callbacks.values()), 'callback integrity')
    rows = [(n,k) for n,k in profile.returns if n > 0]
    require(rows and all(k for _,k in rows) and
            [k for _,k in rows] == list(range(rows[0][1],len(origin)+1)), 'incomplete gameplay returns')
    pending = [k for _,k in rows if k not in profile.callbacks]
    require(len(pending) <= 3 and pending == list(range(len(origin)-len(pending)+1,len(origin)+1)),
            'unresolved display outside shutdown')
    offsets = [host - t for t,host in origin.values()]
    steps = dict(profile.steps)
    shown = {k:v[0] for k,v in profile.callbacks.items() if v[0] > 0}
    print(case, 'clock offset spread', max(offsets)-min(offsets), 'ns, shutdown pending', pending)
    begins = [1]
    if case == 'hide':
        begins.append(int(one(r'^mo-network: display visible frame (\d+)$', text, 'resume tick')))
    for j, first in enumerate(begins):
        last = begins[j+1] if j+1 < len(begins) else lan.CASES[case][1]
        period = [(n,k) for n,k in rows if first <= n < last]
        require(period and period[0][0] == first, 'missing first return')
        times = [shown[k] for _,k in period if k in shown]
        t, host = origin[period[0][1]]
        first_second(f'  tick {first} start', steps[first], times, offsets, host-t)
        if j:
            drawn = int(one(rf'^mo-step {first} drawn (\d+)$', text, 'fresh draw'))
            require(steps[first] <= drawn <= t, 'draw outside start and submit')
            first_second(f'  tick {first} drawn', drawn, times, offsets, host-t)
            first_second(f'  tick {first} submitted', t, times, offsets, host-t)
    # Count only confirmed pictures. Outstanding callbacks at process exit
    # remain unknown and never contribute to this trailing second.
    end = origin[rows[-1][1]][1]
    tail = count(times, end-SECOND)
    print(f'  second ending with last Metal submission  {tail} confirmed pictures')
    require(tail >= 54 and fingerprint(path) == record, 'slow tail or source changed')


if __name__ == '__main__':
    require(__debug__, 'Python assertions must be enabled')
    for name in lan.CASES:
        check(name)
    print('PASS first, resumed and final LAN display windows')
