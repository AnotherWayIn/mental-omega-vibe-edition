# SPDX-License-Identifier: GPL-3.0-or-later
"""Play a real Digital Demon encounter to test SHINBOT's zero passenger survival rules.

Use the f32020 checkpoint and recorded mouse and unit inputs. There is no
damage override or forced destruction. This is an encounter, not a win test.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from test_demon import app, check_assets

HERE = Path(__file__).resolve().parent
RUN = HERE / 'demon05/u-k783t4i4'
START, END = 32020, 40980
INPUTS = {
    'original-input.SAV': '843ccd50ec7124a62e5e5851633e79ee76af2b3a5976aa3db74ab5eb1b295e93',
    'orders.txt': 'ceb4e3ccd2a3022b1f4b8ba3cd30668e9f14af1642b837ddc1a09d50f4a01cce',
    'play.script': '3ae6e332a45d44951847b65f4e22907f119a36431a988295bc2989cd4f3e4ff1',
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def units(trace):
    """Every unit listing terminates with the absolute observed frame number."""
    group = []
    for row in trace.splitlines():
        hit = re.match(r'^harness-list h\d+p? (SHINBOT|SUPR|DUNE) ', row)
        if hit:
            group.append(hit[1])
        snapshot = re.match(r'^harness-order \+(\d+) list: (\d+)', row)
        if snapshot:
            require(int(snapshot[2]) > 0, 'Empty unit listing')
            yield int(snapshot[1]), Counter(group)
            group = []


def verify(trace):
    require(trace.count('resume: loaded RD.SAV') == 1, 'Expected one native reload')
    require('harness-order +32021 players:' in trace, 'Wrong starting checkpoint')
    require(not re.search(r'force-end:|unrecovered|signal \d|crash:', trace, re.I), 'Invalid run')
    require(re.findall(r'^soak-end (.*)$', trace, re.M) == [f'ADEMON.MAP played at frame {END}'],
            'The encounter did not reach its observation window')
    require(re.search(r'^harness-order \d+ clickplayer JUMPJET all SHINBOT .*: [1-9]\d*$', trace, re.M),
            'No player attack against the Shinbot')
    destroyed = re.findall(r'^soak-trigger (\d+) gone 01000536 \[SHIN\]/8\. Destroyed$', trace, re.M)
    require(len(destroyed) == 1, 'Expected one ordinary destruction of the Shinbot')
    event_frame = int(destroyed[0])
    require('harness-locals 15:1 ' in trace, 'Shinbot objective did not complete')
    records = [s for s in trace.splitlines() if s.startswith('mo-survivor ') and ' SHINBOT ' in s]
    require(len(records) == 2, f'Expected two passenger decisions, got {records}')
    checked = []
    decisions = set()
    for row in records:
        match = re.fullmatch(r'mo-survivor f(\d+) SHINBOT (SUPR|DUNE) rank \d+ chance 0 survived 0', row)
        require(match, f'Unexpected passenger outcome {row}')
        decisions.add(int(match[1]))
        checked.append(match[2])
    require(sorted(checked) == ['DUNE', 'SUPR'], 'Missing or duplicate passengers')
    require(len(decisions) == 1, 'Both passengers must resolve together')
    frame = decisions.pop()
    # The campaign trigger is observed up to two frames after the death.
    require(0 <= event_frame - frame <= 2, 'Passenger decisions do not match the destruction')
    before = after = 0
    for t, roster in units(trace):
        if t < frame:
            require(roster == Counter(['SHINBOT', 'SUPR', 'DUNE']), f'Wrong original payload at {t}: {roster}')
            before += 1
        elif t > frame:
            require(not roster, f'Unexpected survivor or extra spawn at {t}: {roster}')
            after += 1
    require(before and after >= 2, 'Need unit listings on both sides of the destruction')
    return dict(destroyed=frame, trigger_frame=event_frame, decisions=records, rosters_before=before, rosters_after=after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, default=app/'Resources/Game')
    args = parser.parse_args()
    check_assets(args.data_dir)
    binary = args.binary.resolve()
    digest = sha(binary.read_bytes())
    inputs = {name: (RUN / name).read_bytes() for name in INPUTS}
    require({name: sha(value) for name, value in inputs.items()} == INPUTS, 'Recorded inputs changed')
    out = Path(tempfile.mkdtemp(dir=HERE, prefix='passengers-'))
    print(out, flush=True)
    print('Executable SHA-256', digest, flush=True)
    write = out/'w'
    write.mkdir()
    (write/'RD.SAV').write_bytes(inputs['original-input.SAV'])

    def commands(name):
        for line in inputs[name].decode().splitlines():
            if line.startswith('+') or int(line.split()[0]) <= END - START:
                yield line

    # Hold the unrelated scientist flight at its safe landing pad. On the
    # current engine he can die on that flight before the Shinbot fight.
    # Retain the original deploy order to unload him at the pad, as well
    # as all combat and sidebar inputs at their recorded times.
    orders = [line for line in commands('orders.txt')
              if not re.match(r'^\d+ moveplayer (?:SHAD|SSRV) ', line)]
    # This patrol approaches later than on the original development build.
    # Leave the air wing engaged instead of withdrawing mid-attack.
    orders.remove('8030 moveplayer JUMPJET all 60 104')
    # Extra read-only listings catch any delayed ejections after the death.
    orders.append('+39337/50 list')
    script = out/'play.script'
    script.write_text('\n'.join([*commands('play.script'), f'{END + 10} quit']) + '\n')
    (out/'orders.txt').write_text('\n'.join(orders) + '\n')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(out), TMPDIR=str(out),
               SDL_AUDIO_DRIVER='dummy', SDL_VIDEO_DRIVER='dummy', MO_CREW_LOG='1', MO_ACTION_LOG='1',
               MO_DIFFICULTY='0', MO_TEST_RENDER_BATCH='1', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_SOAK='250', RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_END=str(END), RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_CRASH_TRACE='1',
               RA2_NATIVE_ORDERS='; '.join(orders))
    cmd = [binary, '--data-dir', args.data_dir.resolve(), '--write-dir='+str(write),
           '--input-script='+str(script), '--run-to=soak-end', '--run-seconds=600',
           '--game-args=-noaudio -CD.', '--load-save=RD.SAV']
    log = out/'run.log'
    with log.open('w') as stream:
        subprocess.run(cmd, cwd='/', env=env, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=630)
    result = verify(log.read_text(errors='replace'))
    require(digest == sha(binary.read_bytes()), 'Test binary changed during play')
    result.update(binary_sha256=digest, recorded_inputs=INPUTS, run_log_sha256=sha(log.read_bytes()),
                  orders_sha256=sha((out/'orders.txt').read_bytes()), script_sha256=sha(script.read_bytes()))
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS Digital Demon SHINBOT destroyed at frame', result['destroyed'], 'with no ejected passengers')


if __name__ == '__main__':
    main()
