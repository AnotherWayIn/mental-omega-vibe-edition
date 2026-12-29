# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the original eight-player logs for each era and export comparable results.

Give the ten-thousand-tick benchmark reports in era order starting with 1914.
The required roster, pacing, combat and settings checks run for every report.
Use --partial only to inspect a prefix before all nine games have finished.
"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from math import isfinite
from pathlib import Path
import re
import sys

import check_armies
import large_lan
import run_clock
from verify_pair import pace

YEARS = ('1914','1939','1945','1960','1980','2000','2050','2100','All')
FACTORIES = {'GAWEAP','NAWEAP','YAWEAP','FAWEAP'}
SHIPYARDS = {'GAYARD','NAYARD','YAYARD','FAYARD'}


def check_environment(root):
    ports = set()
    for player in large_lan.PLAYERS:
        env = json.loads((root/player/'env.json').read_text())
        assert env['RA2_NATIVE_TEST_LAN_LOOPBACK'] == '1'
        assert env['SDL_VIDEO_DRIVER'] == env['SDL_AUDIO_DRIVER'] == 'dummy'
        assert env['RA2_NATIVE_ENHANCEMENTS'] == 'vsync=on'
        port = int(env['RA2_NATIVE_IPX_PORT'])
        assert 0 < port < 65536
        ports.add(port)
    assert len(ports) == 1


def check_samples(ticks, stop):
    expected = [20, 100, 600, 1150, 1500, 1700, 1800, 1900, 2000, *range(2100, stop, 150)]
    assert ticks == expected, (ticks, expected)


def clock_gap(report, root=None):
    """Largest observed difference in elapsed wall and scheduler clocks."""
    times = run_clock.read(root) if root is not None else None
    local_gap = None if times is None else abs(times[0]-times[1])/1e9
    path = report.with_name(report.stem+'-timers.tsv')
    if not path.is_file():
        return local_gap
    with path.open() as stream:
        data = csv.DictReader(stream, delimiter='\t')
        if 'Wall_elapsed_s' not in (data.fieldnames or []):
            return local_gap
        previous = 0
        gaps = []
        for row in data:
            elapsed = float(row['Elapsed_s'])
            wall = float(row['Wall_elapsed_s'])
            assert isfinite(elapsed) and isfinite(wall) and elapsed > previous
            previous = elapsed
            gaps.append(abs(wall-elapsed))
    assert gaps, 'No timer samples in monitor file'
    return max(max(gaps), local_gap or 0)


def inspect(report, level, trial_stage=None, *, sides=large_lan.SIDES):
    lines = report.read_text().splitlines()
    root = Path(lines[0])
    assert len(lines)>5 and 'PASS eight-player Standard LAN, sampled combat, synchronized simulation and pacing' in lines
    gap = clock_gap(report,root)
    if gap is not None:
        assert gap < 1.0, f'Interrupted clock on {report.name}, discrepancy {gap:.2f} seconds'
    check_environment(root)
    with redirect_stdout(StringIO()):
        large_lan.check(root,10000,60,False,True,level)
        check_armies.check(report,level,10000,trial_stage,sides=sides)
    rates, tails = [], []
    for position,player in enumerate(large_lan.PLAYERS):
        path = root/player/'run.log'
        raw = path.read_bytes()
        assert f'{player} trace bytes saved after play {len(raw)}' in lines
        log = raw.decode(errors='replace')
        assert 'mo-metal-submit ' not in log, 'Keep display and simulation runs separate'
        steps = [(int(t),int(ns)) for t,ns in re.findall(r'^mo-step (\d+) start (\d+)$',log,re.M)]
        times = [ns for t,ns in steps if 1<=t<10000]
        assert len(times)==9999
        rates.append(pace(times))
        crcs = [int(n) for n in re.findall(r'^crc (\d+) [a-fA-F0-9]+$',log,re.M)]
        assert crcs == list(range(len(crcs))) and len(crcs)>=10000
        leads = [int(n) for n in re.findall(r'^mo-network: tick \d+ send \d+ ahead (\d+) target 60',log,re.M)]
        tails.append(len(crcs)-10000)
        assert leads and 0<=tails[-1]<=leads[-1] and (position or tails[-1]==0)
        if position==0:
            samples = [(t,units) for t,units in large_lan.snapshots(log) if t<10000]
    check_samples([t for t,_ in samples], 10000)
    factories, shipyards = set(), set()
    totals=[]
    for tick,units in samples:
        counts=Counter()
        for unit in units:
            if unit.house<2:
                continue
            if unit.kind in FACTORIES:
                factories.add(unit.house)
            if unit.kind in SHIPYARDS:
                shipyards.add(unit.house)
            counts[unit.rtti==6]+=1
        totals.append((counts[False],tick,counts[True]))
    assert bool(factories)==(level>=3), (level, factories)
    if level<4:
        assert not shipyards
    peak,at,buildings=max(totals)
    return [YEARS[level-2],level,10000,len(samples),peak,buildings,at,len(factories),len(shipyards),
            *(f'{mean:.3f}' for mean,_,_ in rates),min(low for _,low,_ in rates),
            f'{max(gap for _,_,gap in rates):.2f}',tails[1],report.name,large_lan.opening(root)]


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Run with assertions')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial',action='store_true')
    parser.add_argument('--other-sides',action='store_true')
    parser.add_argument('--trial-stage',help='Require both local 39.2 test bundles, e.g. dev46')
    parser.add_argument('--opening',choices=('handoff','original','defended'),
                        help='Require every game to use the same specified production sequence')
    parser.add_argument('reports',nargs='+',type=Path)
    args=parser.parse_args()
    if len(args.reports)>len(YEARS) or (not args.partial and len(args.reports)!=len(YEARS)):
        parser.error('Expected nine reports from 1914 to All')
    # Write nothing if any game fails validation, including the final one.
    sides = large_lan.OTHER_SIDES if args.other_sides else large_lan.SIDES
    rows = [inspect(report,i,args.trial_stage,sides=sides) for i,report in enumerate(args.reports,2)]
    if args.opening and not all(r[-1] == args.opening for r in rows):
        parser.error('Inconsistent opening orders')
    if args.trial_stage:
        print('Verified signed trial bundles',args.trial_stage,file=sys.stderr)
    if len(rows) < len(YEARS):
        print(f'Partial check only, {len(rows)} of {len(YEARS)} eras', file=sys.stderr)
    table=csv.writer(sys.stdout,delimiter='\t',lineterminator='\n')
    table.writerow('Era Cap SharedTicks MatchedRosters PeakMobile BuildingsAtPeak PeakTick '
                   'AIWithFactories AIWithShipyards HostRate GuestRate LowestSecond LongestMS GuestTail Report Opening'.split())
    table.writerows(rows)
