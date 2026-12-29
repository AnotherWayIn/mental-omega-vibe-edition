# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the visible Modern main menu across native Hide and Activate.

From NativeRetail:
    python3 -B mo/vibe39/diagnostics/menu_resume.py
    python3 -B mo/vibe39/diagnostics/menu_resume.py --click
    python3 -B mo/vibe39/diagnostics/menu_resume.py --check <printed-directory>

The first post-resume capture uses the host's periodic readback on a natural
present. A scripted dump itself calls redraw(), so use it only for the settled
baseline and the later confirmation. Check the submitted game image, not the
desktop. No input to other applications, persistent game profile or LAN peers.
With --click the game's SDL script opens Single Player and Skirmish, selects
1939 and 1945 on the rail, then quits from setup without starting a match.
"""
import argparse
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time
if __package__:
    from .window_helper import window_helper
else:
    from window_helper import window_helper


HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parent / 'dev35/private/Mental Omega Vibe Edition.app'
BUTTONS = {1667: 'Single Player', 1668: 'Internet', 1400: 'Network',
           1670: 'Movies & Credits', 1372: 'Options', 1006: 'Exit Game'}
# Real menu control centres and dialog-space rail marks (port/include/mo_era.hpp).
CLICKS = ('s1+8700 click @ctl=1667\n'
          'd2+2400 click @ctl=1401\n'
          'd3+2800 click 676 424\n'
          'd3+3400 click 691 424\n'
          'd3+4400 quit\n')
DUMP = re.compile(r'^input-script: t\d+ event 32863 .*?\n(?:[^\n]*\n)*?host: window dump (\d+)\n', re.M)
LAYOUT = re.compile(r'host: layout: menu 800x600 at the scale of 800x600: picture '
                    r'(-?\d+),(-?\d+) (\d+)x(\d+) in (\d+)x(\d+)')
CONTROL = re.compile(r'^mo-c (\d+) k2 \((\d+),(\d+),(\d+),(\d+)\) e([01]) .*?drop0 (.*)$', re.M)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def masks(path, layout, controls):
    """Measure visible glyphs independently from control metadata and button chrome."""
    data = path.read_bytes()
    offset, _, width, height, planes, bits = struct.unpack_from('<IIiiHH', data, 10)
    require(data[:2] == b'BM' and (planes, bits) == (1, 32) and width > 0 and height > 0
            and len(data) == offset + width*height*4, f'{path.name}: expected a complete 32-bit SDL BMP')
    left, top, pw, ph, ww, wh = layout
    density = width/ww
    require(abs(height/wh-density) < .01, f'{path.name}: different window scale')
    sx, sy = density*pw/800, density*ph/600
    result = {}
    for key, name in BUTTONS.items():
        x, y, w, h, enabled = controls[key]
        # mo_interface.inc uses a 13-point icon at x+9 and text at x+27.
        # Exclude the border, illuminated bar and neighbouring controls. Green
        # is the middle colour channel in either BGRA or RGBA. The Internet
        # control is deliberately disabled and uses a dimmer foreground.
        for part, x0, x1, threshold, minimum in (
                ('label', 26, w-6, 150 if enabled else 95, 75),
                ('icon', 6, 24, 110 if enabled else 85, 7)):
            xs = range(round(left*density+(x+x0)*sx), round(left*density+(x+x1)*sx))
            ys = range(round(top*density+(y+9)*sy), round(top*density+(y+h-9)*sy))
            require(0 <= xs.start < xs.stop <= width and 0 <= ys.start < ys.stop <= height,
                    f'{name} {part} outside the captured surface')
            lit = set()
            for row in ys:
                base = offset+4*((height-row-1)*width+xs.start)+1
                lit.update((row, xs.start+i) for i, green in enumerate(data[base:base+4*len(xs):4])
                           if green >= threshold)
            area = len(lit)/(sx*sy)
            require(minimum <= area <= (x1-x0)*(h-18)*.50,
                    f'{path.name}: {name} {part} absent or obscured ({area:.1f} lit logical pixels)')
            result[name, part] = lit
    return result


def check_clicks(tail):
    # USER32 logs ordinary button-down hit tests. Rail clicks are consumed
    # earlier, and MO_ERA_LOG reports only accepted changes on mouse-up.
    require(re.findall(r'^click .*? id (-?\d+)$', tail, re.M) == ['1667', '1401'],
            'Expected only Single Player and Skirmish control hits after restore')
    require(re.findall(r'^mo-era: choose (\d+) role (\d+)$', tail, re.M) == [('3', '1'), ('4', '1')],
            'Expected exactly two accepted solo settings, 1939 then 1945')
    require('mo-era: match ' not in tail and 'host: focus lost: pause' not in tail,
            'Gameplay started or focus was lost during the click test')
    # Require the correct dialog and live controls between each pair of hits.
    # A click log by itself is not evidence that its destination opened.
    patterns = [r'click .* id 1667', r'dialog shown #2 .*',
                r'mo-c 1684 k1 .* drop0 Single Player', r'mo-c 1401 k2 .* e1 .* drop0 Skirmish',
                r'click .* id 1401', r'mo-era: setup 1 single 10 host 10', r'dialog shown #3 .*',
                r'mo-c 1684 k1 .* drop0 Skirmish Game', r'mo-c 1450 k2 .* e1 .* drop0 Customize Battle']
    for level in (3, 4):
        patterns.extend([r'input-script: t\d+ event 1025 .*', r'input-script: t\d+ event 1026 .*',
                         rf'mo-era: choose {level} role 1'])
    patterns.extend([r'input-script: t\d+ event 256 .*', 'host: quitting'])
    for pattern in patterns:
        event = re.search('^'+pattern+'$', tail, re.M)
        require(event, f'Unexpected click sequence, missing {pattern}')
        tail = tail[event.end():]
    print('PASS post-activation Single Player → Skirmish → 1939 → 1945, quit from setup')


def verify(root, click=False):
    text = (root/'run.log').read_text(errors='replace')
    require('host: quitting' in text and not re.search(
        r'cannot read line|no point for|crash:|unrecovered|scenario: starting|mo-network: resumed battlefield', text),
        'Unexpected shutdown, script error or gameplay in the menu test')
    dialogs = re.findall(r'^dialog shown #(\d+)', text, re.M)
    require(dialogs == (['1', '2', '3'] if click else ['1']), f'Unexpected dialog sequence: {dialogs}')
    settled = text.index('reached menu-settled')
    dumps = list(DUMP.finditer(text))
    require(len(dumps) == 2 and dumps[0].start() > settled, 'Expected two settled scripted captures')
    lost = text.index('host: focus lost: pause', dumps[0].end())
    back = text.index('host: focus back: resume', lost)
    require(back < dumps[1].start(), 'Activation did not finish before the final capture')
    require('host: focus lost: pause' not in text[back:dumps[1].end()], 'Focus lost during restore')
    # The hide interval exceeds the periodic readback interval, so the first
    # unforced presentation following resume should itself have a BMP.
    natural = text[back:dumps[1].start()]
    first = re.search(r'^host: window dump (\d+)$', natural, re.M)
    require(first and 'mo-present ' not in natural[:first.start()],
            'No independent first repaint captured before the scripted redraw')
    captures = [int(dumps[0][1]), int(first[1]), int(dumps[1][1])]
    require(captures[0] < captures[1] < captures[2], 'Capture order was ambiguous')
    shown = {n: int(t) for n, t in re.findall(r'^mo-metal-shown (\d+) (\d+)$', text, re.M)}
    controls = {}
    for key, x, y, w, h, enabled, title in CONTROL.findall(text[:dumps[0].end()]):
        key = int(key)
        if key in BUTTONS:
            require(title == BUTTONS[key] and int(enabled) == int(key != 1668),
                    f'Unexpected caption or enabled state for button {key}: {title}')
            controls[key] = tuple(map(int, (x, y, w, h, enabled)))
    require(controls.keys() == BUTTONS.keys(), 'Missing main-menu control metadata')
    reference = None
    for stage, number in zip(('settled', 'first repaint', 'later'), captures):
        prefix, tail = text.split(f'host: window dump {number}\n', 1)
        layout = tuple(map(int, LAYOUT.findall(prefix)[-1]))
        # The host reads pixels just before presenting. Match the serial of
        # that particular swap, not a callback from a previous drawable.
        call, end, _ = tail.partition('mo-present ')
        ids = re.findall(r'^mo-metal-submit (\d+) ', call, re.M)
        require(end and len(ids) == 1 and shown.get(ids[0], 0) > 0,
                f'{stage}: captured frame was not confirmed by Metal')
        current = masks(root/f'shot.{number}.bmp', layout, controls)
        print(f'{stage}: shot.{number}.bmp, Metal {ids[0]} shown')
        if reference is None:
            reference = current
            continue
        for key, expected in reference.items():
            actual = current[key]
            overlap = len(expected & actual)/max(len(expected), len(actual))
            print(f'  {key[0]} {key[1]}: {overlap:.1%} glyph overlap')
            require(overlap >= (.75 if key[1] == 'label' else .55),
                    f'{stage}: changed or missing {key[0]} {key[1]}')
    print('PASS all six main-menu labels and icons visible on first repaint and later after Hide/Activate')
    if click:
        check_clicks(text[dumps[1].end():])


def exercise(app, click=False):
    exe = (app/'Contents/MacOS/MentalOmega').resolve(strict=True)
    root = Path(tempfile.mkdtemp(dir=HERE, prefix='menu-resume-'))
    print(root, flush=True)
    print('Executable SHA-256', hashlib.sha256(exe.read_bytes()).hexdigest(), flush=True)
    w = root/'w'
    w.mkdir()
    script = root/'test.script'
    script.write_text('s1+1200 move 300 400\ns1+1900 dump\ns1+7600 dump\n'
                      + (CLICKS if click else 's1+8700 quit\n'))
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(root), TMPDIR=str(root),
               SDL_AUDIO_DRIVER='dummy', RA2_NATIVE_SETTINGS=str(root/'settings'),
               RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_LOG_STDERR='1', RA2_NATIVE_NO_RELAUNCH='1',
               RA2_NATIVE_TEST_LAN_LOOPBACK='1', RA2_NATIVE_IPX_PORT='49424',
               RA2_NATIVE_FOCUS_PAUSE='1', RA2_NATIVE_DIALOG_LOG='1', RA2_NATIVE_SCRIPT_AS_USER='1',
               RA2_NATIVE_ENHANCEMENTS='vsync=on',
               RA2_NATIVE_WINDOW_DUMP=str(root/'shot'), RA2_NATIVE_WINDOW_DUMP_LOG='1',
               RA2_NATIVE_WINDOW_DUMP_MS='1400', RA2_NATIVE_WINDOW_SIZE='1152x720',
               MO_GRAPHICS='modern', MO_DISPLAY_MODE='auto', MO_CONTROL_LOG='1',
               MO_PRESENT_TIMING='1', MO_METAL_TIMING='1')
    if click:
        # Pin a Standard land map in the temporary profile. Islands would
        # intentionally reject the first (1939) mark.
        (w/'RA2MD.INI').write_text('[MultiPlayer]\nSide=UnitedStates\nGameMode=1\n'
                                   '[Skirmish]\nGameMode=1\nScenIndex=4\nTechLevel=10\n')
        env.update(RA2_NATIVE_MSG_LOG='1', MO_ERA_LOG='1')
    cmd = [exe, '--data-dir', exe.parents[1]/'Resources/Game', '--write-dir='+str(w),
           '--input-script='+str(script), '--game-args=-noaudio -CD.', '--run-to=never', '--run-seconds=130']
    log = root/'run.log'
    with window_helper() as helper, log.open('w') as out, subprocess.Popen(cmd, cwd=root, env=env, stdout=out,
            stderr=subprocess.STDOUT, start_new_session=True) as game:
        def wait_for(pattern, timeout):
            until = time.monotonic()+timeout
            while game.poll() is None and time.monotonic() < until:
                text = log.read_text(errors='replace')
                if re.search(pattern, text, re.M):
                    return text
                time.sleep(.05)
            raise RuntimeError(f'Did not observe {pattern} in {log}')
        try:
            pid = str(game.pid)
            wait_for('reached menu ', 105)
            subprocess.run([helper, 'show', pid, exe], check=True, timeout=5)
            wait_for('reached menu-settled', 12)
            wait_for(DUMP.pattern+r'(?:[^\n]*\n)*?mo-present ', 6)
            subprocess.run([helper, 'hide', pid, exe], check=True, timeout=5)
            wait_for(DUMP.pattern+r'(?:[^\n]*\n)*?host: focus lost: pause', 2)
            time.sleep(1.65)
            subprocess.run([helper, 'unhide', pid, exe], check=True, timeout=5)
            require(game.wait(timeout=35 if click else 15) == 0, 'Test app exited abnormally')
        finally:
            if game.poll() is None:
                game.terminate()
                try:
                    game.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    game.kill()
    verify(root, click)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('app', type=Path, nargs='?', default=DEFAULT)
    parser.add_argument('--click', action='store_true', help='also exercise post-activation Skirmish and Tech Era')
    parser.add_argument('--check', type=Path, help='reinspect existing logs and captures only')
    args = parser.parse_args()
    if args.check:
        script = args.check/'test.script'
        verify(args.check, args.click or (script.is_file() and script.read_text().endswith(CLICKS)))
    else:
        exercise(args.app, args.click)
