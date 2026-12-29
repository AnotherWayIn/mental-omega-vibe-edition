# SPDX-License-Identifier: GPL-3.0-or-later
"""Join Metal command buffer completion times with the displayed battlefield."""
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'graphics19'))
import display


def analyze(path):
    lines=(Path(path.read_text().splitlines()[0])/'run.log').read_text(errors='replace').splitlines()
    gpu={}
    for line in lines:
        if line.startswith('mo-gpu '):
            k, start, end = map(int, line.split()[1:])
            if k in gpu or end < start or start <= 0:
                raise ValueError(line)
            gpu[k]=(start,end)
    submits=[item for item in display.parse(lines) if item.kind=='present']
    [index]=[i for i,s in enumerate(submits) if s.frame==530 and submits[i-1].frame==529]
    field=submits[index-529:index+517]
    assert [s.frame for s in field]==list(range(1,1047))
    result=[]
    for s in field:
        a=s.submit
        assert s.status=='shown'
        start,end=gpu[a.serial]
        gap=(a.shown-field[s.frame-2].submit.shown)/1e6 if s.frame>1 else 0
        result.append((s.frame,(end-start)/1e6,(start-a.host)/1e6,(a.shown-end)/1e6,(a.shown-a.host)/1e6,gap))
    for lo,hi in [(10,220),(260,505),(530,1046)]:
        print(f'Frames {lo}–{hi}             median     p95   worst')
        for i,key in enumerate(['GPU ms','start minus submit','shown minus end','shown minus submit','display interval'],1):
            vals=sorted(v[i] for v in result[lo-1:hi])
            print(f'{key:24} {median(vals):6.2f}  {vals[round((len(vals)-1)*0.95)]:6.2f}  {max(vals):6.2f}')
    for row in result:
        if row[0] in [121,511,534,661,808,1006] or row[-1]>35:
            print(row[0],' '.join(f'{v:.3f}' for v in row[1:]))


if __name__=='__main__':
    for path in sys.argv[1:]:
        analyze(Path(path))
