# SPDX-License-Identifier: GPL-3.0-or-later
"""Defend Singapore in unmodified Soviet 17 on Easy with ordinary player orders.

Run with the workspace Python. The default is the installed, native Mac app.
The harness observes the engine's actual win/loss flags at the end of each
simulation tick. This strategy uses the normal frame 28,800 game save and
a new process to complete the defense. It never enters score-screen test mode or advances a trigger.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile
import shutil

from content import Mix, data as original


here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app/Contents'


def check_assets(game):
    # The same mission exists in more than one expansion. Check the highest
    # priority version, including any potential loose map override.
    if any(p.name.lower() == 'sjugger.map' for p in game.iterdir()):
        raise ValueError('Loose map override in test data')
    for path in sorted(game.glob('expandmd*.mix'), reverse=True):
        scenario = Mix(path).get('SJUGGER.MAP')
        if scenario:
            if scenario != original('SJUGGER.MAP'):
                raise ValueError('Unexpected SJUGGER.MAP in ' + str(path))
            print('SJUGGER.MAP', path.name, 'SHA-256', sha256(scenario).hexdigest())
            break
    else:
        raise ValueError('No Juggernaut expansion data')
    for name in ['rules', 'ai', 'art']:
        if (game / (name+'md.ini')).read_bytes() != original(name+'mo.ini'):
            raise ValueError('Unexpected game data for ' + name)


def strategy():
    """Relocate to the ore field and rotate reserves through the Congress."""
    clicks = [(1, 'move 314 300')]
    orders = [
        '+2500/3500 list', '+20000/1200 list', '+30400/650 list',
        '+500/1000 money', '+1400/1000 view',
        '1470 moveplayer SMCV all 136 74', '2670 deploy SMCV',
        '3270 select NACNST 0', '3274 centermap', '3330 where NACNST',
        '5810 clickplayer SENGINEER 0 CAOILD 120 31',
        '5900 clickplayer SENGINEER 1 CAOILD 94 48',
        '6210 moveplayer MOTOR all 148 91', '6250 moveplayer DESO all 135 88',
        '7450 select NAREFN 0', '7470 centermap',
        '26640 select NAREFN 0', '26650 centermap',
    ]

    def click(t, point):
        clicks.extend([(t-14, 'move '+point), (t, 'click '+point)])

    def train(t, kind, count, step):
        clicks.extend((t+i*step, 'click @cameo='+kind) for i in range(count))

    def build(t, ready, kind, sites):
        click(t, '@cameo='+kind)
        click(ready, '@cameo='+kind)
        if len(sites) == 1:
            clicks.extend([(ready+17, 'move '+sites[0]), (ready+50, 'click '+sites[0])])
        else:
            for i, site in enumerate(sites):
                click(ready+35+i*35, site)

    def park(t, ready, kind, sites):
        click(t, '@cameo='+kind)
        click(ready, '@cameo='+kind)
        for i, (x, y) in enumerate(sites):
            at = ready+35+i*17
            clicks.extend([(at-8, f'move @={x},{y}'), (at, f'click @={x},{y}')])
        clicks.extend([(at+14, 'move 317 294'), (at+40, 'rclick 317 294'), (at+54, 'dump')])

    # Move the construction yard before deploying. Use ordinary sidebar clicks
    # and nearby alternative building sites in case a tank is still passing.
    click(3520, '@tab=0')
    build(3580, 4660, 'NAREFN', ['493 273'])
    build(4780, 5160, 'NAPOWR', ['155 225'])
    build(5280, 5570, 'NAHAND', ['72 181', '108 158', '201 287', '227 273'])
    build(5840, 6960, 'NAWEAP', ['501 358', '510 382', '440 382', '536 400'])
    park(7160, 7760, 'NAPRIS', [
        (142,68), (143,69), (142,67), (143,68), (144,68), (141,68), (141,67), (140,67),
    ])
    click(8020, '@tab=3')
    train(8070, 'HARV', 3, 44)
    train(8230, 'SCAR', 19, 27)
    click(8780, '@tab=2')
    train(8820, 'FLAKT', 34, 23)
    click(9690, '@tab=0')
    park(9760, 10140, 'NAPOWR', [
        (143,66), (145,67), (144,68), (142,65), (140,66), (137,71),
        (145,70), (145,69), (146,69), (146,68),
    ])
    sites = [
        (144,71), (145,70), (145,68), (142,65), (143,65), (141,65),
        (140,65), (139,66), (138,66), (135,71), (136,71), (144,66),
        (146,71), (143,72), (139,75), (141,76), (139,77), (137,77),
        (136,78), (134,75), (133,75), (132,75), (132,77), (133,78),
    ]
    for i in range(4):
        park(10460+i*677, 10756+i*677, 'NAHAND', (sites[i*5:]+sites[:i*5])[:14])

    # Supply both the refinery and Congress. Save a reserve of engineers
    # for the final defense and use the maintenance field over the refinery.
    click(13280, '@tab=2')
    for job in [
        (13330, 'SENGINEER', 29, 23), (14060, 'SHOCK', 47, 24),
        (15250, 'E2', 112, 19), (17400, 'FLAKT', 125, 22),
        (20180, 'E2', 79, 21), (21900, 'SHOCK', 49, 26),
        (23200, 'FLAKT', 75, 23), (24980, 'E2', 81, 21),
    ]:
        train(*job)
    click(26760, '@tab=1')
    click(26816, '@cameo=MaintenanceSpecial')
    click(26880, '@NAREFN')
    click(26940, '@tab=2')
    for t in range(26990, 48320, 2370):
        train(t, 'E2', 49, 21)
        train(t+1050, 'FLAKT', 35, 22)
        train(t+1845, 'SENGINEER', 12, 23)
        train(t+2140, 'SHOCK', 8, 22)
    clicks.extend((t, 'dump') for t in [
        7720, 8420, 9410, 13220, 15340, 18400, 24600, 26950, 29600, 33450, 36600, 40500,
    ])

    def move(t, kind, x, y, index='all'):
        orders.append(f'{t} moveplayer {kind} {index} {x} {y}')

    def squads(t, groups):
        for i, (kind, x, y) in enumerate(groups):
            move(t+i*35, kind, x, y)

    def spread(t, kind, positions, count):
        for i in range(count):
            move(t+i*9, kind, *positions[i % len(positions)], index=i)

    def attack(t, kind, enemy, x, y, radius, index='all'):
        orders.append(f'{t} clickplayer {kind} {index} {enemy} {x} {y} {radius}')

    # Split the arriving armor among the western and southeastern approaches.
    for point in [
        (9200,'SCAR',143,84), (13020,'FLAKT',141,86), (13042,'SCAR',145,87),
        (13057,'HTNK',148,89), (13068,'HCAN',139,86), (16100,'SCAR',149,87),
        (16140,'FLAKT',146,85), (16170,'SHOCK',140,89), (16210,'SENGINEER',141,79),
        (16300,'MOTOR',145,89), (16400,'TNKKIL',137,85), (16500,'MAMM',142,86),
        (16600,'E2',139,86),
    ]:
        move(*point)
    for i, t in enumerate(range(14900,50800,1360)):
        move(t, 'E2', *[(141,87),(143,84),(138,86),(140,87)][i%4])
    for t in [17900,21000,25200,26300]:
        squads(t, [('E2',135,73),('SCAR',139,69),('FLAKT',137,70)])
    squads(18100, [('CTNK',141,88),('SENGINEER',143,81),('HTNK',145,89),
                   ('SHOCK',140,87),('E2',137,89)])
    screen = [(143,85),(138,86),(138,78),(146,83),(141,88),(138,74),(143,71)]
    spread(18710, 'SCAR', [(144,79), (143,84), *screen[1:]], 32)
    squads(19500, [('MAMM',145,85),('TNKKIL',137,85),('E2',138,86),('MOTOR',134,82),
                   ('HTNK',145,88),('FLAKT',140,87)])
    for t in [20200,23300,25600,31300,34200,37100,40300]:
        spread(t, 'FLAKT', [(137,86),(143,85),(142,80),(139,77),(142,87),(138,85)], 20)
    squads(22100, [('SHOCK',141,88),('EMPR',140,78),('FLAMER',139,84),('SENGINEER',143,80)])
    for t in [23000,30800,34900,38900,42800]:
        spread(t, 'SCAR', screen, 23)
        spread(t+230, 'HTNK', [(144,85),(147,81),(143,76),(143,88),(138,86),(136,82)], 16)
        move(t+420, 'FLAKT', 142,83)
        move(t+450, 'SHOCK', 139,86)
        move(t+485, 'FLAMER',141,78)
        move(t+500, 'SENGINEER',142,80)
    squads(25300, [('EMPR',138,77),('CTNK',138,86),('HTK',139,77),('HCAN',138,83)])

    # Intercept the northern raid before it reaches the rear power station.
    for t, targets in [
        (27120,[('FLAKT','SHADOW',137,66),('SCAR','SHADOW',137,66),
                ('HTNK','DRIL',139,66),('SHOCK','DRIL',147,66),('HTK','HARP',138,60),
                ('EMPR','LTNK',129,61),('E2','GHOST',128,67),('FLAMER','GHOST',128,67)]),
        (27240,[('FLAKT','HARP',138,60),('SCAR','HARP',138,60),
                ('HTNK','YTNK',129,62),('SHOCK','LTNK',129,61),('HTK','SHADOW',137,65),
                ('EMPR','GHOST',128,67),('E2','GHOST',128,67),('FLAMER','GHOST',128,67)]),
        (27410,[('FLAKT','HARP',138,60),('SCAR','HARP',138,60),
                ('HTNK','ENFO',130,67),('SHOCK','LTNK',129,61),('HTK','SHADOW',137,65),
                ('EMPR','GGI',128,67),('E2','GHOST',128,67),('FLAMER','GHOST',128,67)]),
    ]:
        for i, target in enumerate(targets):
            attack(t+14*i, *target, radius=11)
    squads(27560, [('SENT',145,84),('VOLKOV',144,83),('CHITZ',138,80),('APOC',142,83),
                   ('FLAKT',139,74),('HTNK',134,74),('HTK',134,75),('SHOCK',135,73),
                   ('SCAR',140,74),('EMPR',143,72),('SENGINEER',143,79)])
    for t in [28900,31400]:
        spread(t, 'EMPR', [(137,80),(137,84),(139,86),(141,86),(144,86),(145,84),
                           (145,80),(142,79),(140,79),(138,78),(146,82),(143,87)], 12)
    squads(29900, [('APOC',135,83),('SENT',142,84),('DESO',135,81),
                   ('BOREK',137,86),('FLAMER',135,84)])
    squads(31200, [('MORALES',139,81),('VOLKOV',136,80),('SCHP',138,83)])
    squads(32500, [('SENT',145,84),('FLAKT',143,85),('FLAMER',144,85),('SHOCK',143,84),
                   ('DESO',144,80),('APOC',144,88),('VOLKOV',143,85),('SCHP',146,82)])
    # Order engineers to the Congress itself. Native action selection handles
    # damage, planted bombs, and full health. Retarget enemy artillery locally.
    for i, t in enumerate(range(28100,52000,60)):
        attack(t, 'SENGINEER', 'CASING', 141,82,5, index=i%3)
    for t in range(28400,52200,395):
        for j, (unit, enemy) in enumerate([
            ('SCHP','HOWI'),('MORALES','ENFO'),('CHITZ','GHOST'),('CTNK','V3'),
            ('SENT','ZEP2'),('HTK','ZEP2'),('TNKKIL','BLZZ'),('APOC','MARA'),('HCAN','TELE'),
        ]):
            attack(t+11*j,unit,enemy,141,82,18)
    for t in range(31000,52600,720):
        attack(t, 'EMPR','MARA',146,84,12,index=0)
        attack(t+17, 'EMPR','TELE',142,80,15,index=1)
        attack(t+41, 'SCHP','V3',141,82,17)

    # Let air defenses engage the Kirovs from near Congress, while Buratinos
    # counter the western howitzers. Keep reserve vehicles by the power plants.
    for t in (31010, 32670, 35550, 38460, 42540, 47720):
        for i,(kind,x,y) in enumerate([
            ('JTNK',137,84), ('APOC',139,85), ('TNKKIL',136,86),
            ('BURA',138,84), ('CTNK',136,84), ('BOREK',139,86),
            ('SHK',138,83), ('SDRN',141,84),
        ]):
            orders.append(f'{t+11*i} moveplayer {kind} all {x} {y}')
    for t in range(31540,51900,349):
        orders.append(f'{t} clickplayer BURA all HOWI 130 92 13')
    for t in range(32050, 51850, 947):
        orders.extend([f'{t} clickplayer EMPR 0 HOWI 130 92 11',
                       f'{t+17} clickplayer EMPR 1 HOWI 130 92 11'])
    for t in range(32000,35100,200):
        orders.append(f'{t} clickplayer FLAKT all ZEP2 141 82 7')
    # Rotate a platoon toward the flanking assault on the rear refinery.
    for t in [35060, 36200, 37300, 38340]:
        for i in range(24):
            x,y = [(138,71),(143,71),(140,70),(135,73)][i%4]
            orders.append(f'{t+5*i} moveplayer FLAKT {i} {x} {y}')
        for i,(kind,enemy) in enumerate([
            ('SCAR','SHADOW'),('HTNK','DRIL'),('SENT','HARP'),('CTNK','YTNK'),
            ('TNKKIL','SHADOW'), ('HTK','HARP'), ('MORALES','ENFO'),
        ]):
            orders.append(f'{t+137+11*i} clickplayer {kind} all {enemy} 139 67 14')
    orders.sort(key=lambda x: (int(x.split()[0].split('/')[0]) if not x.startswith('+') else -1, x))
    return orders, sorted(clicks)


def defense():
    """Resume the saved position with extra armor and a guard at the hospital."""
    orders, clicks = strategy()
    orders = [o for o in orders if not o.startswith('+') and int(o.split()[0]) > 28800
              and (int(o.split()[0]) < 30000 or 'moveplayer FLAKT' not in o)]
    clicks = [c for c in clicks if c[0] > 28800 and c[1] == 'dump']

    def tab(t, n):
        clicks.extend([(t-14, f'move @tab={n}'), (t, f'click @tab={n}')])

    def train(t, kind, count, step):
        clicks.extend((t+i*step, f'click @cameo={kind}') for i in range(count))

    tab(28880, 3)
    train(28940, 'HTNK', 24, 26)
    tab(29610, 2)
    for t in range(29690,50000,2170):
        train(t, 'FLAKT', 26, 22)
        train(t+600, 'SHOCK', 26, 23)
        train(t+1240, 'SENGINEER', 21, 24)
        train(t+1770, 'FLAKT', 15, 24)
    for t in [29150,31700,32800,34500,35500,36400,37700,39200]:
        for i in range(46):
            x,y = [(132,69),(134,70),(136,72),(141,70),(143,71),(141,67)][i%6]
            orders.append(f'{t+5*i} moveplayer FLAKT {i} {x} {y}')
        for i in range(11):
            x,y = [(132,69),(136,71),(138,73),(140,71)][i%4]
            orders.append(f'{t+251+5*i} moveplayer HTNK {i} {x} {y}')
        for i in range(11):
            x,y = [(132,69),(137,69),(141,70),(137,73)][i%4]
            orders.append(f'{t+331+5*i} moveplayer SHOCK {i} {x} {y}')
    for t in [35170,35340,35650,36040,36210,36500]:
        orders.append(f'{t} clickplayer SENGINEER 4 CAFHOSP 131 66 3')
    for t in [36400,40700,43500,46400,48700,50700]:
        orders += [f'{t} moveplayer FLAMER all 139 82', f'{t+90} moveplayer HTNK all 139 80',
                   f'{t+41} moveplayer VOLKOV all 137 80', f'{t+160} moveplayer SHOCK all 143 84',
                   f'{t+190} moveplayer EMPR all 141 79', f'{t+210} moveplayer FLAKT all 141 82',
                   f'{t+244} moveplayer SENGINEER all 141 79']
    # Direct selections and clicks use session-relative times. Repeated
    # telemetry queries use the running campaign clock.
    orders.sort(key=lambda o:(int(o.split()[0]), o))
    commands = ['+28801/500 list']
    for cmd in orders:
        frame, action = cmd.split(' ', 1)
        commands.append(f'{int(frame)-28800} {action}')
    return commands, [(1,'move 316 300')] + [(t-28800,cmd) for t,cmd in sorted(clicks)]


def run(exe, game, limit, seed, batch=False, opening=None):
    check_assets(game)
    folder = Path(tempfile.mkdtemp(dir=here, prefix='jugger05-'))
    print('Log', folder / 'run.log', flush=True)
    print('Executable SHA-256', sha256(exe.read_bytes()).hexdigest(), flush=True)
    orders, clicks = strategy() if opening is None else defense()
    if len(orders) >= 2048:
        raise ValueError('Harness order limit exceeded')
    for cmd in orders:
        if not re.fullmatch(r'\+\d+/\d+ (list|money|view)|\d+ (deploy|moveplayer|clickplayer|where|list|select|centermap)\b[\w ]*', cmd):
            raise ValueError('Unexpected harness order ' + cmd)
    if not all(re.fullmatch(r'(move|click|rclick|dump)( @?[a-zA-Z0-9=, ]+)?', cmd) for _,cmd in clicks):
        raise ValueError('Unexpected sidebar or map input')
    (folder / 'orders').write_text('; '.join(orders))
    script = folder / 'play.script'
    script.write_text(''.join(f'{t} {action}\n' for t, action in clicks) + f'{limit+100} quit\n')
    records = [f'{file.name} SHA-256 {sha256(file.read_bytes()).hexdigest()}'
               for file in [exe, Path(__file__), folder / 'orders', script]]
    records.append(f'Easy seed {seed}, batch rendering {batch}')
    (folder / 'provenance.txt').write_text('\n'.join(records)+'\n')
    # Start with a new profile and clean process environment on each launch.
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='500', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_SEED=str(seed), RA2_NATIVE_SOAK_END=str(limit),
               RA2_NATIVE_UNCAPPED='1', MO_MISSION_ID='SJUGGER', MO_DIFFICULTY='0', MO_ACTION_LOG='1', MO_FOUNDATION_LOG='1', MO_REPAIR_LOG='1', MO_EVENT_LOG='1', MO_ACADEMY_LOG='1', MO_SPREAD_LOG='1',
               RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_ORDERS='; '.join(orders),
               RA2_NATIVE_CRASH_TRACE='1', RA2_NATIVE_SAVE_AT='28800,JUGGER.SAV',
               RA2_NATIVE_WINDOW_DUMP=str(folder/'win'), RA2_NATIVE_WINDOW_DUMP_MS='999999',
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    if opening is not None:
        (folder / 'w').mkdir()
        source = opening / 'w/JUGGER.SAV'
        copy = folder / 'w/JUGGER.SAV'
        shutil.copyfile(source, copy)
        if source.read_bytes() != copy.read_bytes():
            raise ValueError('Campaign checkpoint changed during copy')
        for key in ['RA2_NATIVE_SAVE_AT','RA2_NATIVE_SOAK_SEED','MO_MISSION_ID','MO_DIFFICULTY','MO_EVENT_LOG']:
            env.pop(key)
        env['MO_SAVE_LOG'] = '1'
    if batch:
        env['MO_TEST_RENDER_BATCH'] = '1'
    cmd = [exe.resolve(), '--data-dir', game.resolve(), '--write-dir=' + str(folder / 'w'),
           '--input-script=' + str(script), '--run-to=soak-end', '--run-seconds=2200',
           '--game-args=-noaudio -CD.']
    if opening is not None:
        cmd.append('--load-save=JUGGER.SAV')
    with (folder / 'run.log').open('w') as log:
        subprocess.run(cmd, env=env, cwd='/', stdout=log, stderr=subprocess.STDOUT,
                       timeout=2250, check=True)
    with (folder / 'provenance.txt').open('a') as manifest:
        for file in [folder / 'run.log', *(folder / 'w').glob('*.SAV')]:
            manifest.write(f'{file.name} SHA-256 {sha256(file.read_bytes()).hexdigest()}\n')
    return folder


def check(opening, continuation):
    before = (opening / 'run.log').read_text(errors='replace')
    after = (continuation / 'run.log').read_text(errors='replace')
    marker = 'harness-save: frame 28800: saved JUGGER.SAV'
    if marker not in before:
        raise ValueError('Missing campaign checkpoint')
    if (opening / 'w/JUGGER.SAV').read_bytes() != (continuation / 'w/JUGGER.SAV').read_bytes():
        raise ValueError('Unexpected checkpoint file')
    if 'resume: loaded' in before or re.findall(r'^scenario: starting (\S+)',before,re.M) != ['SJUGGER.MAP']:
        raise ValueError('Unexpected opening scenario')
    if 'scenario: starting' in after or re.findall(r'^resume: loaded (\S+)',after,re.M) != ['JUGGER.SAV']:
        raise ValueError('Expected a fresh process loading the same checkpoint')
    if 'harness-order +28801 list:' not in after:
        raise ValueError('Unexpected continuation frame')
    # For a previously played opening, consider only events through its save.
    # All subsequent objectives must have occurred in the loaded game.
    trace = before[:before.index(marker)+len(marker)] + '\n' + after
    if re.search(r'force-end:|unmatched id|unrecovered|signal \d|crash:',trace,re.I):
        raise ValueError('Abnormal game run')
    if 'mo-level player 0 cpu 2' not in trace:
        raise ValueError('Expected Easy campaign difficulty')
    if not re.search(r'^harness-view .* locked 0 zoom .* frame 1400$', trace, re.M):
        raise ValueError('Player did not receive control after the introduction')
    if '[LOSE]Congress_Destroyed' in trace:
        raise ValueError('Congress was destroyed')
    end = re.search(r'^soak-end SJUGGER\.MAP (\w+) at frame (\d+)$', trace, re.M)
    if not end or end[1] != 'won':
        raise ValueError(end[0] if end else 'Missing game result')
    for name in ['NACNST', 'NAHAND', 'NAPOWR', 'NAPRIS', 'NAREFN', 'NAWEAP']:
        if not re.search(r'^harness-list h3p '+name+r' r6 s[1-9]\d* @1\d\d,\d+ ', trace, re.M):
            raise ValueError('Missing deployed base building ' + name)
    steps = {key: int(t) for t, key in re.findall(r'^soak-trigger (\d+) gone (\d+) ', trace, re.M)}
    # A game ending can clear other triggers too. Require both natural
    # countdowns, ordered milestones and the objective completion itself.
    ids = ['01000004', '01000117', '01000130', '01000529', '01000650',
           '01001278', '01001341', '01001604', '01001606', '01001610']
    if not set(ids).issubset(steps):
        raise ValueError('Missing objective triggers ' + str(sorted(set(ids)-steps.keys())))
    times = [steps[key] for key in ids]
    if times != sorted(set(times)) or times[-1] > int(end[2]):
        raise ValueError('Unexpected objective sequence ' + str(times))
    if times[3]-times[2] < 17849 or times[7]-times[6] < 22499 or times[-1]-times[8] < 149:
        raise ValueError('Incomplete preparation, defense or departure sequence')
    if not re.search(r'^harness-order 2670 deploy SMCV: 1$', trace, re.M):
        raise ValueError('Failed to deploy the player MCV')
    if not re.search(r'^mo-academy f\d+ h3 CAACAD -> SHOCK rank 1\.000$', trace, re.M):
        raise ValueError('No trained Shock Trooper received the academy bonus')
    if not re.search(r'^harness-order 1470 moveplayer SMCV all 136 74: 1$', trace, re.M):
        raise ValueError('Failed to relocate the MCV')
    if len(re.findall(r'^harness-order \d+ moveplayer [^:]+: [1-9]\d*$', trace, re.M)) < 20:
        raise ValueError('Missing troop movement orders')
    return int(end[2])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--binary', type=Path, default=app / 'MacOS/MentalOmega')
    cli.add_argument('--data-dir', type=Path, default=app / 'Resources/Game')
    cli.add_argument('--limit', type=int, default=55500)
    cli.add_argument('--seed', type=int, default=1)
    cli.add_argument('--batch', action='store_true', help='Batch rendering on the dummy display')
    cli.add_argument('--opening',type=Path,help='Reuse an existing opening recording and its JUGGER.SAV')
    cli.add_argument('--opening-binary',type=Path,help='Optional separate executable for the opening')
    args = cli.parse_args()
    start = args.opening or run(args.opening_binary or args.binary, args.data_dir, 28802, args.seed, args.batch)
    end = run(args.binary, args.data_dir, args.limit, args.seed, args.batch, start)
    result = check(start,end)
    print('PASS Juggernaut won on Easy, Congress defended at frame', result)
