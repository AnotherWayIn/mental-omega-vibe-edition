# SPDX-License-Identifier: GPL-3.0-or-later
"""Check that the real tactical pass owns every primary accelerated update."""
import argparse
from collections import defaultdict
from pathlib import Path


def read(report):
    folder=Path(report.read_text().splitlines()[0])
    frames=defaultdict(lambda: defaultdict(list))
    for raw in (folder / 'run.log').read_text(errors='replace').splitlines():
        if raw.startswith('mo-step '):
            _, tick, event, wall = raw.split()
            frames[int(tick)][event].append(int(wall))
        elif raw.startswith('mo-present '):
            # The first tick is often encoded immediately as Metal primes
            # the swap interval. Use the start of the actual upload whether
            # or not the swap was deferred, just as on an installed build.
            _, tick, begin, uploaded, ready, drawn, returned = raw.split()
            frames[int(tick)]['upload'].append(int(begin))
            frames[int(tick)]['returned'].append(int(returned))
    return frames


def check(report,ticks=1046):
    if ticks<1: raise ValueError('Tick count must be positive')
    frames=read(report)
    errors=[]
    for tick in range(1,ticks+1):
        events=frames[tick]
        order=['orders','start','draw','drawn','upload','returned']
        if any(len(events[x])!=1 for x in order):
            errors.append((tick,'event count',{x:len(events[x]) for x in order}))
        else:
            times=[events[x][0] for x in order]
            if times!=sorted(times):
                errors.append((tick,'out of order',dict(zip(order,times))))
    print(report.name, 'issues in',len(errors),'of',ticks,'frames')
    for issue in errors[:4]:
        print(*issue)
    if errors: raise SystemExit(1)
    print(f'PASS {ticks} complete draws before {ticks} corresponding uploads'+
          (', including objective ticks 121, 511 and 661' if ticks==1046 else ''))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('--ticks',type=int,default=1046)
    args=parser.parse_args()
    check(args.report,args.ticks)
