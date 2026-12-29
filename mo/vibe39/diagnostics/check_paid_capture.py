# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect the interrupted Lost Alley production order separately from its failed test."""
from collections import Counter
from pathlib import Path
import re

from check_armies import ownership
from check_series import check_environment
from large_lan import HERE, PLAYERS, snapshots
from paid_lan import SAMPLE_TICKS


def inspect(report):
    root = Path(report.read_text().splitlines()[0])
    check_environment(root)
    checks, samples, changes = [], [], []
    for i, name in enumerate(PLAYERS):
        log = (root/name/'run.log').read_text(errors='replace')
        inputs = (root/name/'input.script').read_text().splitlines()
        assert '4220 click @cameo=GAWEAP' in inputs
        assert 'scenario: starting lostalley.yrm' in log and 'mo-era: match 3 mission 0' in log
        assert 'mo-eva f4221 request EVA_Building\n' in log
        crc = re.findall(r'^crc (\d+) ([\da-fA-F]+)$',log,re.M)
        assert 7150 <= len(crc) <= 7150+i*9
        assert [int(t) for t,_ in crc] == list(range(len(crc)))
        checks.append(crc[:7150])
        rows = [(t,units) for t,units in snapshots(log) if t < 7150]
        assert [t for t,_ in rows] == SAMPLE_TICKS
        samples.append([(t,Counter(u[:-1] for u in units)) for t,units in rows])
        changes.append(ownership(rows))
        def seen(tick,house,kind):
            return [u for u in dict(rows)[tick] if u.house == house and u.kind == kind]
        assert seen(4200,0,'GACNST') and not seen(4275,0,'GACNST')
        assert not seen(4200,3,'GACNST') and seen(4275,3,'GACNST')
        for tick,kind in ((5850,'GAWEAP'),(6375,'ROBO')):
            assert not seen(tick,0,kind) and seen(tick,1,kind)
        if i == 0:
            assert 'mo-eva f4254 request EVA_BuildingCaptured\n' in log
            assert 'mo-eva f4374 play EVA_BuildingCaptured ' in log
            assert 'no point for @unit=GACNST/' in log
            assert not re.search(r'^mo-eva f\d+ constructed GAWEAP ',log,re.M)
        else:
            assert 'mo-eva f6312 produced ROBO ' in log
            assert 'mo-eva f6312 play EVA_UnitReady ' in log
            assert 'no point for ' not in log
    assert checks[0]==checks[1] and samples[0]==samples[1] and changes[0]==changes[1]
    assert not list(root.glob('*/w/SYNC*.TXT'))
    assert (4200,4275,0,3,'GACNST',111,131,438,2500) in changes[0][0]
    print('1939 factory test interrupted on the host. This is not a two-player purchase pass.')
    print(len(checks[0]),'matching ticks and',len(samples[0]),'matching roster samples.')
    print('Both ordered at 4220. Host yard changed hands by 4275, capture announcement requested at 4254 and dispatched at 4374.')
    print('Guest War Factory observed at 5850, Robot Tank delivered with Unit Ready at 6312 and observed at 6375.')


if __name__ == '__main__':
    if not __debug__:raise RuntimeError('Run with assertions enabled')
    inspect(HERE/'paid391armour.log')
