# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise Customize Battle with an isolated profile, dummy SDL and loopback only.

python3 -B mo/vibe39/search_test.py --app '...app' --snap [--lan]
python3 -B mo/vibe39/search_test.py --app '...app' --all-modes [--lan]
python3 -B mo/vibe39/search_test.py --app '...app' --previews
To check a saved log, replace --app with --verify /path/printed/by/test.
Pass the same --lan, --all-modes or --previews flags used for the run.
This reads the recorded UI events only. A fresh run also checks the files.
"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
from game_session import one_match

HERE = Path(__file__).resolve().parent
LAN_ONLY = {3, 20, 24, 25}
# Sorted filename and mode memberships from the 3.3.6 catalog and 12 local extras.
MAP_TAGS = '9ff6518225fc106523938c4687e18318b4a173e65d35c37127ea099e1b158dee'
MAP_FILES = '69e95f3dcce19fe4e84a25f3bebb35cd9b6ebb7088ba5d2004f4ed886d9c18b6'
# Visible titles in mode and catalog order, including Basic.Name for the extra maps.
SKIRMISH_LABELS = '29314ef947453bf25b44e1f5375e5d9f9457d6df4134fc8b6b4f0e8dc861f506'
LAN_LABELS = '2d6bcc65f66480923bff74a6927a6ffb490f1c3b55c3c4cc3ccd97fe43060311'
# These LAN lists together cover the entire catalog once.
PREVIEW_LISTS = {1: 587, 3: 36, 12: 40, 13: 28, 14: 10, 15: 32, 17: 23, 21: 22}


def signature(rows):
    text = ''.join(f'{name} {value}\n' for name, value in sorted(rows.items()))
    return hashlib.sha256(text.encode('ascii')).hexdigest()


def check_files(game):
    paths = [path for path in game.iterdir() if path.suffix.lower() == '.yrm']
    assert len(paths) == 778, f'Expected 778 installed maps, found {len(paths)}'
    paths.extend([game/'moindex.ini', game/'mpmodesmd.ini'])
    paths.extend(game/f'momode{i:02d}.ini' for i in range(1, 26))
    rows = {}
    for path in paths:
        with path.open('rb') as source:
            rows[path.name.lower()] = hashlib.file_digest(source, 'sha256').hexdigest()
    assert signature(rows) == MAP_FILES, 'Unexpected map files, mode definitions or catalog'
    print('PASS installed map files and mode definitions', flush=True)


def check_modes(log, lan, previews=False):
    session = 3 if lan else 5
    modes = set(range(1, 26))
    visible = modes if lan else modes - LAN_ONLY
    maps = re.findall(r'^mo-map (\S+) \d+ \d+ (.+)$', log, re.M)
    assert len(maps) == len(dict(maps)) == 778
    assert signature(dict(maps)) == MAP_TAGS, 'Wrong map-to-mode memberships'
    counts = Counter(int(tag[1:]) for _, tags in maps for tag in tags.split(','))
    assert counts.keys() == modes
    seen = set()
    for match in re.findall(r'^mo-mode id (\d+) session (\d+) visible (\d+) maps (\d+) filter m(\d+)$', log, re.M):
        mode, source, shown, count, tag = map(int, match)
        assert mode == tag and source == session and shown == (mode in visible), match
        assert count == counts[mode] and count > 0, match
        seen.add(mode)
    assert seen == modes, modes - seen
    # The script opens Customize Battle twice. Both mode selectors must agree.
    titles = re.findall(r'^list text id 1771: (.*)$', log, re.M)
    labels = dict(zip(sorted(visible), titles))
    assert titles == list(labels.values()) * 2 and len(labels) == len(visible)
    opened = {}
    start = 0
    for match in re.finditer(r'^mo-map-list id (\d+) session (\d+) eligible (\d+) rows (\d+)$', log, re.M):
        mode, source, eligible, size = map(int, match.groups())
        names = re.findall(r'^list text id 1363: (.*)$', log[start:match.start()], re.M)
        assert mode in visible and source == session, match.group()
        assert eligible == size == counts[mode] == len(names), (match.group(), len(names))
        assert all(name.strip() for name in names), f'Blank map name in mode {mode}'
        start = match.end()
        rows = '\n'.join([labels[mode]] + names)
        assert opened.setdefault(mode, rows) == rows, f'Inconsistent list for {labels[mode]}'
    assert opened.keys() == visible, f'Modes never opened: {sorted(visible - opened.keys())}'
    assert signature(opened) == (LAN_LABELS if lan else SKIRMISH_LABELS), 'Wrong map names or order'
    images = re.findall(r'^mo-preview-image (\S+) (\d+)x(\d+) loaded (\d+)$', log, re.M)
    selected = re.findall(r'^mo-preview (\S+) starts \d+', log, re.M)
    assert selected and selected == [name for name, *_ in images], 'Missing preview response'
    assert all(ok == '1' and int(w) and int(h) for _, w, h, ok in images), 'Preview failed to load'
    if previews:
        missing = dict(maps).keys() - set(selected)
        assert not missing, f'{len(missing)} previews missing, first ten: {sorted(missing)[:10]}'
        print('PASS all', len(maps), 'map previews through Customize Battle')
    print('PASS', len(opened), 'visible modes,', len(maps), 'maps and', sum(counts[m] for m in opened),
          'listed rows across all modes')


def script(lan, snap, all_modes=False, previews=False):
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
    if all_modes:
        send('key Home', 500)
        for _ in range(24 if lan else 20):
            send('key Down', 450)
        send('key Home', 500)
    if previews:
        for mode, count in PREVIEW_LISTS.items():
            # Return to the first mode even if the list scrolled on the last page.
            send('click 160 135')
            send('key Home')
            for _ in range(mode-1):
                send('key Down', 250)
            send('click 390 135')
            send('key Home')
            for _ in range(count-1):
                send('key Down', 170)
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


@one_match()
def run(args):
    app = args.app.resolve() / 'Contents'
    exe = app / 'MacOS/MentalOmega'
    if args.all_modes:
        check_files(app/'Resources/Game')
    reports = HERE/'repro'
    reports.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=reports, prefix='search-'))
    print(d, flush=True)
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    print('sha256', digest, flush=True)
    (d / 'script').write_text(script(args.lan, args.snap, args.all_modes, args.previews))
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
    limit = 360 if args.previews else 150
    with (d/'run.log').open('w') as out:
        subprocess.run([exe, '--data-dir', app/'Resources/Game', '--write-dir='+str(d),
                        '--input-script='+str(d/'script'), '--run-to=never', f'--run-seconds={limit}',
                        '--game-args=-noaudio -CD.'], env=env, cwd=d, stdout=out,
                       stderr=subprocess.STDOUT, timeout=limit+90, check=True)
    assert hashlib.sha256(exe.read_bytes()).hexdigest() == digest
    return d


def check_return(log, lan):
    """Confirm the lobby after Cancel, then the changed selection after Use Map."""
    assert not re.search(r'signal \d+|unrecovered|assertion failed|fatal error|crash:', log, re.I)
    dialogs = list(re.finditer(r'^dialog shown #(\d+)\b', log, re.M))
    assert [int(d[1]) for d in dialogs] == list(range(1, 8)), 'Incomplete dialog sequence'
    cancelled = log[dialogs[4].end():dialogs[5].start()]
    reopened = log[dialogs[5].end():dialogs[6].start()]
    shutdown = list(re.finditer(r'^host: (quit requested|quitting)$', log, re.M))
    assert [s[1] for s in shutdown] == ['quit requested', 'quitting']
    assert shutdown[0].start() > dialogs[6].end()
    returned = log[dialogs[6].end():shutdown[0].start()]
    for section, expected in [(cancelled, 'borderorder.yrm'), (returned, 'lostalley.yrm')]:
        assert re.findall(r'^mo-preview (\S+) starts \d+$', section, re.M) == [expected]
        images = re.findall(r'^mo-preview-image (\S+) [1-9]\d*x[1-9]\d* loaded 1$', section, re.M)
        assert images == [expected], f'Missing lobby preview for {expected}'
    accepted = re.findall(r'^mo-map-use id (\d+) session (\d+) index (\d+) file (\S+)', reopened, re.M)
    assert log.count('mo-map-use ') == 1
    assert accepted == [('1', '3' if lan else '5', '2', 'lostalley.yrm')], accepted


def check(d, lan, all_modes=False, previews=False):
    log = (d/'run.log').read_text(errors='replace')
    check_return(log, lan)
    if all_modes:
        check_modes(log, lan, previews)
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
    print('PASS', 'LAN' if lan else 'Skirmish', 'search, cycling, editing, mode reset, preview, cancel and scenario ID')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=HERE.parents[2]/'Mental Omega Vibe Edition.app')
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--lan', action='store_true')
    parser.add_argument('--all-modes', action='store_true', help='Check all installed maps and open every available mode')
    parser.add_argument('--previews', action='store_true', help='Open every map preview. Includes --lan and --all-modes')
    parser.add_argument('--snap', action='store_true')
    parser.add_argument('--port', type=int, default=36543)
    args = parser.parse_args()
    if not __debug__:
        parser.error('Use Python with assertions enabled')
    if args.previews:
        args.lan = args.all_modes = True
    check(args.verify or run(args), args.lan, args.all_modes, args.previews)
