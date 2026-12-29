# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the packaged campaigns and play through real score-screen transitions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import tempfile

from content import Mix, here
from progression import parse_ini, verify_progression
from solo_app import selected_app, verify_inputs


def run_win(binary, private, result, mission, first, second):
    path = result / mission
    path.mkdir()
    script = path / 'win.script'
    # Continue on the first post-victory score screen, then stop in mission two.
    script.write_text('d1+3000 click 720 560\n320 quit\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('MO_', 'RA2_NATIVE_'))}
    env.update(HOME=str(path), TMPDIR=str(path), RA2_NATIVE_SETTINGS=str(path/'settings'),
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy',
               MO_MISSION_ID=mission, MO_DIFFICULTY='2', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_CRASH_TRACE='1',
               RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_UNCAPPED='1',
               RA2_NATIVE_DIALOG_LOG='1', RA2_NATIVE_FORCE_END='100',
               RA2_NATIVE_ORDERS='60 scenario; 280 scenario')
    log = path / 'run.log'
    cmd = [binary, '--data-dir', private, '--write-dir=' + str(path / 'w'),
           '--input-script=' + str(script), '--run-to=never', '--run-seconds=280',
           '--game-args=-noaudio -CD.']
    with log.open('w') as stream:
        proc = subprocess.run(cmd, env=env, cwd='/', stdout=stream,
                              stderr=subprocess.STDOUT, timeout=310)
    text = log.read_text(errors='replace').lower()
    scenarios = re.findall(r'^harness-scenario (\S+)', text, re.M)
    passed = (proc.returncode == 0 and scenarios == [first, second] and
              f'force-end: win at frame 100 in {first}' in text and
              'harness-order 280 scenario: 1' in text and
              'signal ' not in text and 'unrecovered' not in text)
    print(first, '->', second, 'PASS' if passed else f'FAIL see {log}', flush=True)
    return passed


def main():
    app = selected_app()/'Contents'
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--binary', type=Path, default=app / 'MacOS/MentalOmega')
    args.add_argument('--data-dir', type=Path, default=app / 'Resources/Game')
    args.add_argument('--graph-only', action='store_true')
    args.add_argument('--unstaged', action='store_true',
                      help='Test the embedded mapselmo.ini before staging mapselmd.ini')
    args.add_argument('--jobs', type=int, default=1)
    args.add_argument('missions', nargs='*', help='Battle IDs, default is all four openings')
    a = args.parse_args()
    source = a.data_dir.resolve()
    verify_inputs(a.binary, source)
    mixes = [Mix(f) for f in sorted(source.glob('expandmd*.mix'), reverse=True)]

    def read(name):
        return next((b for m in mixes if (b := m.get(name)) is not None), None)

    battle = (source / 'battlemd.ini').read_bytes()
    mapsel = read('mapselmo.ini')
    if not a.unstaged and (source / 'mapselmd.ini').read_bytes() != mapsel:
        raise ValueError('Staged map selector differs from the supplied progression')
    routes = verify_progression(battle, mapsel, read)
    menu = parse_ini(battle)
    entries = {key: menu[key]['scenario'].lower() for key in menu['Battles'].values()}
    # Independent cross-check against the order of story missions in battlemo.
    if ([name for route in routes.values() for name in route[:-1]] != list(entries.values())[:78]
            or [route[-1] for route in routes.values()] != list(entries.values())[-4:]):
        raise ValueError('Campaign progression diverges from the mission list')
    print('PASS 101 maps, 78 transitions, 4 epilogues, 19 standalone operations', flush=True)
    if a.graph_only:
        return
    edges = {x: y for route in routes.values() for x, y in zip(route, route[1:])}
    missions = a.missions or ['all1', 'sov1', 'EPEACE', 'FNOBODY']
    result = Path(tempfile.mkdtemp(dir=here, prefix='progression-'))
    print('Logs', result, flush=True)
    with tempfile.TemporaryDirectory(dir=result) as folder:
        private = Path(folder)
        # APFS copy-on-write copies leave the app's data and signed bundle intact.
        files = [p for p in source.iterdir() if p.is_file() and p.suffix != '.yrm'
                 and p.name != 'mapselmd.ini']
        subprocess.run(['/bin/cp', '-c', *files, private], check=True)
        (private / 'mapselmd.ini').write_bytes(mapsel)
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            runs = [pool.submit(run_win, a.binary.resolve(), private, result,
                                key, entries[key], edges[entries[key]]) for key in missions]
            if not all([run.result() for run in runs]):
                raise SystemExit(1)


if __name__ == '__main__':
    main()
