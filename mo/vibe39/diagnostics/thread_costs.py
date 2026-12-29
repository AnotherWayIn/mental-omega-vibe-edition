# SPDX-License-Identifier: GPL-3.0-or-later
"""Estimate game, rendering and waiting costs from a --trace-cost trial.

mo-thread records are chronological. The previous frame's swap can run inside
the next draw. Subtract it from the active section that triggered it.
"""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys


def read(path):
    d = Path(path.read_text().splitlines()[0])
    events = []
    levels = Counter()
    for raw in (d/'run.log').read_text(errors='replace').splitlines():
        if raw.startswith('mo-thread '):
            _, frame, event, now, cpu, qos = raw.split()
            events.append((int(frame),event,int(now),int(cpu)))
            levels[int(qos)]+=1
    print(path.name, 'QoS stamps', dict(levels))
    assert len(events)>9000, 'use an instrumented binary and MO_THREAD_COST=1'
    totals = defaultdict(lambda: defaultdict(complex))
    tick=-1
    prev=None
    current='other'
    in_swap=False
    switch = {'orders':'orders','start':'input','draw':'drawing','drawn':'prepare',
              'inputBegin':'commands','renderBegin':'terrain','netQueue':'endQueue',
              'pan':'pan','bg':'bg','gadgets':'gadgets','fg':'fg',
              'console':'console','labels':'labels','overlay':'overlay',
              'uploadBegin':'surface','atlasBegin':'atlas','uploadEnd':'encode',
              'encoded':'preLogic','logicBegin':'logic','logicEnd':'finish'}
    for frame,name,clock,cpu in events:
        if prev is not None and tick>=0:
            time=complex((clock-prev[0])/1e6,(cpu-prev[1])/1e6)
            totals[tick]['swap' if in_swap else current]+=time
            totals[tick]['total']+=time
        if name=='orders':
            tick=frame
        if name.startswith('swap'):
            in_swap=name=='swapBegin'
        else:
            current=switch.get(name,'other')
        prev=(clock,cpu)
    return totals


def p95(seq):
    return sorted(seq)[round((len(seq)-1)*.95)]


def stats(data, lo, hi):
    samples=[data[n] for n in range(lo,hi+1)]
    print(lo,hi,'        ms wall median/95   thread median/95')
    for s in ['orders','input','commands','terrain','pan','bg','gadgets','fg','drawing','prepare','surface','atlas','encode','console','labels','overlay','preLogic','logic','finish','endQueue','swap','total']:
        wall=[row[s].real for row in samples]
        cpu=[row[s].imag for row in samples]
        print(f'{s:10s}      {median(wall):6.2f} {p95(wall):6.2f}       {median(cpu):6.2f} {p95(cpu):6.2f}')


if __name__=='__main__':
    for arg in sys.argv[1:]:
        rows=read(Path(arg))
        for first,last in ((30,220),(260,505),(545,1044)):
            stats(rows,first,last)
        for i in (121,511,534,661):
            print(i, 'wall/thread', ' '.join(f'{k} {t.real:.2f}/{t.imag:.2f}' for k,t in rows[i].items()))
