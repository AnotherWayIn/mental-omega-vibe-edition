# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the developer trace with terrain_trial.inject markers, excluding swaps."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def parse(path):
    if path.is_dir():path=path/'run.log'
    elif path.name!='run.log':
        with path.open() as report:
            path=Path(report.readline().strip())/'run.log'
    costs=defaultdict(Counter)
    info=defaultdict(dict)
    frame=None
    swapping=False
    with path.open(errors='replace') as f:
        for line in f:
            if line.startswith('mo-thread '):
                _,n,event,wall,cpu,qos=line.split()
            elif line.startswith('mo-terrain '):
                _,n,event,cpu,*meta=line.split()
                if frame is not None:
                    info[frame][event]=tuple(map(int,meta))
            else:continue
            cpu=int(cpu)
            if frame is not None:
                costs[frame]['swap' if swapping else phase]+=cpu-last
                if event in ('draw','orders','logicBegin','renderBegin'):
                    frame=None
            if event=='renderBegin':
                frame=int(n)
                phase='start'
            elif event in ('swapBegin','swapEnd'):
                swapping=event=='swapBegin'
            elif frame is not None and line.startswith('mo-terrain '):
                phase=event
            last=cpu
    if not info:raise ValueError('No mo-terrain marks. Use the private terrain trial and MO_THREAD_COST=1.')
    for n,row in costs.items():
        row.pop('swap',None)
        if n in info and min(row.values())<0:
            raise ValueError((n,'nonmonotonic thread CPU clock'))
    return costs,info


def rows(path,show_all=False):
    costs,info=parse(path)
    print(path.name,'thread CPU in milliseconds excluding swaps')
    fields=['start','pan','background','register','maskTiles','depth','shroud','tiles','fogged',
            'overlays','trees','shadows','buildings','cleanup','blit','sidebar','foreground','select','maskFrame']
    print('tick full areas cells ground dx dy total',*fields)
    for n,stamps in sorted(info.items()):
        if not show_all and n not in (119,120,121,122,510,511,512,531,533,534,535,660,661,662,807,808,809):continue
        row=costs[n]
        meta=stamps.get('depth',stamps['background'])
        print(n,*meta,'%.3f'%(sum(row.values())/1e6),*['%.3f'%(row[k]/1e6) for k in fields])
    for label,ticks in (('control',[n for n in info if 30<=n<=1046 and n%30==0]),
                        ('spikes',[121,511,534,661,808])):
        values=Counter({k:median(costs[n][k] for n in ticks if n in info)/1e6 for k in fields}) if set(ticks)&set(info) else {}
        if values:print(label,'median',*(f'{k}={v:.3f}' for k,v in values.most_common(6)))


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('reports',nargs='+',type=Path)
    args.add_argument('--all',action='store_true',help='show all marked frames')
    opts=args.parse_args()
    for report in opts.reports:
        rows(report,opts.all)
