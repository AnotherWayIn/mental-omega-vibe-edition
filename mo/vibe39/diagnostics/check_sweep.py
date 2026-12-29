# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the --sweep segment in addition to verify_pair.py's full-match checks."""
from bisect import bisect_right
import math
from pathlib import Path
import re
import sys

from network_draws import Trace


def describe(tag,stamps):
    assert len(stamps)>60 and all(b>a for a,b in zip(stamps,stamps[1:])),tag
    minimum=min(bisect_right(stamps,t+10**9)-pos-1 for pos,t in enumerate(stamps) if t+10**9<=stamps[-1])
    mean=(len(stamps)-1)*1e9/(stamps[-1]-stamps[0])
    gap=max(b-a for a,b in zip(stamps,stamps[1:]))*1e-6
    print(f'{tag} mean {mean:.3f}/s, slowest full second {minimum}, longest interval {gap:.3f} ms')
    return 54<=mean<=66 and minimum>=54


def check(report):
    directory=Path(report.read_text().splitlines()[0])
    host=directory/'Alpha'
    games=[Trace(directory/client/'run.log') for client in ('Alpha','Bravo')]
    commands=(host/'input.script').read_text()
    route=[tuple(map(int,line)) for line in re.findall(r'^(\d+) move (\d+) (\d+)$',commands,re.M)
           if 1720<=int(line[0])<2320]
    # Consecutive samples may land on the same integer pixel at a turn.
    assert route==[(1720+t,304+round(205*math.sin(t*math.tau/111)),
                    296+round(167*math.sin(t*math.tau/79))) for t in range(600)]
    changes=sum((x,y)!=(x1,y1) for (_,x,y),(_,x1,y1) in zip(route,route[1:]))
    print('Scripted pointer samples',len(route),'changes between successive samples',changes)
    trace=(host/'run.log').read_text(errors='replace')
    width=int(re.search(r'^mo-display: .*?play (\d+)x\d+,',trace,re.M)[1])
    assert f'2320 move 0 300\n2410 move {width-1} 300\n2500 move 330 285\n2520 mapcheck' in commands
    assert re.search(r'^host: mapcheck .* 0 come back as another',trace,re.M)
    camera={int(t):(int(x),int(y)) for x,y,t in re.findall(
        r'^harness-view (-?\d+),(-?\d+) locked 0 zoom 1\.000 frame (\d+)',trace,re.M)}
    assert set(range(1690,2521,15))<=camera.keys()
    def samples(lo,hi): return [p for t,p in sorted(camera.items()) if lo<=t<hi]
    centre=samples(1735,2320)
    left=samples(2320,2411)
    right=samples(2425,2501)
    print('Camera samples over battlefield',len(centre),'unique',len(set(centre)))
    print('Left edge',left,'right edge',right)
    valid=[len(set(centre))==1, left[0][0]!=left[-1][0],
           (right[-1][0]-right[0][0])*(left[-1][0]-left[0][0])<0]
    for lo,hi in ((1720,2320),(2320,2500)):
        print('Ticks',lo,'through',hi-1)
        for game in games:
            valid.append(describe(game.name+' simulation',[game.starts[t] for t in range(lo,hi+1)]))
        pictures=[p for p in games[0].present if lo<=p.tick<hi]
        assert all(p.shown and p.scene for p in pictures)
        repeated=sum(a.scene==b.scene for a,b in zip(pictures,pictures[1:]))
        stale=sum(p.scene[0]!=p.tick for p in pictures)
        print(len(pictures),'presentations,',repeated,'repeated draws,',stale,'stale tick labels')
        valid.append(describe('Alpha displayed frames',[p.shown for p in pictures]))
        valid.append(not repeated and not stale)
    assert all(valid), 'Review camera movements, cursor redraws and per-peer timing'
    print('PASS sustained motion and both screen edges')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    check(Path(sys.argv[1]))
