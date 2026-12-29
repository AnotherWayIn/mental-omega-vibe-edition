# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a full Islands match, including a finish before a scripted cutoff.

Use python -B mo/vibe39/check_score.py mo/vibe39/switch25.log.
This is separate from the fixed-duration test, which still requires every
requested tick. A truncated log or a single player reaching the score screen
must never pass this check.
"""
import argparse
from configparser import ConfigParser
from pathlib import Path
import re

from pair import lan, verify


def result(profile, *, require_landing=True, require_return=False):
    # Different starts can finish the battle before a transport departs. The
    # score-and-return test and the naval exercise have distinct criteria.
    assert require_landing or require_return
    evidence = []
    for name, local, saved in [('Alpha', 1, 2), ('Bravo', 0, 8)]:
        folder = profile / name
        log = (folder / 'run.log').read_text(errors='replace')
        begin = 'mo-network: match activity began'
        finish = 'mo-network: match activity ended'
        score = '"GUI:MultiplayerScore"'
        assert log.count(begin) == log.count(finish) == log.count(score) == 1
        assert log.index(begin) < log.index(finish) < log.index(score)
        assert '"GUI:Continue"' in log.split(finish)[1]
        assert 'mo-era: match 4 mission 0' in log
        houses = re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)', log, re.M)
        assert len(houses) == 4 and len({h for h, _, _ in houses}) == 4
        assert sorted(int(human) for _, human, _ in houses) == [0, 0, 1, 1]
        assert all(level == '4' for _, _, level in houses)
        ready = re.findall(r'^mo-ready: (\d) of 2 local (\d)', log, re.M)
        assert ready[-4:] == [('1', str(local)), ('2', '1')] * 2, ready
        assert 'mo-era: choose' not in log
        if local:
            assert log.rindex('mo-ready: 2 of 2 local 1') < log.index('mo-network: host start')
            assert log.count('mo-era: confirmation current') >= 2
        else:
            assert log.index('mo-era: received 2') < log.index('mo-era: received 4')
        cfg = ConfigParser(interpolation=None, strict=False)
        cfg.read(folder / 'w/RA2MD.INI', encoding='latin-1')
        assert cfg.getint('LAN', 'TechLevel') == saved
        assert cfg.getint('Skirmish', 'TechLevel') == 10

        checks = lan.CRC.findall(log)
        assert len(checks) > 1200 and all(int(t) == j for j, (t, _) in enumerate(checks))
        assert not lan.CRC.search(log.split(finish)[1])
        orders = re.findall(r'^mo-landing: (.*)$', log, re.M)
        boats = re.findall(r'^harness-order (\d+) teams Beachhead: \d+\n(?:(?!^harness-order ).*\n)*?^harness-units SAPC @(\d+),(\d+) .* limbo 0 cargo ([1-9]\d*) link \d team Beachhead ', log, re.M)
        crews = re.findall(r'^harness-team Beachhead .+$', log, re.M)
        if require_return:
            after = log.split(score)[1]
            assert re.search(r'^dialog shown #\d+', after, re.M), name
            score_body, lobby = re.split(r'^dialog shown #\d+', after, flags=re.M)[:2]
            assert re.search(r'^host: window dump 4$.*?^click \d+,\d+ -> 0x[\da-f]+ id 1745$',
                             score_body, re.M|re.S), name
            assert 'host: window dump 5' in lobby, name
            for control in ('Join', 'New', 'MainMenu', 'Games'):
                assert f'"GUI:{control}"' in lobby, (name, control)
            assert 'host: quitting' in after
            assert all((folder/f'shot.{n}.bmp').stat().st_size>1024 for n in (4, 5))
            assert (folder/'shot.4.bmp').read_bytes() != (folder/'shot.5.bmp').read_bytes()
            print('PASS', name, 'continued to the Network game list')
        if require_landing:
            assert orders and boats and crews, (name, len(orders), len(boats), len(crews))
            assert any(s.startswith('approach ') for s in orders)
        evidence.append((checks, orders, boats, crews))
        print(name, 'score screen, cap 4, reconfirmed, preference', saved,
              'checks', len(checks), 'loaded ship samples', len(boats), 'formation samples', len(crews))
    assert evidence[0] == evidence[1], 'Peers disagree on the recorded play or ending'
    verify(profile, len(evidence[0][0]), 52)
    for order in evidence[0][1]:
        print(order)
    print('PASS identical simulation through both score screens')
    if require_landing: print('PASS identical amphibious orders, loaded boats and team observations')
    else: print('Amphibious coverage requires the separate landing test')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--return-only',action='store_true',
                        help='Exercise Continue and both Network game lists, without claiming landing coverage')
    parser.add_argument('--require-return',action='store_true',
                        help='Require both the full landing exercise and a return to the game list')
    args = parser.parse_args()
    path = Path(args.log.read_text().splitlines()[0])
    result(path,require_landing=not args.return_only,require_return=args.return_only or args.require_return)
