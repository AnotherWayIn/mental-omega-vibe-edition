#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the sprite comparison using supplied Mac bundles, one isolated match at a time."""
import argparse
from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image

from verify_sprites import SETTINGS, require, verify
from diagnostics.artwork import PORT
from game_session import one_match

EXE = Path("Contents/MacOS/MentalOmega")

INI = """[Video]
ScreenWidth=800
ScreenHeight=600
AllowHiResModes=yes
[MultiPlayer]
Side=UnitedStates
SideEx=-1
GameMode=1
[Skirmish]
GameMode=1
ScenIndex=4
TechLevel=2
SuperWeaponsAllowed=no
GameSpeed=0
Credits=10000
UnitCount=10
Slot01=4,3,-2
Slot02=3,-2,-2
MCVRepacks=no
CratesAppear=no
"""
CELLS = [(78,96),(-78,96),(143,26),(-143,26),(146,-12),(-146,-12),(65,-76),(-65,-76),(14,112)]
SCRIPT = '\n'.join([
    'd1+1500 move 300 400','d1+2900 click @ctl=1667',
    'd2+2700 click @ctl=1401','d3+3200 click @ctl=1559','5 move 315 370',
    '120 click @tab=0','126 move 315 370','144 click @cameo=GAPILE',
    '152 move 315 370','650 click @tab=0','675 click @cameo=GAPILE',
    *(f'{690+6*i} click @unit=GACNST/{x},{y}' for i,(x,y) in enumerate(CELLS)),
    '747 rclick @unit=GACNST/156,90','795 click @tab=2','816 move 315 370',
    '950 dump','1000 click @cameo=E1','1160 quit',''])
ORDERS = ('15 scenario; 20 list; 30 deploy AMCV; 100 list; 115 money; '
          '920 list; 990 money; 1120 list; 1130 money')


def plan(root, exe, digest):
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(root), TMPDIR=str(root),
               RA2_NATIVE_SETTINGS=str(root/'settings'), RA2_NATIVE_NO_RELAUNCH='1',
               RA2_NATIVE_TEST_LAN_LOOPBACK='1', RA2_NATIVE_IPX_PORT='49530', SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_LOG_STDERR='1', RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_SOAK='25', RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SOAK_SPEED='0',
               RA2_NATIVE_ORDERS=ORDERS, RA2_NATIVE_SCRIPT_AS_USER='1', RA2_NATIVE_DIALOG_LOG='1',
               RA2_NATIVE_MSG_LOG='1', MO_GRAPHICS='modern', MO_DISPLAY_MODE='auto', MO_ERA_LOG='1',
               MO_CONTROL_LOG='1', MO_CONSOLE_LOG='1', MO_EVA_LOG='1', MO_TAB_TRACE='1',
               RA2_NATIVE_WINDOW_SIZE='1152x720', RA2_NATIVE_USABLE_POINTS='1440x900',
               RA2_NATIVE_WINDOW_DUMP=str(root/'shot'), RA2_NATIVE_WINDOW_DUMP_LOG='1',
               RA2_NATIVE_WINDOW_DUMP_MS='999999', MO_PRESENT_TIMING='1', MO_METAL_TIMING='1',
               RA2_NATIVE_ENHANCEMENTS='vsync=on', MO_WINDOW_STATS='1')
    argv = [str(exe),'--data-dir',str(exe.parents[1]/'Resources/Game'),'--write-dir='+str(root/'w'),
            '--input-script='+str(root/'input.script'),'--game-args=-CD.','--run-to=never','--run-seconds=170']
    return dict(sha256=digest, ini=INI, script=SCRIPT, env=env, argv=argv)


def purchases(text):
    require([int(n) for n in re.findall(r'^click .*? id (-?\d+)$',text,re.M)][:3] == [1667,1401,1559]
            and 'mo-era: match 2 mission 0' in text and 'scenario: starting borderorder.yrm' in text
            and 'harness-order 30 deploy AMCV: 1' in text, 'Wrong menu path or game setup')
    for tick in (144,675,1000):
        for offset,kind in ((1,'down'),(2,'up')):
            require(f'mo-tab-sdl tick {tick+offset} source desktop {kind} ' in text,
                    f'Missing ordinary {kind} at {tick+offset}')
    require(re.findall(r'^mo-eva f(\d+) (?:constructed|produced) (\S+) ',text,re.M)
            == [('470','GAPILE'),('1056','E1')], 'Wrong build or delivery time')
    for tick,request in ((145,'Building'),(470,'ConstructionComplete'),(1056,'UnitReady')):
        require(f'mo-eva f{tick} request EVA_{request}\n' in text, 'Wrong announcement '+request)
    money = re.findall(r'^harness-money (\d+)\nharness-order (\d+) money: 1$',text,re.M)
    require(money == [('10000','115'),('9500','990'),('9380','1130')], 'Wrong production costs')
    snapshots = {}
    for before,tick in re.findall(r'(.*?)^harness-order (\d+) list: \d+$',text,re.M|re.S):
        snapshots[int(tick)] = Counter(re.findall(r'^harness-list h0p (\S+) .* @[1-9]\d+,[1-9]\d+ ',before,re.M))
    require([snapshots[t]['GAPILE'] for t in (100,920,1120)] == [0,1,1]
            and snapshots[1120]['E1'] == snapshots[920]['E1']+1, 'Missing paid placement or GI delivery')
    print('PASS menu, $500 barracks, $120 GI, build ticks, EVA requests and map delivery')


def capture_plan(folder, exe, case):
    with exe.open('rb') as stream:
        digest = file_digest(stream, 'sha256').hexdigest()
    data = plan(folder, exe, digest)
    mode, filter_name, _ = SETTINGS[case]
    data['env']['MO_GRAPHICS'] = mode
    if case == 'default':
        # Scripted matches bypass the native launcher. check_ui.sh exercises its
        # fresh profile reader. Leave all in-game enhancements at their defaults.
        del data['env']['RA2_NATIVE_ENHANCEMENTS']
    else:
        options = 'vsync=on,scaling=' + filter_name
        if mode == 'modern':
            options += ',hdvehicles=2,queuefive=on,menufill=backdrop,uisize=1.25'
        data['env']['RA2_NATIVE_ENHANCEMENTS'] = options
    if case == 'fullscreen':
        move = '5 move 315 370'
        data['script'] = data['script'].replace(move, move + '\n55 key cmd+Return', 1)
    return data


def capture(folder, exe, case):
    # Running tests elsewhere must not cause a second game to launch.
    check = subprocess.run(['/usr/bin/pgrep', '-x', EXE.name], stdout=subprocess.DEVNULL)
    require(check.returncode == 1, 'A game may already be open. No match started.')
    data = capture_plan(folder, exe, case)
    folder.mkdir(mode=0o700)
    (folder/'w').mkdir()
    (folder/'w/RA2MD.INI').write_text(data['ini'])
    (folder/'input.script').write_text(data['script'])
    (folder/'config.json').write_text(json.dumps(data, indent=2))
    with (folder/'run.log').open('xb') as out:
        subprocess.run(data['argv'], cwd=folder, env=data['env'], stdout=out,
                       stderr=subprocess.STDOUT, timeout=245, check=True)
    text = (folder/'run.log').read_text(errors='replace')
    require(PORT.findall(text) == [str(exe.parents[1])], 'Unexpected game data path')
    require('host: quitting' in text and 'mo-world: retrying' not in text and
            'mo-art: missing' not in text, 'Client failed or graphics fallback occurred')
    purchases(text)
    require(re.findall(r'^host: window dump (\d+)$', text, re.M) == ['0', '1'],
            'Missing in-game image or additional readback')
    frame = folder/'shot.1.bmp'
    target = folder/'game.png'
    subprocess.run(['/usr/bin/sips', '-s', 'format', 'png', frame, '--out', target],
                   check=True, stdout=subprocess.DEVNULL)
    with Image.open(target) as image:
        image.verify()
    for number in (0, 1):
        (folder/f'shot.{number}.bmp').unlink()
    print('Captured', case, target, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path, help='Previous 39.5 app bundle for the control')
    parser.add_argument('current', type=Path, help='Updated app bundle')
    parser.add_argument('output', type=Path, help='New local directory outside the checkout')
    args = parser.parse_args()
    root = args.output.resolve()
    before, after = [bundle.resolve(strict=True)/EXE for bundle in (args.previous, args.current)]
    require(before != after, 'Specify distinct bundles')
    for exe in (before, after):
        require(exe.is_file() and (exe.parents[1]/'Resources/Game').is_dir(), 'Invalid app bundle')
    require(not root.is_relative_to(Path(__file__).resolve().parents[3]),
            'Choose an output directory outside the source checkout')
    with one_match():
        root.mkdir(mode=0o700)
        for case in SETTINGS:
            capture(root/case, before if case == 'before' else after, case)
        verify(root)


if __name__ == '__main__':
    main()
