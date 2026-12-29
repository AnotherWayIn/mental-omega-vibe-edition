# SPDX-License-Identifier: GPL-3.0-or-later
"""Check per-unit healing from two unmodified campaigns with injured starting units."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

from content import Mix, data


here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app/Contents'
# Mission, unit, initial cell, health before the first AI tick, amount per tick.
cases = [('SFATAL', 'GRUMBLE', '118,96', 776, 2),
         ('AHAMARTIA', 'STARDUSTA', '124,288', 625, 20)]


def verify(trace, key, unit, position, initial, amount):
    if re.search(r'force-end:|unrecovered|signal \d|crash:|resume: loaded', trace, re.I):
        raise ValueError('Abnormal game run or a continuation from save')
    if f'soak-end {key}.MAP played at frame 400' not in trace:
        raise ValueError('Missing mission endpoint')
    if f'mo-heal rule {unit} amount {amount} ' not in trace:
        raise ValueError('Missing scenario healing rule')
    pattern = rf'^mo-heal f(\d+) {unit} id(\d+) \+(\d+) hp(\d+)$'
    ticks = [tuple(map(int, m)) for m in re.findall(pattern, trace, re.M)]
    # The native RepairRate reads .03 as a single-precision float, then
    # truncates the number of ticks in that interval to 26.
    if not ticks:
        raise ValueError('No observed healing')
    expected = [(f, ticks[0][1], amount, initial + amount*(i+1))
                for i, f in enumerate(range(0, 400, 26))]
    if ticks != expected:
        raise ValueError((unit, ticks))
    # Verify actual mission state separately from the healing trace.
    positions = re.findall(rf'^harness-list h\d+p? {unit} r1 s(\d+) @{position} ', trace, re.M)
    expected_hp = [initial + amount*(1 + f//26) for f in range(1, 400, 60)]
    if list(map(int, positions)) != expected_hp:
        raise ValueError((unit, positions))
    print('PASS', key, unit, 'healed', amount, 'per interval over', len(ticks),
          'ticks, HP', initial, 'to', ticks[-1][-1], flush=True)


def run(exe, game, case):
    key = case[0]
    name = key + '.MAP'
    if any(p.name.upper() == name for p in game.iterdir()):
        raise ValueError('Loose scenario override in data directory')
    for archive in sorted(game.glob('expandmd*.mix'), reverse=True):
        raw = Mix(archive).get(name)
        if raw:
            if raw != data(name):
                raise ValueError('Unexpected map contents for ' + key)
            break
    else:
        raise ValueError('Missing scenario ' + key)
    folder = Path(tempfile.mkdtemp(dir=here, prefix='heal-'+key+'-'))
    print('Log', folder/'run.log', flush=True)
    script = folder/'play.script'
    script.write_text('1 move 316 300\n430 quit\n')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='200', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SOAK_END='400', RA2_NATIVE_UNCAPPED='1',
               MO_MISSION_ID=key, MO_DIFFICULTY='0', MO_HEAL_LOG='1', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_ORDERS='+1/60 list', RA2_NATIVE_CRASH_TRACE='1',
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    with (folder/'run.log').open('w') as log:
        subprocess.run([exe, '--data-dir', game, '--write-dir='+str(folder/'w'),
                        '--input-script='+str(script), '--run-to=soak-end',
                        '--run-seconds=240', '--game-args=-noaudio -CD.'],
                       env=env, stdout=log, stderr=subprocess.STDOUT, cwd='/', timeout=260, check=True)
    verify((folder/'run.log').read_text(errors='replace'), *case)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--binary', type=Path, default=app/'MacOS/MentalOmega')
    cli.add_argument('--data-dir', type=Path, default=app/'Resources/Game')
    args = cli.parse_args()
    print('Executable SHA-256', sha256(args.binary.read_bytes()).hexdigest())
    if (args.data_dir/'rulesmd.ini').read_bytes() != data('rulesmo.ini'):
        raise ValueError('Unexpected game rules')
    for case in cases:
        run(args.binary.resolve(), args.data_dir.resolve(), case)
