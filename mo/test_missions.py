# SPDX-License-Identifier: GPL-3.0-or-later
"""Check all four campaign openings on Hard, including their actual battlefield views."""
from hashlib import file_digest
from pathlib import Path
import re
import subprocess
import tempfile

from PIL import Image
from solo_app import catalog_errors, check_campaign, selected_app, verify_inputs
from vibe39.game_session import one_match


MISSIONS = [('all1', 'AREDDAWN'), ('sov1', 'SBLEED'), ('EPEACE', 'EPEACE'), ('FNOBODY', 'FNOBODY')]


def visible_fraction(screen):
    """Exclude messages, radar, production sidebar and command bar from the check."""
    if screen.size != (800, 600):
        raise ValueError(f'Expected 800x600 game image, got {screen.size}')
    area = screen.crop((32, 176, 600, 532))
    levels = area.convert('L').histogram()
    return sum(levels[12:])/sum(levels)


def view_errors(trace):
    """A valid view should return control to the player and stay put without input."""
    errors = []
    views = re.findall(r'^harness-view (-?\d+,-?\d+) locked (\d+) zoom [\d.]+ frame (\d+)$', trace, re.M)
    if [(locked, tick) for _, locked, tick in views] != [('1', '900'), ('0', '1400'), ('0', '2100')]:
        errors.append('missing camera probes or unexpected opening control state')
    elif views[1][0] != views[2][0]:
        errors.append('the camera drifted after the introduction')
    # The host always saves a startup image before it plays the script.
    markers = re.findall(r'^(?:host: window dump \d+|harness-order \d+ view: -?\d+)$', trace, re.M)
    if markers != ['host: window dump 0', 'harness-order 900 view: 1', 'harness-order 1400 view: 1',
                   'host: window dump 1', 'harness-order 2100 view: 1']:
        errors.append('expected the gameplay capture between the second and last camera probes')
    return errors


def run(binary, game, root, key, scenario):
    print(scenario, 'map SHA-256', check_campaign(game, scenario), flush=True)
    folder = root/key
    folder.mkdir()
    script = folder/'play.script'
    # Dummy video has no mouse events. A pointer at (0, 0) scrolls the
    # opening offscreen as soon as the cinematic returns control.
    script.write_text('1 move 316 300\n2100 dump\n2102 quit\n')
    checkpoints = [900, 1400, 2100]
    orders = '; '.join(f'{frame} view; {frame} rects' for frame in checkpoints)
    with tempfile.TemporaryDirectory(dir=folder) as profile, (folder/'run.log').open('w') as log:
        scratch = Path(profile)
        env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=profile, TMPDIR=profile,
                   RA2_NATIVE_SETTINGS=str(scratch/'settings'), SDL_VIDEO_DRIVER='dummy',
                   SDL_AUDIO_DRIVER='dummy', RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_IGNORE_FOCUS='1',
                   RA2_NATIVE_CRASH_TRACE='1', RA2_NATIVE_WINDOW_DUMP=str(scratch/'win'),
                   RA2_NATIVE_WINDOW_DUMP_MS='999999', RA2_NATIVE_WINDOW_DUMP_LOG='1',
                   RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='120', RA2_NATIVE_SOAK_SEED='1',
                   RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_ORDERS=orders, MO_ACTION_LOG='1',
                   MO_MISSION_ID=key, MO_DIFFICULTY='2')
        proc = subprocess.run([binary, '--data-dir', game, '--write-dir='+str(scratch/'w'),
                               '--input-script='+str(script), '--run-to=never', '--run-seconds=110',
                               '--game-args=-noaudio -CD.'], env=env, cwd='/', stdout=log,
                              stderr=subprocess.STDOUT, timeout=140)
        trace = (folder/'run.log').read_text(errors='replace')
        errors = catalog_errors(trace, scenario+'.MAP', 2, checkpoints, proc.returncode)
        errors.extend(view_errors(trace))
        shot = scratch/'win.1.bmp'
        if not shot.is_file():
            errors.append('no battlefield image')
        else:
            with Image.open(shot) as image:
                image.save(folder/'last.png')
                fraction = visible_fraction(image)
            print(scenario, f'{fraction:.1%} visible in the tactical area', flush=True)
            if fraction < .25:
                errors.append('battlefield is blank or almost entirely dark')
    print(scenario, 'frames', checkpoints[-1], 'FAIL '+', '.join(errors) if errors else 'PASS', flush=True)
    return not errors


def main():
    app = selected_app()/'Contents'
    binary, game = app/'MacOS/MentalOmega', app/'Resources/Game'
    verify_inputs(binary, game)
    root = Path(tempfile.mkdtemp(dir=Path(__file__).resolve().parent, prefix='openings-'))
    print(root, flush=True)
    with binary.open('rb') as stream:
        print('Executable SHA-256', file_digest(stream, 'sha256').hexdigest(), flush=True)
    with one_match():
        results = [run(binary, game, root, key, scenario) for key, scenario in MISSIONS]
    if not all(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
