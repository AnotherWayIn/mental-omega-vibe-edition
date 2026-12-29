# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate pauses in a two-client trace without changing the measured interval.

The 'orders' timestamp precedes the debug log write and optional scripted
commands. The 'start' timestamp follows those commands. These are elapsed
wall times on each client. A gap alone cannot identify why a thread waited.
"""
import argparse
from pathlib import Path
import re


def inspect(path, frames):
    text = path.read_text()
    folder = Path(text.splitlines()[0])
    print(path.name)
    for player in ('Alpha','Bravo'):
        file = folder/player/'run.log'
        size = file.stat().st_size
        saved = re.findall(rf'^{player} trace bytes saved after play (\d+)$', text, re.M)
        if saved:
            assert saved == [str(size)] and size
        data = file.read_text(errors='replace')
        rows = [(int(i),tag,int(t)) for i,tag,t in re.findall(
            r'^mo-step (\d+) (orders|start) (\d+)$',data,re.M) if 0<int(i)<frames]
        assert len(rows)==(frames-1)*2
        samples = []
        for tick,((i,a,orders),(j,b,start)) in enumerate(zip(rows[::2],rows[1::2]),1):
            assert tick==i==j and a=='orders' and b=='start' and start>=orders
            if tick>1:
                elapsed = (start-previous)/1e6
                samples.append((elapsed,tick,(start-orders)/1e6))
            previous = start
        worst,tick,between = max(samples)
        print(player, 'bytes', size, 'buffered' if saved else 'live output',
              f'longest tick interval {worst:.3f} ms ending at {tick}, orders to start {between:.3f} ms')
        print('Intervals over 20 / 33.34 / 100 ms', *(sum(t>limit for t,_,_ in samples)
                                                      for limit in (20,33.34,100)))
        for time,i,duration in sorted(samples,reverse=True):
            if time < 100:
                break
            before = data.index(f'\nmo-step {i} orders ')
            after = data.index(f'\nmo-step {i} start ',before)
            commands = re.findall(r'^(harness-order .*|harness-save: .*)',data[before:after],re.M)
            print(f'Pause at {i}, {duration:.3f} of {time:.3f} ms between trace markers, '
                  f'{len(commands)} scripted orders or saves recorded in the interval')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Run with assertions')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('reports',nargs='+',type=Path)
    cli.add_argument('--frames',type=int,default=10000)
    args=cli.parse_args()
    for report in args.reports:
        inspect(report,args.frames)
