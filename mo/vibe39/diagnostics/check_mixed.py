# SPDX-License-Identifier: GPL-3.0-or-later
"""Check two local 1914 games with 39 and 39.1 exchanging hosting roles.

Usage from NativeRetail
    python -B mo/vibe39/diagnostics/check_mixed.py mo/vibe39/mixed391{,reverse}.log
"""
import configparser
import hashlib
import json
from pathlib import Path
import plistlib
import re
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from verify_pair import Profile, actions, pace


def check(report, versions, evidence):
    summary = report.read_text()
    assert 'PASS LAN, chat, AI, group orders and matching CRCs' in summary
    assert 'Traceback' not in summary and 'FAIL' not in summary
    directory = Path(summary.splitlines()[0]).resolve(strict=True)
    assert directory.parent == HERE/'repro'
    frames = 2360
    actions(directory, frames, 4)
    records = []
    print('Host', versions[0], 'Guest', versions[1])
    for name, role, build, preference in zip(('Alpha','Bravo'), ('private','public'), versions, (2,9)):
        [(exe, digest)] = re.findall(r'^'+name+r' exe (.+) sha256 ([a-f0-9]{64})$', summary, re.M)
        binary = Path(exe).resolve(strict=True)
        assert digest == hashlib.sha256(binary.read_bytes()).hexdigest()
        assert digest == evidence['hashes' if build=='39.1' else 'original'][role]
        assert plistlib.loads((binary.parents[1]/'Info.plist').read_bytes())['CFBundleVersion'] == build
        p = Profile(directory/name/'run.log')
        trace = p.path.read_text(errors='replace')
        controls = (directory/name/'input.script').read_text()
        # Only the host injects quit. The guest can finish already
        # committed ticks until the lead reported by the network clock.
        assert re.findall(r'^(\d+) quit$',controls,re.M)==([str(frames)] if name=='Alpha' else [])
        assert 'host: quitting' in trace
        lead=int(re.findall(r'^mo-network: tick \d+ send \d+ ahead (\d+) target 60',trace,re.M)[-1])
        end=max(p.crcs)+1
        assert frames<=end<=frames+(lead if name=='Bravo' else 0)
        assert not p.errors and list(p.crcs)==list(range(end))
        assert all(len(v)==1 for v in p.crcs.values())
        records.append([p.crcs[k][0] for k in range(frames)])
        if end>frames:
            print('Guest-only ticks after host quit',end-frames,'negotiated lead',lead)
        assert not re.search(r'crash:|unrecovered|signal \d+|mo-sync: state mismatch',trace)
        assert re.findall(r'^mo-era: match (\d+) mission (\d+)',trace,re.M)==[('2','0')]
        assert re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)',trace,re.M)==[
            (str(i),str(int(i<2)),'2') for i in range(4)]
        assert f'single 10 host {preference}\n' in trace
        if name=='Alpha':
            assert 'mo-network: host start' in trace
        else:
            assert 'mo-era: received 2' in trace and 'mo-era: choose' not in trace
        settings = configparser.ConfigParser(strict=False, interpolation=None)
        settings.read(directory/name/'w/RA2MD.INI', encoding='latin-1')
        assert settings.getint('LAN','TechLevel') == preference
        assert settings.getint('Skirmish','TechLevel') == 10
        assert {int(x) for x in re.findall(r'^mo-lan: frame \d+ target (\d+)',trace,re.M)}=={60}
        assert [n for n,t in p.steps if 1<=n<frames]==list(range(1,frames))
        rate,minimum,longest = pace([t for n,t in p.steps if 1<=n<frames])
        print(f'{name} {build} {digest} {rate:.3f} ticks/s, minimum {minimum}, longest {longest:.2f} ms')
        assert 54<=rate<=66
    assert records[0]==records[1]
    print('PASS', frames, 'matching checks, 1914 for all four players, separate preferences retained')


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=3:
        raise SystemExit(__doc__)
    evidence = json.loads((HERE/'patch/ready/evidence.json').read_text())
    assert evidence['revision']=='39.1'
    check(Path(sys.argv[1]), ('39.1','39'), evidence)
    check(Path(sys.argv[2]), ('39','39.1'), evidence)
    print('PASS both hosting directions over local loopback')
