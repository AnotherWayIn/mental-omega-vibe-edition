# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise Customize Battle with an isolated profile, dummy SDL and loopback only.

python3 -B mo/vibe39/search_test.py --app '...app' --snap [--lan]
python3 -B mo/vibe39/search_test.py --verify /path/printed/by/test [--lan]
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def script(lan, snap):
    events = (['d1+2400 click @ctl=1400', 'd2+2900 click @ctl=1740'] if lan else
              ['d1+2400 click @ctl=1667', 'd2+2100 click @ctl=1401'])
    events.append('d3+3000 click @ctl=1450')
    dialog, t = 4, 2100

    def send(event, gap=250):
        nonlocal t
        events.append(f'd{dialog}+{t} {event}')
        t += gap

    def type_text(text):
        for c in text:
            send('key ' + ('Space' if c == ' ' else c), 160)

    def capture():
        nonlocal t
        t += 300
        if snap:
            send('dump')

    capture()
    type_text('sun')              # Search directly on opening, no mouse focus required.
    capture()
    send('key Up')
    send('key Down')
    type_text('stroke')
    capture()
    type_text('z')                # Zero matches should leave the selected map intact.
    capture()
    send('key Backspace')
    send('key Escape')
    send('key Home')              # Leave search and return to ordinary navigation.
    send('key Tab')
    send('click 160 135')
    send('key End', 500)         # Challenge Hard, or Co-Op Mental on a LAN host.
    type_text('low rider' if lan else 'freedom')
    capture()
    send('click 160 135')
    send('key Home', 500)
    type_text('lost')             # Mode changes must clear the previous search.
    send('key Down')
    send('key Up')
    capture()
    send('click @ctl=1472')       # Cancel with a live query, reopen on original scenario.
    events.append('d5+2700 click @ctl=1450')
    dialog, t = 6, 2100
    type_text('lost alley')
    capture()
    send('click @ctl=1733')
    events.append('d7+2600 quit')
    return '\n'.join(events) + '\n'


def run(args):
    app = args.app.resolve() / 'Contents'
    exe = app / 'MacOS/MentalOmega'
    d = Path(tempfile.mkdtemp(dir=HERE, prefix='search-'))
    print(d, flush=True)
    print('sha256', hashlib.sha256(exe.read_bytes()).hexdigest(), flush=True)
    (d / 'script').write_text(script(args.lan, args.snap))
    (d / 'RA2MD.INI').write_text(f'''[MultiPlayer]
Handle=41,6c,70,68,61,
Side=UnitedStates
Color=2
GameMode=1
[{'LAN' if args.lan else 'Skirmish'}]
GameMode=1
ScenIndex=4
GameSpeed=2
Slot01=4,1,0
Slot02=3,-2,-2
Slot03=3,-2,-2
''')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(d), TMPDIR=str(d),
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy', MO_DUMP_MAPS='1',
               RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_SCRIPT_AS_USER='1',
               RA2_NATIVE_DIALOG_LOG='1', RA2_NATIVE_LIST_LOG='1', RA2_NATIVE_CRASH_TRACE='1',
               RA2_NATIVE_SETTINGS=str(d/'settings'), RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_TEST_LAN_LOOPBACK='1', RA2_NATIVE_IPX_PORT=str(args.port),
               MO_GRAPHICS='modern', MO_DISPLAY_MODE='auto', RA2_NATIVE_USABLE_POINTS='1440x900',
               RA2_NATIVE_WINDOW_SIZE='1152x720', MO_CONTROL_LOG='1', RA2_NATIVE_NO_RELAUNCH='1')
    if args.snap:
        env.update(RA2_NATIVE_WINDOW_DUMP=str(d/'shot'), RA2_NATIVE_WINDOW_DUMP_MS='600000')
    with (d/'run.log').open('w') as out:
        subprocess.run([exe, '--data-dir', app/'Resources/Game', '--write-dir='+str(d),
                        '--input-script='+str(d/'script'), '--run-to=never', '--run-seconds=150',
                        '--game-args=-noaudio -CD.'], env=env, cwd=d, stdout=out,
                       stderr=subprocess.STDOUT, timeout=240, check=True)
    return d


def check(d, lan):
    log = (d/'run.log').read_text(errors='replace')
    assert 'unknown key' not in log and 'no point for' not in log
    modes = list(map(int, re.findall(r'^mo-map-list id (\d+)', log, re.M)))
    assert modes[0] == modes[-1] == 1 and (25 if lan else 23) in modes, modes
    names = re.findall(r'^list text id 1363: (.+)$', log, re.M)[:587]
    assert names[352] == '(4) Sunstroke' and names[287] == '(4) Lost Alley'
    rows = [tuple(map(int, m)) for m in re.findall(
        r'^mo-map-find length (\d+) hits (\d+) row (-?\d+)', log, re.M)]
    print('find', rows)
    for term, direction in [('sun', -1), ('lost', 1)]:
        matches = [i for i, name in enumerate(names) if term in name.lower()]
        first = next(i for i, data in enumerate(rows) if data[:2] == (len(term), len(matches))
                     and data[2] in matches)
        a, b, c = rows[first:first+3]
        assert a == c and b[2] == matches[(matches.index(a[2])+direction) % len(matches)], (a,b,c)
    i = rows.index((9, 1, 352))
    assert rows[i:i+3] == [(9, 1, 352), (10, 0, 352), (9, 1, 352)]
    assert (9 if lan else 7, 1, 0) in rows and rows[-1] == (10, 1, 287)
    visible = [tuple(map(int, pair)) for pair in re.findall(
        r'^mo-rows 1363 top(\d+) height19 shown587 .* choice(\d+)', log, re.M)]
    for expected in (352, 0, 287):
        assert any(row == expected and top <= row < top + 18 for top, row in visible), visible
    for name in ('sunstroke', 'coop_ala' if lan else 'c_freedom', 'lostalley'):
        assert f'mo-preview {name}.yrm ' in log, name
    assert 'mo-preview borderorder.yrm ' in log.split('dialog shown #5')[-1]
    accepted = re.findall(r'^mo-map-use id (\d+) session (\d+) index (\d+) file (\S+)', log, re.M)
    assert accepted == [('1', '3' if lan else '5', '2', 'lostalley.yrm')], accepted
    print('PASS', 'LAN' if lan else 'Skirmish', 'search, cycling, editing, mode reset, preview, cancel and scenario ID')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=HERE/'private/Mental Omega Vibe Edition.app')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--lan', action='store_true')
    parser.add_argument('--snap', action='store_true')
    parser.add_argument('--port', type=int, default=36543)
    args = parser.parse_args()
    check(args.verify or run(args), args.lan)
