# SPDX-License-Identifier: GPL-3.0-or-later
"""Break down SDL timing records without counting deliberate pacing waits as work."""
from collections import defaultdict
from pathlib import Path
import sys


def read(report):
    log = Path(report.read_text().splitlines()[0])/'run.log'
    frames = defaultdict(dict)
    for line in log.read_text(errors='replace').splitlines():
        if line.startswith('mo-step '):
            _,n,kind,ts = line.split()
            frames[int(n)].setdefault(kind,int(ts))
        if line.startswith('mo-present '):
            _,n,begin,tex,finish,drawn,back=line.split()
            row=frames[int(n)]
            if 'drawn' in row and int(begin)>=row['drawn'] and 'present' not in row:
                row.update(present=int(begin),tex=int(tex),finish=int(finish),drawend=int(drawn),back=int(back))
    return frames


def costs(records, tick):
    row = records[tick]
    # The display pump can swap the preceding frame during the current
    # simulation or draw. Never bill that swap to the game thread twice.
    waits = [(records[n]['drawend'],records[n]['back']) for n in (tick-1,tick)
             if 'back' in records[n]]
    def phase(a,b):
        start, end = row[a], row[b]
        if b == 'drawend':
            end = min(end, records[tick+1]['orders'])
        assert end >= start
        wait = sum(max(0,min(end,hi)-max(start,lo)) for lo,hi in waits)
        return (end-start-wait)/1e6
    parts = [phase('orders','start'),phase('start','draw'),phase('draw','drawn'),
             phase('drawn','present'),phase('present','tex'),phase('finish','drawend')]
    return [sum(parts), *parts, (row['back']-row['drawend'])/1e6]


if __name__=='__main__':
    print('milliseconds   work*  orders     sim    draw     gap  upload   queue  return')
    print('* sum through next order or submit, excluding SDL returns, includes preemption')
    for arg in sys.argv[1:]:
        f=Path(arg)
        records=read(f)
        print(f.name)
        for first,end in ((25,240),(250,515),(530,540),(545,1046)):
            rows=[costs(records,i) for i in range(first,end+1)]
            cols=list(zip(*rows))
            for desc,q in [('p50',.50),('p95',.95)]:
                print('%4d–%-4d %s'%(first,end,desc),' '.join(f'{sorted(c)[round(q*(len(c)-1))]:6.2f}' for c in cols))
