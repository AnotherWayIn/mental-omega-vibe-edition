# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise original mission objectives with player input on unmodified maps.

Taciturn stops after the spy is found and starts fleeing. Road to Nowhere
requires a real victory unless --defense-checkpoint explicitly stops play
at the start of the final wave.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
from solo_app import selected_app

here = Path(__file__).resolve().parent
app = selected_app()/'Contents'

# Frame, deployed unit type, index, relative destination. The two repair
# drones cover one launcher each. Move tanks and infantry to both flanks.
DEFENSE = [
    (570, 'SDRN', 0, -8, 0), (576, 'SDRN', 1, 3, 2),
    (582, 'HTNK', 3, 15, 2), (588, 'HTNK', 4, 16, 0),
    (596, 'SHK', 1, 14, 18), (604, 'YURI', 3, 10, 0),
    (610, 'HTNK', 8, -22, -1), (616, 'YURI', 1, -6, -1),
    (620, 'SHK', 2, -13, -1), (626, 'SHK', 4, -7, -4),
    (634, 'SCAR', 1, -15, -1),
]


def commands():
    orders = []
    for frame, kind, index, dx, dy in DEFENSE:
        orders.extend([f'{frame} select {kind} {index}', f'{frame + 2} go {dx} {dy}'])
    # Deploy the mobile factory, centre the western post and move the Tesla
    # Troopers onto the road just outside the wall. The selected group is
    # led by the most recently trained trooper near the barracks.
    orders.extend(['1650 deploy MWF', '3610 select HTNK 0', '3612 centermap',
                   '5755 select SHK all', '5757 go -31 -9',
                   '11150 select TTNK all', '11155 go -15 11',
                   '14500 select WOLF all', '14505 go -7 18',
                   '16400 select FLAMER all', '16405 go -29 -8',
                   '16550 select FLAKT all', '16555 go -29 -6',
                   '16800 select SENT all', '16805 go -21 16',
                   '17000 select YURI all', '17005 go -23 -7',
                   '17800 select WOLF all', '17805 go -38 -17',
                   '18000 select DESO all', '18005 go -22 -4',
                   '18150 select E2 all', '18155 go -28 -10',
                   '18350 select TTNK all', '18355 go -2 5',
                   '18500 select SDRN 0', '18505 go -35 -10',
                   '18800 select HTNK all', '18805 go -2 1',
                   '19200 select SCAR all', '19205 go -37 -8'])
    return orders


def sidebar():
    # Default 800x600 campaign UI, troop tab. Train Tesla Troopers first,
    # then Pyros and Flak Troopers. The mission supplies the barracks and funds.
    return (''.join(f'{t} click 748 351\n' for t in range(720, 1660, 28)) +
            ''.join(f'{t} click 684 351\n' for t in range(5150, 5980, 32)) +
            ''.join(f'{t} click 748 253\n' for t in range(10000, 11000, 28)))


def check_orders(trace):
    if re.search(r'force-end:|unrecovered|signal \d|crash:', trace, re.I):
        raise ValueError('Abnormal or forced game end')
    if 'scenario: starting SROAD.MAP' not in trace or not re.search(
            r'^harness-view .* locked 0 .* frame 530$', trace, re.M):
        raise ValueError('Mission control was unavailable before the first move')
    for order in commands():
        if not re.search(r'^harness-order ' + re.escape(order) + r': [1-9]\d*$', trace, re.M):
            raise ValueError(f'Missing player order {order}')
    if trace.count('harness-go 1 units ') < len(DEFENSE):
        raise ValueError('One or more movements did not select an owned unit')
    group = re.search(r'^harness-go (\d+) units -31,-9$', trace, re.M)
    if not group or int(group[1]) < 40:
        raise ValueError('Expected at least 40 Tesla Troopers in the western movement order')


def check_defense(trace):
    check_orders(trace)
    if 'soak-trigger 21436 gone 01000221 [ATTACK]/x51. FINAL WAVE START' not in trace:
        raise ValueError('The final wave did not start on time')
    marker = 'harness-order +21550 units ICBM: 2'
    preceding, found, _ = trace.partition(marker)
    launchers = re.findall(r'^harness-units ICBM @(\d+,\d+).*? limbo 0 .*? s(\d+) ',
                           '\n'.join(preceding.splitlines()[-2:]), re.M)
    if not found or launchers != [('108,101', '900'), ('147,112', '900')]:
        raise ValueError('Both launchers must survive at full strength')


def check(trace, checkpoint=False):
    result = re.search(r'^soak-end SROAD\.MAP (\w+) at frame (\d+)$', trace, re.M)
    if not result:
        raise ValueError('No engine result')
    if checkpoint:
        if result[1] != 'played' or result[2] != '21570':
            raise ValueError(result[0])
        check_defense(trace)
        return int(result[2])
    if result[1] != 'won':
        raise ValueError(result[0])
    check_orders(trace)
    return check_launch(trace)


def check_launch(trace):
    """Check the terminal mission events independently of the chosen tactics."""
    results = re.findall(r'^soak-end SROAD\.MAP (\w+) at frame (\d+)$', trace, re.M)
    if len(results) != 1 or results[0][0] != 'won':
        raise ValueError('Expected exactly one victory')
    if re.search(r'force-end:|unrecovered|signal \d|crash:', trace, re.I):
        raise ValueError('Abnormal or forced game end')
    victory = int(results[0][1])
    # Victory and defeat both clear the other branch's triggers. Require
    # the three distinct timestamps of the actual countdown and departure.
    events = {key: int(frame) for frame, key in re.findall(
        r'^soak-trigger (\d+) gone (\d+) ', trace, re.M)}
    if not (27435 <= events.get('01000092', 0) < events.get('01000094', 0)
            < events.get('01000099', 0) <= victory):
        raise ValueError('No completed launch sequence')
    return victory


def check_spy(trace):
    if re.search(r'force-end:|unrecovered|signal \d|crash:', trace, re.I):
        raise ValueError('Abnormal or forced game end')
    sequence = [
        r'^scenario: starting ETACI\.MAP$',
        r'^soak-trigger \d+ gone 01000041 .*BattleControl',
        r'^harness-view .* locked 0 .* frame 1280$',
        r'^soak-trigger \d+ gone 01000046 .*Obj1 Initial',
        r'^harness-select YURI all: 3$',
        r'^harness-go 3 units 25,-50$',
        r'^soak-trigger \d+ gone 01000050 .*Find Spy at 11',
        r'^soak-trigger \d+ gone 01000052 .*Warning base',
        r'^harness-units VLADIMIRX .*team \[Spy\] 11 to 18 ',
        r'^soak-end ETACI\.MAP played at frame 2300$',
    ]
    for step in sequence:
        hit = re.search(step, trace, re.M)
        if not hit:
            raise ValueError(f'Missing checkpoint {step}')
        trace = trace[hit.end():]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=app / 'MacOS/MentalOmega')
    parser.add_argument('--data-dir', type=Path, default=app / 'Resources/Game')
    parser.add_argument('--mission', choices=['ETACI', 'SROAD'], default='ETACI')
    parser.add_argument('--defense-checkpoint', action='store_true',
                        help='Stop SROAD at the final wave and check both launchers, without claiming victory')
    args = parser.parse_args()
    if args.defense_checkpoint and args.mission != 'SROAD':
        parser.error('--defense-checkpoint requires --mission SROAD')
    folder = Path(tempfile.mkdtemp(dir=here, prefix=f'objective-{args.mission}-'))
    print('Log', folder / 'run.log', flush=True)
    script = folder / 'play.script'
    if args.mission == 'ETACI':
        # The initial briefing returns control around frame 1150. Walk the
        # three Adepts towards the base and wait for the first pursuit.
        script.write_text('2500 quit\n')
        orders = ['+1280 view', '1375 select YURI all', '1378 go 25 -50',
                  '2250 health', '2280 units VLADIMIRX']
        limit = 2300
    else:
        script.write_text(sidebar() + '29200 quit\n')
        orders = ['+530/5000 view', '+550/1500 units ICBM'] + commands()
        limit = 21570 if args.defense_checkpoint else 29000
    # Use a fresh environment so force-end and other test settings cannot
    # leak into the run. The soak milestone observes the game result.
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='250', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SOAK_END=str(limit), RA2_NATIVE_UNCAPPED='1',
               MO_MISSION_ID=args.mission, MO_DIFFICULTY='0', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_ORDERS='; '.join(orders), RA2_NATIVE_CRASH_TRACE='1',
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    cmd = [args.binary.resolve(), '--data-dir', args.data_dir.resolve(),
           '--write-dir=' + str(folder / 'w'), '--input-script=' + str(script),
           '--run-to=soak-end', '--run-seconds=420', '--game-args=-noaudio -CD.']
    with (folder / 'run.log').open('w') as log:
        subprocess.run(cmd, env=env, cwd='/', stdout=log, stderr=subprocess.STDOUT,
                       timeout=450, check=True)
    trace = (folder / 'run.log').read_text(errors='replace')
    if args.mission == 'ETACI':
        check_spy(trace)
        print('PASS Taciturn checkpoint, three Adepts found the spy and started the pursuit')
    elif args.defense_checkpoint:
        check(trace, checkpoint=True)
        print('PASS Road to Nowhere checkpoint, both launchers at full health entering the final wave')
    else:
        frame = check(trace)
        print('PASS Road to Nowhere won on Easy at frame', frame)


if __name__ == '__main__':
    main()
