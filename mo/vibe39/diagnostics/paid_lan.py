# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the first factory unlock in two installed Mac apps over local UDP.

Run with Python -B and --level 2 or --level 3. Use the same paid construction
sequence on both sides of the boundary. Use --duel to leave the two AI slots
open so neither economy is cut short by an AI capturing the construction yard.
No state injection or queue acceleration.
"""
from collections import Counter
from configparser import ConfigParser
import argparse
import json
from pathlib import Path
import re
import sys

from large_lan import HERE, PLAYERS, pair, snapshots
from check_series import check_environment
from verify_pair import pace

ROOT = HERE.parents[2]
APP = 'Mental Omega Vibe Edition.app'
END = 7150
SAMPLE_TICKS = [20,100,600,1150,1500,1700,1800,1900,2000,*range(2100,END,75)]
STARTS = [('GAPOWR', 1080, 1970), ('GAREFN', 2250, 3900), ('GAWEAP', 4220, 5720)]


def duel(name, original=pair.config):
    ini = original(name)
    ini = ini.replace('Slot02=4,3,-2', 'Slot02=2,-2,-2')
    ini = ini.replace('Slot03=5,4,-2', 'Slot03=2,-2,-2')
    assert ini.count('=2,-2,-2') == 5
    return ini


def opening(host, frames, original=pair.script):
    # Keep the shared LAN opening (yard, barracks, infantry, chat).
    # Try a ring of cells around the actual starting point on Lost Alley.
    events = [s for s in original(host, frames) if s != '1080 click @cameo=GAREFN']
    spots = [(-87,95), (86,96), (151,12), (-151,12), (74,-63), (-74,-63),
             (129,70), (-129,70), (22,116), (-44,116), (186,49), (-186,49),
             (10,-89), (108,-44), (-108,-44), (166,-13), (-166,-13)]
    for kind, order, ready in STARTS:
        events.extend([f'{order-15} click @tab=0', f'{order} click @cameo={kind}',
                       f'{ready} click @cameo={kind}'])
        for j, (x,y) in enumerate(spots):
            events.append(f'{ready+24+j*7} click @unit=GACNST/{x},{y}')
        events.append(f'{ready+169} rclick @unit=GACNST/170,90')
    events += ['5980 click @tab=3', '6020 click @cameo=ROBO']
    return events


def actions(host, original=pair.actions):
    return original(host) + '; +2100/75 list'


def check(report, level, public_host=False, two_only=False):
    meta = report.read_text().splitlines()
    root = Path(meta[0])
    check_environment(root)
    from large_lan import released_pair
    revision, hashes = released_pair(meta, public_host)
    verify(root,level,two_only)
    for i, name in enumerate(PLAYERS):
        role = 'public' if bool(i) != public_host else 'private'
        assert any(s.startswith(name+' exe ') and s.endswith(' sha256 '+hashes[role]) for s in meta)
        size = (root/name/'run.log').stat().st_size
        assert f'{name} trace bytes saved after play {size}' in meta
        print(name,role,f'released build {revision}, all trace bytes present')


def verify(root, level, two_only=False):
    check_environment(root)
    digests, observations = [], []
    for i, name in enumerate(PLAYERS):
        folder = root/name
        env = json.loads((folder/'env.json').read_text())
        assert env['MO_EVA_LOG'] == env['RA2_NATIVE_SCRIPT_AS_USER'] == '1'
        assert env['RA2_NATIVE_ORDERS'] == actions(i == 0)
        assert 'RA2_NATIVE_SOAK' not in env and 'RA2_NATIVE_UNCAPPED' not in env
        script = (folder/'input.script').read_text().splitlines()
        for kind, order, ready in STARTS:
            for tick in (order, ready):
                assert f'{tick} click @cameo={kind}' in script
        assert '5980 click @tab=3' in script and '6020 click @cameo=ROBO' in script
        log = (folder/'run.log').read_text(errors='replace')
        assert 'scenario: starting lostalley.yrm' in log
        assert not re.search(r'mo-sync: state mismatch|unrecovered|crash:|harness-spawn|signal \d+',log)
        assert 'mo-era: supers 0 mode 1 ' in log and f'mo-era: match {level} mission 0' in log
        houses = re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)', log, re.M)
        assert sorted(houses)==[(str(j),str(int(j<2)),str(level)) for j in range(2 if two_only else 4)]
        conf = ConfigParser(interpolation=None,strict=False)
        conf.read(folder/'w/RA2MD.INI',encoding='latin1')
        assert conf.getint('LAN','TechLevel') == (10 if i else level)
        if not i:
            assert conf.getint('LAN','Credits') == 10000 and not conf.getboolean('LAN','CratesAppear')
        for other, suffix in zip(PLAYERS, ('7', '8')):
            assert f'list text id 1343: [{other}] {other.lower()}chat' in log
            assert f'{other}:{other.lower()} ready {suffix}' in log
        assert len(re.findall(r'^harness-go [1-9]\d* units', log, re.M)) >= 5
        seq = re.findall(r'^crc (\d+) ([a-fA-F0-9]+)$',log,re.M)
        ahead = [int(v) for v in re.findall(r'^mo-network: tick \d+ send \d+ ahead (\d+) target \d+', log, re.M)]
        assert ahead and END <= len(seq) <= END + i * ahead[-1]
        assert [int(tick) for tick,_ in seq] == list(range(len(seq)))
        digests.append(seq[:END])
        rows = [(n,units) for n,units in snapshots(log) if n<END]
        assert [n for n,_ in rows] == SAMPLE_TICKS
        observations.append([(tick,Counter(u[:-1] for u in units)) for tick,units in rows])
        def placed(kind):
            return [tick for tick,units in rows if any(u.kind==kind and u.house==i for u in units)]
        def receipts(event):
            return [(int(t), kind) for t,kind in re.findall(
                rf'^mo-eva f(\d+) {event} (\w+)', log, re.M)]
        built, units = receipts('constructed'), receipts('produced')
        missing = set(re.findall(r'no point for (\S+)',log))
        print(name,'buildings',built,'deliveries',units,'unavailable targets',sorted(missing))
        print(name,'first on-map observations',
              [(k,min(placed(k), default=None)) for k in ('GACNST','GAPILE','GAPOWR','GAREFN','CMIN','GAWEAP','ROBO')])
        expected = ['GAPILE', 'GAPOWR', 'GAREFN'] + (['GAWEAP'] if level==3 else [])
        assert [k for t,k in built if k in expected] == expected, name
        times = {k:(order,ready) for k,order,ready in STARTS}
        times['GAPILE'] = (144,675)
        for t,k in built:
            # Construction Complete marks a finished queue. The player can
            # wait before placing it. The map must show it after the click.
            assert k in expected, (name,k,t)
            order,ready = times[k]
            assert order < t <= ready and placed(k) and min(placed(k)) > ready, (name,k,t)
            assert f'mo-eva f{t} request EVA_ConstructionComplete\n' in log
        for t,k in units:
            assert f'mo-eva f{t} request EVA_UnitReady\n' in log, (name,k,t)
        assert placed('CMIN') and any(k==('ENGINEER' if i else 'E1') for t,k in units)
        kinds = {k for _,k in receipts('add')}
        if level == 2:
            assert missing == {'@cameo=GAWEAP','@cameo=ROBO'}, (name, missing)
            unresolved = re.findall(r'^input-script: frame (\d+): no point for (\S+)$',log,re.M)
            expected_misses = [(str(t+d), '@cameo='+k)
                               for t,k in ((4220,'GAWEAP'), (5720,'GAWEAP'), (6020,'ROBO'))
                               for d in range(3)]
            assert unresolved == expected_misses, (name,unresolved)
            assert not {'GAWEAP','ROBO'} & kinds
            assert not placed('GAWEAP') and not placed('ROBO')
            assert not any(k=='ROBO' for _,k in units)
        else:
            assert not missing and {'GAWEAP','ROBO'} <= kinds
            for t in (4221,6021):
                assert f'mo-eva f{t} request EVA_Building\n' in log
            robot, = [t for t,k in units if k=='ROBO']
            assert 6020 < robot <= min(placed('ROBO')) < END
            plays = [int(t) for t in re.findall(r'^mo-eva f(\d+) play EVA_UnitReady ',log,re.M)]
            assert any(robot <= t <= robot+120 for t in plays), (name, robot, plays)
            print(name,'Robot Tank at',robot,'Unit Ready playback at',min(t for t in plays if t>=robot))
        steps = [int(ts) for n,ts in re.findall(r'^mo-step (\d+) start (\d+)$', log, re.M)
                 if 1<=int(n)<END]
        assert len(steps)==END-1
        print(name,'simulation mean %.3f ticks/s, lowest rolling second %d, max gap %.2f ms'%pace(steps))
    assert digests[0]==digests[1] and observations[0]==observations[1]
    assert not list(root.glob('*/w/SYNC*.TXT'))
    print('PASS paid LAN opening at level',level,END,'shared comparisons,',len(observations[0]),'matching rosters')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Run with assertions')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--level',required=True,type=int,choices=[2,3])
    cli.add_argument('--public-host',action='store_true')
    cli.add_argument('--duel',action='store_true')
    cli.add_argument('--check',type=Path)
    opt=cli.parse_args()
    if opt.check:
        check(opt.check,opt.level,opt.public_host,opt.duel)
        sys.exit(0)
    pair.script=opening
    pair.actions=actions
    if opt.duel:
        pair.config=duel
    pair.verify=lambda profile,*_:verify(profile,opt.level,opt.duel)
    apps=[ROOT/APP,ROOT/'Public'/APP]
    if opt.public_host:
        apps.reverse()
    sys.argv=[str(pair.__file__), '--lan', '--fixed-yards', '--vsync', '--map', '2',
              '--standard-score-exit', '--app',str(apps[0]), '--peer',str(apps[1]),
              '--port','29827','--speed','0','--frames',str(END),'--timeout','465',
              '--mixer','--production-log','--buffer-trace','--guest-level','10','--level',str(opt.level)]
    pair.run()
