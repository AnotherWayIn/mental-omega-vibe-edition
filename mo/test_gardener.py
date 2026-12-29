# SPDX-License-Identifier: GPL-3.0-or-later
"""Play The Gardener using the native input harness and require a genuine victory.

Starts the original Allied mission on Easy with a fixed replay seed. No
fixture, save or forced outcome. The technician boards the Tsurugi, and
the player sends movement orders and two attacks on visible vehicles.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

from content import Mix

here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app/Contents'
mission_sha = 'bbd07a9d8f3a367a2e9ab8fb7eef3d8ed1c2c5e67e86c40f59d444d6c013bca5'

T, S, C, P, E = 'TENGU', 'SSRV', 'CARV', 'PRES', 'EINS'

# Frame, controllable unit type and destination cell.
ROUTE = [
    # Collect armor and locate the first scientist in the southeast.
    (940, T, 141, 110), (1180, T, 138, 129), (1570, T, 133, 123),
    (1940, T, 123, 125), (2380, T, 116, 123), (2620, S, 121, 124),
    (2890, T, 108, 125), (3320, T, 98, 123), (3720, S, 103, 124),
    (3790, T, 90, 119), (4230, T, 81, 110), (4700, T, 72, 100),
    # Bring CARV out of danger at the second temple, repair the Tsurugi,
    # then cross between the tank patrols.
    (4900, C, 74, 102), (5020, S, 72, 101), (5080, T, 81, 99), (5500, T, 72, 90),
    (5800, S, 53, 87), (5800, T, 71, 78), (5805, C, 52, 87),
    (6020, T, 50, 86), (6550, T, 48, 81), (7060, T, 47, 79),
    (7720, T, 40, 82), (8240, T, 31, 82), (8310, S, 42, 86),
    # Rescue the third scientist, then escort all three north.
    (8315, C, 42, 86), (8680, T, 25, 78), (9230, T, 38, 73),
    (9740, P, 41, 86), (9800, T, 48, 72), (10000, S, 49, 72),
    (10005, C, 50, 72), (10010, P, 49, 73), (10300, T, 54, 67),
    (10400, S, 63, 39), (10403, C, 64, 37), (10406, P, 63, 38),
    (10560, T, 62, 40), (11170, T, 78, 34), (11600, T, 93, 34),
    # Enter the last compound from the east and flank the defending tank.
    (11900, T, 100, 45), (12200, T, 102, 51), (13500, T, 95, 57),
    (14700, T, 89, 58), (15700, T, 85, 56), (16400, S, 107, 33),
    # Send the first three to the rendezvous and escort EINS out last.
    (16405, C, 108, 33), (16410, P, 109, 33), (16500, T, 83, 47),
    (16900, T, 84, 52), (17500, E, 108, 33),
]
ACTIONS = ['7135 clickplayer TENGU 0 FV 41 78', '12550 clickplayer TENGU 0 ETNK 98 56']

def orders():
    trace = ['+795 view', '+805/200 players', '+915 weapon TENGU', '+1010/100 units BFRT',
             '+1020/150 locals 1 2 3 4']
    clicks = ['800 click CTECH TENGU']
    for frame, unit, x, y in ROUTE:
        clicks.append(f'{frame} moveplayer {unit} 0 {x} {y}')
    return trace, sorted(clicks + ACTIONS, key=lambda c: int(c.split()[0]))

def verify(s):
    if not __debug__:
        raise RuntimeError('Run this replay with Python assertions enabled')
    if re.search(r'force-end:|unrecovered|signal \d|crash:|resume: loaded', s, re.I):
        raise ValueError('Unexpected game end or resume')
    current = re.search(r'^soak-end AGARDENER\.MAP (\w+) at frame (\d+)$', s, re.M)
    if not current or current[1] != 'won':
        raise ValueError(current[0] if current else 'No engine win')
    # Each mission reuses trigger IDs. Only inspect the first mission here.
    s = s[:current.end()]
    assert re.findall(r'^scenario: starting (\S+)', s, re.M) == ['AGARDENER.MAP']
    assert 'soak-trigger 2 gone 01000182 [D]Easy' in s
    assert re.search(r'^harness-view .* locked 0 .* frame 795$', s, re.M)
    assert 'harness-click CTECH action 3 -> TENGU ok' in s
    assert re.search(r'^harness-weapon TENGU w2 .* cargo 1 ', s, re.M)
    for target in ('FV @41,78', 'ETNK @98,56'):
        assert f'harness-player-click TENGU -> {target} action 5' in s
    for line in orders()[1]:
        assert re.search(r'^harness-order ' + re.escape(line) + r': 1$', s, re.M), line
    frames = {key: int(frame) for frame, key in re.findall(r'^soak-trigger (\d+) gone (\d+) ', s, re.M)}
    discoveries = [frames['010000'+i] for i in ('48','36','22','42')]
    arrivals = [frames['010001'+i] for i in ('30','37','39','41')]
    assert 800 < min(discoveries) and len(set(discoveries)) == 4
    assert max(discoveries) <= frames['01000120'] < frames['01000122'] < frames['01000124']
    assert frames['01000124'] < min(arrivals) <= max(arrivals) <= frames['01000128']
    assert frames['01000128'] < frames['01000135'] < frames['01000146'] < frames['01000148'] < int(current[2])
    assert 'harness-locals 1:1 2:1 3:1 4:1' in s
    assert re.search(r'^harness-units BFRT .* cargo 4 .* s1250 ', s, re.M)
    print('PASS technician boarded Tsurugi and four scientists found', discoveries)
    print('PASS four scientists reached evacuation', sorted(arrivals))
    print('PASS transport reached the portal at frame', frames['01000148'])
    print('PASS', current[0])

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--binary', type=Path, default=app/'MacOS/MentalOmega')
    cli.add_argument('--data-dir', type=Path, default=app/'Resources/Game')
    cli.add_argument('--continue-campaign', action='store_true',
                     help='Use Continue at the victory screen and check that Panic Cycle loads')
    args = cli.parse_args()
    binary, game = args.binary.resolve(), args.data_dir.resolve()
    assert not (game/'AGARDENER.MAP').exists()
    mission = Mix(game/'expandmd97.mix').get('AGARDENER.MAP')
    assert sha256(mission).hexdigest() == mission_sha
    home = Path(tempfile.mkdtemp(prefix='gardener-', dir=here))
    print('Log', home/'run.log', flush=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    print('Executable SHA-256', digest, flush=True)
    print('Mission SHA-256', mission_sha, flush=True)
    traces, clicks = orders()
    if args.continue_campaign:
        clicks.append('19400 scenario')
    cmds = '; '.join(traces+clicks)
    (home/'orders.txt').write_text(cmds + '\n')
    limit = 30000
    script = home/'play.script'
    script.write_text('d1+3000 click 720 560\n19460 quit\n' if args.continue_campaign else f'{limit+5} quit\n')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(home), TMPDIR=str(home),
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='200', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SOAK_END=str(limit), RA2_NATIVE_UNCAPPED='1',
               MO_MISSION_ID='AGARDENER', MO_DIFFICULTY='0', MO_ACTION_LOG='1', MO_CREW_LOG='1',
               RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_DIALOG_LOG='1',
               RA2_NATIVE_ORDERS=cmds, RA2_NATIVE_CRASH_TRACE='1',
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    cmd = [binary, '--data-dir', game, '--write-dir='+str(home/'w'), '--input-script='+str(script),
           '--run-to=never' if args.continue_campaign else '--run-to=soak-end',
           '--run-seconds=480', '--game-args=-noaudio -CD.']
    with (home/'run.log').open('w') as log:
        subprocess.run(cmd, env=env, cwd='/', stdout=log, stderr=subprocess.STDOUT,
                       timeout=520, check=True)
    assert sha256(binary.read_bytes()).hexdigest() == digest
    trace = (home/'run.log').read_text(errors='replace')
    assert 'mo-level player 0 cpu 2' in trace
    verify(trace)
    if args.continue_campaign:
        assert 'harness-scenario APANIC.MAP' in trace and 'harness-order 19400 scenario: 1' in trace
        print('PASS continued from The Gardener into Panic Cycle')

if __name__ == '__main__':
    main()
